from paxini_host.config import DEFAULT_SENSORS
from paxini_host.device import MultiSensorPoller, build_default_devices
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
