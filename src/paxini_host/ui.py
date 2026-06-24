from __future__ import annotations

from collections import deque
from queue import Empty, Queue
from threading import Event, Thread
import argparse
import math
import sys
import time

from PySide6 import QtCore, QtGui, QtWidgets

from .config import (
    DEFAULT_SENSORS,
    M2324_CORE_MODEL,
    SensorConfig,
    make_sensor_config,
    resolve_sensor_template,
)
from .device import MultiSensorPoller, PxsrDevice, SensorSnapshot, build_default_devices
from .hand_protocol import HAND_BAUDRATE, HandBoardInfo, HandBoardSession, HandSensorDescriptor
from .transport import MockTransport, Transport, list_serial_ports


class TrendWidget(QtWidgets.QWidget):
    def __init__(self, accent: str, parent: QtWidgets.QWidget | None = None):
        super().__init__(parent)
        self._samples: deque[tuple[int, int, int]] = deque(maxlen=180)
        self._colors = (
            QtGui.QColor("#e63946"),
            QtGui.QColor("#2a9d8f"),
            QtGui.QColor("#457b9d"),
        )
        self._accent = QtGui.QColor(accent)
        self.setMinimumHeight(170)

    def append(self, snapshot: SensorSnapshot) -> None:
        self._samples.append((snapshot.fx, snapshot.fy, snapshot.fz))
        self.update()

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:  # noqa: N802
        del event
        painter = QtGui.QPainter(self)
        try:
            painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            rect = self.rect().adjusted(8, 8, -8, -8)
            painter.fillRect(rect, QtGui.QColor("#f7f7f8"))
            painter.setPen(QtGui.QPen(self._accent, 1))
            painter.drawRoundedRect(rect, 10, 10)
            if len(self._samples) < 2:
                return

            max_value = max(max(abs(v) for v in sample) for sample in self._samples)
            max_value = max(max_value, 32)
            baseline = rect.center().y()
            span = max(rect.height() * 0.38, 1)

            for channel in range(3):
                path = QtGui.QPainterPath()
                for index, sample in enumerate(self._samples):
                    x = rect.left() + index * rect.width() / max(len(self._samples) - 1, 1)
                    if channel == 2:
                        normalized = sample[channel] / max_value
                        y = rect.bottom() - normalized * span
                    else:
                        normalized = sample[channel] / max_value
                        y = baseline - normalized * span
                    if index == 0:
                        path.moveTo(x, y)
                    else:
                        path.lineTo(x, y)
                painter.setPen(QtGui.QPen(self._colors[channel], 2))
                painter.drawPath(path)
        finally:
            painter.end()


