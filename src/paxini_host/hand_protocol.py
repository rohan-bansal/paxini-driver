from __future__ import annotations

from collections import deque
from dataclasses import dataclass, replace
from threading import Lock
from typing import Any
import re
import time


HAND_BAUDRATE = 460800
CONTROL_RESPONSE_TYPE = 0x55
STREAM_RESPONSE_TYPE = 0x56
REQUEST_HEADER = bytes((0x55, 0xAA))
CONTROL_RESPONSE_HEADER = bytes((0xAA, 0x55))
STREAM_RESPONSE_HEADER = bytes((0xAA, 0x56))
SLOT_NAMES = ("Thumb", "Index", "Middle", "Ring", "Little", "Palm")
KNOWN_MODELS_BY_COUNT = {
    9: "MC-M2020-Elite",
    25: "IP-S1610-Elite",
    52: "DP-S2015-Elite",
    68: "M2324-Core",
}
KNOWN_MODELS_BY_PRODUCT_CODE = {
    "PXSR-STDDP03F": "DP-S1813-Elite",
    "PXSR-STDDP03G": "DP-S2015-Elite",
    "PXSR-STDIP03A": "M2324-Core",
    "PXSR-STDIP03B": "IP-S1610-Elite",
    "PXSR-STDMC03A": "MC-M2020-Elite",
}


class HandProtocolError(ValueError):
    pass


@dataclass(frozen=True)
class HandSensorDescriptor:
    slot_index: int
    group_index: int
    taxel_count: int
    product_code: str | None = None

    @property
    def slot_name(self) -> str:
        return SLOT_NAMES[self.slot_index]

    @property
    def key(self) -> str:
        return f"{self.slot_name.lower()}-{self.group_index}"

    @property
    def model_hint(self) -> str:
        if self.product_code in KNOWN_MODELS_BY_PRODUCT_CODE:
            return KNOWN_MODELS_BY_PRODUCT_CODE[self.product_code]
        return KNOWN_MODELS_BY_COUNT.get(self.taxel_count, f"unknown-{self.taxel_count}")


@dataclass(frozen=True)
class HandControlFrame:
    function_code: int
    address: int
    payload: bytes
    raw_frame: bytes

    @property
    def data_length(self) -> int:
        return len(self.payload)

    def decoded(self) -> Any:
        if self.address == 0 and self.function_code in (0x03, 0x17):
            return _clean_text(self.payload)
        if self.address == 16 and self.function_code == 0x03:
            return decode_sensor_type_payload(self.payload)
        if self.address == 48 and self.function_code == 0x03:
            return decode_data_point_payload(self.payload)
        if self.function_code == 0x10:
            return self.payload[0] if self.payload else None
        return self.payload


@dataclass(frozen=True)
class HandSensorSample:
    descriptor: HandSensorDescriptor
    fx: int
    fy: int
    fz: int
    taxels: tuple[tuple[int, int, int], ...]


@dataclass(frozen=True)
class HandStreamFrame:
    sensors: tuple[HandSensorSample, ...]
    raw_frame: bytes


@dataclass(frozen=True)
class HandBoardInfo:
    board_version: str
    sensor_descriptors: tuple[HandSensorDescriptor, ...]
    slot_layout: tuple[tuple[int, ...], ...]
    discovered_counts: tuple[int, ...]


def calc_checksum(data: bytes) -> int:
    return ((~(sum(data) & 0xFF) + 1) & 0xFF)


def _build_command(function_code: int, address: int, payload: bytes = b"", read_length: int = 0) -> bytes:
    frame = bytearray(REQUEST_HEADER)
    frame.extend((0x00, function_code))
    frame.extend(address.to_bytes(2, "little"))
    frame.extend((len(payload) if payload else read_length).to_bytes(2, "little"))
    frame.extend(payload)
    frame.append(calc_checksum(frame))
    return bytes(frame)


def build_get_version_command() -> bytes:
    return _build_command(0x03, 0, read_length=16)


def build_get_sensor_types_command() -> bytes:
    return _build_command(0x03, 16, read_length=4)


def build_get_data_points_command() -> bytes:
    return _build_command(0x03, 48, read_length=68)


def build_set_just_data_command() -> bytes:
    return _build_command(0x10, 22, payload=bytes((1, 0, 3)))


