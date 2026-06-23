"""
PyQt5 GUI for realtime iSCAT processing with Daheng GalaxySDK cameras.

This standalone GUI does not modify GalaxyView built-in .plx plugins.
Close GalaxyView before opening the same camera here.
"""

from __future__ import annotations

import json
import os
import queue
import sys
import threading
import time
from dataclasses import asdict
from pathlib import Path
from typing import Optional
import re

import cv2
import numpy as np

_DLL_DIRECTORY_HANDLE = None
_SDK_DLL_DIR = Path(__file__).resolve().parents[1] / "APIDll" / "Win64"
if _SDK_DLL_DIR.exists():
    os.environ["PATH"] = str(_SDK_DLL_DIR) + os.pathsep + os.environ.get("PATH", "")
    if hasattr(os, "add_dll_directory"):
        _DLL_DIRECTORY_HANDLE = os.add_dll_directory(str(_SDK_DLL_DIR))


def resource_base_dir() -> Path:
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent


def app_icon_path() -> Optional[Path]:
    base = resource_base_dir()
    candidates = [
        base / "iscat_icon" / "iscat_app.ico",
        base / "iscat_icon" / "iscat.png",
        Path(__file__).resolve().parent / "iscat_icon" / "iscat_app.ico",
        Path(__file__).resolve().parent / "iscat_icon" / "iscat.png",
    ]
    for path in candidates:
        if path.exists():
            return path
    return None

from PyQt5.QtCore import QPoint, QRect, QObject, QTimer, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QIcon, QImage, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

import gxipy as gx

from realtime_iscat_plugin import (
    DISPLAY_PROCESSED,
    DISPLAY_RAW,
    DISPLAY_SPLIT,
    DualRecorder,
    FramePacket,
    IScatProcessor,
    RuntimeConfig,
    acquisition_worker,
    add_sdk_dll_path,
    configure_camera,
    convert_raw_to_gray,
    draw_overlay,
    make_display,
    normalize_to_u8,
    save_metadata,
)


UI_TEXT = {
    "zh": {
        "window_title": "实时 iSCAT - 大恒 GalaxySDK",
        "language": "语言",
        "camera": "相机",
        "device": "设备",
        "enumerate": "枚举",
        "open": "打开",
        "close": "关闭",
        "start": "开始采集",
        "stop": "停止采集",
        "camera_params": "相机参数",
        "exposure": "曝光时间",
        "gain": "增益",
        "set": "设置",
        "exposure_auto": "自动曝光",
        "auto_target_gray": "自动曝光目标灰度",
        "auto_exposure_min": "自动曝光最小",
        "auto_exposure_max": "自动曝光最大",
        "gain_auto": "自动增益",
        "apply_exposure": "应用曝光",
        "apply_gain": "应用增益",
        "current_exposure": "当前曝光",
        "current_gain": "当前增益",
        "roi": "ROI",
        "roi_hint": "在图像上拖框选择 ROI",
        "apply_roi": "应用选中 ROI",
        "full_frame": "恢复全画幅",
        "processing": "iSCAT 处理",
        "n_frames": "N 帧",
        "display_gain": "显示倍率",
        "reset_background": "重置背景",
        "display": "显示",
        "mode": "模式",
        "color_mode": "采集颜色",
        "color_gray": "灰白",
        "color_color": "彩色",
        "zoom": "缩放",
        "zoom_fit": "适应窗口",
        "zoom_1x": "1:1",
        "zoom_2x": "2x",
        "zoom_4x": "4x",
        "split": "并排",
        "raw": "原图",
        "processed": "处理图",
        "frame_rate": "帧率",
        "target": "目标帧率",
        "enable_target": "启用目标采集帧率",
        "record_fps_follows": "录制 FPS 跟随相机",
        "apply_frame_rate": "应用帧率",
        "read_match_fps": "读取/匹配当前 FPS",
        "current": "当前",
        "recording": "录制",
        "advanced_naming": "高级命名",
        "sample": "样品",
        "particle_size": "粒径",
        "custom_name": "自定义",
        "capture_photo": "拍照保存",
        "fps": "FPS",
        "output": "输出目录...",
        "start_recording": "开始录制",
        "stop_recording": "停止录制",
        "idle": "空闲",
        "no_camera": "未发现相机",
        "camera_closed": "相机已关闭",
        "no_image": "无图像",
    },
    "en": {
        "window_title": "Realtime iSCAT - Daheng GalaxySDK",
        "language": "Language",
        "camera": "Camera",
        "device": "Device",
        "enumerate": "Enumerate",
        "open": "Open",
        "close": "Close",
        "start": "Start",
        "stop": "Stop",
        "camera_params": "Camera Params",
        "exposure": "Exposure",
        "gain": "Gain",
        "set": "Set",
        "exposure_auto": "Exposure auto",
        "auto_target_gray": "Auto target gray",
        "auto_exposure_min": "Auto exposure min",
        "auto_exposure_max": "Auto exposure max",
        "gain_auto": "Gain auto",
        "apply_exposure": "Apply Exposure",
        "apply_gain": "Apply Gain",
        "current_exposure": "Current exposure",
        "current_gain": "Current gain",
        "roi": "ROI",
        "roi_hint": "Drag on image to select ROI",
        "apply_roi": "Apply Selected ROI",
        "full_frame": "Full Frame",
        "processing": "iSCAT Processing",
        "n_frames": "N frames",
        "display_gain": "Display gain",
        "reset_background": "Reset Background",
        "display": "Display",
        "mode": "Mode",
        "color_mode": "Color mode",
        "color_gray": "Gray",
        "color_color": "Color",
        "zoom": "Zoom",
        "zoom_fit": "Fit",
        "zoom_1x": "1:1",
        "zoom_2x": "2x",
        "zoom_4x": "4x",
        "split": "Split",
        "raw": "Raw",
        "processed": "Processed",
        "frame_rate": "Frame Rate",
        "target": "Target",
        "enable_target": "Enable target frame rate",
        "record_fps_follows": "Record FPS follows camera",
        "apply_frame_rate": "Apply Frame Rate",
        "read_match_fps": "Read / Match Current FPS",
        "current": "Current",
        "recording": "Recording",
        "advanced_naming": "Advanced naming",
        "sample": "Sample",
        "particle_size": "Particle size",
        "custom_name": "Custom",
        "capture_photo": "Capture Photo",
        "fps": "FPS",
        "output": "Output...",
        "start_recording": "Start Recording",
        "stop_recording": "Stop Recording",
        "idle": "Idle",
        "no_camera": "No camera found",
        "camera_closed": "Camera closed",
        "no_image": "No image",
    },
}


