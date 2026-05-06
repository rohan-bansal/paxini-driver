from __future__ import annotations

from dataclasses import dataclass


REQUEST_HEADER = b"\x55\xAA"
RESPONSE_HEADER = b"\xAA\x55"
READ_FUNCTION = 0xFB
WRITE_FUNCTION = 0x79


class ProtocolError(ValueError):
    pass


@dataclass(frozen=True)
class ReadRequest:
    device_addr: int
    start_addr: int
    length: int


@dataclass(frozen=True)
class WriteRequest:
    device_addr: int
    start_addr: int
    payload: bytes


@dataclass(frozen=True)
class ReadResponse:
    device_addr: int
    start_addr: int
    returned_length: int
    status: int
    data: bytes


@dataclass(frozen=True)
class WriteResponse:
    device_addr: int
    start_addr: int
    returned_length: int
    status: int


def calc_lrc(data: bytes) -> int:
    return (-sum(data)) & 0xFF


def _build_frame(header: bytes, payload: bytes) -> bytes:
    frame = header + len(payload).to_bytes(2, "little") + payload
    return frame + bytes([calc_lrc(frame)])


def _validate_frame(frame: bytes, expected_header: bytes) -> bytes:
    if len(frame) < 5:
        raise ProtocolError("Frame is too short")
    if frame[:2] != expected_header:
        raise ProtocolError(f"Unexpected frame header: {frame[:2].hex()}")

    payload_length = int.from_bytes(frame[2:4], "little")
    expected_length = 4 + payload_length + 1
    if len(frame) != expected_length:
        raise ProtocolError(
            f"Frame length mismatch: expected {expected_length}, got {len(frame)}"
        )
    if frame[-1] != calc_lrc(frame[:-1]):
        raise ProtocolError("LRC check failed")
    return frame[4:-1]


def build_read_frame(device_addr: int, start_addr: int, length: int) -> bytes:
    payload = (
        bytes([device_addr, 0x00, READ_FUNCTION])
        + start_addr.to_bytes(4, "little")
        + length.to_bytes(2, "little")
    )
    return _build_frame(REQUEST_HEADER, payload)


def build_write_frame(device_addr: int, start_addr: int, payload_data: bytes) -> bytes:
    payload = (
        bytes([device_addr, 0x00, WRITE_FUNCTION])
        + start_addr.to_bytes(4, "little")
        + len(payload_data).to_bytes(2, "little")
        + payload_data
    )
    return _build_frame(REQUEST_HEADER, payload)


def parse_read_request(frame: bytes) -> ReadRequest:
    payload = _validate_frame(frame, REQUEST_HEADER)
    if len(payload) != 9:
        raise ProtocolError(f"Unexpected read request size: {len(payload)}")
    if payload[2] != READ_FUNCTION:
        raise ProtocolError(f"Unexpected read function: {payload[2]:#x}")
    return ReadRequest(
        device_addr=payload[0],
        start_addr=int.from_bytes(payload[3:7], "little"),
        length=int.from_bytes(payload[7:9], "little"),
    )


def parse_write_request(frame: bytes) -> WriteRequest:
    payload = _validate_frame(frame, REQUEST_HEADER)
    if len(payload) < 9:
        raise ProtocolError(f"Unexpected write request size: {len(payload)}")
    if payload[2] != WRITE_FUNCTION:
        raise ProtocolError(f"Unexpected write function: {payload[2]:#x}")
    data_length = int.from_bytes(payload[7:9], "little")
    if len(payload[9:]) != data_length:
        raise ProtocolError("Write request data length mismatch")
    return WriteRequest(
        device_addr=payload[0],
        start_addr=int.from_bytes(payload[3:7], "little"),
        payload=payload[9:],
    )


def build_read_response(
    device_addr: int,
    start_addr: int,
    data: bytes,
    status: int = 0,
) -> bytes:
    payload = (
        bytes([device_addr, 0x00, READ_FUNCTION])
        + start_addr.to_bytes(4, "little")
        + len(data).to_bytes(2, "little")
        + bytes([status])
        + data
    )
    return _build_frame(RESPONSE_HEADER, payload)


def build_write_response(
    device_addr: int,
    start_addr: int,
    returned_length: int,
    status: int = 0,
) -> bytes:
    payload = (
        bytes([device_addr, 0x00, WRITE_FUNCTION])
        + start_addr.to_bytes(4, "little")
        + returned_length.to_bytes(2, "little")
        + bytes([status])
    )
    return _build_frame(RESPONSE_HEADER, payload)


def parse_read_response(frame: bytes) -> ReadResponse:
    payload = _validate_frame(frame, RESPONSE_HEADER)
    if len(payload) < 10:
        raise ProtocolError(f"Unexpected read response size: {len(payload)}")
    if payload[2] != READ_FUNCTION:
        raise ProtocolError(f"Unexpected read response function: {payload[2]:#x}")
    returned_length = int.from_bytes(payload[7:9], "little")
    status = payload[9]
    data = payload[10:]
    if len(data) != returned_length:
        raise ProtocolError(
            f"Read response data length mismatch: expected {returned_length}, got {len(data)}"
        )
    return ReadResponse(
        device_addr=payload[0],
        start_addr=int.from_bytes(payload[3:7], "little"),
        returned_length=returned_length,
        status=status,
        data=data,
    )


def parse_write_response(frame: bytes) -> WriteResponse:
    payload = _validate_frame(frame, RESPONSE_HEADER)
    if len(payload) != 10:
        raise ProtocolError(f"Unexpected write response size: {len(payload)}")
    if payload[2] != WRITE_FUNCTION:
        raise ProtocolError(f"Unexpected write response function: {payload[2]:#x}")
    return WriteResponse(
        device_addr=payload[0],
        start_addr=int.from_bytes(payload[3:7], "little"),
        returned_length=int.from_bytes(payload[7:9], "little"),
        status=payload[9],
    )