def build_set_auto_get_data_command(enabled: bool) -> bytes:
    return _build_command(0x10, 23, payload=bytes((1 if enabled else 0,)))


def build_set_hand_calibration_command() -> bytes:
    return _build_command(0x17, 2, payload=bytes((1,)))


def build_get_sensor_version_command(slot_index: int, group_index: int) -> bytes:
    return _build_command(
        0x17,
        0,
        payload=bytes((slot_index, group_index, 0xFB, 0x84, 0x17, 0xAA, 0x00)),
    )


def is_valid_checksum(frame: bytes) -> bool:
    return len(frame) >= 2 and calc_checksum(frame[:-1]) == frame[-1]


def parse_control_frame(frame: bytes) -> HandControlFrame:
    if len(frame) < 9:
        raise HandProtocolError("HAND control frame is too short")
    if not frame.startswith(CONTROL_RESPONSE_HEADER):
        raise HandProtocolError("HAND control frame header mismatch")
    if not is_valid_checksum(frame):
        raise HandProtocolError("HAND control frame checksum mismatch")
    payload_length = int.from_bytes(frame[6:8], "little")
    if len(frame) != payload_length + 9:
        raise HandProtocolError(
            f"HAND control frame length mismatch: {len(frame)} != {payload_length + 9}"
        )
    return HandControlFrame(
        function_code=frame[3],
        address=int.from_bytes(frame[4:6], "little"),
        payload=frame[8:-1],
        raw_frame=frame,
    )


def parse_stream_frame(frame: bytes, descriptors: tuple[HandSensorDescriptor, ...]) -> HandStreamFrame:
    if len(frame) < 7:
        raise HandProtocolError("HAND stream frame is too short")
    if not frame.startswith(STREAM_RESPONSE_HEADER):
        raise HandProtocolError("HAND stream frame header mismatch")
    if not is_valid_checksum(frame):
        raise HandProtocolError("HAND stream frame checksum mismatch")
    declared_length = int.from_bytes(frame[3:5], "little")
    if len(frame) != declared_length + 6:
        raise HandProtocolError(
            f"HAND stream frame length mismatch: {len(frame)} != {declared_length + 6}"
        )
    payload = frame[6:-1]
    samples: list[HandSensorSample] = []
    cursor = 0
    for descriptor in descriptors:
        block_length = 6 + descriptor.taxel_count * 3
        block = payload[cursor : cursor + block_length]
        if len(block) != block_length:
            raise HandProtocolError(
                f"Incomplete stream block for {descriptor.key}: {len(block)} != {block_length}"
            )
        fx = int.from_bytes(block[0:2], "little", signed=True)
        fy = int.from_bytes(block[2:4], "little", signed=True)
        fz = _decode_force_axis_z(block[4:6])
        taxels = tuple(
            (
                int.from_bytes(block[offset : offset + 1], "little", signed=True),
                int.from_bytes(block[offset + 1 : offset + 2], "little", signed=True),
                block[offset + 2],
            )
            for offset in range(6, len(block), 3)
        )
        samples.append(
            HandSensorSample(
                descriptor=descriptor,
                fx=fx,
                fy=fy,
                fz=fz,
                taxels=taxels,
            )
        )
        cursor += block_length
    if cursor != len(payload):
        raise HandProtocolError(f"Unexpected trailing stream payload: {len(payload) - cursor} bytes")
    return HandStreamFrame(sensors=tuple(samples), raw_frame=frame)


def decode_sensor_type_payload(payload: bytes) -> tuple[tuple[int, ...], ...]:
    groups: list[list[int]] = []
    for byte in payload:
        bits = [((byte >> (7 - index)) & 1) for index in range(8)]
        bits.reverse()
        groups.append(bits[:4])
        groups.append(bits[4:])
    while len(groups) < 8:
        groups.append([])
    groups[5].extend(groups[6])
    groups[5].extend(groups[7])
    return tuple(tuple(group) for group in groups[:6])


def decode_data_point_payload(payload: bytes) -> tuple[int, ...]:
    counts: list[int] = []
    for index in range(0, len(payload), 2):
        pair = payload[index : index + 2]
        if len(pair) < 2:
            break
        count = _choose_reasonable_count(
            int.from_bytes(pair, "big"),
            int.from_bytes(pair, "little"),
        )
        if count is not None:
            counts.append(count)
    return tuple(counts)


