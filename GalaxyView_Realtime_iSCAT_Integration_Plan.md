# 大恒相机实时 iSCAT 数据处理展示与录制技术方案

## 1. 目标与约束

你的现有 `data_process.py` 脚本完成的是离线 AVI 视频处理：

1. 从视频文件读取帧。
2. 将每帧转换为灰度 `float32`。
3. 维护长度为 `N` 的帧队列，计算当前 `N` 帧平均图像 `curr_avg`。
4. 用上一组平均图像 `prev_avg` 做比值差分：

```python
ratiometric_diff = (curr_avg - prev_avg) / (prev_avg + 1e-6)
display_img = np.clip(ratiometric_diff * 128 + 128, 0, 255).astype(np.uint8)
```

本方案要把它改造成实时相机流处理系统，实现三类功能：

1. 实时采集、实时处理、实时展示。
2. 动态切换原始图像、处理后图像、前后并排对比。
3. 同时录制保存处理前与处理后的图像序列或视频。

根据对 GalaxySDK 目录和水星二代应用说明书的分析，`GalaxyView.exe` 的内置插件位于：

```text
Demo\Win64\resource\gxplugins
```

其中 `.plx` 是 PE/DLL 文件，导出函数为：

```cpp
CreatePluginObject
DestoryPluginObject
```

但是当前 SDK 没有公开 `AVIPlugin / AVIPluginExtended / PLUGIN_MSG` 等 GalaxyView 插件接口头文件。因此，不建议第一阶段直接开发 `.plx` 插件。更稳妥的路线是先基于公开 API 开发一个独立实时处理程序；后续如果从大恒拿到 GalaxyView 插件 SDK，再把核心处理模块移植为 `.plx` 插件。

## 2. 推荐总体架构

建议把系统拆成 5 个模块：

```text
相机采集模块
  -> 帧格式转换模块
  -> iSCAT 实时处理模块
  -> 实时显示模块
  -> 双路录制模块
```

核心数据流：

```text
Galaxy Camera Raw Frame
    |
    | PixelFormat 转 Mono8 或 Mono16/float32
    v
Raw Gray Frame
    |---------------------> 原始图像显示队列
    |---------------------> 原始图像录制队列
    |
    v
N 帧滑动平均 + 相邻平均比值差分
    |
    v
Processed Gray Frame
    |---------------------> 处理图像显示队列
    |---------------------> 处理图像录制队列
```

关键原则：

1. 采集线程不要做耗时显示和磁盘写入，只负责快速取帧、复制必要数据、入队。
2. 处理线程维护 `deque(maxlen=N)` 和 `prev_avg`，输出处理后帧。
3. 显示线程只显示最新帧，允许丢弃旧帧，保证界面跟手。
4. 录制线程尽量完整写入帧，必要时提示掉帧计数。
5. 原始图像与处理图像保存应记录同一帧号或时间戳，便于实验复现。

## 3. Python 方案

### 3.1 适用场景

Python 方案适合快速验证算法、调参数、做实验原型。优点是改动快、可直接复用你现有的 NumPy/OpenCV 算法；缺点是高帧率和大分辨率下容易受 GIL、内存拷贝、OpenCV 写盘速度限制。

建议第一阶段先用 Python 完成 MVP：

1. 使用 `gxipy` 直接连接相机。
2. 用 OpenCV 窗口显示原始/处理/并排图像。
3. 用 `cv2.VideoWriter` 同时保存原始和处理后 AVI。
4. 加入键盘控制：切换显示模式、开始/停止录制、调整 `N` 和增益显示倍率。

### 3.2 依赖与入口

SDK 中已有 Python 封装：

```text
Development\Samples\Python\gxipy
Development\Samples\Python\GxSimpleGrab.py
Development\Samples\Python\GxAcquireCallback.py
```

建议新建独立程序，例如：

```text
Projects\RealtimeIScatPython\realtime_iscat.py
```

运行前把 `gxipy` 加入 `PYTHONPATH`，或把项目放到 `Development\Samples\Python` 同级方便导入。

