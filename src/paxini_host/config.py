from __future__ import annotations

from dataclasses import dataclass, field
from math import ceil, hypot, sqrt
from pathlib import Path

from .display_layout import (
    DisplayParams,
    DisplaySample,
    OFFICIAL_DISPLAY_PARAMS,
    generate_dense_display_layout,
    load_official_display_topologies,
)


APP_FORCE_BASE = 1008
APP_TAXEL_BASE = 1038
RECALIBRATE_REGISTER = 2
TEMPLATE_ASSET_DIR = Path(__file__).resolve().parents[2] / "assets" / "sensor_templates"


@dataclass(frozen=True)
class SensorConfig:
    sensor_id: str
    display_name: str
    model: str
    device_addr: int
    taxel_count: int
    width_mm: float
    height_mm: float
    accent: str
    positions: tuple[tuple[float, float], ...] = field(default_factory=tuple)
    image_path: str | None = None
    display_layout: tuple[DisplaySample, ...] = field(default_factory=tuple)
    display_params: DisplayParams | None = None

    @property
    def application_block_length(self) -> int:
        return (APP_TAXEL_BASE - APP_FORCE_BASE) + self.taxel_count * 3


def generate_taxel_positions(
    taxel_count: int,
    width_mm: float,
    height_mm: float,
) -> tuple[tuple[float, float], ...]:
    aspect_ratio = max(width_mm / max(height_mm, 1.0), 0.2)
    cols = max(1, ceil(sqrt(taxel_count * aspect_ratio)))
    rows = max(1, ceil(taxel_count / cols))

    points: list[tuple[float, float]] = []
    for index in range(taxel_count):
        row = index // cols
        col = index % cols
        x = (col + 0.5) / cols
        y = (row + 0.5) / rows
        points.append((x, y))
    return tuple(points)


def make_sensor_config(
    sensor_id: str,
    display_name: str,
    model: str,
    device_addr: int,
    taxel_count: int,
    width_mm: float,
    height_mm: float,
    accent: str,
    positions: tuple[tuple[float, float], ...] | None = None,
    image_path: str | None = None,
    display_layout: tuple[DisplaySample, ...] | None = None,
    display_params: DisplayParams | None = None,
) -> SensorConfig:
    return SensorConfig(
        sensor_id=sensor_id,
        display_name=display_name,
        model=model,
        device_addr=device_addr,
        taxel_count=taxel_count,
        width_mm=width_mm,
        height_mm=height_mm,
        accent=accent,
        positions=positions or generate_taxel_positions(taxel_count, width_mm, height_mm),
        image_path=image_path,
        display_layout=display_layout or (),
        display_params=display_params,
    )


S2015_TEMPLATE_PATH = str(TEMPLATE_ASSET_DIR / "S2015.png")
S1610_TEMPLATE_PATH = str(TEMPLATE_ASSET_DIR / "S1610.png")
M2020_TEMPLATE_PATH = str(TEMPLATE_ASSET_DIR / "M2020.png")
M2324_CORE_MODEL = "M2324-Core"
M2324_CORE_TAXEL_COUNT = 68


