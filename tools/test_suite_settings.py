"""Load the settings the team edits in VS Code before a run."""
import json
import math

MOTORS = ('HL', 'HR', 'VL', 'VR', 'LAT')
TESTS = ('bench', 'log', 'direction', 'rise', 'dive', 'hold', 'continuous', 'hold_ascent', 'sensors')
MAX_EFFORT = .50
MAX_WET_EFFORT = 1.0
MAX_BENCH_EFFORT = 1.0
RANGES = {
    'bench_effort': (.05, MAX_BENCH_EFFORT),
    'direction_effort': (.10, MAX_WET_EFFORT),
    'hold_effort': (.10, MAX_WET_EFFORT),
    'travel_effort': (.10, MAX_WET_EFFORT),
    'target_cm': (8, 45),
    'deadband_cm': (1, 5),
    'hold_seconds': (5, 60),
    'upper_stop_cm': (4, 20),
    'lower_stop_cm': (22, 50),
    'travel_seconds': (1, 8),
}

def load_settings(path):
    data = json.loads(path.read_text())
    if not isinstance(data, dict) or data.keys() != RANGES.keys() | {'motor_direction'}:
        raise ValueError('Settings must contain exactly the fields in water_test_settings.json.')
    signs = data['motor_direction']
    if not isinstance(signs, dict) or signs.keys() != set(MOTORS) or any(
        type(value) is not int or value not in (-1, 1) for value in signs.values()
    ):
        raise ValueError('Give each of HL, HR, VL, VR and LAT a motor_direction of 1 or -1.')
    for name, (low, high) in RANGES.items():
        value = data[name]
        if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError(f'{name} must be between {low:g} and {high:g}.')
    if not data['upper_stop_cm'] < data['target_cm'] < data['lower_stop_cm']:
        raise ValueError('Depths must be ordered: upper stop, hold target, lower stop.')
    return data
