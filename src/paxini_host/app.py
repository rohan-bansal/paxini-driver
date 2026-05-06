from __future__ import annotations

import sys

def main() -> int:
    try:
        from .ui import parse_args, run
    except ModuleNotFoundError as exc:
        if exc.name == "PySide6":
            print(
                "Qt bindings are required to run the GUI. Install them with "
                "`python3 -m pip install --user shiboken6 PySide6_Essentials`.",
                file=sys.stderr,
            )
            return 1
        raise
    args = parse_args(sys.argv[1:])
    return run(default_port=args.port, use_mock=args.mock)


if __name__ == "__main__":
    raise SystemExit(main())