class CameraWorker(QObject):
    error = pyqtSignal(str)
    opened = pyqtSignal(dict)
    closed = pyqtSignal()
    started = pyqtSignal()
    stopped = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.manager: Optional[gx.DeviceManager] = None
        self.cam = None
        self.image_convert = None
        self.device_info: dict = {}
        self.frame_queue: queue.Queue = queue.Queue(maxsize=64)
        self.stop_event = threading.Event()
        self.thread: Optional[threading.Thread] = None
        self.is_open = False
        self.is_streaming = False

    def enumerate_devices(self) -> list[dict]:
        add_sdk_dll_path()
        self.manager = gx.DeviceManager()
        dev_num, dev_info_list = self.manager.update_all_device_list()
        return dev_info_list[:dev_num]

    def open_camera(self, index: int, config: RuntimeConfig) -> None:
        try:
            if self.manager is None:
                self.manager = gx.DeviceManager()
            dev_num, dev_info_list = self.manager.update_all_device_list()
            if dev_num == 0:
                raise RuntimeError("No Daheng camera was found")
            if index < 1 or index > dev_num:
                raise ValueError(f"Camera index must be in [1, {dev_num}]")
            self.cam = self.manager.open_device_by_index(index)
            self.image_convert = self.manager.create_image_format_convert()
            configure_camera(self.cam, config)
            self.device_info = dev_info_list[index - 1]
            self.is_open = True
            self.opened.emit(self.device_info)
        except Exception as exc:
            self.error.emit(str(exc))

    def close_camera(self) -> None:
        try:
            self.stop_acquisition()
            if self.cam is not None:
                self.cam.close_device()
            self.cam = None
            self.image_convert = None
            self.device_info = {}
            self.is_open = False
            self.closed.emit()
        except Exception as exc:
            self.error.emit(str(exc))

    def start_acquisition(self, max_queue: int = 64) -> None:
        try:
            if not self.is_open or self.cam is None or self.image_convert is None:
                raise RuntimeError("Open a camera first")
            if self.is_streaming:
                return
            self.frame_queue = queue.Queue(maxsize=max_queue)
            self.stop_event.clear()
            self.thread = threading.Thread(
                target=acquisition_worker,
                args=(self.cam, self.image_convert, self.frame_queue, self.stop_event),
                name="GalaxyGuiAcquisition",
                daemon=True,
            )
            self.thread.start()
            self.is_streaming = True
            self.started.emit()
        except Exception as exc:
            self.error.emit(str(exc))

    def stop_acquisition(self) -> None:
        if not self.is_streaming:
            return
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join(timeout=3.0)
        self.thread = None
        self.is_streaming = False
        self.stopped.emit()


