# RealtimeIScatGUI

RealtimeIScatGUI 是一个基于大恒 GalaxySDK 的实时图像采集与 iSCAT 处理工具。它可以直接连接大恒工业相机，实时显示原图、处理图或并排图，并支持 ROI、曝光控制、帧率匹配、拍照保存和双路录制。

本程序是独立 GUI 工具，不修改 GalaxyView 自带插件，也不会写入 GalaxyView 的插件目录。

## 主要功能

- 枚举、打开、关闭大恒相机
- 开始、停止实时采集
- 原图 / 处理图 / 并排显示
- 灰度 / 彩色原图显示切换
- iSCAT 实时处理，支持修改 N 帧窗口和显示倍率
- ROI 框选与应用
- ROI 后自动尝试提高采集帧率
- 显示缩放：适应窗口、1:1、2x、4x，并支持鼠标滚轮缩放
- 手动曝光、自动曝光 Off / Once / Continuous
- 手动增益、自动增益
- 读取和匹配当前采集帧率
- 双路录制保存：原图视频和处理图视频
- 拍照保存：原图和处理图
- 高级命名：时间、样品、粒径或自定义名称

## 使用打包版

如果你只是想使用程序，推荐下载 Release 中的 Windows 打包版：

```text
RealtimeIScatGUI_windows_x64.zip
```

解压后保留整个文件夹，不要只复制单独的 exe：

```text
RealtimeIScatGUI/
  RealtimeIScatGUI.exe
  _internal/
  使用说明.md
```

运行步骤：

1. 安装大恒 GalaxySDK 或相机驱动。
2. 插入相机。
3. 打开 GalaxyView，确认相机可以被正常枚举。
4. 关闭 GalaxyView，避免相机被占用。
5. 双击 `RealtimeIScatGUI.exe`。
6. 在程序中点击 `枚举`、`打开`、`开始采集`。

注意：相机驱动不能完全省略。USB3.0/GigE 工业相机通常需要系统级驱动，只有 EXE 文件无法替代驱动安装。

## 从源码运行

源码运行适合需要修改程序或调试的人。

### 环境要求

- Windows 10/11 x64
- Python 3.10 或 3.11 x64
- 大恒 GalaxySDK / 相机驱动
- 大恒相机可被 GalaxyView 正常识别

### 安装 Python 依赖

在项目根目录执行：

```powershell
pip install numpy opencv-python PyQt5
```

### 启动 GUI

```powershell
python .\RealtimeIScatPythonPlugin\realtime_iscat_gui.py
```

## 基本使用流程

1. 点击 `枚举`，查找已连接相机。
2. 选择相机后点击 `打开`。
3. 点击 `开始采集`。
4. 在 `显示` 区域选择：
   - 原图
   - 处理图
   - 并排
5. 在 `iSCAT 处理` 区域修改：
   - N 帧
   - 显示倍率
   - 重置背景
6. 需要局部采集时，在图像上拖拽选择 ROI，然后点击 `应用选中 ROI`。
7. 需要保存时：
   - 点击 `拍照保存` 保存当前帧
   - 点击 `开始录制` 保存视频

## iSCAT 参数说明

### N 帧

程序会对最近 N 帧做平均，然后与上一组平均帧计算差分比例。N 越大，画面越平滑，但响应会更慢。

### 显示倍率

显示倍率只影响处理图的对比度显示，不改变相机曝光，也不改变原始数据。

当前处理逻辑近似为：

```text
diff = (current_average - previous_average) / previous_average
display = diff * display_gain + 128
```

### 重置背景

重置背景会清空当前时间缓存和参考帧。建议在以下情况点击：

- 修改 ROI 后
- 修改曝光后
- 移动样品后
- 光照明显变化后

## ROI 和缩放

ROI 应用后，相机会尽量只输出选中区域。这样可以减少图像尺寸，并可能提高采集帧率。

ROI 应用后，程序会自动切到原图显示。你可以在 `显示 > 缩放` 中选择：

- 适应窗口
- 1:1
- 2x
- 4x

也可以在图像区域用鼠标滚轮缩放。

## 保存与命名

程序支持拍照和视频录制。

保存内容包括：

```text
raw_*.png / raw_*.avi
processed_*.png / processed_*.avi
metadata_*.json
```

默认命名格式：

```text
时间
```

开启 `高级命名` 后：

如果没有填写自定义名称：

```text
时间-样品-粒径
```

如果填写了自定义名称：

```text
时间-自定义名称
```

当前内置样品：

```text
二氧化钛
```

当前内置粒径：

```text
5, 20, 50, 100, 200, 500
```

## 常见问题

### 枚举不到相机

- 确认相机已经插好。
- 确认大恒 GalaxySDK / 驱动已经安装。
- 先用 GalaxyView 检查相机是否可见。
- 关闭 GalaxyView 后再打开本程序。
- USB3.0 相机请使用 USB3.0 接口和合格线缆。

### 打开相机失败

- 同一台相机不能被 GalaxyView 和本程序同时占用。
- 关闭其他相机软件后重试。
- 重新插拔相机。
- 必要时以管理员身份运行程序。

### 程序启动后界面卡顿

可能原因：

- 图像分辨率较大
- 帧率较高
- 彩色转换开销较大
- 并排显示会让显示图像宽度变大
- iSCAT N 帧平均会增加计算量

可以尝试：

- 降低采集帧率
- 使用 ROI
- 使用灰度显示
- 减小 N 帧
- 切换到原图或处理图单独显示，避免并排显示

### 自动曝光没有变化

建议先开始采集，再切换自动曝光模式。部分相机需要有实时图像输入后，自动曝光才会更新。

### EXE 提示缺少 DLL

不要只复制 `RealtimeIScatGUI.exe`，需要复制整个打包文件夹。  
如果仍然报错，请重新安装大恒 GalaxySDK。

## 项目结构

```text
RealtimeIScatPythonPlugin/
  realtime_iscat_gui.py      GUI 主程序
  realtime_iscat_plugin.py   相机采集、处理、录制逻辑
  gxipy/                     大恒 Python SDK 包
  iscat_icon/                程序图标资源

RealtimeIScatGUI.spec        PyInstaller 打包配置
RealtimeIScatGUI_Distribution_Readme.md
dist/RealtimeIScatGUI/       打包后的 Windows 应用
```

## 开发者打包

安装 PyInstaller：

```powershell
pip install pyinstaller
```

在项目根目录执行：

```powershell
python -m PyInstaller .\RealtimeIScatGUI.spec --clean --noconfirm
```

打包结果位于：

```text
dist\RealtimeIScatGUI
```

分发时请压缩整个 `RealtimeIScatGUI` 文件夹。

## 说明

本工具依赖大恒 GalaxySDK 与相机驱动。不同相机型号支持的功能节点可能略有差异，例如自动曝光、帧率控制、ROI 对齐约束等。如果某个功能不可用，请先在 GalaxyView 中确认该相机型号是否支持对应功能。
