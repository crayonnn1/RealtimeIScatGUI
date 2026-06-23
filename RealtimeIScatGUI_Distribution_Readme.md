# RealtimeIScatGUI 分发与使用说明

## 适用环境

- Windows 10/11 x64
- 大恒 GalaxySDK / 相机驱动已安装
- 大恒 USB3.0/GigE 相机可被 GalaxyView 正常枚举

## 使用者操作步骤

1. 安装大恒 GalaxySDK 或相机驱动。
2. 插入相机，打开 GalaxyView 确认能看到相机。
3. 关闭 GalaxyView，避免相机被占用。
4. 解压 `RealtimeIScatGUI` 文件夹。
5. 双击 `RealtimeIScatGUI.exe`。
6. 在程序中依次点击：
   - `枚举`
   - `打开`
   - `开始采集`

## 文件夹内容

分发时建议保留整个文件夹，不要只复制单独的 exe：

```text
RealtimeIScatGUI/
  RealtimeIScatGUI.exe
  _internal/
  APIDll/
  gxipy/
  README.md
```

实际文件名可能随 PyInstaller 版本略有不同，但原则是：不要拆散 exe 周围的依赖文件。

## 常见问题

### 枚举不到相机

- 确认 GalaxySDK / 驱动已经安装。
- 确认 GalaxyView 能枚举到相机。
- 关闭 GalaxyView 后再打开本程序。
- USB3.0 相机请使用 USB3.0 接口和合格线缆。

### 打开相机失败

- 同一台相机不能被 GalaxyView 和本程序同时打开。
- 重新插拔相机后再试。
- 以管理员身份运行程序再试。

### 程序打不开或提示缺少 DLL

- 不要只复制 `RealtimeIScatGUI.exe`，需要复制整个 `RealtimeIScatGUI` 文件夹。
- 确认 `APIDll/Win64` 中的大恒 DLL 没有被删除。
- 重新安装 GalaxySDK。

## 开发者重新打包

在开发机上进入 GalaxySDK 根目录：

```powershell
python -m pip install pyinstaller
python -m PyInstaller .\RealtimeIScatGUI.spec --clean --noconfirm
```

打包结果位于：

```text
dist\RealtimeIScatGUI
```

将整个 `dist\RealtimeIScatGUI` 文件夹压缩后分发。