class HeatmapWidget(QtWidgets.QWidget):
    def __init__(self, sensor: SensorConfig, parent: QtWidgets.QWidget | None = None):
        super().__init__(parent)
        self._sensor = sensor
        self._current_taxels: list[list[float]] = [[0.0, 0.0, 0.0] for _ in sensor.positions]
        self._target_taxels: list[list[float]] = [[0.0, 0.0, 0.0] for _ in sensor.positions]
        self._current_forces = [0.0, 0.0, 0.0]
        self._target_forces = [0.0, 0.0, 0.0]
        self._has_snapshot = False
        self._template = QtGui.QImage(sensor.image_path) if sensor.image_path else QtGui.QImage()
        self._display_layout = sensor.display_layout
        self._display_params = sensor.display_params
        self._base_color = QtGui.QColor("#449999")
        self._palette = self._build_palette()
        self._animation_timer = QtCore.QTimer(self)
        self._animation_timer.setInterval(16)
        self._animation_timer.timeout.connect(self._advance_animation)
        self.setMinimumHeight(420)

    def update_snapshot(self, snapshot: SensorSnapshot) -> None:
        self._target_forces = [float(snapshot.fx), float(snapshot.fy), float(snapshot.fz)]
        self._target_taxels = [[float(fx), float(fy), float(fz)] for fx, fy, fz in snapshot.taxels]
        if not self._has_snapshot:
            self._current_forces = self._target_forces.copy()
            self._current_taxels = [values.copy() for values in self._target_taxels]
            self._has_snapshot = True
            self.update()
            return
        if not self._animation_timer.isActive():
            self._animation_timer.start()

    def _advance_animation(self) -> None:
        if not self._has_snapshot:
            self._animation_timer.stop()
            return
        alpha = 0.2
        max_delta = 0.0
        for index, target in enumerate(self._target_forces):
            current = self._current_forces[index]
            updated = current + (target - current) * alpha
            self._current_forces[index] = updated
            max_delta = max(max_delta, abs(target - updated))

        if len(self._current_taxels) != len(self._target_taxels):
            self._current_taxels = [values.copy() for values in self._target_taxels]
        else:
            for index, target_values in enumerate(self._target_taxels):
                current_values = self._current_taxels[index]
                for axis, target in enumerate(target_values):
                    current = current_values[axis]
                    updated = current + (target - current) * alpha
                    current_values[axis] = updated
                    max_delta = max(max_delta, abs(target - updated))

        if max_delta < 0.12:
            self._current_forces = self._target_forces.copy()
            self._current_taxels = [values.copy() for values in self._target_taxels]
            self._animation_timer.stop()
        self.update()

    def _build_palette(self) -> tuple[QtGui.QColor, ...]:
        stops = [
            QtGui.QColor("#00FF00"),
            QtGui.QColor("#7FFF00"),
            QtGui.QColor("#FFD700"),
            QtGui.QColor("#FFA500"),
            QtGui.QColor("#FF7F00"),
            QtGui.QColor("#FF7256"),
            QtGui.QColor("#FF6347"),
            QtGui.QColor("#FF4500"),
            QtGui.QColor("#EE0000"),
            QtGui.QColor("#CD0000"),
        ]
        palette: list[QtGui.QColor] = []
        for value in range(256):
            ratio = value / 255.0
            if ratio <= 0.1:
                color = self._lerp_color(self._base_color, stops[1], ratio * 10.0)
            elif ratio <= 0.2:
                color = self._lerp_color(stops[1], stops[2], (ratio - 0.1) * 10.0)
            elif ratio <= 0.3:
                color = self._lerp_color(stops[2], stops[3], (ratio - 0.2) * 10.0)
            elif ratio <= 0.4:
                color = self._lerp_color(stops[3], stops[4], (ratio - 0.3) * 10.0)
            elif ratio <= 0.5:
                color = self._lerp_color(stops[4], stops[5], (ratio - 0.4) * 10.0)
            elif ratio <= 0.6:
                color = self._lerp_color(stops[5], stops[6], (ratio - 0.5) * 10.0)
            elif ratio <= 0.7:
                color = self._lerp_color(stops[6], stops[7], (ratio - 0.6) * 10.0)
            elif ratio <= 0.8:
                color = self._lerp_color(stops[7], stops[8], (ratio - 0.7) * 10.0)
            else:
                color = self._lerp_color(stops[8], stops[9], min((ratio - 0.8) * 5.0, 1.0))
            palette.append(color)
        return tuple(palette)

    def _lerp_color(self, start: QtGui.QColor, end: QtGui.QColor, ratio: float) -> QtGui.QColor:
        ratio = min(max(ratio, 0.0), 1.0)
        return QtGui.QColor(
            int(start.red() + (end.red() - start.red()) * ratio),
            int(start.green() + (end.green() - start.green()) * ratio),
            int(start.blue() + (end.blue() - start.blue()) * ratio),
        )

    def _blend_palette(self, value: float) -> QtGui.QColor:
        clamped = int(min(max(value, 0.0), 255.0))
        return QtGui.QColor(self._palette[clamped])

    def _interpolate_taxel(self, sample: tuple[float, ...]) -> tuple[float, float, float]:
        _, _, _, i0, i1, i2, i3, w0, w1, w2, w3 = sample
        if i0 < 0 or i0 >= len(self._current_taxels):
            return 0.0, 0.0, 0.0
        if i1 < 0:
            fx, fy, fz = self._current_taxels[i0]
            return float(fx), float(fy), float(fz)

        fx = 0.0
        fy = 0.0
        fz = 0.0
        for index, weight in zip((i0, i1, i2, i3), (w0, w1, w2, w3)):
            if 0 <= index < len(self._current_taxels):
                taxel = self._current_taxels[index]
                fx += taxel[0] * weight
                fy += taxel[1] * weight
                fz += taxel[2] * weight
        return fx, fy, abs(fz)

    def _rotate_point(
        self,
        x: float,
        y: float,
        z: float,
        rot_x: float,
        rot_y: float,
    ) -> tuple[float, float, float]:
        if rot_x:
            cos_x = math.cos(rot_x)
            sin_x = math.sin(rot_x)
            y, z = y * cos_x - z * sin_x, y * sin_x + z * cos_x
        if rot_y:
            cos_y = math.cos(rot_y)
            sin_y = math.sin(rot_y)
            x, z = x * cos_y + z * sin_y, -x * sin_y + z * cos_y
        return x, y, z

    def _project_point(
        self,
        x: float,
        y: float,
        z: float,
        radius_world: float,
        rect: QtCore.QRectF,
        camera_height: float,
    ) -> tuple[float, float, float, float] | None:
        aspect = max(rect.width() / max(rect.height(), 1.0), 0.1)
        tan_half_fov = math.tan(math.radians(75.0) / 2.0)
        camera_z = z - camera_height
        if camera_z >= -0.1:
            return None
        ndc_x = x / (-camera_z * tan_half_fov * aspect)
        ndc_y = y / (-camera_z * tan_half_fov)
        if abs(ndc_x) > 1.4 or abs(ndc_y) > 1.4:
            return None
        screen_x = rect.left() + (ndc_x + 1.0) * 0.5 * rect.width()
        screen_y = rect.top() + (1.0 - (ndc_y + 1.0) * 0.5) * rect.height()
        pixel_radius = max(0.55, rect.height() * 0.5 * (radius_world / (-camera_z * tan_half_fov)))
        return screen_x, screen_y, pixel_radius, camera_z

    def _resolve_projected_samples(
        self,
        rect: QtCore.QRectF,
    ) -> tuple[tuple[float, float, float, QtGui.QColor, bool], ...]:
        if not self._display_layout or self._display_params is None:
            return ()

        total_fx, total_fy, total_fz = self._current_forces
        safe_total_fx = min(max(total_fx, -255.0), 255.0)
        safe_total_fy = min(max(total_fy, -255.0), 255.0)
        safe_total_fz = min(max(total_fz, 0.0), 255.0)
        max_local_fz = max((taxel[2] for taxel in self._current_taxels), default=0.0)
        rot_x = 0.0
        rot_y = 0.0
        if self._display_params.rotate_with_force:
            rot_x = -math.pi / 2.0 * safe_total_fy / 255.0
            rot_y = math.pi / 2.0 * safe_total_fx / 255.0

        nodes: list[tuple[float, float, float, QtGui.QColor, bool, float]] = []
        for sample in self._display_layout:
            x0, y0, z0, *_ = sample
            fx, fy, fz = self._interpolate_taxel(sample)
            if self._display_params.rotate_with_force:
                world_x = x0
                world_y = y0 + self._display_params.displacement
                world_z = z0
            else:
                world_x = x0 + self._display_params.ball_size * (fx / 255.0)
                world_y = y0 + self._display_params.displacement + self._display_params.ball_size * (fy / 255.0)
                world_z = z0 - abs((fz / 255.0 * 40.0 + 1.0) * self._display_params.ball_size)
            world_x, world_y, world_z = self._rotate_point(world_x, world_y, world_z, rot_x, rot_y)
            radius_world = min(
                self._display_params.ball_size * (1.0 + max(fz, 0.0) / 255.0 * 3.0),
                self._display_params.ball_size * 3.0,
            )
            projected = self._project_point(
                x=world_x,
                y=world_y,
                z=world_z,
                radius_world=radius_world,
                rect=rect,
                camera_height=self._display_params.camera_height,
            )
            if projected is None:
                continue
            screen_x, screen_y, pixel_radius, depth = projected
            color_index = 0
            if max_local_fz > 0 and safe_total_fz > 0:
                color_index = int(min(255.0, math.floor(fz / max_local_fz * safe_total_fz)))
            color = self._blend_palette(color_index)
            nodes.append((depth, screen_x, screen_y, color, fz > 0.0, pixel_radius))

        nodes.sort(key=lambda item: item[0])
        return tuple((x, y, radius, color, active) for _, x, y, color, active, radius in nodes)

    def _paint_projected_view(self, painter: QtGui.QPainter, rect: QtCore.QRectF) -> None:
        background = QtGui.QLinearGradient(rect.topLeft(), rect.bottomRight())
        background.setColorAt(0.0, QtGui.QColor("#06131a"))
        background.setColorAt(0.55, QtGui.QColor("#0a1e29"))
        background.setColorAt(1.0, QtGui.QColor("#040a10"))
        painter.setPen(QtGui.QPen(QtGui.QColor("#15313d"), 1))
        painter.setBrush(background)
        painter.drawRoundedRect(rect, 12, 12)

        inner = rect.adjusted(10, 10, -10, -10)
        samples = self._resolve_projected_samples(inner)
        for x, y, radius, color, active in samples:
            base_color = QtGui.QColor(color if active else self._base_color)
            base_color.setAlpha(215 if active else 120)
            painter.setBrush(base_color)
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.drawEllipse(QtCore.QPointF(x, y), radius, radius)
            if active:
                core_color = QtGui.QColor(color)
                core_color.setAlpha(235)
                painter.setBrush(core_color)
                painter.drawEllipse(QtCore.QPointF(x, y), max(radius * 0.42, 0.55), max(radius * 0.42, 0.55))

    def _paint_flat_fallback(self, painter: QtGui.QPainter, rect: QtCore.QRectF) -> None:
        painter.fillRect(rect, QtGui.QColor("#fbfbfc"))
        painter.setPen(QtGui.QPen(QtGui.QColor("#d0d7de"), 1))
        painter.drawRoundedRect(rect, 12, 12)

        content_rect = rect.adjusted(6, 6, -6, -6)
        if not self._template.isNull():
            pixmap = QtGui.QPixmap.fromImage(self._template)
            scaled = pixmap.size()
            scaled.scale(content_rect.size(), QtCore.Qt.AspectRatioMode.KeepAspectRatio)
            image_rect = QtCore.QRectF(
                content_rect.center().x() - scaled.width() / 2,
                content_rect.center().y() - scaled.height() / 2,
                scaled.width(),
                scaled.height(),
            )
            painter.drawPixmap(image_rect, pixmap, QtCore.QRectF(pixmap.rect()))
        else:
            image_rect = self._fit_sensor_aspect_rect(content_rect)
            painter.setPen(QtGui.QPen(QtGui.QColor("#e5e7eb"), 1))
            painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(image_rect, 8, 8)

        for index, (x_norm, y_norm) in enumerate(self._sensor.positions):
            if index >= len(self._current_taxels):
                continue
            _, _, fz = self._current_taxels[index]
            color = self._blend_palette(fz)
            color.setAlpha(180 if fz > 0 else 80)
            point = QtCore.QPointF(
                image_rect.left() + x_norm * image_rect.width(),
                image_rect.top() + y_norm * image_rect.height(),
            )
            painter.setBrush(color if fz > 0 else self._base_color)
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            radius = 3.0 + min(fz, 255.0) * 0.02
            painter.drawEllipse(point, radius, radius)

    def _fit_sensor_aspect_rect(self, rect: QtCore.QRectF) -> QtCore.QRectF:
        sensor_aspect = self._sensor.width_mm / max(self._sensor.height_mm, 1.0)
        rect_aspect = rect.width() / max(rect.height(), 1.0)
        if rect_aspect > sensor_aspect:
            height = rect.height()
            width = height * sensor_aspect
        else:
            width = rect.width()
            height = width / max(sensor_aspect, 0.1)
        return QtCore.QRectF(
            rect.center().x() - width / 2.0,
            rect.center().y() - height / 2.0,
            width,
            height,
        )

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:  # noqa: N802
        del event
        painter = QtGui.QPainter(self)
        try:
            painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            rect = QtCore.QRectF(self.rect().adjusted(12, 12, -12, -12))
            if self._display_layout and self._display_params is not None:
                self._paint_projected_view(painter, rect)
            else:
                self._paint_flat_fallback(painter, rect)
        finally:
            painter.end()


