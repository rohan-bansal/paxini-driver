from paxini_host.config import (
    APP_FORCE_BASE,
    DEFAULT_SENSORS,
    DIRECT_SENSOR_PRESETS,
    M2324_CORE_SENSOR,
)
from paxini_host.device import MultiSensorPoller, PxsrDevice, build_default_devices
from paxini_host.protocol import build_read_frame, parse_read_request
from paxini_host.transport import MockTransport


def test_mock_transport_returns_three_sensor_snapshots() -> None:
    transport = MockTransport(DEFAULT_SENSORS)
    devices = build_default_devices(transport)
    snapshots = []
    errors = []
    poller = MultiSensorPoller(
        devices=devices,
        on_snapshot=snapshots.append,
        on_error=errors.append,
    )

    poller.poll_once()

    assert errors == []
    assert len(snapshots) == 3
    assert {snapshot.sensor.sensor_id for snapshot in snapshots} == {"dp", "ip", "mc"}
    assert snapshots[0].sensor.taxel_count == len(snapshots[0].taxels)
    assert snapshots[1].sensor.taxel_count == len(snapshots[1].taxels)
    assert snapshots[2].sensor.taxel_count == len(snapshots[2].taxels)


def test_m2324_direct_preset_reads_full_application_block() -> None:
    assert M2324_CORE_SENSOR in DIRECT_SENSOR_PRESETS
    assert M2324_CORE_SENSOR.taxel_count == 68
    assert M2324_CORE_SENSOR.application_block_length == 234

    snapshot = PxsrDevice(M2324_CORE_SENSOR, MockTransport((M2324_CORE_SENSOR,))).read_snapshot()
    assert len(snapshot.taxels) == 68

    request = parse_read_request(
        build_read_frame(
            M2324_CORE_SENSOR.device_addr,
            APP_FORCE_BASE,
            M2324_CORE_SENSOR.application_block_length,
        )
    )
    assert request.length == 234
