#!/usr/bin/env python3
"""List Pi 4 range UARTs, or acquire all three SEN0598 sensors to CSV without motors."""
import argparse
import csv
import time
from pathlib import Path
from range_sensors import FIELDS, RangeService, discover_ports, require_pi4


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--list', action='store_true', help='Resolve UART3/4/5 to this Pi\'s actual /dev devices')
    parser.add_argument('--output', type=Path, help='New CSV filename, required for acquisition')
    args = parser.parse_args()
    try:
        require_pi4()
        ports = discover_ports()
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    for name, port in ports.items():
        print(f'{name}: {port}', flush=True)
    if args.list:
        return
    if args.output is None:
        parser.error('--output is required unless --list is used')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        def record(row):
            writer.writerow(row)
            stream.flush()
            print(f"{row['sensor']}: {row['distance_mm']} mm · {row['status']}", flush=True)
        service = RangeService(ports, on_result=record)
        service.start()
        try:
            while service.thread.is_alive():
                time.sleep(.2)
        except KeyboardInterrupt:
            pass
        finally:
            service.close()
        if service.errors.get('reader'):
            raise SystemExit('Range reader stopped: '+service.errors['reader'])


if __name__ == '__main__':
    main()