class SensorPanel(QtWidgets.QFrame):
    recalibrate_requested = QtCore.Signal(str)

    def __init__(self, sensor: SensorConfig, parent: QtWidgets.QWidget | None = None):
        super().__init__(parent)
        self.sensor = sensor
        self.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        self.setStyleSheet(
            "QFrame { background: #ffffff; border: 1px solid #d9dde3; border-radius: 10px; }"
        )
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)
        header = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel(f"{sensor.display_name}  {sensor.model}")
        title.setStyleSheet("font-size: 20px; font-weight: 700; color: #1f2937;")
        self.status = QtWidgets.QLabel("Offline")
        self.status.setStyleSheet("color: #6b7280;")
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self.status)
        layout.addLayout(header)

        value_row = QtWidgets.QHBoxLayout()
        self.fx_label = QtWidgets.QLabel("Fx: 0")
        self.fy_label = QtWidgets.QLabel("Fy: 0")
        self.fz_label = QtWidgets.QLabel("Fz: 0")
        for label in (self.fx_label, self.fy_label, self.fz_label):
            label.setStyleSheet("font-size: 17px; font-weight: 600;")
            value_row.addWidget(label)
        value_row.addStretch(1)
        recal_button = QtWidgets.QPushButton("Recalibrate")
        recal_button.clicked.connect(lambda: self.recalibrate_requested.emit(self.sensor.sensor_id))
        value_row.addWidget(recal_button)
        layout.addLayout(value_row)

        self.trend = TrendWidget(sensor.accent)
        self.heatmap = HeatmapWidget(sensor)
        layout.addWidget(self.trend, 1)
        layout.addWidget(self.heatmap, 4)

    def set_error(self, message: str) -> None:
        self.status.setText(message)
        self.status.setStyleSheet("color: #d62828; font-weight: 600;")

    def update_snapshot(self, snapshot: SensorSnapshot) -> None:
        self.status.setText("Online")
        self.status.setStyleSheet("color: #2a9d8f; font-weight: 600;")
        self.fx_label.setText(f"Fx: {snapshot.fx:>4d}")
        self.fy_label.setText(f"Fy: {snapshot.fy:>4d}")
        self.fz_label.setText(f"Fz: {snapshot.fz:>4d}")
        self.trend.append(snapshot)
        self.heatmap.update_snapshot(snapshot)


