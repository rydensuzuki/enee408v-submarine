#!/usr/bin/env python3
"""Capture Bar02 CSV and raw serial messages; never sends motor commands."""
import argparse
import csv
import time
from pathlib import Path
import serial

HEADER = "timestamp_ms,pressure_mbar,temperature_c,depth_m,valid,status"

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    raw_path = args.output.with_suffix(".serial.log")
    # Exclusive create avoids accidentally overwriting an earlier trial.
    if args.output.exists() or raw_path.exists():
        parser.error("Output or companion serial log already exists; choose a new filename")
    with serial.Serial(args.port, 115200, timeout=1) as device, \
         args.output.open("x", newline="") as stream, raw_path.open("x") as raw:
        writer = csv.writer(stream)
        writer.writerow(HEADER.split(","))
        print("Opening serial may reset ESP32. This tool is for depth_test firmware only.")
        deadline = time.monotonic() + 15
        while True:
            line = device.readline().decode("utf-8", errors="replace").strip()
            if line:
                raw.write(line + "\n")
                raw.flush()
                print(line)
                if line.startswith("# ERROR sensor init"):
                    raise SystemExit("Sensor initialization failed; check wiring and retry")
                if line.startswith("# SENSOR READY") or line == HEADER:
                    break
            if time.monotonic() > deadline:
                raise SystemExit("No depth firmware startup detected; check port, reset board, and retry")
        input("Put sensing face in AIR. Press Enter to request ZERO: ")
        device.write(b"ZERO\n")
        try:
            while True:
                line = device.readline().decode("utf-8", errors="replace").strip()
                if not line:
                    continue
                raw.write(line + "\n")
                raw.flush()
                if line.startswith("#"):
                    print(line)
                    continue
                if line == HEADER:
                    continue
                fields = line.split(",")
                if len(fields) == 6:
                    try:
                        int(fields[0])
                    except ValueError:
                        print("Skipped unrecognized row:", line)
                        continue
                    writer.writerow(fields)
                    stream.flush()
                    print(line)
        except KeyboardInterrupt:
            print(f"\nSaved {args.output} and {raw_path}")

if __name__ == "__main__":
    main()