class ImageView(QLabel):
    roiSelected = pyqtSignal(tuple)

    def __init__(self) -> None:
        super().__init__("No image")
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(720, 480)
        self.setStyleSheet("background:#181818;color:#cfcfcf;border:1px solid #3a3a3a;")
        self._last_image: Optional[np.ndarray] = None
        self._pixmap: Optional[QPixmap] = None
        self._draw_rect = QRect()
        self._selecting = False
        self._selection_start = QPoint()
        self._selection_end = QPoint()
        self._empty_text = "No image"
        self._zoom = 0.0
        self.setMouseTracking(True)

    def set_zoom(self, zoom: float) -> None:
        self._zoom = float(zoom)
        self.update()

    def set_empty_text(self, text: str) -> None:
        self._empty_text = text
        self.update()

    def set_image(self, image: np.ndarray) -> None:
        self._last_image = image
        if image.ndim == 2:
            h, w = image.shape
            qimg = QImage(image.data, w, h, image.strides[0], QImage.Format_Grayscale8)
        else:
            rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            h, w = rgb.shape[:2]
            qimg = QImage(rgb.data, w, h, rgb.strides[0], QImage.Format_RGB888)
        self._pixmap = QPixmap.fromImage(qimg.copy())
        self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#181818"))
        if self._pixmap is None:
            painter.setPen(QColor("#cfcfcf"))
            painter.drawText(self.rect(), Qt.AlignCenter, self._empty_text)
            return

        if self._zoom > 0:
            target_w = max(1, int(self._pixmap.width() * self._zoom))
            target_h = max(1, int(self._pixmap.height() * self._zoom))
            scaled = self._pixmap.scaled(target_w, target_h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        else:
            scaled = self._pixmap.scaled(self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        x = (self.width() - scaled.width()) // 2
        y = (self.height() - scaled.height()) // 2
        self._draw_rect = QRect(x, y, scaled.width(), scaled.height())
        painter.drawPixmap(self._draw_rect, scaled)

        if self._selecting:
            rect = QRect(self._selection_start, self._selection_end).normalized().intersected(self._draw_rect)
            painter.setPen(QPen(QColor("#00d0ff"), 2, Qt.SolidLine))
            painter.drawRect(rect)

    def wheelEvent(self, event) -> None:
        if self._pixmap is None:
            return
        steps = event.angleDelta().y() / 120.0
        if steps == 0:
            return
        current = self._zoom if self._zoom > 0 else min(
            self.width() / max(1, self._pixmap.width()),
            self.height() / max(1, self._pixmap.height()),
        )
        self._zoom = max(0.1, min(8.0, current * (1.2 ** steps)))
        self.update()
        event.accept()

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.LeftButton or self._pixmap is None:
            return
        if not self._draw_rect.contains(event.pos()):
            return
        self._selecting = True
        self._selection_start = event.pos()
        self._selection_end = event.pos()
        self.update()

    def mouseMoveEvent(self, event) -> None:
        if not self._selecting:
            return
        self._selection_end = event.pos()
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.LeftButton or not self._selecting:
            return
        self._selection_end = event.pos()
        self._selecting = False
        rect = QRect(self._selection_start, self._selection_end).normalized().intersected(self._draw_rect)
        if rect.width() < 6 or rect.height() < 6:
            self.update()
            return
        image_rect = self._widget_rect_to_image_rect(rect)
        if image_rect is not None:
            self.roiSelected.emit(image_rect)
        self.update()

    def _widget_rect_to_image_rect(self, rect: QRect) -> Optional[tuple]:
        if self._pixmap is None or self._draw_rect.width() <= 0 or self._draw_rect.height() <= 0:
            return None
        image_w = self._pixmap.width()
        image_h = self._pixmap.height()
        scale_x = image_w / self._draw_rect.width()
        scale_y = image_h / self._draw_rect.height()
        x = int((rect.x() - self._draw_rect.x()) * scale_x)
        y = int((rect.y() - self._draw_rect.y()) * scale_y)
        w = int(rect.width() * scale_x)
        h = int(rect.height() * scale_y)
        x = max(0, min(x, image_w - 1))
        y = max(0, min(y, image_h - 1))
        w = max(1, min(w, image_w - x))
        h = max(1, min(h, image_h - y))
        return x, y, w, h


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Realtime iSCAT GUI - Daheng GalaxySDK")
        icon_path = app_icon_path()
        if icon_path is not None:
            self.setWindowIcon(QIcon(str(icon_path)))
        self.resize(1180, 760)

        self.camera = CameraWorker()
        self.camera.error.connect(self.show_error)
        self.camera.opened.connect(self.on_camera_opened)
        self.camera.closed.connect(self.on_camera_closed)
        self.camera.started.connect(lambda: self.set_status("Acquisition started"))
        self.camera.stopped.connect(lambda: self.set_status("Acquisition stopped"))

        self.processor = IScatProcessor(n=4, gain=128.0, bias=128.0, eps=1e-6)
        self.recorder: Optional[DualRecorder] = None
        self.last_processed: Optional[np.ndarray] = None
        self.last_raw: Optional[np.ndarray] = None
        self.frame_counter = 0
        self.fps_counter = 0
        self.fps_last_time = time.time()
        self.frame_rate_last_read = 0.0
        self.camera_values_last_read = 0.0
        self.current_fps = 0.0
        self.recording_requested = False
        self.selected_roi: Optional[tuple[int, int, int, int]] = None
        self.exposure_auto_pending = False
        self.pending_exposure_auto_mode: Optional[str] = None

        self.devices: list[dict] = []
        self.output_dir = Path(__file__).resolve().parent / "recordings"
        self.lang = "zh"

        self._build_ui()
        self._connect_ui()
        self.apply_language()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.on_timer)
        self.timer.start(15)

        self.enumerate_cameras()

    def _build_ui(self) -> None:
        root = QWidget()
        main_layout = QHBoxLayout(root)

        controls = QWidget()
        controls.setMinimumWidth(420)
        controls_layout = QVBoxLayout(controls)
        controls_layout.setContentsMargins(10, 10, 10, 10)
        controls_layout.setSpacing(10)

        self.language_group = QGroupBox("Language")
        language_layout = QFormLayout(self.language_group)
        self.language_label = QLabel("Language")
        self.language_combo = QComboBox()
        self.language_combo.addItem("中文", "zh")
        self.language_combo.addItem("English", "en")
        language_layout.addRow(self.language_label, self.language_combo)

        self.camera_group = QGroupBox("Camera")
        camera_layout = QGridLayout(self.camera_group)
        self.device_label = QLabel("Device")
        self.device_combo = QComboBox()
        self.enum_btn = QPushButton("Enumerate")
        self.open_btn = QPushButton("Open")
        self.close_btn = QPushButton("Close")
        self.start_btn = QPushButton("Start")
        self.stop_btn = QPushButton("Stop")
        camera_layout.addWidget(self.device_label, 0, 0)
        camera_layout.addWidget(self.device_combo, 0, 1, 1, 2)
        camera_layout.addWidget(self.enum_btn, 1, 0, 1, 3)
        camera_layout.addWidget(self.open_btn, 2, 0)
        camera_layout.addWidget(self.close_btn, 2, 1)
        camera_layout.addWidget(self.start_btn, 3, 0, 1, 2)
        camera_layout.addWidget(self.stop_btn, 3, 2)

        self.params_group = QGroupBox("Camera Params")
        params_layout = QFormLayout(self.params_group)
        self.exposure_spin = QDoubleSpinBox()
        self.exposure_spin.setRange(1.0, 10_000_000.0)
        self.exposure_spin.setValue(10000.0)
        self.exposure_spin.setDecimals(1)
        self.exposure_spin.setSuffix(" us")
        self.use_exposure_check = QCheckBox("Set")
        self.use_exposure_check.setVisible(False)
        exposure_row = QHBoxLayout()
        exposure_row.addWidget(self.exposure_spin)
        exposure_row.addWidget(self.use_exposure_check)

        self.gain_spin = QDoubleSpinBox()
        self.gain_spin.setRange(0.0, 48.0)
        self.gain_spin.setValue(0.0)
        self.gain_spin.setDecimals(2)
        self.use_gain_check = QCheckBox("Set")
        gain_row = QHBoxLayout()
        gain_row.addWidget(self.gain_spin)
        gain_row.addWidget(self.use_gain_check)

        self.exposure_auto_combo = QComboBox()
        self.exposure_auto_combo.addItems(["Off", "Once", "Continuous"])
        self.auto_target_gray_spin = QSpinBox()
        self.auto_target_gray_spin.setRange(1, 255)
        self.auto_target_gray_spin.setValue(100)
        self.auto_exposure_min_spin = QDoubleSpinBox()
        self.auto_exposure_min_spin.setRange(1.0, 10_000_000.0)
        self.auto_exposure_min_spin.setValue(20.0)
        self.auto_exposure_min_spin.setDecimals(1)
        self.auto_exposure_min_spin.setSuffix(" us")
        self.auto_exposure_max_spin = QDoubleSpinBox()
        self.auto_exposure_max_spin.setRange(1.0, 10_000_000.0)
        self.auto_exposure_max_spin.setValue(30000.0)
        self.auto_exposure_max_spin.setDecimals(1)
        self.auto_exposure_max_spin.setSuffix(" us")
        self.apply_exposure_btn = QPushButton("Apply Exposure")
        self.apply_exposure_btn.setVisible(False)
        self.gain_auto_combo = QComboBox()
        self.gain_auto_combo.addItems(["Off", "Once", "Continuous"])
        self.apply_gain_btn = QPushButton("Apply Gain")
        self.current_exposure_label = QLabel("-")
        self.current_gain_label = QLabel("-")
        self.current_exposure_label.setWordWrap(True)
        self.current_gain_label.setWordWrap(True)
        self.exposure_label = QLabel("Exposure")
        self.exposure_auto_label = QLabel("Exposure auto")
        self.auto_target_gray_label = QLabel("Auto target gray")
        self.auto_exposure_min_label = QLabel("Auto exposure min")
        self.auto_exposure_max_label = QLabel("Auto exposure max")
        self.current_exposure_title = QLabel("Current exposure")
        self.gain_label = QLabel("Gain")
        self.gain_auto_label = QLabel("Gain auto")
        self.current_gain_title = QLabel("Current gain")

        params_layout.addRow(self.exposure_label, exposure_row)
        params_layout.addRow(self.exposure_auto_label, self.exposure_auto_combo)
        params_layout.addRow(self.auto_target_gray_label, self.auto_target_gray_spin)
        params_layout.addRow(self.auto_exposure_min_label, self.auto_exposure_min_spin)
        params_layout.addRow(self.auto_exposure_max_label, self.auto_exposure_max_spin)
        params_layout.addRow(self.apply_exposure_btn)
        params_layout.addRow(self.current_exposure_title, self.current_exposure_label)
        self.current_exposure_title.setVisible(False)
        self.current_exposure_label.setVisible(False)
        params_layout.addRow(self.gain_label, gain_row)
        params_layout.addRow(self.gain_auto_label, self.gain_auto_combo)
        params_layout.addRow(self.apply_gain_btn)
        params_layout.addRow(self.current_gain_title, self.current_gain_label)

        self.roi_group = QGroupBox("ROI")
        roi_layout = QGridLayout(self.roi_group)
        self.roi_label = QLabel("Drag on image to select ROI")
        self.roi_label.setWordWrap(True)
        self.apply_roi_btn = QPushButton("Apply Selected ROI")
        self.full_roi_btn = QPushButton("Full Frame")
        roi_layout.addWidget(self.roi_label, 0, 0, 1, 2)
        roi_layout.addWidget(self.apply_roi_btn, 1, 0)
        roi_layout.addWidget(self.full_roi_btn, 1, 1)

        self.process_group = QGroupBox("iSCAT Processing")
        process_layout = QFormLayout(self.process_group)
        self.n_spin = QSpinBox()
        self.n_spin.setRange(1, 128)
        self.n_spin.setValue(4)
        self.display_gain_spin = QDoubleSpinBox()
        self.display_gain_spin.setRange(1.0, 10000.0)
        self.display_gain_spin.setValue(128.0)
        self.display_gain_spin.setDecimals(1)
        self.reset_btn = QPushButton("Reset Background")
        self.n_frames_label = QLabel("N frames")
        self.display_gain_label = QLabel("Display gain")
        process_layout.addRow(self.n_frames_label, self.n_spin)
        process_layout.addRow(self.display_gain_label, self.display_gain_spin)
        process_layout.addRow(self.reset_btn)

        self.display_group = QGroupBox("Display")
        display_layout = QFormLayout(self.display_group)
        self.color_mode_combo = QComboBox()
        self.color_mode_combo.addItem("Gray", "gray")
        self.color_mode_combo.addItem("Color", "color")
        self.display_combo = QComboBox()
        self.display_combo.addItem("Split", DISPLAY_SPLIT)
        self.display_combo.addItem("Raw", DISPLAY_RAW)
        self.display_combo.addItem("Processed", DISPLAY_PROCESSED)
        self.zoom_combo = QComboBox()
        self.zoom_combo.addItem("Fit", 0.0)
        self.zoom_combo.addItem("1:1", 1.0)
        self.zoom_combo.addItem("2x", 2.0)
        self.zoom_combo.addItem("4x", 4.0)
        self.color_mode_label = QLabel("Color mode")
        self.display_mode_label = QLabel("Mode")
        self.zoom_label = QLabel("Zoom")
        display_layout.addRow(self.color_mode_label, self.color_mode_combo)
        display_layout.addRow(self.display_mode_label, self.display_combo)
        display_layout.addRow(self.zoom_label, self.zoom_combo)

        self.frame_group = QGroupBox("Frame Rate")
        frame_layout = QFormLayout(self.frame_group)
        self.frame_rate_spin = QDoubleSpinBox()
        self.frame_rate_spin.setRange(0.1, 10000.0)
        self.frame_rate_spin.setValue(30.0)
        self.frame_rate_spin.setDecimals(3)
        self.frame_rate_spin.setSuffix(" Hz")
        self.frame_rate_enable_check = QCheckBox("Enable target frame rate")
        self.match_record_fps_check = QCheckBox("Record FPS follows camera")
        self.match_record_fps_check.setChecked(True)
        self.apply_frame_rate_btn = QPushButton("Apply Frame Rate")
        self.read_frame_rate_btn = QPushButton("Read / Match Current FPS")
        self.current_frame_rate_label = QLabel("-")
        self.current_frame_rate_label.setWordWrap(True)
        self.frame_target_label = QLabel("Target")
        self.current_frame_rate_title = QLabel("Current")
        frame_layout.addRow(self.frame_target_label, self.frame_rate_spin)
        frame_layout.addRow(self.frame_rate_enable_check)
        frame_layout.addRow(self.match_record_fps_check)
        frame_layout.addRow(self.apply_frame_rate_btn)
        frame_layout.addRow(self.read_frame_rate_btn)
        frame_layout.addRow(self.current_frame_rate_title, self.current_frame_rate_label)

        self.record_group = QGroupBox("Recording")
        record_layout = QGridLayout(self.record_group)
        self.output_label = QLabel(str(self.output_dir))
        self.output_label.setWordWrap(True)
        self.output_btn = QPushButton("Output...")
        self.record_btn = QPushButton("Start Recording")
        self.record_btn.setCheckable(True)
        self.capture_btn = QPushButton("Capture Photo")
        self.advanced_naming_check = QCheckBox("Advanced naming")
        self.sample_combo = QComboBox()
        self.sample_combo.addItem("二氧化钛")
        self.particle_size_combo = QComboBox()
        for size in ("5", "20", "50", "100", "200", "500"):
            self.particle_size_combo.addItem(size)
        self.custom_name_edit = QLineEdit()
        self.custom_name_edit.setPlaceholderText("optional")
        self.fps_spin = QDoubleSpinBox()
        self.fps_spin.setRange(1.0, 1000.0)
        self.fps_spin.setValue(30.0)
        self.fps_spin.setDecimals(1)
        self.fps_label = QLabel("FPS")
        self.sample_label = QLabel("Sample")
        self.particle_size_label = QLabel("Particle size")
        self.custom_name_label = QLabel("Custom")
        record_layout.addWidget(self.fps_label, 0, 0)
        record_layout.addWidget(self.fps_spin, 0, 1)
        record_layout.addWidget(self.output_btn, 1, 0)
        record_layout.addWidget(self.output_label, 1, 1)
        record_layout.addWidget(self.advanced_naming_check, 2, 0, 1, 2)
        record_layout.addWidget(self.sample_label, 3, 0)
        record_layout.addWidget(self.sample_combo, 3, 1)
        record_layout.addWidget(self.particle_size_label, 4, 0)
        record_layout.addWidget(self.particle_size_combo, 4, 1)
        record_layout.addWidget(self.custom_name_label, 5, 0)
        record_layout.addWidget(self.custom_name_edit, 5, 1)
        record_layout.addWidget(self.capture_btn, 6, 0, 1, 2)
        record_layout.addWidget(self.record_btn, 7, 0, 1, 2)

        self.info_label = QLabel("Idle")
        self.info_label.setWordWrap(True)

        controls_layout.addWidget(self.language_group)
        controls_layout.addWidget(self.camera_group)
        controls_layout.addWidget(self.params_group)
        controls_layout.addWidget(self.roi_group)
        controls_layout.addWidget(self.process_group)
        controls_layout.addWidget(self.display_group)
        controls_layout.addWidget(self.frame_group)
        controls_layout.addWidget(self.record_group)
        controls_layout.addWidget(self.info_label)
        controls_layout.addStretch(1)

        self.image_view = ImageView()
        self.image_view.roiSelected.connect(self.on_roi_selected)
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setMinimumWidth(450)
        scroll_area.setMaximumWidth(560)
        scroll_area.setWidget(controls)
        main_layout.addWidget(scroll_area)
        main_layout.addWidget(self.image_view, 1)

        self.setCentralWidget(root)
        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.update_naming_controls()
        self._update_button_states()

    def _connect_ui(self) -> None:
        self.language_combo.currentIndexChanged.connect(self.on_language_changed)
        self.enum_btn.clicked.connect(self.enumerate_cameras)
        self.open_btn.clicked.connect(self.open_camera)
        self.close_btn.clicked.connect(self.close_camera)
        self.start_btn.clicked.connect(self.start_acquisition)
        self.stop_btn.clicked.connect(self.stop_acquisition)
        self.n_spin.valueChanged.connect(self.on_n_changed)
        self.display_gain_spin.valueChanged.connect(self.on_display_gain_changed)
        self.color_mode_combo.currentIndexChanged.connect(self.on_color_mode_changed)
        self.zoom_combo.currentIndexChanged.connect(self.on_zoom_changed)
        self.reset_btn.clicked.connect(self.reset_background)
        self.output_btn.clicked.connect(self.choose_output_dir)
        self.record_btn.clicked.connect(self.toggle_recording)
        self.capture_btn.clicked.connect(self.capture_photo)
        self.advanced_naming_check.toggled.connect(self.update_naming_controls)
        self.exposure_spin.editingFinished.connect(self.apply_manual_exposure_time)
        self.exposure_auto_combo.currentIndexChanged.connect(self.on_exposure_auto_changed)
        self.apply_gain_btn.clicked.connect(self.apply_gain_settings)
        self.apply_roi_btn.clicked.connect(self.apply_selected_roi)
        self.full_roi_btn.clicked.connect(self.apply_full_frame_roi)
        self.apply_frame_rate_btn.clicked.connect(self.apply_frame_rate_settings)
        self.read_frame_rate_btn.clicked.connect(self.refresh_frame_rate)

    def text(self, key: str) -> str:
        return UI_TEXT.get(self.lang, UI_TEXT["en"]).get(key, key)

    def on_language_changed(self, _index: int = 0) -> None:
        self.lang = self.language_combo.currentData() or "zh"
        self.apply_language()

    def apply_language(self) -> None:
        self.setWindowTitle(self.text("window_title"))
        self.language_group.setTitle(self.text("language"))
        self.language_label.setText(self.text("language"))
        self.camera_group.setTitle(self.text("camera"))
        self.device_label.setText(self.text("device"))
        self.enum_btn.setText(self.text("enumerate"))
        self.open_btn.setText(self.text("open"))
        self.close_btn.setText(self.text("close"))
        self.start_btn.setText(self.text("start"))
        self.stop_btn.setText(self.text("stop"))

        self.params_group.setTitle(self.text("camera_params"))
        self.exposure_label.setText(self.text("exposure"))
        self.use_exposure_check.setText(self.text("set"))
        self.exposure_auto_label.setText(self.text("exposure_auto"))
        self.auto_target_gray_label.setText(self.text("auto_target_gray"))
        self.auto_exposure_min_label.setText(self.text("auto_exposure_min"))
        self.auto_exposure_max_label.setText(self.text("auto_exposure_max"))
        self.apply_exposure_btn.setText(self.text("apply_exposure"))
        self.current_exposure_title.setText(self.text("current_exposure"))
        self.gain_label.setText(self.text("gain"))
        self.use_gain_check.setText(self.text("set"))
        self.gain_auto_label.setText(self.text("gain_auto"))
        self.apply_gain_btn.setText(self.text("apply_gain"))
        self.current_gain_title.setText(self.text("current_gain"))

        self.roi_group.setTitle(self.text("roi"))
        if self.selected_roi is None:
            self.roi_label.setText(self.text("roi_hint"))
        self.apply_roi_btn.setText(self.text("apply_roi"))
        self.full_roi_btn.setText(self.text("full_frame"))

        self.process_group.setTitle(self.text("processing"))
        self.n_frames_label.setText(self.text("n_frames"))
        self.display_gain_label.setText(self.text("display_gain"))
        self.reset_btn.setText(self.text("reset_background"))

        self.display_group.setTitle(self.text("display"))
        self.color_mode_label.setText(self.text("color_mode"))
        current_color = self.color_mode_combo.currentData()
        self.color_mode_combo.blockSignals(True)
        self.color_mode_combo.clear()
        self.color_mode_combo.addItem(self.text("color_gray"), "gray")
        self.color_mode_combo.addItem(self.text("color_color"), "color")
        color_index = self.color_mode_combo.findData(current_color)
        self.color_mode_combo.setCurrentIndex(max(0, color_index))
        self.color_mode_combo.blockSignals(False)
        self.display_mode_label.setText(self.text("mode"))
        current_mode = self.display_combo.currentData()
        self.display_combo.blockSignals(True)
        self.display_combo.clear()
        self.display_combo.addItem(self.text("split"), DISPLAY_SPLIT)
        self.display_combo.addItem(self.text("raw"), DISPLAY_RAW)
        self.display_combo.addItem(self.text("processed"), DISPLAY_PROCESSED)
        index = self.display_combo.findData(current_mode)
        self.display_combo.setCurrentIndex(max(0, index))
        self.display_combo.blockSignals(False)

        self.zoom_label.setText(self.text("zoom"))
        current_zoom = self.zoom_combo.currentData()
        self.zoom_combo.blockSignals(True)
        self.zoom_combo.clear()
        self.zoom_combo.addItem(self.text("zoom_fit"), 0.0)
        self.zoom_combo.addItem(self.text("zoom_1x"), 1.0)
        self.zoom_combo.addItem(self.text("zoom_2x"), 2.0)
        self.zoom_combo.addItem(self.text("zoom_4x"), 4.0)
        zoom_index = self.zoom_combo.findData(current_zoom)
        self.zoom_combo.setCurrentIndex(max(0, zoom_index))
        self.zoom_combo.blockSignals(False)

        self.frame_group.setTitle(self.text("frame_rate"))
        self.frame_target_label.setText(self.text("target"))
        self.frame_rate_enable_check.setText(self.text("enable_target"))
        self.match_record_fps_check.setText(self.text("record_fps_follows"))
        self.apply_frame_rate_btn.setText(self.text("apply_frame_rate"))
        self.read_frame_rate_btn.setText(self.text("read_match_fps"))
        self.current_frame_rate_title.setText(self.text("current"))

        self.record_group.setTitle(self.text("recording"))
        self.fps_label.setText(self.text("fps"))
        self.output_btn.setText(self.text("output"))
        self.advanced_naming_check.setText(self.text("advanced_naming"))
        self.sample_label.setText(self.text("sample"))
        self.particle_size_label.setText(self.text("particle_size"))
        self.custom_name_label.setText(self.text("custom_name"))
        self.capture_btn.setText(self.text("capture_photo"))
        self.record_btn.setText(self.text("stop_recording") if self.record_btn.isChecked() else self.text("start_recording"))
        self.update_naming_controls()

        if self.info_label.text() in ("Idle", "空闲"):
            self.info_label.setText(self.text("idle"))
        self.image_view.set_empty_text(self.text("no_image"))
        self._update_button_states()

    def runtime_config(self) -> RuntimeConfig:
        manual_exposure = self.exposure_spin.value() if self.exposure_auto_combo.currentText() == "Off" else None
        return RuntimeConfig(
            device_index=max(1, self.device_combo.currentIndex() + 1),
            exposure_us=manual_exposure,
            gain=self.gain_spin.value() if self.use_gain_check.isChecked() else None,
            trigger_mode="Off",
            window_size=self.n_spin.value(),
            display_gain=self.display_gain_spin.value(),
            display_mode=self.display_combo.currentData(),
            color_mode=self.color_mode_combo.currentData(),
            record=False,
            fps=self.fps_spin.value(),
            output_dir=str(self.output_dir),
            max_queue=64,
        )

    def remote_feature_control(self):
        if not self.camera.is_open or self.camera.cam is None:
            raise RuntimeError("Open a camera first")
        return self.camera.cam.get_remote_device_feature_control()

    @staticmethod
    def _feature_value(value):
        if isinstance(value, tuple):
            return value[0]
        return value

    def read_float_feature(self, name: str) -> Optional[float]:
        try:
            value = self.remote_feature_control().get_float_feature(name).get()
            return float(self._feature_value(value))
        except Exception:
            return None

    def read_int_feature(self, name: str) -> Optional[int]:
        try:
            value = self.remote_feature_control().get_int_feature(name).get()
            return int(self._feature_value(value))
        except Exception:
            return None

    def read_enum_feature(self, name: str) -> Optional[str]:
        try:
            raw_value = self.remote_feature_control().get_enum_feature(name).get()
            if isinstance(raw_value, tuple):
                for item in raw_value:
                    if isinstance(item, bytes):
                        return item.decode(errors="ignore")
                    if isinstance(item, str):
                        return item
                value = raw_value[0]
            else:
                value = raw_value
            if isinstance(value, bytes):
                return value.decode(errors="ignore")
            return str(value)
        except Exception:
            return None

    def set_enum_feature(self, name: str, value: str) -> bool:
        try:
            self.remote_feature_control().get_enum_feature(name).set(value)
            return True
        except Exception as exc:
            self.set_status(f"{name} not set: {exc}")
            return False

    def set_float_feature(self, name: str, value: float) -> bool:
        try:
            self.remote_feature_control().get_float_feature(name).set(float(value))
            return True
        except Exception as exc:
            self.set_status(f"{name} not set: {exc}")
            return False

    def set_int_feature(self, name: str, value: int) -> bool:
        try:
            self.remote_feature_control().get_int_feature(name).set(int(value))
            return True
        except Exception as exc:
            self.set_status(f"{name} not set: {exc}")
            return False

    def set_bool_feature(self, name: str, value: bool) -> bool:
        try:
            self.remote_feature_control().get_bool_feature(name).set(bool(value))
            return True
        except Exception as exc:
            self.set_status(f"{name} not set: {exc}")
            return False

    def enumerate_cameras(self) -> None:
        try:
            self.devices = self.camera.enumerate_devices()
            self.device_combo.clear()
            if not self.devices:
                self.device_combo.addItem(self.text("no_camera"))
                self.set_status(self.text("no_camera"))
            else:
                for i, dev in enumerate(self.devices, start=1):
                    model = dev.get("model_name", "Unknown")
                    sn = dev.get("sn", dev.get("serial_number", ""))
                    self.device_combo.addItem(f"{i}: {model} {sn}")
                self.set_status(f"Found {len(self.devices)} camera(s)")
            self._update_button_states()
        except Exception as exc:
            self.show_error(str(exc))

    def open_camera(self) -> None:
        self.camera.open_camera(self.device_combo.currentIndex() + 1, self.runtime_config())
        self._update_button_states()

    def close_camera(self) -> None:
        self.stop_recording()
        self.camera.close_camera()
        self._update_button_states()

    def start_acquisition(self) -> None:
        self.processor.reset()
        self.last_processed = None
        self.last_raw = None
        self.camera.start_acquisition(max_queue=64)
        self._update_button_states()

    def stop_acquisition(self) -> None:
        self.stop_recording()
        self.camera.stop_acquisition()
        self._update_button_states()

    def on_camera_opened(self, device_info: dict) -> None:
        text = json.dumps(device_info, ensure_ascii=False, indent=2)
        self.info_label.setText(text)
        self.refresh_camera_values()
        if self.exposure_auto_pending:
            self.apply_exposure_auto_mode(self.pending_exposure_auto_mode or self.exposure_auto_combo.currentText())
        else:
            self.set_status("Camera opened")
        self._update_button_states()

    def on_camera_closed(self) -> None:
        self.info_label.setText(self.text("camera_closed"))
        self.set_status(self.text("camera_closed"))
        self._update_button_states()

    def on_n_changed(self, value: int) -> None:
        self.processor.set_window_size(value)
        self.last_processed = None

    def on_display_gain_changed(self, value: float) -> None:
        self.processor.set_display_gain(value)

    def on_color_mode_changed(self, _index: int = 0) -> None:
        self.last_raw = None
        self.last_processed = None
        self.set_status(f"Color mode: {self.color_mode_combo.currentData()}")

    def on_zoom_changed(self, _index: int = 0) -> None:
        self.image_view.set_zoom(float(self.zoom_combo.currentData() or 0.0))

    def reset_background(self) -> None:
        self.processor.reset()
        self.last_processed = None
        self.set_status("Background reset")

    @staticmethod
    def _canonical_auto_mode(value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        text = str(value).strip()
        numeric_modes = {"0": "Off", "1": "Continuous", "2": "Once"}
        if text in numeric_modes:
            return numeric_modes[text]
        lower = text.lower()
        for mode in ("Off", "Once", "Continuous"):
            if lower == mode.lower() or lower.endswith(mode.lower()):
                return mode
        return text or None

    def update_exposure_edit_state(self, auto_mode: Optional[str] = None) -> None:
        mode = self._canonical_auto_mode(auto_mode) or self.exposure_auto_combo.currentText()
        can_edit = self.camera.is_open and mode == "Off"
        self.exposure_spin.setEnabled(can_edit)

    def on_exposure_auto_changed(self, _index: int = 0) -> None:
        if not self.exposure_auto_combo.signalsBlocked():
            self.apply_exposure_auto_mode(self.exposure_auto_combo.currentText())
        self.update_exposure_edit_state(self.exposure_auto_combo.currentText())

    def configure_auto_exposure_limits(self) -> list[str]:
        notes: list[str] = []
        if not self.set_enum_feature("ExposureMode", "Timed"):
            notes.append("ExposureMode")
        if not self.set_int_feature("ExpectedGrayValue", self.auto_target_gray_spin.value()):
            notes.append("ExpectedGrayValue")

        min_us = self.auto_exposure_min_spin.value()
        max_us = self.auto_exposure_max_spin.value()
        if max_us < min_us:
            max_us = min_us
            self.auto_exposure_max_spin.setValue(max_us)

        if not self.set_float_feature("AutoExposureTimeMin", min_us):
            notes.append("AutoExposureTimeMin")
        if not self.set_float_feature("AutoExposureTimeMax", max_us):
            notes.append("AutoExposureTimeMax")
        return notes

    def sync_exposure_from_camera(self, force: bool = False) -> None:
        if not self.camera.is_open:
            self.update_exposure_edit_state()
            return

        auto_mode = self._canonical_auto_mode(self.read_enum_feature("ExposureAuto"))
        mode_changed = False
        if (
            not self.exposure_auto_pending
            and auto_mode in ("Off", "Once", "Continuous")
            and auto_mode != self.exposure_auto_combo.currentText()
        ):
            self.exposure_auto_combo.blockSignals(True)
            self.exposure_auto_combo.setCurrentText(auto_mode)
            self.exposure_auto_combo.blockSignals(False)
            mode_changed = True
        else:
            auto_mode = auto_mode or self.exposure_auto_combo.currentText()

        exposure = self.read_float_feature("ExposureTime")
        should_update_value = (
            exposure is not None
            and (force or auto_mode != "Off" or mode_changed or not self.exposure_spin.hasFocus())
        )
        if should_update_value:
            self.exposure_spin.blockSignals(True)
            self.exposure_spin.setValue(exposure)
            self.exposure_spin.blockSignals(False)
            self.current_exposure_label.setText(f"{exposure:.3f} us")

        self.update_exposure_edit_state(auto_mode)

    def refresh_camera_values(self) -> None:
        self.sync_exposure_from_camera(force=True)
        expected_gray = self.read_int_feature("ExpectedGrayValue")
        if expected_gray is not None:
            self.auto_target_gray_spin.setValue(max(1, min(255, expected_gray)))
        auto_min = self.read_float_feature("AutoExposureTimeMin")
        if auto_min is not None:
            self.auto_exposure_min_spin.setValue(auto_min)
        auto_max = self.read_float_feature("AutoExposureTimeMax")
        if auto_max is not None:
            self.auto_exposure_max_spin.setValue(auto_max)
        gain = self.read_float_feature("Gain")
        if gain is not None:
            self.current_gain_label.setText(f"{gain:.3f} dB")
            self.gain_spin.setValue(gain)
        self.refresh_frame_rate()

    def apply_manual_exposure_time(self) -> None:
        if not self.camera.is_open:
            return
        if self.exposure_auto_combo.currentText() != "Off":
            return
        if self.set_float_feature("ExposureTime", self.exposure_spin.value()):
            self.sync_exposure_from_camera(force=True)
            self.set_status(f"ExposureTime set to {self.exposure_spin.value():.1f} us")

    def apply_exposure_auto_mode(self, auto_mode: str) -> None:
        if not self.camera.is_open:
            self.exposure_auto_pending = True
            self.pending_exposure_auto_mode = auto_mode
            self.set_status(f"ExposureAuto selected: {auto_mode}; open camera to apply")
            return
        missing = []
        if auto_mode != "Off":
            self.set_enum_feature("ExposureAuto", "Off")
            missing = self.configure_auto_exposure_limits()
        if not self.set_enum_feature("ExposureAuto", auto_mode):
            return
        if auto_mode == "Off":
            self.set_float_feature("ExposureTime", self.exposure_spin.value())
        self.exposure_auto_pending = False
        self.pending_exposure_auto_mode = None
        if auto_mode != "Once":
            self.sync_exposure_from_camera(force=True)
        else:
            self.update_exposure_edit_state("Once")
        actual_mode = self.exposure_auto_combo.currentText() if auto_mode != "Once" else auto_mode
        if actual_mode != auto_mode and not (auto_mode == "Once" and actual_mode == "Off"):
            extra = f"; unsupported/skipped: {', '.join(missing)}" if missing else ""
            self.set_status(f"ExposureAuto requested {auto_mode}, camera reports {actual_mode}{extra}")
            return
        extra = f"; skipped: {', '.join(missing)}" if missing else ""
        self.set_status(f"Exposure applied: auto={auto_mode}{extra}")

    def apply_gain_settings(self) -> None:
        if not self.camera.is_open:
            self.show_error("Open a camera first")
            return
        auto_mode = self.gain_auto_combo.currentText()
        self.set_enum_feature("GainAuto", auto_mode)
        if auto_mode == "Off" and self.use_gain_check.isChecked():
            self.set_float_feature("Gain", self.gain_spin.value())
        gain = self.read_float_feature("Gain")
        if gain is not None:
            self.current_gain_label.setText(f"{gain:.3f} dB")
        self.set_status(f"Gain applied: auto={auto_mode}")

    def apply_frame_rate_settings(self) -> None:
        if not self.camera.is_open:
            self.show_error("Open a camera first")
            return
        enabled = self.frame_rate_enable_check.isChecked()
        if enabled:
            if not self.set_enum_feature("AcquisitionFrameRateMode", "On"):
                self.set_bool_feature("AcquisitionFrameRateEnable", True)
            self.set_float_feature("AcquisitionFrameRate", self.frame_rate_spin.value())
        else:
            if not self.set_enum_feature("AcquisitionFrameRateMode", "Off"):
                self.set_bool_feature("AcquisitionFrameRateEnable", False)
        self.refresh_frame_rate()
        self.set_status("Frame rate settings applied")

    def read_float_range(self, name: str) -> Optional[dict]:
        try:
            return self.remote_feature_control().get_float_feature(name).get_range()
        except Exception:
            return None

    def optimize_frame_rate_after_roi(self) -> None:
        if not self.camera.is_open:
            return
        if not self.frame_rate_enable_check.isChecked():
            if not self.set_enum_feature("AcquisitionFrameRateMode", "Off"):
                self.set_bool_feature("AcquisitionFrameRateEnable", False)
            return

        frame_range = self.read_float_range("AcquisitionFrameRate")
        max_fps = None
        if isinstance(frame_range, dict):
            for key in ("max", "maximum", "Max", "Maximum"):
                if key in frame_range:
                    max_fps = frame_range[key]
                    break
        if max_fps is not None:
            self.frame_rate_spin.setValue(float(max_fps))
            if not self.set_enum_feature("AcquisitionFrameRateMode", "On"):
                self.set_bool_feature("AcquisitionFrameRateEnable", True)
            self.set_float_feature("AcquisitionFrameRate", float(max_fps))

    def refresh_frame_rate(self) -> None:
        if not self.camera.is_open:
            return
        current = self.read_float_feature("CurrentAcquisitionFrameRate")
        if current is None:
            current = self.read_float_feature("AcquisitionFrameRate")
        if current is None:
            self.current_frame_rate_label.setText("Unsupported")
            return
        self.current_frame_rate_label.setText(f"{current:.3f} Hz")
        if self.match_record_fps_check.isChecked():
            self.fps_spin.setValue(max(1.0, current))
        self.set_status(f"Current camera FPS: {current:.3f} Hz")

    def on_roi_selected(self, rect: tuple) -> None:
        if self.last_raw is None:
            self.selected_roi = None
            self.roi_label.setText("No raw frame yet")
            return
        x, y, w, h = rect
        raw_h, raw_w = self.last_raw.shape[:2]
        mode = self.display_combo.currentData()
        if mode == DISPLAY_SPLIT:
            if x >= raw_w:
                self.selected_roi = None
                self.roi_label.setText("Select ROI on the left raw image in Split mode")
                return
            right = min(x + w, raw_w)
            w = right - x
        x = max(0, min(int(x), raw_w - 1))
        y = max(0, min(int(y), raw_h - 1))
        w = max(1, min(int(w), raw_w - x))
        h = max(1, min(int(h), raw_h - y))
        x, y, w, h = self._align_roi(x, y, w, h)
        self.selected_roi = (x, y, w, h)
        self.roi_label.setText(f"Selected ROI: X={x}, Y={y}, W={w}, H={h}")

    @staticmethod
    def _align_roi(x: int, y: int, w: int, h: int) -> tuple[int, int, int, int]:
        # Most industrial cameras require ROI values to follow increments.
        # Even alignment is a conservative default for Bayer/mono sensors.
        x = max(0, (x // 2) * 2)
        y = max(0, (y // 2) * 2)
        w = max(2, (w // 2) * 2)
        h = max(2, (h // 2) * 2)
        return x, y, w, h

    def apply_selected_roi(self) -> None:
        if self.selected_roi is None:
            self.show_error("Drag on image to select ROI first")
            return
        self.apply_camera_roi(*self.selected_roi)

    def apply_full_frame_roi(self) -> None:
        if not self.camera.is_open:
            self.show_error("Open a camera first")
            return
        restart = self.camera.is_streaming
        if restart:
            self.camera.stop_acquisition()
        self.set_int_feature("OffsetX", 0)
        self.set_int_feature("OffsetY", 0)
        width_max = self.read_int_feature("WidthMax")
        height_max = self.read_int_feature("HeightMax")
        if width_max is not None:
            self.set_int_feature("Width", width_max)
        if height_max is not None:
            self.set_int_feature("Height", height_max)
        self.selected_roi = None
        self.roi_label.setText("Full frame")
        self.processor.reset()
        self.last_processed = None
        if restart:
            self.camera.start_acquisition(max_queue=64)
        self.refresh_frame_rate()
        self.set_status("Full frame ROI applied")

    def apply_camera_roi(self, x: int, y: int, w: int, h: int) -> None:
        if not self.camera.is_open:
            self.show_error("Open a camera first")
            return
        base_x = self.read_int_feature("OffsetX") or 0
        base_y = self.read_int_feature("OffsetY") or 0
        target_x = base_x + x
        target_y = base_y + y
        restart = self.camera.is_streaming
        if restart:
            self.camera.stop_acquisition()
        ok = True
        ok = self.set_int_feature("OffsetX", 0) and ok
        ok = self.set_int_feature("OffsetY", 0) and ok
        ok = self.set_int_feature("Width", w) and ok
        ok = self.set_int_feature("Height", h) and ok
        ok = self.set_int_feature("OffsetX", target_x) and ok
        ok = self.set_int_feature("OffsetY", target_y) and ok
        self.processor.reset()
        self.last_processed = None
        self.last_raw = None
        self.display_combo.setCurrentIndex(max(0, self.display_combo.findData(DISPLAY_RAW)))
        self.zoom_combo.setCurrentIndex(max(0, self.zoom_combo.findData(0.0)))
        self.optimize_frame_rate_after_roi()
        if restart:
            self.camera.start_acquisition(max_queue=64)
        if ok:
            self.set_status(f"ROI applied: X={target_x}, Y={target_y}, W={w}, H={h}")
        else:
            self.set_status("ROI partially applied; check camera constraints")

    def choose_output_dir(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, "Choose output directory", str(self.output_dir))
        if selected:
            self.output_dir = Path(selected)
            self.output_label.setText(str(self.output_dir))

    def update_naming_controls(self) -> None:
        enabled = self.advanced_naming_check.isChecked()
        for widget in (
            self.sample_label,
            self.sample_combo,
            self.particle_size_label,
            self.particle_size_combo,
            self.custom_name_label,
            self.custom_name_edit,
        ):
            widget.setEnabled(enabled)

    @staticmethod
    def sanitize_filename_part(text: str) -> str:
        text = text.strip()
        text = re.sub(r'[\\/:*?"<>|]+', "_", text)
        text = re.sub(r"\s+", "_", text)
        return text.strip("._-")

    def build_base_name(self) -> str:
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        if not self.advanced_naming_check.isChecked():
            return timestamp

        custom = self.sanitize_filename_part(self.custom_name_edit.text())
        if custom:
            return f"{timestamp}-{custom}"

        sample = self.sanitize_filename_part(self.sample_combo.currentText())
        size = self.sanitize_filename_part(self.particle_size_combo.currentText())
        return f"{timestamp}-{sample}-{size}"

    def capture_photo(self) -> None:
        if self.last_raw is None or self.last_processed is None:
            self.show_error("No frame to save yet")
            return
        self.output_dir.mkdir(parents=True, exist_ok=True)
        base_name = self.build_base_name()
        raw_path = self.output_dir / f"raw_{base_name}.png"
        processed_path = self.output_dir / f"processed_{base_name}.png"
        raw_ok = cv2.imwrite(str(raw_path), self.last_raw)
        processed_ok = cv2.imwrite(str(processed_path), self.last_processed)
        if not raw_ok or not processed_ok:
            self.show_error("Failed to save one or more photos")
            return
        self.set_status(f"Saved photos: {raw_path.name}, {processed_path.name}")

    def toggle_recording(self, checked: bool) -> None:
        if checked:
            self.recording_requested = True
            self.record_btn.setText(self.text("stop_recording"))
            self.set_status("Recording will start on next frame")
        else:
            self.stop_recording()

    def start_recording_if_needed(self, raw: np.ndarray) -> None:
        if not self.recording_requested:
            return
        if self.recorder is not None and self.recorder.enabled:
            return
        height, width = raw.shape[:2]
        self.recorder = DualRecorder(self.output_dir, self.fps_spin.value(), base_name=self.build_base_name())
        self.recorder.start((width, height), raw_is_color=(raw.ndim == 3))
        self.set_status(f"Recording: {self.recorder.raw_path.name}")

    def stop_recording(self) -> None:
        self.recording_requested = False
        if self.recorder is not None:
            self.recorder.release()
            if self.camera.device_info:
                save_metadata(self.output_dir, self.recorder, self.runtime_config(), self.camera.device_info)
        self.recorder = None
        self.record_btn.blockSignals(True)
        self.record_btn.setChecked(False)
        self.record_btn.setText(self.text("start_recording"))
        self.record_btn.blockSignals(False)

    def on_timer(self) -> None:
        now = time.time()
        if self.camera.is_open and now - self.camera_values_last_read >= 0.5:
            self.camera_values_last_read = now
            self.sync_exposure_from_camera()
        if not self.camera.is_streaming:
            return
        latest: Optional[FramePacket] = None
        while True:
            try:
                latest = self.camera.frame_queue.get_nowait()
            except queue.Empty:
                break
        if latest is None:
            return

        color_mode = self.color_mode_combo.currentData()
        raw_gray = normalize_to_u8(latest.raw_gray)
        raw_view = latest.raw_bgr if color_mode == "color" and latest.raw_bgr is not None else raw_gray
        processed = self.processor.process(raw_gray)
        if processed is not None:
            self.last_processed = processed
        elif self.last_processed is None:
            self.last_processed = np.zeros_like(raw_gray)

        self.last_raw = raw_view
        self.start_recording_if_needed(raw_view)
        if self.recorder is not None and self.recorder.enabled:
            self.recorder.write(raw_view, self.last_processed)

        mode = self.display_combo.currentData()
        view = make_display(raw_view, self.last_processed, mode)
        label = (
            f"frame={latest.frame_id} mode={mode} N={self.processor.n} "
            f"gain={self.processor.gain:.1f} fps={self.current_fps:.1f} "
            f"rec={'on' if self.recorder and self.recorder.enabled else 'off'}"
        )
        self.image_view.set_image(draw_overlay(view, label))

        self.frame_counter += 1
        self.fps_counter += 1
        now = time.time()
        if now - self.fps_last_time >= 1.0:
            self.current_fps = self.fps_counter / (now - self.fps_last_time)
            self.fps_counter = 0
            self.fps_last_time = now
            if now - self.frame_rate_last_read >= 2.0:
                self.frame_rate_last_read = now
                self.refresh_frame_rate()
            self.set_status(label)

    def _update_button_states(self) -> None:
        has_devices = bool(self.devices)
        is_open = self.camera.is_open
        is_streaming = self.camera.is_streaming
        self.open_btn.setEnabled(has_devices and not is_open)
        self.close_btn.setEnabled(is_open)
        self.start_btn.setEnabled(is_open and not is_streaming)
        self.stop_btn.setEnabled(is_streaming)
        self.enum_btn.setEnabled(not is_open)
        self.device_combo.setEnabled(not is_open)
        self.apply_gain_btn.setEnabled(is_open)
        self.apply_roi_btn.setEnabled(is_open)
        self.full_roi_btn.setEnabled(is_open)
        self.apply_frame_rate_btn.setEnabled(is_open)
        self.read_frame_rate_btn.setEnabled(is_open)
        self.capture_btn.setEnabled(is_open)
        self.auto_target_gray_spin.setEnabled(is_open)
        self.auto_exposure_min_spin.setEnabled(is_open)
        self.auto_exposure_max_spin.setEnabled(is_open)
        self.update_exposure_edit_state()

    def set_status(self, message: str) -> None:
        self.status.showMessage(message)

    def show_error(self, message: str) -> None:
        self.set_status(message)
        QMessageBox.warning(self, "Realtime iSCAT", message)

    def closeEvent(self, event) -> None:
        self.stop_recording()
        self.camera.close_camera()
        event.accept()


def main() -> int:
    add_sdk_dll_path()
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