HAND_SENSOR_DEFAULTS: dict[str, dict[str, object]] = {
    "Thumb": {
        "display_name": "Fingertip",
        "width_mm": 20.0,
        "height_mm": 15.0,
        "accent": "#ee6c4d",
    },
    "Index": {
        "display_name": "Finger Pad",
        "width_mm": 16.0,
        "height_mm": 10.0,
        "accent": "#2a9d8f",
    },
    "Palm": {
        "display_name": "Palm",
        "width_mm": 20.0,
        "height_mm": 20.0,
        "accent": "#457b9d",
    },
}


def build_hand_sensor_configs(descriptors: tuple[HandSensorDescriptor, ...]) -> tuple[SensorConfig, ...]:
    configs: list[SensorConfig] = []
    for descriptor in descriptors:
        defaults = HAND_SENSOR_DEFAULTS.get(
            descriptor.slot_name,
            {
                "display_name": descriptor.slot_name,
                "width_mm": 18.0,
                "height_mm": 18.0,
                "accent": "#64748b",
            },
        )
        if descriptor.model_hint.startswith("unknown-"):
            if descriptor.slot_name == "Palm" and descriptor.taxel_count == 58:
                model = "Palm-58"
            else:
                model = f"Unknown-{descriptor.taxel_count}"
        else:
            model = descriptor.model_hint
        if model == M2324_CORE_MODEL:
            defaults = {
                **defaults,
                "display_name": "M2324 Square",
                "width_mm": 23.0,
                "height_mm": 24.0,
                "accent": "#8b5cf6",
            }
        positions, image_path, display_layout, display_params = resolve_sensor_template(
            model=model,
            taxel_count=descriptor.taxel_count,
            slot_name=descriptor.slot_name,
        )
        if model == "Palm-58" and descriptor.product_code == "PXSR-STDMC03A":
            model = "MC-M2020-Elite"
        configs.append(
            make_sensor_config(
                sensor_id=f"{descriptor.slot_name.lower()}-g{descriptor.group_index}",
                display_name=str(defaults["display_name"]),
                model=model,
                device_addr=descriptor.group_index,
                taxel_count=descriptor.taxel_count,
                width_mm=float(defaults["width_mm"]),
                height_mm=float(defaults["height_mm"]),
                accent=str(defaults["accent"]),
                positions=positions,
                image_path=image_path,
                display_layout=display_layout,
                display_params=display_params,
            )
        )
    return tuple(configs)


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, default_port: str | None = None, use_mock: bool = False):
        super().__init__()
        self.setWindowTitle("PaXini PX-6AX GEN3 Linux Host")
        self.resize(1540, 920)
        self._default_port = default_port
        self._backend_mode: str | None = None
        self._transport: Transport | None = None
        self._devices: dict[str, PxsrDevice] = {}
        self._poller: MultiSensorPoller | None = None
        self._hand_session: HandBoardSession | None = None
        self._hand_thread: Thread | None = None
        self._hand_stop = Event()
        self._hand_descriptor_configs: dict[str, SensorConfig] = {}
        self._snapshot_queue: Queue[SensorSnapshot] = Queue()
        self._error_queue: Queue[str] = Queue()
        self._panels: dict[str, SensorPanel] = {}
        self._sensor_buttons: dict[str, QtWidgets.QPushButton] = {}

        central = QtWidgets.QWidget()
        root = QtWidgets.QVBoxLayout(central)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)

        toolbar = QtWidgets.QHBoxLayout()
        self.port_combo = QtWidgets.QComboBox()
        self.port_combo.setMinimumWidth(280)
        self.refresh_button = QtWidgets.QPushButton("Refresh Ports")
        self.refresh_button.clicked.connect(self.refresh_ports)
        self.mock_checkbox = QtWidgets.QCheckBox("Use Mock Transport")
        self.mock_checkbox.setChecked(use_mock)
        self.connect_button = QtWidgets.QPushButton("Connect")
        self.connect_button.clicked.connect(self.connect_transport)
        self.disconnect_button = QtWidgets.QPushButton("Disconnect")
        self.disconnect_button.clicked.connect(self.disconnect_transport)
        self.disconnect_button.setEnabled(False)
        self.recal_all_button = QtWidgets.QPushButton("Recalibrate All")
        self.recal_all_button.clicked.connect(self.recalibrate_all)
        self.recal_all_button.setEnabled(False)
        for widget in (
            QtWidgets.QLabel("Serial Port"),
            self.port_combo,
            self.refresh_button,
            self.mock_checkbox,
            self.connect_button,
            self.disconnect_button,
            self.recal_all_button,
        ):
            toolbar.addWidget(widget)
        toolbar.addStretch(1)
        root.addLayout(toolbar)

        self.sensor_switcher = QtWidgets.QHBoxLayout()
        self.sensor_switcher.setSpacing(10)
        root.addLayout(self.sensor_switcher)

        self.view_stack = QtWidgets.QStackedWidget()
        self.view_stack.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding,
            QtWidgets.QSizePolicy.Policy.Expanding,
        )
        self.log_view = QtWidgets.QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(400)
        self.log_view.setStyleSheet("background: #111827; color: #d1d5db;")
        self.log_view.setMinimumHeight(120)

        self.main_splitter = QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical)
        self.main_splitter.addWidget(self.view_stack)
        self.main_splitter.addWidget(self.log_view)
        self.main_splitter.setStretchFactor(0, 6)
        self.main_splitter.setStretchFactor(1, 1)
        root.addWidget(self.main_splitter, 1)

        self._set_sensor_panels(DEFAULT_SENSORS)

        self.setCentralWidget(central)

        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self.process_queues)
        self._timer.start(33)

        self.refresh_ports()
        QtCore.QTimer.singleShot(0, lambda: self.main_splitter.setSizes([760, 160]))

    def log(self, message: str) -> None:
        self.log_view.appendPlainText(message)

    def refresh_ports(self) -> None:
        ports = list_serial_ports()
        self.port_combo.clear()
        self.port_combo.addItems(ports)
        if self._default_port and self._default_port not in ports:
            self.port_combo.addItem(self._default_port)
        if self._default_port:
            index = self.port_combo.findText(self._default_port)
            if index >= 0:
                self.port_combo.setCurrentIndex(index)
        self.log(f"Discovered ports: {ports or ['<none>']}")

    def connect_transport(self) -> None:
        if self._transport is not None or self._hand_session is not None:
            return
        try:
            if self.mock_checkbox.isChecked():
                self._connect_mock_backend()
            else:
                self._connect_hand_backend()
        except Exception as exc:  # noqa: BLE001
            self.log(f"Connect failed: {exc}")
            return

        self.connect_button.setEnabled(False)
        self.disconnect_button.setEnabled(True)
        self.recal_all_button.setEnabled(True)
        self.mock_checkbox.setEnabled(False)
        self.refresh_button.setEnabled(False)
        self.log(f"Connected ({self._backend_mode})")

    def disconnect_transport(self) -> None:
        self._disconnect_mock_backend()
        self._disconnect_hand_backend()
        self._devices.clear()
        self._backend_mode = None
        self.connect_button.setEnabled(True)
        self.disconnect_button.setEnabled(False)
        self.recal_all_button.setEnabled(False)
        self.mock_checkbox.setEnabled(True)
        self.refresh_button.setEnabled(True)
        self.log("Disconnected")

    def _connect_mock_backend(self) -> None:
        self.log("Using mock transport")
        self._set_sensor_panels(DEFAULT_SENSORS)
        self._transport = MockTransport()
        devices = build_default_devices(self._transport)
        self._devices = {device.sensor.sensor_id: device for device in devices}
        self._poller = MultiSensorPoller(
            devices=devices,
            on_snapshot=self._snapshot_queue.put,
            on_error=self._error_queue.put,
        )
        self._poller.start()
        self._backend_mode = "mock"

    def _connect_hand_backend(self) -> None:
        port = self.port_combo.currentText().strip()
        if not port:
            raise ValueError("No serial port selected")
        self.log(f"Opening {port} @ {HAND_BAUDRATE}")
        session = HandBoardSession(port=port, baudrate=HAND_BAUDRATE)
        info = session.initialize(timeout=1.2)
        configs = build_hand_sensor_configs(info.sensor_descriptors)
        self._set_sensor_panels(configs)
        self._hand_session = session
        self._hand_descriptor_configs = {
            descriptor.key: config for descriptor, config in zip(info.sensor_descriptors, configs)
        }
        self._backend_mode = "hand"
        self._log_hand_info(info)
        self._hand_stop.clear()
        self._hand_thread = Thread(target=self._run_hand_stream, daemon=True)
        self._hand_thread.start()

    def _disconnect_mock_backend(self) -> None:
        if self._poller is not None:
            self._poller.stop()
            self._poller = None
        if self._transport is not None:
            self._transport.close()
            self._transport = None

    def _disconnect_hand_backend(self) -> None:
        self._hand_stop.set()
        session = self._hand_session
        if session is not None:
            try:
                session.stop_stream(timeout=0.3)
            except Exception:  # noqa: BLE001
                pass
        if self._hand_thread is not None:
            self._hand_thread.join(timeout=1.0)
            self._hand_thread = None
        if session is not None:
            session.close()
        self._hand_session = None
        self._hand_descriptor_configs.clear()

    def recalibrate_all(self) -> None:
        if self._backend_mode == "hand":
            self._run_hand_recalibration("all sensors")
            return
        for sensor_id in self._devices:
            self._run_recalibration(sensor_id)

    def recalibrate_one(self, sensor_id: str) -> None:
        if self._backend_mode == "hand":
            panel = self._panels.get(sensor_id)
            label = panel.sensor.display_name if panel is not None else sensor_id
            self._run_hand_recalibration(label)
            return
        self._run_recalibration(sensor_id)

    def _run_recalibration(self, sensor_id: str) -> None:
        device = self._devices.get(sensor_id)
        if device is None:
            return

        def worker() -> None:
            try:
                device.recalibrate()
            except Exception as exc:  # noqa: BLE001
                self._error_queue.put(f"{device.sensor.display_name}: recalibration failed: {exc}")
            else:
                self._error_queue.put(f"{device.sensor.display_name}: recalibration requested")

        Thread(target=worker, daemon=True).start()

    def _run_hand_recalibration(self, label: str) -> None:
        session = self._hand_session
        if session is None:
            return

        def worker() -> None:
            try:
                session.recalibrate()
            except Exception as exc:  # noqa: BLE001
                self._error_queue.put(f"HAND board: recalibration failed: {exc}")
            else:
                self._error_queue.put(f"HAND board: recalibration requested ({label})")

        Thread(target=worker, daemon=True).start()

    def process_queues(self) -> None:
        while True:
            try:
                snapshot = self._snapshot_queue.get_nowait()
            except Empty:
                break
            panel = self._panels.get(snapshot.sensor.sensor_id)
            if panel is not None:
                panel.update_snapshot(snapshot)
        while True:
            try:
                error = self._error_queue.get_nowait()
            except Empty:
                break
            self.log(error)
            if error.startswith("HAND stream failed") and self._backend_mode == "hand":
                for panel in self._panels.values():
                    panel.set_error("Stream error")
                continue
            for sensor in DEFAULT_SENSORS:
                if sensor.display_name in error:
                    panel = self._panels.get(sensor.sensor_id)
                    if panel is not None:
                        panel.set_error(error)

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:  # noqa: N802
        self.disconnect_transport()
        super().closeEvent(event)

    def _set_sensor_panels(self, sensors: tuple[SensorConfig, ...]) -> None:
        while self.sensor_switcher.count():
            item = self.sensor_switcher.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        while self.view_stack.count():
            widget = self.view_stack.widget(0)
            self.view_stack.removeWidget(widget)
            widget.deleteLater()
        self._panels.clear()
        self._sensor_buttons.clear()

        for sensor in sensors:
            panel = SensorPanel(sensor)
            panel.recalibrate_requested.connect(self.recalibrate_one)
            self.view_stack.addWidget(panel)
            self._panels[sensor.sensor_id] = panel
            button = QtWidgets.QPushButton(sensor.display_name)
            button.setCheckable(True)
            button.setStyleSheet(
                "QPushButton {"
                " padding: 10px 18px;"
                " border-radius: 10px;"
                " border: 1px solid #d9dde3;"
                " background: #f8fafc;"
                " color: #334155;"
                " font-size: 15px;"
                " font-weight: 600;"
                "}"
                "QPushButton:checked {"
                f" background: {sensor.accent};"
                " color: white;"
                " border-color: transparent;"
                "}"
            )
            button.clicked.connect(
                lambda checked=False, sensor_id=sensor.sensor_id: self._show_sensor_panel(sensor_id)
            )
            self.sensor_switcher.addWidget(button)
            self._sensor_buttons[sensor.sensor_id] = button
        self.sensor_switcher.addStretch(1)
        if sensors:
            self._show_sensor_panel(sensors[0].sensor_id)

    def _show_sensor_panel(self, sensor_id: str) -> None:
        panel = self._panels.get(sensor_id)
        if panel is None:
            return
        self.view_stack.setCurrentWidget(panel)
        for current_id, button in self._sensor_buttons.items():
            button.setChecked(current_id == sensor_id)

    def _log_hand_info(self, info: HandBoardInfo) -> None:
        self.log(f"HAND board version: {info.board_version}")
        for descriptor in info.sensor_descriptors:
            self.log(
                "HAND sensor: "
                f"{descriptor.slot_name} group={descriptor.group_index} "
                f"taxels={descriptor.taxel_count} model={descriptor.model_hint}"
            )

    def _run_hand_stream(self) -> None:
        session = self._hand_session
        if session is None:
            return
        try:
            while not self._hand_stop.is_set():
                try:
                    stream = session.read_stream_frame(timeout=0.5)
                except TimeoutError:
                    continue
                for sample in stream.sensors:
                    config = self._hand_descriptor_configs.get(sample.descriptor.key)
                    if config is None:
                        continue
                    self._snapshot_queue.put(
                        SensorSnapshot(
                            timestamp=time.time(),
                            sensor=config,
                            fx=sample.fx,
                            fy=sample.fy,
                            fz=sample.fz,
                            taxels=sample.taxels,
                            raw_request=b"",
                            raw_response=stream.raw_frame,
                        )
                    )
        except Exception as exc:  # noqa: BLE001
            self._error_queue.put(f"HAND stream failed: {exc}")


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", default=None, help="Serial port, for example /dev/ttyACM0")
    parser.add_argument("--mock", action="store_true", help="Use mock transport")
    return parser.parse_args(argv)


def run(default_port: str | None = None, use_mock: bool = False) -> int:
    app = QtWidgets.QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    window = MainWindow(default_port=default_port, use_mock=use_mock)
    window.show()
    return app.exec()