M2324_CORE_SIGNAL_COORDS_MM: tuple[tuple[float, float, float], ...] = (
    (-11.89447127, -0.16887893, 2.70021999),
    (-11.89447127, 4.60473342, 2.70021999),
    (-11.89447127, 8.58274371, 2.70021999),
    (-11.89446186, 13.35635595, 2.70024463),
    (-11.89445610, 17.33436608, 2.70025972),
    (-11.89445109, 22.10797824, 2.70027284),
    (-8.79153916, 1.60205036, 5.35042742),
    (-8.79154005, 5.64017489, 5.35042723),
    (-8.79154113, 9.00527864, 5.35042700),
    (-8.79154306, 13.04340336, 5.35042659),
    (-8.79154414, 16.40850700, 5.35042636),
    (-8.79154503, 20.44663140, 5.35042617),
    (-8.70851256, -0.57136454, 2.70028698),
    (-8.69029127, 22.59506554, 2.70029314),
    (-5.88987686, 1.91434700, 5.78250092),
    (-5.89040258, 5.81987755, 5.78244597),
    (-5.89026571, 9.07675297, 5.78246027),
    (-5.89010686, 12.98500416, 5.78247688),
    (-5.88997881, 16.24188037, 5.78249026),
    (-5.88908402, 20.14751501, 5.78258377),
    (-5.80567504, -0.57136454, 2.70028698),
    (-5.79352751, 22.59506554, 2.70029314),
    (-2.90283752, -0.57136454, 2.70028698),
    (-2.95059178, 2.07326614, 5.99296076),
    (-2.95079201, 5.91248514, 5.99295219),
    (-2.95068843, 9.11369336, 5.99295663),
    (-2.95056956, 12.95514299, 5.99296171),
    (-2.95047487, 16.15635136, 5.99296576),
    (-2.95001663, 19.99566876, 5.99298537),
    (-2.89676376, 22.59506554, 2.70029314),
    (0.00000000, -0.57136454, 2.70028698),
    (0.00000000, 2.11496159, 6.05251958),
    (0.00000000, 5.93799612, 6.05251958),
    (0.00000000, 9.12385823, 6.05251958),
    (0.00000000, 12.94689277, 6.05251958),
    (0.00000000, 16.13275488, 6.05251958),
    (0.00000000, 19.95578942, 6.05251958),
    (0.00000000, 22.59506554, 2.70029314),
    (2.90283752, -0.57136454, 2.70028698),
    (2.95059178, 2.07326614, 5.99296076),
    (2.95079201, 5.91248514, 5.99295219),
    (2.95068843, 9.11369336, 5.99295663),
    (2.95056956, 12.95514299, 5.99296171),
    (2.95047487, 16.15635136, 5.99296576),
    (2.95001663, 19.99566876, 5.99298537),
    (2.89676376, 22.59506554, 2.70029314),
    (5.80567504, -0.57136454, 2.70028698),
    (5.79352751, 22.59506554, 2.70029314),
    (5.88987686, 1.91434700, 5.78250092),
    (5.89040258, 5.81987755, 5.78244597),
    (5.89026571, 9.07675297, 5.78246027),
    (5.89010686, 12.98500416, 5.78247688),
    (5.88997881, 16.24188037, 5.78249026),
    (5.88908402, 20.14751501, 5.78258377),
    (8.70851256, -0.57136454, 2.70028698),
    (8.69029127, 22.59506554, 2.70029314),
    (8.79153916, 1.60205036, 5.35042742),
    (8.79154005, 5.64017489, 5.35042723),
    (8.79154113, 9.00527864, 5.35042700),
    (8.79154306, 13.04340336, 5.35042659),
    (8.79154414, 16.40850700, 5.35042636),
    (8.79154503, 20.44663140, 5.35042617),
    (11.89447127, -0.16887893, 2.70021999),
    (11.89447127, 4.60473342, 2.70021999),
    (11.89447127, 8.58274371, 2.70021999),
    (11.89446186, 13.35635595, 2.70024463),
    (11.89445610, 17.33436608, 2.70025972),
    (11.89445109, 22.10797824, 2.70027284),
)


def generate_m2324_core_positions() -> tuple[tuple[float, float], ...]:
    xs = [x for x, _, _ in M2324_CORE_SIGNAL_COORDS_MM]
    ys = [y for _, y, _ in M2324_CORE_SIGNAL_COORDS_MM]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    return tuple(
        (
            (x - min_x) / (max_x - min_x),
            (y - min_y) / (max_y - min_y),
        )
        for x, y, _ in M2324_CORE_SIGNAL_COORDS_MM
    )


M2324_CORE_POSITIONS = generate_m2324_core_positions()


