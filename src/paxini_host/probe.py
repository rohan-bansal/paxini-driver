from __future__ import annotations

import argparse
import sys
import time

from .config import APP_FORCE_BASE, DIRECT_SENSOR_PRESETS
from .protocol import build_read_frame


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Probe a PaXini adapter over serial.")
    parser.add_argument("--port", required=True, help="Serial port, for example /dev/ttyACM0")
    parser.add_argument("--baudrate", type=int, default=921600)
    parser.add_argument("--addr", type=lambda x: int(x, 0), default=0x01)
    parser.add_argument("--start", type=int, default=1038)
    parser.add_argument("--length", type=int, default=32)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--timeout", type=float, default=0.3)
    parser.add_argument("--settle", type=float, default=0.08, help="Delay after write before reading")
    parser.add_argument("--read-size", type=int, default=128)
    parser.add_argument(
        "--sensor",
        choices=[sensor.sensor_id for sensor in DIRECT_SENSOR_PRESETS],
        help="Use one of the built-in sensor presets instead of manual addr/start/length.",
    )
    return parser.parse_args(argv)


def build_frame(args: argparse.Namespace) -> tuple[str, bytes]:
    if args.sensor:
        sensor = next(sensor for sensor in DIRECT_SENSOR_PRESETS if sensor.sensor_id == args.sensor)
        frame = build_read_frame(sensor.device_addr, APP_FORCE_BASE, sensor.application_block_length)
        return sensor.model, frame
    return f"addr={args.addr:#04x} start={args.start} len={args.length}", build_read_frame(
        args.addr,
        args.start,
        args.length,
    )


def main() -> int:
    args = parse_args(sys.argv[1:])
    label, frame = build_frame(args)
    print(f"probe {label}")
    print(f"tx {frame.hex(' ').upper()}")

    try:
        import serial
    except ModuleNotFoundError:
        print(
            "pyserial is required for probe mode. Install it with "
            "`python3 -m pip install --user pyserial`.",
            file=sys.stderr,
        )
        return 1

    serial_port = serial.Serial(port=args.port, baudrate=args.baudrate, timeout=args.timeout)
    try:
        for index in range(args.repeat):
            serial_port.reset_input_buffer()
            serial_port.reset_output_buffer()
            serial_port.write(frame)
            serial_port.flush()
            time.sleep(args.settle)
            response = serial_port.read(args.read_size)
            print(f"{index}: rx {response.hex(' ').upper()}")
            time.sleep(0.05)
    finally:
        serial_port.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