### 3.3 Python 实现步骤

1. 枚举并打开相机：

```python
device_manager = gx.DeviceManager()
dev_num, dev_info_list = device_manager.update_all_device_list()
cam = device_manager.open_device_by_index(1)
```

2. 设置相机参数：

```python
remote = cam.get_remote_device_feature_control()
remote.get_enum_feature("UserSetSelector").set("Default")
remote.get_command_feature("UserSetLoad").send_command()
remote.get_float_feature("ExposureTime").set(10000.0)
remote.get_enum_feature("TriggerMode").set("Off")
```

3. 开启采集，循环取帧：

```python
cam.stream_on()
image = cam.data_stream[0].dq_buf(1000)
```

4. 将图像转换成灰度数组。

5. 调用 iSCAT 处理器得到处理后帧。

6. 根据显示模式展示：

```text
raw       仅原始图像
processed 仅处理图像
split     左原始，右处理
```

7. 同时写入两个 `VideoWriter`：

```text
raw_YYYYmmdd_HHMMSS.avi
processed_YYYYmmdd_HHMMSS.avi
```

8. 停止采集，释放相机与视频文件。

### 3.4 Python 核心处理类

```python
from collections import deque
import numpy as np

class IScatProcessor:
    def __init__(self, n=4, gain=128.0, bias=128.0, eps=1e-6):
        self.n = n
        self.gain = gain
        self.bias = bias
        self.eps = eps
        self.buffer = deque(maxlen=n)
        self.prev_avg = None

    def set_window_size(self, n: int):
        n = max(1, int(n))
        if n != self.n:
            self.n = n
            old = list(self.buffer)[-n:]
            self.buffer = deque(old, maxlen=n)
            self.prev_avg = None

    def reset(self):
        self.buffer.clear()
        self.prev_avg = None

    def process(self, gray_u8_or_u16):
        gray = gray_u8_or_u16.astype(np.float32)
        self.buffer.append(gray)

        if len(self.buffer) < self.n:
            return None

        curr_avg = np.mean(self.buffer, axis=0)

        if self.prev_avg is None:
            self.prev_avg = curr_avg.copy()
            return None

        diff = (curr_avg - self.prev_avg) / (self.prev_avg + self.eps)
        display = np.clip(diff * self.gain + self.bias, 0, 255).astype(np.uint8)
        self.prev_avg = curr_avg.copy()
        return display
```

### 3.5 Python 主循环骨架

下面代码是技术骨架，实际项目中需要补齐像素格式判断、异常处理和 GUI 控件。

