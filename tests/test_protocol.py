from paxini_host.protocol import (
    build_read_frame,
    build_read_response,
    build_write_frame,
    calc_lrc,
    parse_read_request,
    parse_read_response,
    parse_write_request,
)


def test_build_read_frame_matches_manual_example() -> None:
    frame = build_read_frame(device_addr=0x01, start_addr=1038, length=32)
    assert frame.hex(" ").upper() == "55 AA 09 00 01 00 FB 0E 04 00 00 20 00 CA"


def test_calc_lrc_matches_manual_example() -> None:
    payload = bytes.fromhex("55 AA 09 00 01 00 FB 0E 04 00 00 20 00")
    assert calc_lrc(payload) == 0xCA


def test_round_trip_read_request_parsing() -> None:
    frame = build_read_frame(device_addr=0x03, start_addr=1008, length=186)
    request = parse_read_request(frame)
    assert request.device_addr == 0x03
    assert request.start_addr == 1008
    assert request.length == 186


def test_round_trip_write_request_parsing() -> None:
    frame = build_write_frame(device_addr=0x02, start_addr=2, payload_data=b"\x01")
    request = parse_write_request(frame)
    assert request.device_addr == 0x02
    assert request.start_addr == 2
    assert request.payload == b"\x01"


def test_parse_read_response() -> None:
    response = build_read_response(
        device_addr=0x03,
        start_addr=1008,
        data=bytes([0xFF, 0x04, 0x10, 0x01, 0x02, 0x03]),
    )
    parsed = parse_read_response(response)
    assert parsed.device_addr == 0x03
    assert parsed.start_addr == 1008
    assert parsed.returned_length == 6
    assert parsed.status == 0
    assert parsed.data == bytes([0xFF, 0x04, 0x10, 0x01, 0x02, 0x03])
