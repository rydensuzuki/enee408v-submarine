"""Finite, motor-off onboard recording; no ARM or thrust commands."""
import json
import os
import threading
import time
import uuid
from pathlib import Path

class AutonomousCheckout:
    def __init__(self, root=None):
        self.root = Path(root or Path.home()/"submarine-test-runs")
        self.lock = threading.RLock()
        self.cancel = threading.Event()
        self.state = {"active": False, "status": "not_started"}
        latest = self.root/"latest.json"
        if latest.exists():
            try:
                self.state = json.loads(latest.read_text())
                if self.state.get("active"):
                    self.state.update(active=False, status="interrupted", detail="Previous server ended before completion")
            except (ValueError, OSError): pass

    def snapshot(self):
        with self.lock: return dict(self.state)

    def save(self):
        tmp = self.root/"latest.tmp"
        with tmp.open("w") as f:
            json.dump(self.state, f, indent=2); f.flush(); os.fsync(f.fileno())
        tmp.replace(self.root/"latest.json")
        (self.root/self.state["run_id"]/"summary.json").write_text(json.dumps(self.state, indent=2))

    def start(self, controller, confirmed):
        with self.lock, controller.lock:
            if self.state.get("active"): raise ValueError("A recording is already active")
            s = controller.snapshot()
            if confirmed is not True: raise ValueError("Confirm motor power is disconnected")
            if s.get("profile") != "integration" or s.get("phase") != "ready" or not s.get("integration_capable"):
                raise ValueError("Connect combined firmware and wait for Ready")
            if s.get("imu_age_ms") is None or s["imu_age_ms"] > 250 or s.get("depth_age_ms") is None or s["depth_age_ms"] > 350:
                raise ValueError("Fresh IMU and Bar30 streams required")
            if not s.get("telemetry", {}).get("valid"): raise ValueError("Valid Bar30 required")
            if s["telemetry"].get("mode") != 0 or any(s.get("actual", {}).values()):
                raise ValueError("All motor outputs must be stopped")
            run_id = time.strftime("%Y%m%d-%H%M%S-")+uuid.uuid4().hex[:8]
            (self.root/run_id).mkdir(parents=True)
            self.cancel.clear()
            self.state = dict(active=True,status="countdown",run_id=run_id,started_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),duration_s=60,disconnect_delay_s=15,rows=0,valid_rows=0,ethernet_down_rows=0,detail="Disconnect Ethernet now; recording starts in 15 seconds",path=str(self.root/run_id))
            self.save()
            threading.Thread(target=self.run,args=(controller,),daemon=True).start()

    def run(self, controller):
        deadline=time.monotonic()+15
        try:
            while time.monotonic()<deadline:
                if self.cancel.wait(.1): raise RuntimeError("Cancelled")
            with self.lock:
                self.state.update(status="recording",detail="Recording on onboard host; motors remain off"); self.save()
            deadline=time.monotonic()+60
            with (self.root/self.state["run_id"]/"samples.jsonl").open("w") as f:
                while time.monotonic()<deadline:
                    if self.cancel.is_set(): raise RuntimeError("Cancelled")
                    s=controller.snapshot()
                    fresh=(s.get("connected") and s.get("phase")=="ready" and s.get("imu_age_ms") is not None and s["imu_age_ms"]<300 and s.get("depth_age_ms") is not None and s["depth_age_ms"]<500 and bool(s.get("telemetry",{}).get("valid")))
                    try: ethernet_carrier=Path('/sys/class/net/eth0/carrier').read_text().strip()
                    except OSError: ethernet_carrier='unknown'
                    row=dict(ethernet_carrier=ethernet_carrier,utc=time.time(),monotonic=time.monotonic(),fresh=bool(fresh),imu=s.get("imu"),telemetry=s.get("telemetry"),outputs=s.get("actual"))
                    f.write(json.dumps(row)+"\n"); f.flush(); os.fsync(f.fileno())
                    with self.lock:
                        self.state["rows"]+=1; self.state["valid_rows"]+=int(bool(fresh)); self.state["ethernet_down_rows"]+=int(ethernet_carrier=="0"); self.save()
                    if not fresh: raise RuntimeError("Sensor or controller stream lost; partial recording saved")
                    self.cancel.wait(.2)
            with self.lock: self.state.update(status="completed",detail="Timed onboard sensor recording completed; this does not prove thrust, calibration or Ethernet absence")
        except Exception as exc:
            with self.lock: self.state.update(status="failed",detail=str(exc))
        finally:
            with self.lock:
                self.state.update(active=False,finished_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())); self.save()