```python
import cv2
import time
import gxipy as gx
import numpy as np
from pathlib import Path

def normalize_to_u8(gray):
    if gray.dtype == np.uint8:
        return gray
    max_value = np.max(gray)
    if max_value <= 0:
        return np.zeros_like(gray, dtype=np.uint8)
    return np.clip(gray.astype(np.float32) / max_value * 255, 0, 255).astype(np.uint8)

def raw_image_to_gray(raw_image):
    arr = raw_image.get_numpy_array()
    if arr is None:
        return None
    if arr.ndim == 3:
        return cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    return normalize_to_u8(arr)

def main():
    out_dir = Path("recordings")
    out_dir.mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")

    processor = IScatProcessor(n=4, gain=128.0)
    display_mode = "split"
    recording = True
    raw_writer = None
    proc_writer = None

    dm = gx.DeviceManager()
    dev_num, _ = dm.update_all_device_list()
    if dev_num == 0:
        raise RuntimeError("No camera found")

    cam = dm.open_device_by_index(1)
    remote = cam.get_remote_device_feature_control()
    remote.get_enum_feature("TriggerMode").set("Off")

    cam.stream_on()
    try:
        while True:
            image = cam.data_stream[0].dq_buf(1000)
            try:
                if image.frame_data.status != gx.GxFrameStatusList.SUCCESS:
                    continue

                raw_gray = raw_image_to_gray(image)
                if raw_gray is None:
                    continue

                processed = processor.process(raw_gray)
                raw_show = normalize_to_u8(raw_gray)

                if processed is None:
                    processed = np.zeros_like(raw_show)

                h, w = raw_show.shape[:2]
                if recording and raw_writer is None:
                    fourcc = cv2.VideoWriter_fourcc(*"MJPG")
                    fps = 30.0
                    raw_writer = cv2.VideoWriter(str(out_dir / f"raw_{stamp}.avi"), fourcc, fps, (w, h), False)
                    proc_writer = cv2.VideoWriter(str(out_dir / f"processed_{stamp}.avi"), fourcc, fps, (w, h), False)

                if recording:
                    raw_writer.write(raw_show)
                    proc_writer.write(processed)

                if display_mode == "raw":
                    view = raw_show
                elif display_mode == "processed":
                    view = processed
                else:
                    view = np.hstack([raw_show, processed])

                cv2.imshow("Realtime iSCAT", view)
                key = cv2.waitKey(1) & 0xFF
                if key == ord("q"):
                    break
                elif key == ord("1"):
                    display_mode = "raw"
                elif key == ord("2"):
                    display_mode = "processed"
                elif key == ord("3"):
                    display_mode = "split"
                elif key == ord("r"):
                    recording = not recording
                elif key == ord("["):
                    processor.set_window_size(processor.n - 1)
                elif key == ord("]"):
                    processor.set_window_size(processor.n + 1)
                elif key == ord("c"):
                    processor.reset()
            finally:
                cam.data_stream[0].q_buf(image)
    finally:
        cam.stream_off()
        cam.close_device()
        if raw_writer:
            raw_writer.release()
        if proc_writer:
            proc_writer.release()
        cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
```

### 3.6 Python 方案的性能优化

如果实时性不足，按优先级处理：

1. 降低 ROI：只采集实验关心区域。
2. 将相机像素格式设置为 `Mono8`，减少转换成本。
3. 用 `np.stack(buffer, axis=0).mean(axis=0)` 替代频繁 Python 循环。
4. 将录制改为图像序列或后台线程写盘。
5. 显示端只显示最新帧，录制端按队列写入。
6. 如果分辨率高且帧率高，转 C++。

## 4. C++ 方案

### 4.1 适用场景

C++ 方案适合最终工程化部署。优点是延迟低、可控性强、和 GalaxySDK 示例工程一致；缺点是开发周期更长，UI 和视频保存需要更多工程工作。

建议基于现有 C++ 示例改造：

```text
Development\Samples\C++\GxImageProcess
```

这个示例已经包含：

```cpp
m_objStreamPtr->RegisterCaptureCallback(...)
m_objStreamPtr->StartGrab()
m_objFeatureControlPtr->GetCommandFeature("AcquisitionStart")->Execute()
m_objFeatureControlPtr->GetCommandFeature("AcquisitionStop")->Execute()
m_objStreamPtr->StopGrab()
m_objStreamPtr->UnregisterCaptureCallback()
```

### 4.2 C++ 工程结构建议

建议新增独立工程，而不是直接改 SDK 示例：

```text
Projects\RealtimeIScatCpp
  RealtimeIScat.sln
  src\
    main.cpp
    CameraController.h/.cpp
    IScatProcessor.h/.cpp
    DisplayController.h/.cpp
    DualVideoRecorder.h/.cpp
    FrameQueue.h
  third_party\
    opencv
```

如果要快速验证，也可以复制 `GxImageProcess` 示例，另存为新工程后改造。

### 4.3 C++ 模块职责

`CameraController`

1. 枚举相机。
2. 打开设备。
3. 设置曝光、ROI、像素格式、触发模式。
4. 注册采集回调。
5. 将回调帧转成 `cv::Mat` 后推入处理队列。

`IScatProcessor`

1. 维护 `std::deque<cv::Mat>`。
2. 将输入灰度帧转换为 `CV_32F`。
3. 计算滑动平均。
4. 计算比值差分并输出 `CV_8U` 显示帧。