def generate_m2324_core_display_layout() -> tuple[DisplaySample, ...]:
    samples: list[DisplaySample] = [
        (x, y, z, index, -1, -1, -1, 1.0, 0.0, 0.0, 0.0)
        for index, (x, y, z) in enumerate(M2324_CORE_SIGNAL_COORDS_MM)
    ]
    nearest_spacing = []
    for index, (x0, y0, _) in enumerate(M2324_CORE_SIGNAL_COORDS_MM):
        distances = [
            hypot(x1 - x0, y1 - y0)
            for other_index, (x1, y1, _) in enumerate(M2324_CORE_SIGNAL_COORDS_MM)
            if other_index != index
        ]
        if distances:
            nearest_spacing.append(min(distances))
    median_spacing = sorted(nearest_spacing)[len(nearest_spacing) // 2] if nearest_spacing else 3.0
    include_threshold = median_spacing * 1.6
    merge_threshold = median_spacing * 0.25

    xs = [x for x, _, _ in M2324_CORE_SIGNAL_COORDS_MM]
    ys = [y for _, y, _ in M2324_CORE_SIGNAL_COORDS_MM]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    seen = {(round(x, 3), round(y, 3)) for x, y, _ in M2324_CORE_SIGNAL_COORDS_MM}

    for row in range(34):
        y = min_y + (max_y - min_y) * row / 33
        for col in range(34):
            x = min_x + (max_x - min_x) * col / 33
            distances = sorted(
                (
                    (hypot(px - x, py - y), index)
                    for index, (px, py, _) in enumerate(M2324_CORE_SIGNAL_COORDS_MM)
                ),
                key=lambda item: item[0],
            )
            if len(distances) < 4:
                continue
            if distances[0][0] <= merge_threshold:
                continue
            if distances[0][0] > include_threshold or distances[3][0] > include_threshold * 2.2:
                continue

            key = (round(x, 3), round(y, 3))
            if key in seen:
                continue

            weights = [1.0 / max(distance, 1e-6) ** 2 for distance, _ in distances[:4]]
            weight_sum = sum(weights)
            normalized = [weight / weight_sum for weight in weights]
            neighbors = [index for _, index in distances[:4]]
            z = sum(
                M2324_CORE_SIGNAL_COORDS_MM[index][2] * weight
                for index, weight in zip(neighbors, normalized)
            )
            samples.append(
                (
                    x,
                    y,
                    z,
                    neighbors[0],
                    neighbors[1],
                    neighbors[2],
                    neighbors[3],
                    normalized[0],
                    normalized[1],
                    normalized[2],
                    normalized[3],
                )
            )
            seen.add(key)
    return tuple(samples)

S2015_ELITE_POSITIONS: tuple[tuple[float, float], ...] = (
    (0.4211, 0.0000),
    (0.5614, 0.0000),
    (0.3041, 0.0351),
    (0.6784, 0.0351),
    (0.4912, 0.0702),
    (0.8187, 0.0702),
    (0.0468, 0.1053),
    (0.1404, 0.1053),
    (0.3743, 0.1053),
    (0.6082, 0.1053),
    (0.2339, 0.1404),
    (0.7251, 0.1404),
    (0.4444, 0.1754),
    (0.9123, 0.1754),
    (0.6550, 0.2105),
    (0.0000, 0.2456),
    (0.3041, 0.2456),
    (0.5380, 0.2456),
    (0.7719, 0.2456),
    (0.2105, 0.2807),
    (0.1170, 0.3158),
    (0.3977, 0.3158),
    (0.7018, 0.3158),
    (0.8655, 0.3158),
    (0.9591, 0.3158),
    (0.6082, 0.3509),
    (0.2339, 0.4211),
    (0.4912, 0.4211),
    (0.7485, 0.4211),
    (0.1404, 0.4561),
    (0.3509, 0.4561),
    (0.8655, 0.4561),
    (0.9825, 0.4561),
    (0.0468, 0.4912),
    (0.6316, 0.5263),
    (0.4444, 0.5614),
    (0.7251, 0.5614),
    (0.1170, 0.5965),
    (0.0234, 0.6316),
    (0.2105, 0.6316),
    (0.8187, 0.6316),
    (0.9825, 0.6316),
    (0.3509, 0.6667),
    (0.5380, 0.6667),
    (0.6316, 0.6667),
    (0.0936, 0.7368),
    (0.4444, 0.7719),
    (0.7018, 0.7719),
    (0.7953, 0.7719),
    (0.3743, 0.8772),
    (0.5848, 0.9123),
    (0.4444, 0.9825),
)

S1610_ELITE_POSITIONS: tuple[tuple[float, float], ...] = (
    (0.6792, 0.0000),
    (0.5472, 0.0602),
    (0.4151, 0.1203),
    (0.8491, 0.1203),
    (0.7170, 0.1805),
    (0.2830, 0.2406),
    (0.5849, 0.2406),
    (0.1321, 0.2707),
    (0.9811, 0.3308),
    (0.3962, 0.3609),
    (0.7358, 0.3910),
    (0.8679, 0.4211),
    (0.1698, 0.4511),
    (0.5094, 0.5113),
    (0.0377, 0.5414),
    (0.2830, 0.5414),
    (0.8113, 0.6015),
    (0.9623, 0.6316),
    (0.6604, 0.6617),
    (0.1887, 0.7519),
    (0.4717, 0.7519),
    (0.8113, 0.8421),
    (0.0377, 0.8722),
    (0.3396, 0.9023),
    (0.5849, 0.9624),
)

M2020_ELITE_POSITIONS: tuple[tuple[float, float], ...] = (
    (0.5123, 0.0000),
    (0.1773, 0.1587),
    (0.8079, 0.1587),
    (0.4926, 0.4444),
    (0.0000, 0.6349),
    (0.7291, 0.6349),
    (0.2562, 0.6667),
    (0.9852, 0.6667),
    (0.4335, 0.9841),
)

PALM_58_TEMPLATE_POSITIONS: tuple[tuple[float, float], ...] = (
    (0.5123, 0.0000),
    (0.4138, 0.0635),
    (0.6108, 0.0635),
    (0.2759, 0.0952),
    (0.7094, 0.0952),
    (0.5320, 0.1270),
    (0.1773, 0.1587),
    (0.8079, 0.1587),
    (0.0788, 0.1905),
    (0.3744, 0.1905),
    (0.9064, 0.1905),
    (0.4926, 0.2222),
    (0.6305, 0.2222),
    (0.2562, 0.2540),
    (0.1773, 0.2857),
    (0.3350, 0.2857),
    (0.8473, 0.2857),
    (0.0197, 0.3175),
    (0.4138, 0.3175),
    (0.7291, 0.3175),
    (0.9852, 0.3175),
    (0.1182, 0.3492),
    (0.5714, 0.3492),
    (0.9064, 0.3492),
    (0.0591, 0.4127),
    (0.2167, 0.4127),
    (0.3547, 0.4127),
    (0.8276, 0.4127),
    (0.4926, 0.4444),
    (0.6502, 0.4444),
    (0.0000, 0.4762),
    (0.7488, 0.4762),
    (0.9458, 0.4762),
    (0.0985, 0.5079),
    (0.4138, 0.5079),
    (0.2562, 0.5397),
    (0.1773, 0.5714),
    (0.3350, 0.5714),
    (0.5714, 0.5714),
    (0.6502, 0.5714),
    (0.4926, 0.6032),
    (0.8670, 0.6032),
    (0.0000, 0.6349),
    (0.7291, 0.6349),
    (0.2562, 0.6667),
    (0.4138, 0.6667),
    (0.9852, 0.6667),
    (0.1182, 0.6984),
    (0.3350, 0.6984),
    (0.6502, 0.6984),
    (0.8079, 0.6984),
    (0.5517, 0.7302),
    (0.9064, 0.7302),
    (0.3350, 0.8254),
    (0.4532, 0.8254),
    (0.5911, 0.9206),
    (0.5123, 0.9524),
    (0.4335, 0.9841),
)


def resolve_sensor_template(
    model: str,
    taxel_count: int,
    slot_name: str | None = None,
) -> tuple[
    tuple[tuple[float, float], ...] | None,
    str | None,
    tuple[DisplaySample, ...],
    DisplayParams | None,
]:
    official_layouts = load_official_display_topologies()
    if model == "DP-S2015-Elite" and taxel_count == 52:
        return (
            S2015_ELITE_POSITIONS,
            S2015_TEMPLATE_PATH,
            official_layouts.get(model, ()),
            OFFICIAL_DISPLAY_PARAMS.get(model),
        )
    if model == "IP-S1610-Elite" and taxel_count == 25:
        return (
            S1610_ELITE_POSITIONS,
            S1610_TEMPLATE_PATH,
            official_layouts.get(model, ()),
            OFFICIAL_DISPLAY_PARAMS.get(model),
        )
    if model == "MC-M2020-Elite" and taxel_count == 9:
        return (
            M2020_ELITE_POSITIONS,
            M2020_TEMPLATE_PATH,
            official_layouts.get(model, ()),
            OFFICIAL_DISPLAY_PARAMS.get(model),
        )
    if model == M2324_CORE_MODEL and taxel_count == M2324_CORE_TAXEL_COUNT:
        return (
            M2324_CORE_POSITIONS,
            None,
            generate_m2324_core_display_layout(),
            DisplayParams(camera_height=30.0, displacement=-11.0, ball_size=0.09),
        )
    if slot_name == "Palm" and taxel_count == 58:
        return (
            PALM_58_TEMPLATE_POSITIONS,
            M2020_TEMPLATE_PATH,
            generate_dense_display_layout(
                PALM_58_TEMPLATE_POSITIONS,
                cols=30,
                rows=22,
                width_world=14.0,
                height_world=20.0,
                base_z=4.2,
                dome_height=1.8,
            ),
            DisplayParams(
                camera_height=24.0,
                displacement=-8.0,
                ball_size=0.085,
                p_scale=0.8,
                rotate_with_force=True,
            ),
        )
    return None, None, (), None


DEFAULT_SENSORS: tuple[SensorConfig, ...] = (
    make_sensor_config(
        sensor_id="dp",
        display_name="Fingertip",
        model="DP-S2015-Elite",
        device_addr=0x03,
        taxel_count=52,
        width_mm=20.0,
        height_mm=15.0,
        accent="#ee6c4d",
        positions=S2015_ELITE_POSITIONS,
        image_path=S2015_TEMPLATE_PATH,
        display_layout=load_official_display_topologies().get("DP-S2015-Elite", ()),
        display_params=OFFICIAL_DISPLAY_PARAMS.get("DP-S2015-Elite"),
    ),
    make_sensor_config(
        sensor_id="ip",
        display_name="Finger Pad",
        model="IP-S1610-Elite",
        device_addr=0x02,
        taxel_count=25,
        width_mm=16.0,
        height_mm=10.0,
        accent="#2a9d8f",
        positions=S1610_ELITE_POSITIONS,
        image_path=S1610_TEMPLATE_PATH,
        display_layout=load_official_display_topologies().get("IP-S1610-Elite", ()),
        display_params=OFFICIAL_DISPLAY_PARAMS.get("IP-S1610-Elite"),
    ),
    make_sensor_config(
        sensor_id="mc",
        display_name="Palm",
        model="MC-M2020-Elite",
        device_addr=0x01,
        taxel_count=9,
        width_mm=20.0,
        height_mm=20.0,
        accent="#457b9d",
        positions=M2020_ELITE_POSITIONS,
        image_path=M2020_TEMPLATE_PATH,
        display_layout=load_official_display_topologies().get("MC-M2020-Elite", ()),
        display_params=OFFICIAL_DISPLAY_PARAMS.get("MC-M2020-Elite"),
    ),
)

M2324_CORE_SENSOR = make_sensor_config(
    sensor_id="m2324",
    display_name="M2324 Square",
    model=M2324_CORE_MODEL,
    device_addr=0x03,
    taxel_count=M2324_CORE_TAXEL_COUNT,
    width_mm=23.0,
    height_mm=24.0,
    accent="#8b5cf6",
    positions=M2324_CORE_POSITIONS,
)

DIRECT_SENSOR_PRESETS: tuple[SensorConfig, ...] = DEFAULT_SENSORS + (M2324_CORE_SENSOR,)
