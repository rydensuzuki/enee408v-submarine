#!/usr/bin/env python3
"""Bounded SEN0140/Bar30 serial checkout. Never writes motor commands."""
import argparse
import json
import math
import os
from pathlib import Path
import time
import uuid


def classify(row):
    if not isinstance(row, dict) or 'error' in row:
        return None
    def finite(x):
        return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
    if not finite(row.get('device_ms')):
        return None
    if all(isinstance(row.get(k), list) and len(row[k]) == 3 and
           all(finite(x) for x in row[k]) for k in ('accel_raw', 'gyro_raw')):
        return 'imu'
    if row.get('sensor') == 'bar30' and all(finite(row.get(k)) for k in ('pressure_mbar', 'temperature_c')):
        return 'bar30'
    return None


def main():
    import serial
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', required=True)
    parser.add_argument('--seconds', type=int, default=60)
    parser.add_argument('--delay', type=int, default=0, help='Delay before recording, for Ethernet removal')
    parser.add_argument('--output', type=Path, default=Path.home()/'submarine-test-runs')
    args = parser.parse_args()
    if not 5 <= args.seconds <= 600 or not 0 <= args.delay <= 60:
        parser.error('seconds must be 5–600; delay must be 0–60')
    run = args.output/(time.strftime('%Y%m%d-%H%M%S-')+uuid.uuid4().hex[:8])
    run.mkdir(parents=True)
    summary = dict(status='starting', run_id=run.name, started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                   port=args.port, duration_s=args.seconds, counts={'imu': 0, 'bar30': 0},
                   sensor_errors=0, malformed_lines=0, ethernet_down_rows=0,
                   max_gap_s={'imu': 0, 'bar30': 0}, output=str(run))
    def save():
        temporary = run/'summary.tmp'
        with temporary.open('w') as f:
            json.dump(summary, f, indent=2); f.flush(); os.fsync(f.fileno())
        temporary.replace(run/'summary.json')
    save()
    print('Run directory: '+str(run), flush=True)
    last, device_last = {}, {}
    try:
        # Force line settings again: this restored Pi CP2102 acquisition in bench checks.
        with serial.Serial(args.port, 9600, timeout=.1, exclusive=True) as device:
            device.baudrate = 115200
            summary['status'] = 'countdown'; save()
            print(f'Motors remain off. Recording begins in {args.delay}s.', flush=True)
            time.sleep(args.delay)
            device.reset_input_buffer()
            start = time.monotonic(); end = start+args.seconds
            last = dict(imu=start, bar30=start)
            summary['status'] = 'recording'; save()
            buffer = b''
            with (run/'samples.jsonl').open('w') as log:
                while time.monotonic() < end:
                    buffer += device.read(1024)
                    if len(buffer) > 16384:
                        summary['malformed_lines'] += 1; buffer = b''
                    while b'\n' in buffer:
                        raw, buffer = buffer.split(b'\n', 1)
                        if not raw.strip():
                            continue
                        now = time.monotonic()
                        try:
                            text = raw.decode('utf-8').strip()
                            row = json.loads(text)
                        except (ValueError, UnicodeDecodeError):
                            if raw.startswith(b'#'):
                                continue
                            summary['malformed_lines'] += 1
                            continue
                        kind = classify(row)
                        if isinstance(row, dict) and 'error' in row:
                            summary['sensor_errors'] += 1
                        if kind:
                            if kind in device_last and row['device_ms'] <= device_last[kind]:
                                summary['sensor_errors'] += 1
                            device_last[kind] = row['device_ms']
                            summary['counts'][kind] += 1
                            summary['max_gap_s'][kind] = max(summary['max_gap_s'][kind], now-last[kind])
                            last[kind] = now
                        try:
                            carrier = Path('/sys/class/net/eth0/carrier').read_text().strip()
                        except OSError:
                            carrier = 'unknown'
                        if kind and carrier == '0':
                            summary['ethernet_down_rows'] += 1
                        log.write(json.dumps(dict(received_utc=time.time(), elapsed_s=now-start,
                                                  ethernet_carrier=carrier, data=row))+'\n')
                        log.flush()
                    if any(time.monotonic()-value > 2 for value in last.values()):
                        raise RuntimeError('A required sensor stream is missing/stale for over 2 seconds')
                    save()
                log.flush(); os.fsync(log.fileno())
            for kind in last:
                summary['max_gap_s'][kind] = max(summary['max_gap_s'][kind], time.monotonic()-last[kind])
            summary['status'] = 'passed' if not summary['sensor_errors'] and not summary['malformed_lines'] else 'failed'
            summary['detail'] = 'Acquisition check only; not calibrated depth/orientation or motor validation'
    except (Exception, KeyboardInterrupt) as exc:
        summary.update(status='failed', detail=str(exc) or 'Interrupted')
    finally:
        summary['finished_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
        save()
        print(json.dumps(summary, indent=2), flush=True)
    return 0 if summary['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