`DisplayController`

1. 支持原始、处理后、并排显示。
2. 支持动态切换显示模式。
3. 支持动态修改 `N`、显示倍率 `gain`、暂停处理、重置背景。

`DualVideoRecorder`

1. 同时保存原始帧和处理帧。
2. 支持开始/暂停/停止录制。
3. 文件名包含时间戳、曝光、ROI、N、gain 等元数据。

### 4.4 C++ iSCAT 处理类骨架

```cpp
#pragma once
#include <opencv2/opencv.hpp>
#include <deque>

class IScatProcessor {
public:
    IScatProcessor(int n = 4, float gain = 128.0f, float bias = 128.0f, float eps = 1e-6f)
        : n_(n), gain_(gain), bias_(bias), eps_(eps) {}

    void SetWindowSize(int n) {
        n_ = std::max(1, n);
        while (static_cast<int>(buffer_.size()) > n_) {
            buffer_.pop_front();
        }
        prevAvg_.release();
    }

    void SetGain(float gain) {
        gain_ = gain;
    }

    void Reset() {
        buffer_.clear();
        prevAvg_.release();
    }

    bool Process(const cv::Mat& gray, cv::Mat& processed8u) {
        cv::Mat gray32;
        gray.convertTo(gray32, CV_32F);

        buffer_.push_back(gray32);
        while (static_cast<int>(buffer_.size()) > n_) {
            buffer_.pop_front();
        }

        if (static_cast<int>(buffer_.size()) < n_) {
            return false;
        }

        cv::Mat currAvg = cv::Mat::zeros(gray.size(), CV_32F);
        for (const auto& frame : buffer_) {
            currAvg += frame;
        }
        currAvg /= static_cast<float>(buffer_.size());

        if (prevAvg_.empty()) {
            prevAvg_ = currAvg.clone();
            return false;
        }

        cv::Mat denom = prevAvg_ + eps_;
        cv::Mat diff;
        cv::divide(currAvg - prevAvg_, denom, diff);

        cv::Mat display32 = diff * gain_ + bias_;
        display32.convertTo(processed8u, CV_8U);

        prevAvg_ = currAvg.clone();
        return true;
    }

private:
    int n_;
    float gain_;
    float bias_;
    float eps_;
    std::deque<cv::Mat> buffer_;
    cv::Mat prevAvg_;
};
```

### 4.5 C++ 采集回调处理思路

在 GalaxySDK C++ 示例中，采集流程通常是：

```cpp
m_objStreamPtr->RegisterCaptureCallback(m_pSampleCaptureEventHandler, this);
m_objStreamPtr->StartGrab();
m_objFeatureControlPtr->GetCommandFeature("AcquisitionStart")->Execute();
```

回调函数里不要直接写视频文件，建议只做轻量操作：

```cpp
void OnFrame(const CImageDataPointer& image) {
    if (image->GetStatus() != GX_FRAME_STATUS_SUCCESS) {
        return;
    }

    cv::Mat rawGray = ConvertGalaxyImageToGrayMat(image);
    frameQueue.Push(rawGray.clone(), image->GetFrameID(), GetTimestamp());
}
```

处理线程：

```cpp
while (running) {
    FrameItem item;
    if (!frameQueue.Pop(item)) {
        continue;
    }

    cv::Mat processed;
    bool ok = processor.Process(item.gray, processed);
    if (!ok) {
        continue;
    }

    display.SetFrames(item.gray, processed);
    recorder.Write(item.gray, processed);
}
```

### 4.6 C++ 显示与交互

最简单版本可以用 OpenCV HighGUI：

```cpp
if (mode == DisplayMode::Raw) {
    cv::imshow("Realtime iSCAT", raw8u);
} else if (mode == DisplayMode::Processed) {
    cv::imshow("Realtime iSCAT", processed8u);
} else {
    cv::Mat view;
    cv::hconcat(raw8u, processed8u, view);
    cv::imshow("Realtime iSCAT", view);
}
```

