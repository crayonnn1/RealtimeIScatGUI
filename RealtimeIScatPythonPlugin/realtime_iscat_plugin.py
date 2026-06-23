"""
Realtime iSCAT processing tool for Daheng GalaxySDK cameras.

This is a plugin-style standalone Python tool. It does not modify or replace
GalaxyView's built-in .plx plugins. Keep this file next to the copied gxipy
package, as required by the GalaxySDK Python samples.
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import sys
import threading
import time
from collections import deque
from ctypes import addressof, c_ubyte
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional, Tuple

import cv2
import numpy as np

# gxipy loads GalaxySDK DLLs while being imported. Add the local SDK DLL folder
# before importing gxipy so the tool also works on machines without PATH edits.
_DLL_DIRECTORY_HANDLE = None
_SDK_DLL_DIR = Path(__file__).resolve().parents[1] / "APIDll" / "Win64"
if _SDK_DLL_DIR.exists():
    os.environ["PATH"] = str(_SDK_DLL_DIR) + os.pathsep + os.environ.get("PATH", "")
    if hasattr(os, "add_dll_directory"):
        _DLL_DIRECTORY_HANDLE = os.add_dll_directory(str(_SDK_DLL_DIR))

import gxipy as gx
from gxipy.gxidef import GxFrameStatusList, GxPixelFormatEntry
from gxipy.ImageFormatConvert import Utility


DISPLAY_RAW = "raw"
DISPLAY_PROCESSED = "processed"
DISPLAY_SPLIT = "split"


@dataclass
class RuntimeConfig:
    device_index: int = 1
    exposure_us: Optional[float] = None
    gain: Optional[float] = None
    trigger_mode: str = "Off"
    window_size: int = 4
    display_gain: float = 128.0
    display_bias: float = 128.0
    eps: float = 1e-6
    display_mode: str = DISPLAY_SPLIT
    color_mode: str = "gray"
    record: bool = False
    fps: float = 30.0
    output_dir: str = "recordings"
    max_queue: int = 64


@dataclass
class FramePacket:
    frame_id: int
    timestamp_ns: int
    raw_gray: np.ndarray
    raw_bgr: Optional[np.ndarray] = None


class IScatProcessor:
    def __init__(self, n: int, gain: float, bias: float, eps: float) -> None:
        self.n = max(1, int(n))
        self.gain = float(gain)
        self.bias = float(bias)
        self.eps = float(eps)
        self._frames: deque[np.ndarray] = deque(maxlen=self.n)
        self._prev_avg: Optional[np.ndarray] = None

    def set_window_size(self, n: int) -> None:
        n = max(1, int(n))
        if n == self.n:
            return
        old_frames = list(self._frames)[-n:]
        self.n = n
        self._frames = deque(old_frames, maxlen=n)
        self._prev_avg = None
        print(f"[processor] window size set to {self.n}; background reset")

    def set_display_gain(self, gain: float) -> None:
        self.gain = max(1.0, float(gain))
        print(f"[processor] display gain set to {self.gain:.2f}")

    def reset(self) -> None:
        self._frames.clear()
        self._prev_avg = None
        print("[processor] temporal buffer and background reset")

    def process(self, gray: np.ndarray) -> Optional[np.ndarray]:
        gray32 = gray.astype(np.float32, copy=False)
        self._frames.append(gray32)

        if len(self._frames) < self.n:
            return None

        curr_avg = np.mean(np.stack(self._frames, axis=0), axis=0)
        if self._prev_avg is None:
            self._prev_avg = curr_avg.copy()
            return None

        diff = (curr_avg - self._prev_avg) / (self._prev_avg + self.eps)
        display_data = diff * self.gain + self.bias
        processed = np.clip(display_data, 0, 255).astype(np.uint8)
        self._prev_avg = curr_avg.copy()
        return processed


class DualRecorder:
    def __init__(self, output_dir: Path, fps: float, base_name: Optional[str] = None) -> None:
        self.output_dir = output_dir
        self.fps = float(fps)
        self.raw_writer: Optional[cv2.VideoWriter] = None
        self.processed_writer: Optional[cv2.VideoWriter] = None
        self.base_name = base_name or time.strftime("%Y%m%d_%H%M%S")
        self.frame_count = 0
        self.enabled = False

    @property
    def raw_path(self) -> Path:
        return self.output_dir / f"raw_{self.base_name}.avi"

    @property
    def processed_path(self) -> Path:
        return self.output_dir / f"processed_{self.base_name}.avi"

    def start(self, size: Tuple[int, int], raw_is_color: bool = False) -> None:
        if self.enabled:
            return
        self.output_dir.mkdir(parents=True, exist_ok=True)
        width, height = size
        fourcc = cv2.VideoWriter_fourcc(*"MJPG")
        self.raw_writer = cv2.VideoWriter(str(self.raw_path), fourcc, self.fps, (width, height), raw_is_color)
        self.processed_writer = cv2.VideoWriter(
            str(self.processed_path), fourcc, self.fps, (width, height), False
        )
        if not self.raw_writer.isOpened() or not self.processed_writer.isOpened():
            self.release()
            raise RuntimeError("Failed to open output video writers")
        self.enabled = True
        print(f"[record] raw video: {self.raw_path}")
        print(f"[record] processed video: {self.processed_path}")

    def write(self, raw: np.ndarray, processed: np.ndarray) -> None:
        if not self.enabled:
            return
        if self.raw_writer is None or self.processed_writer is None:
            return
        self.raw_writer.write(raw)
        self.processed_writer.write(processed)
        self.frame_count += 1

    def release(self) -> None:
        if self.raw_writer is not None:
            self.raw_writer.release()
        if self.processed_writer is not None:
            self.processed_writer.release()
        if self.enabled:
            print(f"[record] saved {self.frame_count} paired frames")
        self.raw_writer = None
        self.processed_writer = None
        self.enabled = False


def add_sdk_dll_path() -> None:
    root = Path(__file__).resolve().parents[1]
    dll_dir = root / "APIDll" / "Win64"
    if dll_dir.exists():
        os.environ["PATH"] = str(dll_dir) + os.pathsep + os.environ.get("PATH", "")
        if hasattr(os, "add_dll_directory"):
            os.add_dll_directory(str(dll_dir))


def set_feature_if_present(feature_control, name: str, value) -> None:
    try:
        if isinstance(value, str):
            feature_control.get_enum_feature(name).set(value)
        elif isinstance(value, float):
            feature_control.get_float_feature(name).set(value)
        elif isinstance(value, int):
            feature_control.get_int_feature(name).set(value)
        print(f"[camera] {name} = {value}")
    except Exception as exc:
        print(f"[camera] skip {name}: {exc}")


def configure_camera(cam, config: RuntimeConfig) -> None:
    remote = cam.get_remote_device_feature_control()

    try:
        remote.get_enum_feature("UserSetSelector").set("Default")
        remote.get_command_feature("UserSetLoad").send_command()
        print("[camera] loaded default user set")
    except Exception as exc:
        print(f"[camera] skip UserSetLoad: {exc}")

    set_feature_if_present(remote, "TriggerMode", config.trigger_mode)
    if config.exposure_us is not None:
        set_feature_if_present(remote, "ExposureTime", float(config.exposure_us))
    if config.gain is not None:
        set_feature_if_present(remote, "Gain", float(config.gain))


def normalize_to_u8(image: np.ndarray) -> np.ndarray:
    if image.dtype == np.uint8:
        return image
    if image.dtype == np.uint16:
        return np.right_shift(image, 8).astype(np.uint8)
    min_val = float(np.min(image))
    max_val = float(np.max(image))
    if max_val <= min_val:
        return np.zeros(image.shape, dtype=np.uint8)
    scaled = (image.astype(np.float32) - min_val) * (255.0 / (max_val - min_val))
    return np.clip(scaled, 0, 255).astype(np.uint8)


def convert_raw_to_gray(raw_image, image_convert) -> Optional[np.ndarray]:
    pixel_format = raw_image.get_pixel_format()

    if Utility.is_gray(pixel_format):
        gray = raw_image.get_numpy_array()
        if gray is None:
            return None
        return normalize_to_u8(gray)

    if pixel_format == GxPixelFormatEntry.RGB8:
        rgb = raw_image.get_numpy_array()
        if rgb is None:
            return None
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)

    image_convert.set_dest_format(GxPixelFormatEntry.RGB8)
    buffer_size = image_convert.get_buffer_size_for_conversion(raw_image)
    output_array = (c_ubyte * buffer_size)()
    output_address = addressof(output_array)
    image_convert.convert(raw_image, output_address, buffer_size, False)
    rgb = np.frombuffer(output_array, dtype=np.uint8, count=buffer_size)
    rgb = rgb.reshape(raw_image.get_height(), raw_image.get_width(), 3)
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)


def convert_raw_to_gray_bgr(raw_image, image_convert) -> tuple[Optional[np.ndarray], Optional[np.ndarray]]:
    pixel_format = raw_image.get_pixel_format()

    if Utility.is_gray(pixel_format):
        gray = raw_image.get_numpy_array()
        if gray is None:
            return None, None
        gray = normalize_to_u8(gray)
        return gray, cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)

    if pixel_format == GxPixelFormatEntry.RGB8:
        rgb = raw_image.get_numpy_array()
        if rgb is None:
            return None, None
        bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        return gray, bgr

    image_convert.set_dest_format(GxPixelFormatEntry.RGB8)
    buffer_size = image_convert.get_buffer_size_for_conversion(raw_image)
    output_array = (c_ubyte * buffer_size)()
    output_address = addressof(output_array)
    image_convert.convert(raw_image, output_address, buffer_size, False)
    rgb = np.frombuffer(output_array, dtype=np.uint8, count=buffer_size)
    rgb = rgb.reshape(raw_image.get_height(), raw_image.get_width(), 3)
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    return gray, bgr


def make_display(raw: np.ndarray, processed: np.ndarray, mode: str) -> np.ndarray:
    processed_view = cv2.cvtColor(processed, cv2.COLOR_GRAY2BGR) if raw.ndim == 3 and processed.ndim == 2 else processed
    if mode == DISPLAY_RAW:
        return raw
    if mode == DISPLAY_PROCESSED:
        return processed_view
    return np.hstack((raw, processed_view))


def draw_overlay(view: np.ndarray, text: str) -> np.ndarray:
    canvas = cv2.cvtColor(view, cv2.COLOR_GRAY2BGR) if view.ndim == 2 else view.copy()
    cv2.putText(canvas, text, (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 255), 2, cv2.LINE_AA)
    return canvas


def acquisition_worker(cam, image_convert, frame_queue: queue.Queue, stop_event: threading.Event) -> None:
    cam.stream_on()
    print("[camera] stream on")
    try:
        while not stop_event.is_set():
            image = None
            try:
                image = cam.data_stream[0].dq_buf(1000)
                if image.frame_data.status != GxFrameStatusList.SUCCESS:
                    continue
                gray, bgr = convert_raw_to_gray_bgr(image, image_convert)
                if gray is None:
                    continue
                packet = FramePacket(
                    frame_id=int(image.frame_data.frame_id),
                    timestamp_ns=time.time_ns(),
                    raw_gray=gray.copy(),
                    raw_bgr=bgr.copy() if bgr is not None else None,
                )
                try:
                    frame_queue.put(packet, timeout=0.001)
                except queue.Full:
                    try:
                        frame_queue.get_nowait()
                    except queue.Empty:
                        pass
                    frame_queue.put_nowait(packet)
            except Exception as exc:
                print(f"[camera] acquisition warning: {exc}")
            finally:
                if image is not None:
                    try:
                        cam.data_stream[0].q_buf(image)
                    except Exception:
                        pass
    finally:
        cam.stream_off()
        print("[camera] stream off")


def save_metadata(output_dir: Path, recorder: DualRecorder, config: RuntimeConfig, device_info: dict) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    metadata = {
        "tool": "RealtimeIScatPythonPlugin",
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "device_info": device_info,
        "config": asdict(config),
        "raw_video": str(recorder.raw_path) if recorder.frame_count else None,
        "processed_video": str(recorder.processed_path) if recorder.frame_count else None,
        "paired_frames": recorder.frame_count,
    }
    meta_path = output_dir / f"metadata_{recorder.base_name}.json"
    meta_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[record] metadata: {meta_path}")


def run(config: RuntimeConfig) -> None:
    add_sdk_dll_path()

    output_dir = Path(config.output_dir).resolve()
    processor = IScatProcessor(config.window_size, config.display_gain, config.display_bias, config.eps)
    recorder = DualRecorder(output_dir, config.fps)
    display_mode = config.display_mode
    recording_requested = config.record
    last_processed: Optional[np.ndarray] = None
    frame_queue: queue.Queue = queue.Queue(maxsize=config.max_queue)
    stop_event = threading.Event()

    manager = gx.DeviceManager()
    dev_num, dev_info_list = manager.update_all_device_list()
    if dev_num == 0:
        raise RuntimeError("No Daheng camera was found")
    if config.device_index < 1 or config.device_index > dev_num:
        raise ValueError(f"device_index must be in [1, {dev_num}]")

    device_info = dev_info_list[config.device_index - 1]
    print("[camera] selected device:")
    for key, value in device_info.items():
        print(f"  {key}: {value}")

    cam = manager.open_device_by_index(config.device_index)
    image_convert = manager.create_image_format_convert()

    worker: Optional[threading.Thread] = None
    try:
        configure_camera(cam, config)
        worker = threading.Thread(
            target=acquisition_worker,
            args=(cam, image_convert, frame_queue, stop_event),
            name="GalaxyAcquisition",
            daemon=True,
        )
        worker.start()

        print("[keys] 1 raw | 2 processed | 3 split | r record | c reset | [/] N | -/= gain | q quit")

        while True:
            try:
                packet = frame_queue.get(timeout=0.5)
            except queue.Empty:
                key = cv2.waitKey(1) & 0xFF
                if key == ord("q"):
                    break
                continue

            raw = normalize_to_u8(packet.raw_gray)
            processed = processor.process(raw)
            if processed is not None:
                last_processed = processed
            elif last_processed is None:
                last_processed = np.zeros_like(raw)

            if recording_requested and not recorder.enabled:
                height, width = raw.shape[:2]
                recorder.start((width, height))

            if recorder.enabled:
                recorder.write(raw, last_processed)

            view = make_display(raw, last_processed, display_mode)
            label = (
                f"frame={packet.frame_id} mode={display_mode} "
                f"N={processor.n} gain={processor.gain:.1f} rec={'on' if recorder.enabled else 'off'}"
            )
            cv2.imshow("Realtime iSCAT Python Plugin", draw_overlay(view, label))

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("1"):
                display_mode = DISPLAY_RAW
            elif key == ord("2"):
                display_mode = DISPLAY_PROCESSED
            elif key == ord("3"):
                display_mode = DISPLAY_SPLIT
            elif key == ord("r"):
                if recorder.enabled:
                    recording_requested = False
                    recorder.release()
                else:
                    recording_requested = True
            elif key == ord("c"):
                processor.reset()
                last_processed = None
            elif key == ord("["):
                processor.set_window_size(processor.n - 1)
                last_processed = None
            elif key == ord("]"):
                processor.set_window_size(processor.n + 1)
                last_processed = None
            elif key == ord("-"):
                processor.set_display_gain(processor.gain / 1.25)
            elif key == ord("="):
                processor.set_display_gain(processor.gain * 1.25)
    finally:
        stop_event.set()
        if worker is not None:
            worker.join(timeout=3.0)
        recorder.release()
        save_metadata(output_dir, recorder, config, device_info)
        cam.close_device()
        cv2.destroyAllWindows()
        print("[app] exit")


def parse_args(argv: list[str]) -> RuntimeConfig:
    parser = argparse.ArgumentParser(description="Realtime iSCAT processing for Daheng GalaxySDK cameras")
    parser.add_argument("--device-index", type=int, default=1, help="1-based camera index")
    parser.add_argument("--exposure-us", type=float, default=None, help="ExposureTime value in microseconds")
    parser.add_argument("--gain", type=float, default=None, help="Camera Gain value")
    parser.add_argument("--trigger-mode", choices=["On", "Off"], default="Off")
    parser.add_argument("--window-size", "-n", type=int, default=4, help="Temporal averaging window size")
    parser.add_argument("--display-gain", type=float, default=128.0, help="Ratiometric difference display gain")
    parser.add_argument("--display-bias", type=float, default=128.0, help="Display gray bias")
    parser.add_argument("--display-mode", choices=[DISPLAY_RAW, DISPLAY_PROCESSED, DISPLAY_SPLIT], default=DISPLAY_SPLIT)
    parser.add_argument("--record", action="store_true", help="Start recording immediately")
    parser.add_argument("--fps", type=float, default=30.0, help="Output video FPS")
    parser.add_argument("--output-dir", default="recordings", help="Output directory")
    parser.add_argument("--max-queue", type=int, default=64, help="Acquisition queue length")
    args = parser.parse_args(argv)
    return RuntimeConfig(**vars(args))


if __name__ == "__main__":
    run(parse_args(sys.argv[1:]))
