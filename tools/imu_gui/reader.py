"""Read LSM9DS1 over the Pi's I2C bus; emit JSON lines in SI units."""
import json
import math
import time
try:
    import board
    import adafruit_lsm9ds1
    sensor = adafruit_lsm9ds1.LSM9DS1_I2C(board.I2C())
    while True:
        sample = dict(time=time.time(), acceleration=list(sensor.acceleration),
                      gyro=list(sensor.gyro), magnetic=list(sensor.magnetic),
                      temperature=sensor.temperature)
        values = sample['acceleration'] + sample['gyro'] + sample['magnetic'] + [sample['temperature']]
        if not all(math.isfinite(v) for v in values):
            raise ValueError('Sensor returned a non-finite value')
        print(json.dumps(sample), flush=True)
        time.sleep(0.05)
except Exception as exc:
    print(json.dumps({'error': str(exc)}), flush=True)
