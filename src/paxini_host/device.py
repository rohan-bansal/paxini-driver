from __future__ import annotations

from dataclasses import dataclass
from queue import Queue
from threading import Event, Thread
import time
from typing import Callable

from .config import APP_FORCE_BASE, APP_TAXEL_BASE, DEFAULT_SENSORS, RECALIBRATE_REGISTER, SensorConfig
from .protocol import (
    ProtocolError,
    build_read_frame,
    build_write_frame,
    parse_read_response,
    parse_write_response,
)
from .transport import Transport


@dataclass(frozen=True)
class SensorSnapshot:
    timestamp: float
    sensor: SensorConfig
    fx: int
    fy: int
    fz: int
    taxels: tuple[tuple[int, int, int], ...]
    raw_request: bytes
    raw_response: bytes


def _signed_byte(value: int) -> int:
    return value - 256 if value > 127 else value


class PxsrDevice:
    def __init__(self, sensor: SensorConfig, transport: Transport):
        self.sensor = sensor
        self.transport = transport

    def read_snapshot(self) -> SensorSnapshot:
        request = build_read_frame(
            device_addr=self.sensor.device_addr,
            start_addr=APP_FORCE_BASE,
            length=self.sensor.application_block_length,
        )
        response = self.transport.request(request)
        parsed = parse_read_response(response)
        if parsed.device_addr != self.sensor.device_addr:
            raise ProtocolError(
                f"Device address mismatch for {self.sensor.sensor_id}: "
                f"{parsed.device_addr:#x} != {self.sensor.device_addr:#x}"
            )
        if parsed.status != 0:
            raise ProtocolError(
                f"Read returned non-zero status for {self.sensor.sensor_id}: {parsed.status}"
            )
        force = parsed.data[:3]
        taxel_bytes = parsed.data[(APP_TAXEL_BASE - APP_FORCE_BASE) :]
        if len(taxel_bytes) != self.sensor.taxel_count * 3:
            raise ProtocolError(
                f"Unexpected taxel payload size for {self.sensor.sensor_id}: {len(taxel_bytes)}"
            )
        taxels = tuple(
            (
                _signed_byte(taxel_bytes[offset]),
                _signed_byte(taxel_bytes[offset + 1]),
                taxel_bytes[offset + 2],
            )
            for offset in range(0, len(taxel_bytes), 3)
        )
        return SensorSnapshot(
            timestamp=time.time(),
            sensor=self.sensor,
            fx=_signed_byte(force[0]),
            fy=_signed_byte(force[1]),
            fz=force[2],
            taxels=taxels,
            raw_request=request,
            raw_response=response,
        )

    def recalibrate(self) -> None:
        self._write_recalibration_state(0x01)
        self._write_recalibration_state(0x00)

    def _write_recalibration_state(self, value: int) -> None:
        request = build_write_frame(
            device_addr=self.sensor.device_addr,
            start_addr=RECALIBRATE_REGISTER,
            payload_data=bytes([value]),
        )
        response = self.transport.request(request)
        parsed = parse_write_response(response)
        if parsed.status != 0:
            raise ProtocolError(
                f"Recalibration write failed for {self.sensor.sensor_id}: {parsed.status}"
            )


class MultiSensorPoller:
    def __init__(
        self,
        devices: tuple[PxsrDevice, ...],
        on_snapshot: Callable[[SensorSnapshot], None] | None = None,
        on_error: Callable[[str], None] | None = None,
    ):
        self.devices = devices
        self.on_snapshot = on_snapshot
        self.on_error = on_error
        self._stop_event = Event()
        self._thread: Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = Thread(target=self.run_forever, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=1.0)
            self._thread = None

    def poll_once(self) -> None:
        for device in self.devices:
            try:
                snapshot = device.read_snapshot()
            except Exception as exc:  # noqa: BLE001
                if self.on_error is not None:
                    self.on_error(f"{device.sensor.display_name}: {exc}")
                continue
            if self.on_snapshot is not None:
                self.on_snapshot(snapshot)

    def run_forever(self) -> None:
        while not self._stop_event.is_set():
            self.poll_once()
            time.sleep(0.002)


def build_default_devices(transport: Transport) -> tuple[PxsrDevice, ...]:
    return tuple(PxsrDevice(sensor=config, transport=transport) for config in DEFAULT_SENSORS)
