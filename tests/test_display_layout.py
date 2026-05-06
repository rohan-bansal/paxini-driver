from paxini_host.config import resolve_sensor_template
from paxini_host.display_layout import OFFICIAL_DISPLAY_PARAMS, load_official_display_topologies


def test_load_official_display_topologies_counts() -> None:
    layouts = load_official_display_topologies()
    assert len(layouts["DP-S2015-Elite"]) == 1208
    assert len(layouts["IP-S1610-Elite"]) == 1485
    assert len(layouts["MC-M2020-Elite"]) == 441
    assert layouts["DP-S2015-Elite"][0][3] == 0
    assert layouts["DP-S2015-Elite"][52][4] >= 0


def test_resolve_sensor_template_for_palm_58_uses_projected_display() -> None:
    positions, image_path, display_layout, display_params = resolve_sensor_template(
        model="Palm-58",
        taxel_count=58,
        slot_name="Palm",
    )
    assert positions is not None
    assert image_path is not None
    assert len(display_layout) > 58
    assert display_params is not None
    assert display_params.rotate_with_force is True


def test_official_models_expose_render_params() -> None:
    _, _, display_layout, display_params = resolve_sensor_template(
        model="DP-S2015-Elite",
        taxel_count=52,
    )
    assert len(display_layout) == 1208
    assert display_params == OFFICIAL_DISPLAY_PARAMS["DP-S2015-Elite"]