def bind_descriptors(
    slot_layout: tuple[tuple[int, ...], ...],
    discovered_counts: tuple[int, ...],
) -> tuple[HandSensorDescriptor, ...]:
    descriptors: list[HandSensorDescriptor] = []
    count_index = 0
    for slot_index, group_bits in enumerate(slot_layout):
        for group_index, is_present in enumerate(group_bits):
            if not is_present:
                continue
            if count_index >= len(discovered_counts):
                raise HandProtocolError("Not enough data-point entries for discovered HAND layout")
            descriptors.append(
                HandSensorDescriptor(
                    slot_index=slot_index,
                    group_index=group_index,
                    taxel_count=discovered_counts[count_index],
                )
            )
            count_index += 1
    if count_index != len(discovered_counts):
        raise HandProtocolError(
            f"Unused HAND data-point entries remain: {len(discovered_counts) - count_index}"
        )
    return tuple(descriptors)


class HandFrameBuffer:
    def __init__(self) -> None:
        self._buffer = bytearray()
        self._frames: deque[bytes] = deque()

    def feed(self, chunk: bytes) -> None:
        if not chunk:
            return
        self._buffer.extend(chunk)
        self._extract()

    def pop(self) -> bytes | None:
        return self._frames.popleft() if self._frames else None

    def _extract(self) -> None:
        while True:
            start = self._find_frame_start()
            if start < 0:
                if self._buffer and self._buffer[-1] == 0xAA:
                    self._buffer[:] = self._buffer[-1:]
                else:
                    self._buffer.clear()
                return
            if start > 0:
                del self._buffer[:start]
            frame_length = self._expected_frame_length()
            if frame_length is None or len(self._buffer) < frame_length:
                return
            candidate = bytes(self._buffer[:frame_length])
            if not is_valid_checksum(candidate):
                del self._buffer[0]
                continue
            self._frames.append(candidate)
            del self._buffer[:frame_length]

    def _find_frame_start(self) -> int:
        for index in range(len(self._buffer) - 1):
            if self._buffer[index] == 0xAA and self._buffer[index + 1] in (0x55, 0x56):
                return index
        return -1

    def _expected_frame_length(self) -> int | None:
        if len(self._buffer) < 2:
            return None
        if self._buffer[1] == 0x55:
            if len(self._buffer) < 8:
                return None
            return int.from_bytes(self._buffer[6:8], "little") + 9
        if self._buffer[1] == 0x56:
            if len(self._buffer) < 5:
                return None
            return int.from_bytes(self._buffer[3:5], "little") + 6
        return None


