# Hardware Debug Notes

## Environment

- Adapter USB identity: `28e9:018a GDMicroelectronics Paxini__Adapter`
- Linux device node: `/dev/ttyACM0`
- CDC ACM bulk endpoints are exposed; no additional HID interface is present.

## Current Findings

### 1. The adapter is reachable from Linux

The board enumerates reliably as `ttyACM0` and accepts framed writes over the serial port.

### 2. The adapter does not directly return the manual sensor UART response

Sending the manual read frame for the sensor protocol:

```text
55 AA 09 00 01 00 FB 0E 04 00 00 20 00 CA
```

does **not** return the documented sensor payload. Instead, the adapter returns a fixed 10-byte short frame:

```text
AA 55 00 AA BB BB 01 00 03 01
AA 55 00 AA BB BB 01 00 03 DB
```

The final byte alternates on repeated valid requests.

### 3. The short frame is an adapter-level ACK/NACK, not sensor data

Observed behavior:

- Bad header: no response
- Bad LRC: short frame with a different status pattern
- Wrong payload length: short frame with a different status pattern
- Any well-formed frame with payload length `9`: same `AA 55 00 AA BB BB 01 00 03 xx` response, even with random payload bytes

This strongly suggests:

- the high-speed adapter validates an outer frame format,
- but the public sensor UART frame is **not** sufficient to retrieve live sensor data through the adapter,
- and there is likely an additional board-side protocol, handshake, or mode switch required for `HAND` mode.

### 4. The extracted Windows `HAND` protocol works on Linux at `460800`

Using commands reverse-engineered from `pxsr-gen3/resources/app/dist/index.c9ae79e2.js`:

```text
55 AA 00 03 00 00 10 00 EE    getHandBoardVersion
55 AA 00 03 30 00 44 00 8A    getDataPoints
55 AA 00 03 10 00 04 00 EA    getSensorTypes
55 AA 00 10 17 00 01 00 01 D8 setAutoGetData(1)
```

the adapter returns valid responses on Linux. Example board version response:

```text
AA 55 00 03 00 00 10 00 41 44 41 50 54 45 52 5F 46 57 30 32 2E 31 38 00 F8
```

which decodes to:

```text
ADAPTER_FW02.18
```

### 5. The real startup sequence is now confirmed

The Windows app logic and Linux hardware behavior match this sequence:

1. `getHandBoardVersion`
2. `getDataPoints`
3. `getSensorTypes`
4. `setAutoGetData(1)`

After `setAutoGetData(1)`, the board starts pushing `AA 56 ...` live frames continuously.

### 6. The current board exposes three active HAND slots

The observed slot layout decodes to:

- `Thumb`, group `2`
- `Index`, group `1`
- `Palm`, group `0`

The live stream frame length matches three sensor blocks with taxel counts:

- `52`
- `25`
- `58`

The first two match `DP-S2015-Elite` and `IP-S1610-Elite`. The third active block currently behaves as a `58`-taxel palm sensor in the live stream.

## Useful Commands

Probe one request repeatedly:

```bash
cd /home/pi/paxini-linux-host
PYTHONPATH=src paxini-probe --port /dev/ttyACM0 --addr 0x01 --start 1038 --length 32 --repeat 6
```

Probe with the built-in DP preset:

```bash
cd /home/pi/paxini-linux-host
PYTHONPATH=src paxini-probe --port /dev/ttyACM0 --sensor dp --repeat 3
```

Run the Linux HAND board debugger:

```bash
cd /home/pi/paxini-linux-host
PYTHONPATH=src paxini-hand-debug --port /dev/ttyACM0 --frames 5
```

## Next Likely Steps

1. Switch the GUI data source from the direct-UART prototype to the new `HAND` backend.
2. Turn the discovered `HAND` slot descriptors into calibrated heatmap layouts.
3. Verify the palm sensor model name against the real hardware, because the live stream currently reports a `58`-taxel block.
4. Install `PySide6` and run the GUI end-to-end against `/dev/ttyACM0`.
