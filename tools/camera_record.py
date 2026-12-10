"""Onboard Camera Module 3 recording. Camera-only mode never opens a serial device."""
import argparse
from contextlib import contextmanager
import fcntl
import json
from pathlib import Path
import select
import shutil
import signal
import subprocess
import sys
import threading
import time


def save_json(path, data):
    pending = path.with_suffix('.tmp')
    pending.write_text(json.dumps(data) + '\n')
    pending.replace(path)


def read_state(directory):
    try:
        return json.loads((directory / 'camera.json').read_text())
    except FileNotFoundError:
        return {}


@contextmanager
def record_with_hold(directory):
    # The runner owns the write end. EOF also finalizes the clip if the runner dies.
    command = [sys.executable, str(Path(__file__).resolve()), str(directory)]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as child:
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                state = read_state(directory)
                if child.poll() is not None or state.get('error'):
                    raise RuntimeError(state.get('error', 'Camera recorder exited during startup'))
                if state.get('status') == 'recording':
                    break
                time.sleep(.05)
            else:
                raise RuntimeError('Camera did not write video frames before the startup deadline')
            yield
        finally:
            child.stdin.close()
            try:
                child.wait(timeout=6)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
            if read_state(directory).get('status') not in ('failed', 'saved'):
                save_json(directory / 'camera.json', {'status':'failed', 'error':'Camera did not finalize the clip'})


def has_picture(path):
    import av
    try:
        with av.open(str(path)) as stream:
            return bool(stream.streams.video) and next(stream.decode(video=0), None) is not None
    except (av.error.FFmpegError, OSError, ValueError, EOFError):
        return False


def capture(directory, dry, stopped):
    from libcamera import controls
    from picamera2 import Picamera2
    from picamera2.encoders import H264Encoder
    from picamera2.outputs import PyavOutput

    if shutil.disk_usage(directory).free < 96 * 1024**2:
        raise RuntimeError('Camera needs 96 MiB of free space for video and run logs')
    partial = directory / 'camera.partial.mp4'
    state_path = directory / 'camera.json'
    def clock():
        return time.clock_gettime(time.CLOCK_MONOTONIC)
    errors = []
    first = None
    last = None

    class VideoOutput(PyavOutput):
        def outputframe(self, frame, keyframe=True, timestamp=None, packet=None, audio=False):
            nonlocal first, last
            super().outputframe(frame, keyframe, timestamp, packet, audio)
            if not audio and not errors:
                last = clock()
                if first is None and keyframe:
                    first = last

    with Picamera2() as camera:
        config = camera.create_video_configuration(main={'size':(960, 540), 'format':'RGB888'},
                                                  controls={'FrameRate':20})
        camera.configure(config)
        if 'AfMode' in camera.camera_controls:
            camera.set_controls({'AfMode':controls.AfModeEnum.Continuous})
        output = VideoOutput(str(partial), format='mp4',
                             options={'movflags':'frag_keyframe+delay_moov+default_base_moof', 'flush_packets':'1'})
        output.error_callback = errors.append
        camera.start_recording(H264Encoder(bitrate=2_000_000, iperiod=20), output)
        started = clock()
        next_space_check = started + 1
        next_preview = started
        ready = False
        try:
            while not stopped.is_set():
                now = clock()
                if not dry and select.select([sys.stdin], [], [], 0)[0]:
                    break
                if now >= next_space_check:
                    if shutil.disk_usage(directory).free < 32 * 1024**2:
                        raise RuntimeError('Video stopped to leave space for the run logs')
                    next_space_check = now + 1
                if errors:
                    raise RuntimeError(f'Video write failed: {errors[0]}')
                if not ready and now-started > 12:
                    raise RuntimeError('Camera produced no playable video frames')
                if ready and now-last > 3:
                    raise RuntimeError('Camera stopped producing video frames')
                if not ready and first is not None and partial.exists() and partial.stat().st_size > 1024:
                    ready = has_picture(partial)
                    if ready:
                        save_json(state_path, {'status':'recording', 'first_frame_monotonic':first})
                if dry and ready and now >= next_preview:
                    image = camera.capture_image()
                    image.thumbnail((480, 270))
                    temp = directory / 'preview.tmp'
                    image.save(temp, format='JPEG')
                    temp.replace(directory / 'preview.jpg')
                    next_preview = now + .5
                if dry and first is not None and now-first >= 10:
                    break
                if now-started > 250:
                    raise RuntimeError('Camera recording exceeded the run time limit')
                stopped.wait(.1)
        finally:
            camera.stop_recording()
    if errors:
        raise RuntimeError(f'Video write failed: {errors[0]}')
    if not ready:
        raise RuntimeError('Recording stopped before camera startup completed')
    if not has_picture(partial):
        raise RuntimeError('Saved video has no decodable picture')
    partial.replace(directory / 'camera.mp4')
    save_json(state_path, {'status':'saved', 'first_frame_monotonic':first})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--dry', action='store_true')
    args = parser.parse_args()
    stopped = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stopped.set())
    if args.dry:
        args.directory.mkdir()
    state_path = args.directory / 'camera.json'
    try:
        # Dry preview also excludes maintenance and other console jobs.
        with (args.directory.parent / '.water-test-serial.lock').open('a') as lock:
            if args.dry:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            save_json(state_path, {'status':'starting'})
            capture(args.directory, args.dry, stopped)
    except Exception as error:
        message = f'Camera: {error}'
        state = read_state(args.directory)
        if state.get('status') == 'recording':
            # A later fault can leave complete MP4 fragments worth recovering.
            partial = args.directory / 'camera.partial.mp4'
            try:
                if has_picture(partial):
                    partial.replace(args.directory / 'camera.mp4')
            except (OSError, ValueError, EOFError):
                pass
        save_json(state_path, {**state, 'status':'failed', 'error':message})
        if args.dry:
            save_json(args.directory / 'summary.json', {'status':'aborted', 'test':'camera', 'error':message})
        raise SystemExit(message)
    if args.dry:
        result = {'status':'completed', 'test':'camera'}
        if stopped.is_set():
            result.update(status='stopped', end_reason='operator_stop')
        save_json(args.directory / 'summary.json', result)


if __name__ == '__main__':
    main()