键盘控制建议：

```text
1: 显示原始图像
2: 显示处理后图像
3: 并排对比
R: 开始/暂停录制
C: 清空背景与平均缓冲
[: 减小 N
]: 增大 N
-: 降低显示倍率 gain
=: 提高显示倍率 gain
Q: 退出
```

如果需要更像 GalaxyView 的界面，可以用 Qt 或 MFC 做 UI。GalaxyView 本身基于 Qt5，但没有公开插件 SDK 时，独立 Qt 程序更现实。

### 4.7 C++ 双路录制

OpenCV `VideoWriter` 示例：

```cpp
class DualVideoRecorder {
public:
    void Start(const std::string& rawPath, const std::string& procPath, double fps, cv::Size size) {
        int fourcc = cv::VideoWriter::fourcc('M', 'J', 'P', 'G');
        rawWriter_.open(rawPath, fourcc, fps, size, false);
        procWriter_.open(procPath, fourcc, fps, size, false);
        recording_ = rawWriter_.isOpened() && procWriter_.isOpened();
    }

    void Write(const cv::Mat& raw8u, const cv::Mat& processed8u) {
        if (!recording_) return;
        rawWriter_.write(raw8u);
        procWriter_.write(processed8u);
    }

    void Stop() {
        recording_ = false;
        rawWriter_.release();
        procWriter_.release();
    }

private:
    bool recording_ = false;
    cv::VideoWriter rawWriter_;
    cv::VideoWriter procWriter_;
};
```

高可靠实验记录建议额外保存一个 `metadata.json`：

```json
{
  "camera_model": "MER2/ME2P/ME2L...",
  "start_time": "2026-06-10 20:00:00",
  "exposure_time_us": 10000,
  "roi": [0, 0, 1024, 1024],
  "pixel_format": "Mono8",
  "processor": {
    "algorithm": "ratiometric temporal average difference",
    "window_size": 4,
    "gain": 128,
    "bias": 128,
    "eps": 1e-6
  }
}
```

## 5. 关于“集成进大恒相机软件”的三种层级

### 5.1 第一层：独立程序调用 GalaxySDK，推荐优先做

这是最可行路线。程序不嵌入 GalaxyView，但直接控制同一台相机，实现实时采集、处理、显示、保存。

优点：

1. 不依赖未公开的 `.plx` 插件 ABI。
2. 可以直接使用 SDK 示例。
3. Python 和 C++ 都能实现。
4. 迭代最快，风险最低。

缺点：

1. 功能不出现在 GalaxyView 菜单里。
2. 不能直接复用 GalaxyView 的设备树和属性面板。

### 5.2 第二层：GalaxyView 外部协同程序

让 GalaxyView 继续用于调参和观察，自己的程序单独负责采集处理。注意同一台相机通常不能被两个程序同时打开，因此这种模式适合：

1. 先用 GalaxyView 调好参数。
2. 保存 UserSet。
3. 关闭 GalaxyView。
4. 启动自己的实时处理程序加载同样参数。

### 5.3 第三层：真正写 GalaxyView `.plx` 插件

只有拿到官方插件 SDK 后才建议做。已知条件：

1. 插件文件放在 `Demo\Win64\resource\gxplugins`。
2. 文件后缀为 `.plx`，本质是 DLL/PE。
3. 必须导出 `CreatePluginObject` 和 `DestoryPluginObject`。
4. 插件对象大概率需要实现 `AVIPlugin` 或 `AVIPluginExtended`。

可能的插件目录：

```text
Demo\Win64\resource\gxplugins\RealtimeIScat.plx
Demo\Win64\resource\gxplugins\RealtimeIScat\
  config.json
  presets\
  recordings\
```

但是当前 SDK 没有公开接口定义，因此不能可靠编译出可加载插件。需要向大恒技术支持索要：

```text
AVIPlugin.h
AVIPluginExtended.h
PLUGIN_MSG 定义
插件基类或接口文档
插件示例工程
插件与 GalaxyView 图像窗口/采集状态交互文档
```

