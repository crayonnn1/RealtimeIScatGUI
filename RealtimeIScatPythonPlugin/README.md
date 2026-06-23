# Realtime iSCAT Python Plugin Tool

这是一个基于 GalaxySDK Python 路线的独立实时处理工具。它采用“插件式工具”组织方式，但不修改 GalaxyView 自带 `.plx` 插件，也不写入：

```text
Demo\Win64\resource\gxplugins
```

## 本地核对结论

本地 SDK 结构与参考文章中的 Python 开发路线一致：

```text
Development\Samples\Python\gxipy
Development\Samples\Python\GxSimpleGrab.py
Development\Samples\Python\GxAcquireCallback.py
APIDll\Win64\GxIAPI.dll
APIDll\Win64\DxImageProc.dll
APIDll\Win64\GxIAPICPPEx.dll
```

GalaxySDK 的 Python README 也说明：用户程序如果依赖 `gxipy`，需要将 `gxipy` 复制到用户开发目录。本目录已经包含一份 `gxipy` 副本。

## 功能

`realtime_iscat_plugin.py` 实现：

1. 直接打开大恒相机并实时采集。
2. 将实时帧转为灰度图。
3. 使用原 `data_process.py` 的核心逻辑执行 iSCAT 比值差分：

```python
diff = (curr_avg - prev_avg) / (prev_avg + eps)
display = clip(diff * display_gain + display_bias, 0, 255)
```

4. 支持原始图像、处理后图像、并排图像动态切换。
5. 支持处理前和处理后双路 AVI 同时录制。
6. 保存 `metadata_*.json`，记录设备信息、处理参数、输出文件和帧数。

## 运行环境

已在本机检查到：

```text
Python 3.11 x64
opencv-python / cv2
numpy
PyQt5
```

如果在另一台电脑运行，需要安装：

```powershell
pip install numpy opencv-python
```

GUI 版本还需要：

```powershell
pip install PyQt5
```

并确保 GalaxySDK 已安装，相机驱动正常，且相机没有被 GalaxyView 或其他程序占用。

## GUI 版本

启动 GUI：

```powershell
cd D:\zishe_download\大恒相机\GalaxySDK
python .\RealtimeIScatPythonPlugin\realtime_iscat_gui.py
```

GUI 初版功能：

```text
0. 左侧控制栏支持滚轮滚动，避免控件挤压
0. 支持中文 / English 界面切换
1. 枚举相机
2. 打开/关闭相机
3. 开始/停止采集
4. 实时显示原图/处理图/并排
5. 修改 N 和显示倍率
6. 重置背景
7. 双路录制保存
8. 在图像上拖框选择 ROI，并应用到相机
9. 手动曝光 / 自动曝光 Off、Once、Continuous
10. 手动增益 / 自动增益 Off、Once、Continuous
11. 设置目标采集帧率，读取当前帧率，并让录制 FPS 自动匹配相机帧率
```

界面使用顺序：

```text
0. 顶部 Language / 语言 可切换中文或英文
1. 点击 Enumerate 枚举相机
2. 选择设备
3. 如需设置曝光/增益，勾选对应 Set
4. 点击 Open
5. 点击 Start
6. 在 Display Mode 中切换 Raw / Processed / Split
7. 调整 N frames 和 Display gain
8. 点击 Reset Background 可重置时域背景
9. 在图像上拖框，然后点击 Apply Selected ROI 可裁剪相机 ROI
10. 点击 Full Frame 可恢复全画幅
11. Exposure auto 选择 Off / Once / Continuous，点击 Apply Exposure
12. Gain auto 选择 Off / Once / Continuous，点击 Apply Gain
13. 勾选 Enable target frame rate 后设置 Target，点击 Apply Frame Rate
14. 勾选 Record FPS follows camera 后，Read / Match Current FPS 会把录制 FPS 同步为当前相机帧率
15. 点击 Start Recording / Stop Recording 保存处理前后双路 AVI
16. 点击 Stop，再 Close
```

ROI 使用注意：

```text
1. Split 模式下，请在左侧原始图像区域拖框；如果拖到右侧处理图区域，程序会忽略或裁剪到左侧。
2. 应用 ROI 时程序会短暂停止采集，写入 Width / Height / OffsetX / OffsetY，然后恢复采集。
3. ROI 数值会自动按 2 像素对齐，以适配多数 Bayer/Mono 相机的 ROI 增量约束。
4. 如果相机对 ROI 有更严格的步进要求，状态栏会提示部分设置失败，此时可稍微调整拖框大小再试。
```

曝光和增益建议：

```text
1. 调试阶段可以用 ExposureAuto / GainAuto 的 Once 或 Continuous。
2. 正式 iSCAT 录制前建议设置为 Off，并固定 ExposureTime / Gain。
3. 自动曝光或自动增益在录制过程中改变图像亮度，会影响比值差分背景稳定性。
```

帧率建议：

```text
1. Current frame rate 显示的是相机上报的 CurrentAcquisitionFrameRate；如果不支持，则退回读取 AcquisitionFrameRate。
2. Record FPS follows camera 开启后，录制 FPS 会跟随当前相机帧率。
3. GUI 下方状态栏显示的是软件处理/显示 FPS，不一定等于相机实际采集 FPS。
```

## 命令行版本

在项目根目录运行：

```powershell
cd D:\zishe_download\大恒相机\GalaxySDK
python .\RealtimeIScatPythonPlugin\realtime_iscat_plugin.py
```

常用参数：

```powershell
python .\RealtimeIScatPythonPlugin\realtime_iscat_plugin.py --device-index 1 --window-size 4 --display-gain 128 --fps 30 --record
```

设置曝光：

```powershell
python .\RealtimeIScatPythonPlugin\realtime_iscat_plugin.py --exposure-us 10000
```

指定输出目录：

```powershell
python .\RealtimeIScatPythonPlugin\realtime_iscat_plugin.py --output-dir .\RealtimeIScatPythonPlugin\recordings
```

## 按键控制

窗口激活后：

```text
1       显示原始图像
2       显示处理后图像
3       显示左右并排对比
r       开始/停止双路录制
c       清空 N 帧缓冲和上一平均帧背景
[       减小 N
]       增大 N
-       降低处理显示倍率
=       提高处理显示倍率
q       退出
```

## 输出文件

默认输出到当前运行目录下的：

```text
recordings\
  raw_YYYYmmdd_HHMMSS.avi
  processed_YYYYmmdd_HHMMSS.avi
  metadata_YYYYmmdd_HHMMSS.json
```

## 注意事项

1. 该工具是独立相机控制程序，运行时不要同时用 GalaxyView 打开同一台相机。
2. 第一帧处理图不会立即出现，需要等待 `N` 帧形成第一组平均图，再等待下一组平均图用于差分。
3. 若实时性不足，优先降低 ROI、降低帧率、设置相机为 Mono8。
4. 若需要真正嵌入 GalaxyView 菜单，需要向大恒获取 GalaxyView 插件 SDK 和 `AVIPlugin` 相关头文件。
