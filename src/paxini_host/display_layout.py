from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import json
import math


DisplaySample = tuple[float, float, float, int, int, int, int, float, float, float, float]


@dataclass(frozen=True)
class DisplayParams:
    camera_height: float
    displacement: float
    ball_size: float
    p_scale: float = 1.0
    rotate_with_force: bool = False


_OFFICIAL_TOPOLOGIES_PATH = Path(__file__).with_name("official_display_topologies.json")

OFFICIAL_DISPLAY_PARAMS: dict[str, DisplayParams] = {
    "DP-S2015-Elite": DisplayParams(camera_height=24.0, displacement=-8.0, ball_size=0.09),
    "IP-S1610-Elite": DisplayParams(camera_height=18.0, displacement=-8.0, ball_size=0.06),
    "MC-M2020-Elite": DisplayParams(
        camera_height=24.0,
        displacement=-8.0,
        ball_size=0.09,
        p_scale=0.8,
        rotate_with_force=True,
    ),
}


@lru_cache(maxsize=1)
def load_official_display_topologies() -> dict[str, tuple[DisplaySample, ...]]:
    raw = json.loads(_OFFICIAL_TOPOLOGIES_PATH.read_text())
    layouts: dict[str, tuple[DisplaySample, ...]] = {}
    for model, entries in raw.items():
        samples: list[DisplaySample] = []
        for entry in entries:
            if len(entry) == 4:
                x, y, z, idx = entry
                samples.append(
                    (float(x), float(y), float(z), int(idx), -1, -1, -1, 1.0, 0.0, 0.0, 0.0)
                )
                continue
            x, y, z, n0, n1, n2, n3, w0, w1, w2, w3 = entry
            samples.append(
                (
                    float(x),
                    float(y),
                    float(z),
                    int(n0),
                    int(n1),
                    int(n2),
                    int(n3),
                    float(w0),
                    float(w1),
                    float(w2),
                    float(w3),
                )
            )
        layouts[model] = tuple(samples)
    return layouts


def generate_dense_display_layout(
    base_positions: tuple[tuple[float, float], ...],
    cols: int,
    rows: int,
    width_world: float,
    height_world: float,
    base_z: float,
    dome_height: float,
) -> tuple[DisplaySample, ...]:
    if not base_positions:
        return ()

    nearest = []
    for index, (x0, y0) in enumerate(base_positions):
        distances = [
            math.hypot(x1 - x0, y1 - y0)
            for other_index, (x1, y1) in enumerate(base_positions)
            if other_index != index
        ]
        if distances:
            nearest.append(min(distances))
    median_spacing = sorted(nearest)[len(nearest) // 2] if nearest else 0.08
    include_threshold = median_spacing * 1.7
    merge_threshold = median_spacing * 0.28

    def to_world(x: float, y: float) -> tuple[float, float, float]:
        wx = (x - 0.5) * width_world
        wy = y * height_world
        dx = (x - 0.5) / 0.52
        dy = (y - 0.48) / 0.72
        dome = max(0.0, 1.0 - dx * dx - dy * dy)
        wz = base_z + dome_height * dome
        return wx, wy, wz

    samples: list[DisplaySample] = []
    seen = set[tuple[float, float]]()
    for index, (x, y) in enumerate(base_positions):
        wx, wy, wz = to_world(x, y)
        samples.append((wx, wy, wz, index, -1, -1, -1, 1.0, 0.0, 0.0, 0.0))
        seen.add((round(x, 4), round(y, 4)))

    for row in range(rows):
        y = row / max(rows - 1, 1)
        for col in range(cols):
            x = col / max(cols - 1, 1)
            distances = sorted(
                ((math.hypot(px - x, py - y), index) for index, (px, py) in enumerate(base_positions)),
                key=lambda item: item[0],
            )
            if len(distances) < 4:
                continue
            if distances[0][0] <= merge_threshold:
                continue
            if distances[0][0] > include_threshold or distances[3][0] > include_threshold * 2.2:
                continue

            key = (round(x, 4), round(y, 4))
            if key in seen:
                continue

            weights = [1.0 / max(distance, 1e-6) ** 2 for distance, _ in distances[:4]]
            weight_sum = sum(weights)
            normalized = [weight / weight_sum for weight in weights]
            neighbors = [index for _, index in distances[:4]]
            wx, wy, wz = to_world(x, y)
            samples.append(
                (
                    wx,
                    wy,
                    wz,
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