拿到后，把本方案中的 `IScatProcessor`、`DualVideoRecorder` 作为纯算法/服务模块嵌入插件即可。

## 6. 两种语言方案对比

| 项目 | Python | C++ |
|---|---|---|
| 开发速度 | 快 | 中等 |
| 算法调参 | 最方便 | 需要编译 |
| 高帧率稳定性 | 一般 | 好 |
| 大分辨率性能 | 中低 | 高 |
| UI 工程化 | PyQt/OpenCV 可做 | Qt/MFC/OpenCV 更稳 |
| 与 GalaxySDK 示例一致性 | 有官方 gxipy 示例 | 最接近官方工程 |
| 后续转 `.plx` 插件 | 不适合直接转 | 最适合 |

建议路线：

1. 第一阶段用 Python 完成实时算法验证。
2. 第二阶段用 C++ 重写核心采集、显示、录制，保证性能。
3. 第三阶段如果拿到官方 GalaxyView 插件 SDK，再封装成 `.plx`。

## 7. 里程碑计划

### M1：Python 实时原型

目标：

1. 打开相机并实时显示原始图像。
2. 实时输出 iSCAT 处理图像。
3. 支持 `1/2/3` 切换原始、处理、并排。
4. 支持双路 AVI 保存。

验收：

1. 连续运行 10 分钟不崩溃。
2. 输出 `raw.avi` 和 `processed.avi`。
3. 处理效果与离线 `data_process.py` 对同一视频的结果一致。

### M2：Python 参数面板

目标：

1. 支持动态修改 `N`。
2. 支持动态修改显示倍率 `gain`。
3. 支持一键重置背景。
4. 保存实验元数据。

验收：

1. 参数修改不需要重启程序。
2. 元数据可追溯到录制文件。

### M3：C++ 高性能版本

目标：

1. 基于 GalaxySDK C++ 示例完成采集。
2. 使用 OpenCV `cv::Mat` 实现 iSCAT 处理。
3. 使用独立线程处理显示和录制。

验收：

1. 在目标 ROI 和帧率下实时运行。
2. 处理线程不阻塞采集线程。
3. 掉帧率和平均处理耗时可显示或记录。

### M4：GalaxyView 插件化可行性验证

目标：

1. 联系大恒获取插件 SDK。
2. 编译最小 `.plx` 插件并在 GalaxyView 菜单中显示。
3. 将 C++ 核心模块嵌入插件。

验收：

1. GalaxyView 能加载 `RealtimeIScat.plx`。
2. 插件能获取当前相机帧或与 GalaxyView 采集窗口交互。
3. 插件完成实时处理、切换显示和双路录制。

## 8. 关键风险与处理

1. GalaxyView 插件接口未公开  
   处理：先做独立程序；插件化等拿到官方接口后再做。

2. 高分辨率下 Python 实时性不足  
   处理：降低 ROI、使用 Mono8、减少显示刷新、写盘放后台，必要时转 C++。

3. 录制导致采集卡顿  
   处理：采集、处理、录制分线程；录制队列满时提示并允许丢弃旧帧。

4. 原始图和处理图不同步  
   处理：每帧记录 frame_id 和 timestamp；同一处理输出关联当前 `curr_avg` 的最后一帧 ID。

5. 比值差分对曝光和光照漂移敏感  
   处理：提供一键重置背景、固定曝光/增益、记录 UserSet；必要时加入暗场/平场预处理。

## 9. 最终推荐

当前最推荐的技术路径是：

```text
Python 独立程序快速验证
  -> C++ 独立程序工程化
  -> 获取大恒插件 SDK 后再封装 GalaxyView .plx
```

不要一开始就尝试逆向 `.plx` 插件接口。目录结构已经确认，但接口 ABI 不公开，直接硬写风险很高。把算法处理、显示、录制先做成独立模块，后续无论是独立软件还是 GalaxyView 插件，都能复用同一套核心逻辑。
