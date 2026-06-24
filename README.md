# PaXini Linux Host

Linux host tooling for the PaXini `PX-6AX GEN3` family.

The repository currently contains two paths:

- The original direct sensor UART prototype based on the public PDF protocol.
- A working Linux `HAND` board implementation for the high-speed adapter exposed as `/dev/ttyACM0`.

## 启动方式

`paxini-linux-host` 是 Linux 端源码项目，推荐直接用 Python 启动：

```bash
cd /home/pi/paxini-linux-host
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[test]'
```

然后按用途选择：

```bash
# GUI，默认会打开窗口；加 --mock 可先用模拟数据
paxini-host --mock
paxini-host --port /dev/ttyACM0

# 只看 HAND 板握手和实时帧
paxini-hand-debug --port /dev/ttyACM0 --frames 5

# 只探测低层 UART 协议
paxini-probe --port /dev/ttyACM0 --sensor dp
paxini-probe --port /dev/ttyACM0 --sensor m2324
```

`pxsr-gen3` 是 Windows 下的打包版 Electron 程序，不是这边的 Linux 源码树。它的启动方式就是直接运行根目录下的 `pxsr-gen3.exe`，程序会加载 `resources/app/dist-electron/main/index.js` 和 `resources/app/dist/index.html` 来打开界面。

## Confirmed HAND Board Facts

- Adapter USB ID: `28e9:018a`
- Linux device node: `/dev/ttyACM0`
- Working baudrate: `460800`
- Working startup sequence:
  - `getHandBoardVersion`
  - `getDataPoints`
  - `getSensorTypes`
  - `setAutoGetData(1)`

The extracted Windows protocol and Linux hardware probing confirm that this adapter is not a transparent UART bridge. It has its own host-side command set and a separate live stream format.

## Quick Start

```bash
cd /home/pi/paxini-linux-host
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[test]'
```

If you only need the GUI runtime without the full `PySide6` meta package:

```bash
python3 -m pip install --user shiboken6 PySide6_Essentials
```

Real HAND board debug:

```bash
paxini-hand-debug --port /dev/ttyACM0 --frames 5
```

Mock GUI:

```bash
paxini-host --mock
```

Low-level direct UART probe for the PDF protocol:

```bash
paxini-probe --port /dev/ttyACM0 --sensor dp
paxini-probe --port /dev/ttyACM0 --sensor m2324
```

## Troubleshooting

- If `python3 -m venv .venv` fails with `ensurepip is not available`, install the Debian/Ubuntu package that matches your Python version, for example `python3.10-venv`, then recreate the virtual environment.
- If `pip install -e '.[test]'` complains about `build_editable`, upgrade the packaging tools first:

```bash
python3 -m pip install --user -U pip setuptools wheel
```

- If `paxini-host: command not found` appears, the install did not finish. Run the install step again, or launch the module directly after the package is installed:

```bash
PYTHONPATH=src python3 -m paxini_host --mock
```

- If the GUI says Qt bindings are missing, install:

```bash
python3 -m pip install --user shiboken6 PySide6_Essentials
```

## Current Status

- `HAND` control commands now work on Linux.
- The Linux debug CLI can discover the connected slot layout and print live `Fx/Fy/Fz` data.
- The desktop GUI now uses the `HAND` backend for real hardware and keeps the old prototype only for mock mode.
- On this machine `PySide6` is still missing, so the GUI code has been updated but not launched here yet.
