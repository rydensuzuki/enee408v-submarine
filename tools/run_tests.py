#!/usr/bin/env python3
"""Compile and run portable C++ tests without PlatformIO or attached hardware."""
from pathlib import Path
import shutil
import subprocess
import tempfile
root = Path(__file__).resolve().parents[1]
compiler = shutil.which("clang++") or shutil.which("g++")
if not compiler:
    raise SystemExit("Install a C++ compiler to run desktop tests")
with tempfile.TemporaryDirectory(prefix="enee408v-test-") as tmp:
    exe = Path(tmp) / "core-test"
    subprocess.run([compiler, "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-I" + str(root / "firmware/lib/BenchCore"),
                    str(root / "firmware/test/core_test.cpp"), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
    exe = Path(tmp) / "motor-program-test"
    subprocess.run([compiler, "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-I" + str(root / "firmware/test/fakes"),
                    "-I" + str(root / "firmware/include"),
                    "-I" + str(root / "firmware/lib/BenchCore"),
                    "-I" + str(root / "firmware/lib/MotorDriver"),
                    str(root / "firmware/test/motor_program_test.cpp"),
                    "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)

    exe = Path(tmp) / "heave-program-test"
    subprocess.run([compiler, "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    *["-I" + str(root / p) for p in ["firmware/test/fakes", "firmware/include", "firmware/lib/BenchCore", "firmware/lib/MotorDriver", "firmware/lib/DepthControl"]],
                    str(root / "firmware/test/heave_program_test.cpp"), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)

    exe = Path(tmp) / "checked-sensor-test"
    subprocess.run([compiler, "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-I" + str(root / "firmware/test/sensor_fakes"),
                    "-I" + str(root / "firmware/lib/CheckedMS5837"),
                    str(root / "firmware/test/checked_sensor_test.cpp"),
                    str(root / "firmware/lib/CheckedMS5837/MS5837.cpp"), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)

    exe = Path(tmp) / "range-core-test"
    subprocess.run([compiler, "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-I" + str(root / "firmware/lib/RangeCore"),
                    str(root / "firmware/test/range_core_test.cpp"), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)

    exe = Path(tmp) / "range-io-test"
    subprocess.run([compiler, "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    *["-I" + str(root / p) for p in ["firmware/test/range_fakes", "firmware/include", "firmware/lib/RangeCore", "firmware/lib/RangeIO"]],
                    str(root / "firmware/test/range_io_test.cpp"), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)

    exe = Path(tmp) / "heave-ranges-program-test"
    subprocess.run([compiler, "-std=c++11", "-Wall", "-Wextra", "-Werror", "-DENABLE_RANGES",
                    "-include", str(root / "firmware/test/range_fakes/uart_state.h"),
                    *["-I" + str(root / p) for p in ["firmware/test/range_fakes", "firmware/test/fakes", "firmware/include", "firmware/lib/BenchCore", "firmware/lib/MotorDriver", "firmware/lib/DepthControl", "firmware/lib/RangeCore", "firmware/lib/RangeIO"]],
                    str(root / "firmware/test/heave_program_test.cpp"), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
