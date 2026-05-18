# 🎙 会议录音机

同时录制系统音频与麦克风，自动混音导出 WAV / MP3 文件。

## 功能

- **双通道录音** — 同时录制系统音频（Loopback / 立体声混音）和麦克风
- **实时电平表** — 录音过程中实时显示会议声音和麦克风的音量电平
- **独立增益控制** — 分别调节系统音频和麦克风的增益（0.1x ~ 3.0x）
- **自动混音** — 停止录音后自动将两路音频混合为单声道文件
- **多格式导出** — 支持 WAV 无损格式和 MP3 压缩格式
- **录音记录** — 记录每次录音操作和文件保存信息

## 截图

> 运行 `main.py` 即可启动图形界面。

## 环境要求

- Windows 10 / 11
- Python 3.10+
- 音频设备：需要支持 Loopback 的声卡（用于录制系统声音）

## 安装

```bash
git clone https://github.com/Lukk4a/MeetingRecorder.git
cd MeetingRecorder
pip install -r requirements.txt
```

## 使用

```bash
python main.py
```

1. 选择**系统音频设备**（通常带有 Loopback、Stereo Mix 或立体声混音字样）
2. 选择**麦克风设备**
3. 根据需要调节增益滑块
4. 点击 **开始录音**
5. 点击 **停止录音**，文件自动保存到指定目录

## 打包为 EXE

```bash
pip install pyinstaller
pyinstaller 会议录音机.spec
```

打包后的 EXE 位于 `dist/` 目录。

> MP3 导出需要 ffmpeg，打包时请确保 ffmpeg.exe 在可执行文件同目录下。

## 项目结构

```
MeetingRecorder/
├── main.py              # 图形界面（customtkinter）
├── audio_recorder.py    # 录音核心逻辑（PyAudio）
├── requirements.txt     # Python 依赖
├── 会议录音机.spec       # PyInstaller 打包配置
└── .gitignore
```

## 依赖

- [PyAudio](https://pypi.org/project/PyAudio/) — 音频采集
- [NumPy](https://pypi.org/project/numpy/) — 音频数据处理
- [CustomTkinter](https://pypi.org/project/customtkinter/) — 现代化 GUI
- [pydub](https://pypi.org/project/pydub/) — MP3 编码（需 ffmpeg）

## License

MIT
