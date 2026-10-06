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