class HandBoardSession:
    def __init__(self, port: str, baudrate: int = HAND_BAUDRATE, timeout: float = 0.1):
        try:
            import serial
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "pyserial is required for HAND mode. Install it with "
                "`python3 -m pip install --user pyserial`."
            ) from exc
        self._serial = serial.Serial(port=port, baudrate=baudrate, timeout=timeout)
        self._frame_buffer = HandFrameBuffer()
        self._descriptors: tuple[HandSensorDescriptor, ...] = ()
        self._lock = Lock()

    @property
    def descriptors(self) -> tuple[HandSensorDescriptor, ...]:
        return self._descriptors

    def close(self) -> None:
        with self._lock:
            if self._serial.is_open:
                self._serial.close()

    def initialize(self, timeout: float = 1.0) -> HandBoardInfo:
        self.stop_stream(timeout=0.3)
        self.drain(0.15)
        version_frame = self._request_control(
            build_get_version_command(),
            timeout=timeout,
            expected_function=0x03,
            expected_address=0,
        )
        counts_frame = self._request_control(
            build_get_data_points_command(),
            timeout=timeout,
            expected_function=0x03,
            expected_address=48,
        )
        types_frame = self._request_control(
            build_get_sensor_types_command(),
            timeout=timeout,
            expected_function=0x03,
            expected_address=16,
        )
        board_version = str(version_frame.decoded())
        discovered_counts = tuple(int(value) for value in counts_frame.decoded())
        slot_layout = tuple(tuple(int(bit) for bit in group) for group in types_frame.decoded())
        descriptors = bind_descriptors(slot_layout, discovered_counts)
        self._descriptors = self._resolve_sensor_versions(descriptors, timeout=timeout)
        self._request_control(
            build_set_auto_get_data_command(True),
            timeout=timeout,
            expected_function=0x10,
            expected_address=23,
        )
        return HandBoardInfo(
            board_version=board_version,
            sensor_descriptors=self._descriptors,
            slot_layout=slot_layout,
            discovered_counts=discovered_counts,
        )

    def stop_stream(self, timeout: float = 0.3) -> None:
        try:
            self._request_control(
                build_set_auto_get_data_command(False),
                timeout=timeout,
                expected_function=0x10,
                expected_address=23,
            )
        except TimeoutError:
            return

    def recalibrate(self, timeout: float = 1.0) -> None:
        self._request_control(
            build_set_hand_calibration_command(),
            timeout=timeout,
            expected_function=0x17,
            expected_address=2,
        )

    def read_stream_frame(self, timeout: float = 1.0) -> HandStreamFrame:
        if not self._descriptors:
            raise RuntimeError("HAND board is not initialized")
        with self._lock:
            deadline = time.monotonic() + timeout
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Timed out waiting for HAND stream frame")
                frame = self._read_frame(remaining)
                if frame.startswith(STREAM_RESPONSE_HEADER):
                    return parse_stream_frame(frame, self._descriptors)

    def drain(self, duration: float = 0.1) -> None:
        with self._lock:
            deadline = time.monotonic() + duration
            while time.monotonic() < deadline:
                waiting = self._serial.in_waiting
                if waiting:
                    self._frame_buffer.feed(self._serial.read(waiting))
                    while self._frame_buffer.pop() is not None:
                        pass
                else:
                    time.sleep(0.01)

    def _request_control(
        self,
        command: bytes,
        timeout: float,
        expected_function: int | None = None,
        expected_address: int | None = None,
    ) -> HandControlFrame:
        with self._lock:
            self._serial.write(command)
            self._serial.flush()
            deadline = time.monotonic() + timeout
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(f"Timed out waiting for HAND response to {command.hex(' ')}")
                frame = self._read_frame(remaining)
                if not frame.startswith(CONTROL_RESPONSE_HEADER):
                    continue
                parsed = parse_control_frame(frame)
                if expected_function is not None and parsed.function_code != expected_function:
                    continue
                if expected_address is not None and parsed.address != expected_address:
                    continue
                return parsed

    def _resolve_sensor_versions(
        self,
        descriptors: tuple[HandSensorDescriptor, ...],
        timeout: float,
    ) -> tuple[HandSensorDescriptor, ...]:
        resolved: list[HandSensorDescriptor] = []
        for descriptor in descriptors:
            product_code = self._read_sensor_product_code(descriptor, timeout=timeout)
            resolved.append(replace(descriptor, product_code=product_code))
        return tuple(resolved)

    def _read_sensor_product_code(
        self,
        descriptor: HandSensorDescriptor,
        timeout: float,
    ) -> str | None:
        try:
            frame = self._request_control(
                build_get_sensor_version_command(descriptor.slot_index, descriptor.group_index),
                timeout=timeout,
                expected_function=0x17,
                expected_address=0,
            )
        except TimeoutError:
            return None
        return extract_product_code(frame.payload)

    def _read_frame(self, timeout: float) -> bytes:
        pending = self._frame_buffer.pop()
        if pending is not None:
            return pending
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            waiting = self._serial.in_waiting
            chunk = self._serial.read(waiting or 1)
            if not chunk:
                continue
            self._frame_buffer.feed(chunk)
            pending = self._frame_buffer.pop()
            if pending is not None:
                return pending
        raise TimeoutError("Timed out while reading HAND frame")


def _choose_reasonable_count(big_endian: int, little_endian: int) -> int | None:
    candidates = sorted({value for value in (big_endian, little_endian) if 0 < value <= 512})
    return candidates[0] if candidates else None


def _decode_force_axis_z(raw: bytes) -> int:
    signed_value = int.from_bytes(raw, "little", signed=True)
    return 256 + signed_value if signed_value < 0 else signed_value


def _clean_text(payload: bytes) -> str:
    return "".join(chr(byte) for byte in payload if 31 < byte < 127).strip()


def extract_product_code(payload: bytes) -> str | None:
    text = _clean_text(payload)
    match = re.search(r"PXSR-[A-Z0-9]+", text)
    return match.group(0) if match else None
