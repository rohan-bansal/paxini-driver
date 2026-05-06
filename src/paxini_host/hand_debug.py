from __future__ import annotations

import argparse
import sys

from .hand_protocol import HAND_BAUDRATE, HandBoardSession


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Debug the PaXini HAND board on Linux.")
    parser.add_argument("--port", required=True, help="Serial port, for example /dev/ttyACM0")
    parser.add_argument("--baudrate", type=int, default=HAND_BAUDRATE)
    parser.add_argument("--frames", type=int, default=5, help="Number of live stream frames to print.")
    parser.add_argument("--timeout", type=float, default=1.0)
    parser.add_argument("--raw", action="store_true", help="Print raw stream frame hex.")
    return parser.parse_args(argv)


def main() -> int:
    args = parse_args(sys.argv[1:])
    session = HandBoardSession(port=args.port, baudrate=args.baudrate)
    try:
        info = session.initialize(timeout=args.timeout)
        print(f"board_version: {info.board_version}")
        print("discovered_sensors:")
        for descriptor in info.sensor_descriptors:
            print(
                f"  - slot={descriptor.slot_name:<6} group={descriptor.group_index:<2} "
                f"taxels={descriptor.taxel_count:<3} model={descriptor.model_hint}"
            )
        for frame_index in range(args.frames):
            stream = session.read_stream_frame(timeout=args.timeout)
            print(f"frame {frame_index}:")
            for sample in stream.sensors:
                print(
                    f"  - {sample.descriptor.slot_name:<6} group={sample.descriptor.group_index:<2} "
                    f"fx={sample.fx:<6} fy={sample.fy:<6} fz={sample.fz:<6} "
                    f"taxels={len(sample.taxels)}"
                )
            if args.raw:
                print(f"  raw={stream.raw_frame.hex(' ')}")
    finally:
        try:
            session.stop_stream(timeout=0.3)
        finally:
            session.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
