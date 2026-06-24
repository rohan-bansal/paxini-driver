from paxini_host.hand_protocol import (
    HandFrameBuffer,
    HandSensorDescriptor,
    bind_descriptors,
    build_get_data_points_command,
    build_get_sensor_version_command,
    build_get_sensor_types_command,
    build_get_version_command,
    build_set_hand_calibration_command,
    build_set_auto_get_data_command,
    calc_checksum,
    decode_data_point_payload,
    decode_sensor_type_payload,
    extract_product_code,
    parse_control_frame,
    parse_stream_frame,
)


def test_build_hand_commands_match_hardware_frames() -> None:
    assert build_get_version_command().hex(" ") == "55 aa 00 03 00 00 10 00 ee"
    assert build_get_sensor_types_command().hex(" ") == "55 aa 00 03 10 00 04 00 ea"
    assert build_get_data_points_command().hex(" ") == "55 aa 00 03 30 00 44 00 8a"
    assert build_get_sensor_version_command(0, 0).hex(" ") == "55 aa 00 17 00 00 07 00 00 00 fb 84 17 aa 00 a3"
    assert build_set_auto_get_data_command(True).hex(" ") == "55 aa 00 10 17 00 01 00 01 d8"
    assert build_set_hand_calibration_command().hex(" ") == "55 aa 00 17 02 00 01 00 01 e6"


def test_parse_control_version_response() -> None:
    frame = bytes.fromhex("aa 55 00 03 00 00 10 00 41 44 41 50 54 45 52 5f 46 57 30 32 2e 31 38 00 f8")
    parsed = parse_control_frame(frame)
    assert parsed.address == 0
    assert parsed.function_code == 3
    assert parsed.decoded() == "ADAPTER_FW02.18"


def test_extract_product_code_from_sensor_version_payload() -> None:
    payload = (
        b"\x01TOUCHSEN_G012GM_AL1.0.4_FW1.0.5_2026012208"
        + b"\x00" * 10
        + b"PAXINI PXSR-STDDP03G-v1.0.4"
        + b"\x00" * 10
    )
    assert extract_product_code(payload) == "PXSR-STDDP03G"


def test_decode_sensor_layout_and_counts_from_hardware_samples() -> None:
    sensor_types = decode_sensor_type_payload(bytes.fromhex("24 00 10 00"))
    assert sensor_types == (
        (0, 0, 1, 0),
        (0, 1, 0, 0),
        (0, 0, 0, 0),
        (0, 0, 0, 0),
        (0, 0, 0, 0),
        (1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
    )
    counts = decode_data_point_payload(
        bytes.fromhex(
            "00 00 00 34 00 00 00 00 00 19 00 00 00 00 00 00 "
            "00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 "
            "00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 "
            "00 00 00 00 00 3a 00 00 00 00 00 00 00 00 00 00 "
            "00 00"
        )
    )
    assert counts == (52, 25, 58)
    descriptors = bind_descriptors(sensor_types, counts)
    assert [(item.slot_name, item.group_index, item.taxel_count) for item in descriptors] == [
        ("Thumb", 2, 52),
        ("Index", 1, 25),
        ("Palm", 0, 58),
    ]


def test_frame_buffer_extracts_control_and_stream_frames() -> None:
    control = bytes.fromhex("aa 55 00 10 17 00 01 00 00 d9")
    payload = bytes.fromhex("01 00 02 00 03 00 7f ff 80")
    stream = bytes([0xAA, 0x56, 0x00, 0x0A, 0x00, 0x00, *payload])
    stream = stream + bytes((calc_checksum(stream),))
    buffer = HandFrameBuffer()
    buffer.feed(b"\x00\x00" + control[:4])
    assert buffer.pop() is None
    buffer.feed(control[4:] + stream)
    assert buffer.pop() == control
    assert buffer.pop() == stream


def test_parse_stream_frame() -> None:
    descriptor = HandSensorDescriptor(slot_index=0, group_index=0, taxel_count=1)
    payload = bytes.fromhex("05 00 fb ff 19 00 fe 03 ff")
    frame = bytes([0xAA, 0x56, 0x00, 0x0A, 0x00, 0x00, *payload])
    frame = frame + bytes((calc_checksum(frame),))
    parsed = parse_stream_frame(frame, (descriptor,))
    sample = parsed.sensors[0]
    assert sample.fx == 5
    assert sample.fy == -5
    assert sample.fz == 25
    assert sample.taxels == ((-2, 3, 255),)


def test_parse_stream_frame_decodes_sign_extended_force_z() -> None:
    descriptor = HandSensorDescriptor(slot_index=0, group_index=0, taxel_count=1)
    payload = bytes.fromhex("7f 00 f3 ff f0 ff 01 ff 80")
    frame = bytes([0xAA, 0x56, 0x00, 0x0A, 0x00, 0x00, *payload])
    frame = frame + bytes((calc_checksum(frame),))
    parsed = parse_stream_frame(frame, (descriptor,))
    sample = parsed.sensors[0]
    assert sample.fx == 127
    assert sample.fy == -13
    assert sample.fz == 240
    assert sample.taxels == ((1, -1, 128),)


def test_m2324_taxel_count_maps_to_core_model_hint() -> None:
    descriptor = HandSensorDescriptor(slot_index=5, group_index=0, taxel_count=68)
    assert descriptor.model_hint == "M2324-Core"


def test_m2324_product_code_maps_to_core_model_hint() -> None:
    descriptor = HandSensorDescriptor(
        slot_index=1,
        group_index=0,
        taxel_count=68,
        product_code="PXSR-STDIP03A",
    )
    assert descriptor.model_hint == "M2324-Core"
