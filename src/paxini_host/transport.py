from __future__ import annotations

from dataclasses import dataclass
from threading import Lock
import math
import time
from typing import Protocol

from .config import APP_FORCE_BASE, APP_TAXEL_BASE, DEFAULT_SENSORS, RECALIBRATE_REGISTER, SensorConfig
from .protocol import (
    ProtocolError,
    build_read_response,
    build_write_response,
    parse_read_request,
    parse_write_request,
)


class Transport(Protocol):
    def request(self, frame: bytes, timeout: float = 0.2) -> bytes:
        ...

    def close(self) -> None:
        ...


def list_serial_ports() -> list[str]:
    try:
        from serial.tools import list_ports
    except ModuleNotFoundError:
        return []
    return [port.device for port in list_ports.comports()]


class SerialTransport:
    def __init__(self, port: str, baudrate: int = 921600, timeout: float = 0.2):
        try:
            import serial
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "pyserial is required for real hardware access. Install it with "
                "`python3 -m pip install --user pyserial`."
            ) from exc
        self._serial = serial.Serial(port=port, baudrate=baudrate, timeout=timeout)
        self._lock = Lock()

    def request(self, frame: bytes, timeout: float = 0.2) -> bytes:
        with self._lock:
            original_timeout = self._serial.timeout
            self._serial.timeout = timeout
            try:
                self._serial.reset_input_buffer()
                self._serial.write(frame)
                self._serial.flush()
                header = self._serial.read(4)
                if len(header) != 4:
                    raise TimeoutError("Timed out waiting for response header")
                payload_length = int.from_bytes(header[2:4], "little")
                payload_and_lrc = self._serial.read(payload_length + 1)
                if len(payload_and_lrc) != payload_length + 1:
                    raise TimeoutError("Timed out waiting for response payload")
                return header + payload_and_lrc
            finally:
                self._serial.timeout = original_timeout

    def close(self) -> None:
        if self._serial.is_open:
            self._serial.close()


@dataclass
class _MockState:
    sensor: SensorConfig
    phase_shift: float
    zero_fx: int = 0
    zero_fy: int = 0
    zero_fz: int = 0


class MockTransport:
    def __init__(self, sensor_configs: tuple[SensorConfig, ...] = DEFAULT_SENSORS):
        self._states = {
            config.device_addr: _MockState(config, phase_shift=index * 0.7)
            for index, config in enumerate(sensor_configs)
        }

    def request(self, frame: bytes, timeout: float = 0.2) -> bytes:
        try:
            read_request = parse_read_request(frame)
        except ProtocolError:
            read_request = None
        if read_request is not None:
            state = self._states.get(read_request.device_addr)
            if state is None:
                raise TimeoutError(f"Unknown mock device address {read_request.device_addr:#x}")
            register_space = self._application_space(state)
            start = read_request.start_addr - APP_FORCE_BASE
            end = start + read_request.length
            data = register_space[start:end]
            if len(data) != read_request.length:
                raise ProtocolError("Read request exceeds available mock register space")
            return build_read_response(
                device_addr=read_request.device_addr,
                start_addr=read_request.start_addr,
                data=data,
                status=0,
            )

        write_request = parse_write_request(frame)
        state = self._states.get(write_request.device_addr)
        if state is None:
            raise TimeoutError(f"Unknown mock device address {write_request.device_addr:#x}")
        if write_request.start_addr == RECALIBRATE_REGISTER and write_request.payload[:1] == b"\x01":
            fx, fy, fz = self._current_resultant(state)
            state.zero_fx = fx
            state.zero_fy = fy
            state.zero_fz = fz
        return build_write_response(
            device_addr=write_request.device_addr,
            start_addr=write_request.start_addr,
            returned_length=len(write_request.payload),
            status=0,
        )

    def close(self) -> None:
        return None

    def _application_space(self, state: _MockState) -> bytes:
        length = (APP_TAXEL_BASE - APP_FORCE_BASE) + state.sensor.taxel_count * 3
        register_space = bytearray(length)
        fx, fy, fz = self._current_resultant(state)
        register_space[0] = fx & 0xFF
        register_space[1] = fy & 0xFF
        register_space[2] = fz & 0xFF

        base = APP_TAXEL_BASE - APP_FORCE_BASE
        now = time.monotonic()
        for index in range(state.sensor.taxel_count):
            magnitude = (index % 7) / 6.0
            phase = now * 2.5 + index * 0.21 + state.phase_shift
            taxel_fx = int(18 * magnitude * math.sin(phase))
            taxel_fy = int(12 * magnitude * math.cos(phase * 0.9))
            taxel_fz = max(0, int(50 + 60 * magnitude * (0.5 + 0.5 * math.sin(phase * 0.6))))
            offset = base + index * 3
            register_space[offset] = taxel_fx & 0xFF
            register_space[offset + 1] = taxel_fy & 0xFF
            register_space[offset + 2] = taxel_fz & 0xFF
        return bytes(register_space)

    def _current_resultant(self, state: _MockState) -> tuple[int, int, int]:
        now = time.monotonic()
        magnitude = 22 + 18 * math.sin(now * 0.7 + state.phase_shift)
        fx = int(20 * math.sin(now * 1.3 + state.phase_shift)) - state.zero_fx
        fy = int(16 * math.cos(now * 1.1 + state.phase_shift)) - state.zero_fy
        fz = max(0, int(magnitude) - state.zero_fz)
        return fx, fy, min(fz, 255)
