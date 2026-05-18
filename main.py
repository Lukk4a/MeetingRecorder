import customtkinter as ctk
from tkinter import messagebox, filedialog
import tkinter as tk
import threading
import os
import ctypes
from datetime import datetime
from audio_recorder import AudioRecorder

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass

ACCENT = "#6366f1"
ACCENT_HOVER = "#4f46e5"
ACCENT_LIGHT = "#eef2ff"
DANGER = "#ef4444"
DANGER_HOVER = "#dc2626"
SUCCESS = "#10b981"
WARNING = "#f59e0b"
TEXT_PRIMARY = "#1e293b"
TEXT_SECONDARY = "#64748b"
TEXT_MUTED = "#94a3b8"
LEVEL_NORMAL = "#6366f1"
LEVEL_WARN = "#f59e0b"
LEVEL_HOT = "#ef4444"
LEVEL_BG = "#e2e8f0"
FONT_FAMILY = "Microsoft YaHei"

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")


class LevelMeter(tk.Canvas):
    def __init__(self, parent, height=8, bg_color="#ffffff", **kwargs):
        super().__init__(parent, height=height, highlightthickness=0, bg=bg_color, **kwargs)
        self._level = 0.0
        self._peak = 0.0
        self._peak_hold = 0
        self._bar_height = height
        self._bg_color = bg_color
        self.bind("<Configure>", self._redraw)

    def set_level(self, level):
        self._level = min(level, 1.0)
        if self._level > self._peak:
            self._peak = self._level
            self._peak_hold = 30
        elif self._peak_hold > 0:
            self._peak_hold -= 1
        else:
            self._peak *= 0.93
        self._redraw()

    def _redraw(self, event=None):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 4 or h < 4:
            return

        r = h // 2
        self._rounded_rect(0, 0, w, h, r, fill=LEVEL_BG, outline="")

        fill_w = int(w * self._level)
        if fill_w > 2:
            if self._level < 0.55:
                color = LEVEL_NORMAL
            elif self._level < 0.8:
                color = LEVEL_WARN
            else:
                color = LEVEL_HOT
            self._rounded_rect(0, 0, fill_w, h, r, fill=color, outline="")

        if self._peak > 0.02:
            peak_x = max(2, min(int(w * self._peak), w - 2))
            self.create_line(peak_x, 1, peak_x, h - 1, fill="#475569", width=1.5)

    def _rounded_rect(self, x1, y1, x2, y2, r, **kwargs):
        r = min(r, (x2 - x1) // 2, (y2 - y1) // 2)
        if r < 1:
            self.create_rectangle(x1, y1, x2, y2, **kwargs)
            return
        self.create_arc(x1, y1, x1 + 2 * r, y1 + 2 * r, start=90, extent=90, style="pieslice", **kwargs)
        self.create_arc(x2 - 2 * r, y1, x2, y1 + 2 * r, start=0, extent=90, style="pieslice", **kwargs)
        self.create_arc(x1, y2 - 2 * r, x1 + 2 * r, y2, start=180, extent=90, style="pieslice", **kwargs)
        self.create_arc(x2 - 2 * r, y2 - 2 * r, x2, y2, start=270, extent=90, style="pieslice", **kwargs)
        self.create_rectangle(x1 + r, y1, x2 - r, y2, **kwargs)
        self.create_rectangle(x1, y1 + r, x2, y2 - r, **kwargs)


class RecorderApp:
    def __init__(self):
        self.root = ctk.CTk()
        self.root.title("会议录音机")
        self.root.geometry("720x840")
        self.root.minsize(620, 720)
        self.root.resizable(True, True)

        self.recorder = AudioRecorder()
        self.is_recording = False
        self.output_dir = os.path.expanduser("~/Documents/Recordings")
        self.recording_history = []
        self.speaker_values = []
        self.mic_values = []
        self._pulse_id = None

        self.recorder.set_level_callback(self._on_level_update)

        self._setup_ui()
        self._refresh_devices()
        self._update_status("就绪", SUCCESS)

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _setup_ui(self):
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(0, weight=1)

        self._main_frame = ctk.CTkFrame(self.root, fg_color="transparent")
        self._main_frame.grid(row=0, column=0, sticky="nsew", padx=20, pady=(16, 12))
        self._main_frame.grid_columnconfigure(0, weight=1)
        self._main_frame.grid_columnconfigure(1, weight=1)

        row = 0
        self._build_header(self._main_frame, row); row += 1
        self._build_record_center(self._main_frame, row); row += 1
        self._build_device_section(self._main_frame, row); row += 1
        self._build_level_output_row(self._main_frame, row); row += 1
        self._main_frame.grid_rowconfigure(row, weight=1)
        self._build_history_section(self._main_frame, row)

    def _build_header(self, parent, row):
        header = ctk.CTkFrame(parent, fg_color="transparent")
        header.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(4, 18))
        header.grid_columnconfigure(0, weight=1)

        left = ctk.CTkFrame(header, fg_color="transparent")
        left.grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(left, text="🎙  会议录音机",
                     font=ctk.CTkFont(family=FONT_FAMILY, size=22, weight="bold"),
                     text_color=TEXT_PRIMARY).pack(anchor="w")
        ctk.CTkLabel(left, text="同时录制系统音频与麦克风 · 自动混音导出",
                     font=ctk.CTkFont(family=FONT_FAMILY, size=12),
                     text_color=TEXT_MUTED).pack(anchor="w", pady=(4, 0))

        self._status_frame = ctk.CTkFrame(header, fg_color="transparent")
        self._status_frame.grid(row=0, column=1, sticky="e")

        self._status_indicator = ctk.CTkLabel(self._status_frame, text="●",
                                              font=ctk.CTkFont(size=14),
                                              text_color=SUCCESS)
        self._status_indicator.pack(side="left", padx=(0, 6))
        self._status_label = ctk.CTkLabel(self._status_frame, text="就绪",
                                          font=ctk.CTkFont(family=FONT_FAMILY, size=13, weight="bold"),
                                          text_color=SUCCESS)
        self._status_label.pack(side="left")

    def _build_record_center(self, parent, row):
        card = ctk.CTkFrame(parent, corner_radius=16,
                            fg_color=("#f1f5f9", "#1e293b"),
                            border_width=0)
        card.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(0, 14))
        card.grid_columnconfigure(1, weight=1)

        btn_frame = ctk.CTkFrame(card, fg_color="transparent")
        btn_frame.grid(row=0, column=0, padx=(28, 0), pady=24)

        self.record_btn = ctk.CTkButton(
            btn_frame, text="●  开始录音",
            command=self._toggle_recording,
            font=ctk.CTkFont(family=FONT_FAMILY, size=15, weight="bold"),
            width=190, height=54, corner_radius=27,
            fg_color=ACCENT, hover_color=ACCENT_HOVER,
            text_color="#ffffff"
        )
        self.record_btn.pack()

        timer_frame = ctk.CTkFrame(card, fg_color="transparent")
        timer_frame.grid(row=0, column=1, padx=(0, 28), sticky="e")

        self.time_label = ctk.CTkLabel(timer_frame, text="00:00:00",
                                       font=ctk.CTkFont(family="Consolas", size=30, weight="bold"),
                                       text_color=TEXT_MUTED)
        self.time_label.pack()
        self._timer_hint = ctk.CTkLabel(timer_frame, text="录音时长",
                                        font=ctk.CTkFont(family=FONT_FAMILY, size=11),
                                        text_color=TEXT_MUTED)
        self._timer_hint.pack(pady=(2, 0))

    def _build_device_section(self, parent, row):
        card = ctk.CTkFrame(parent, corner_radius=12,
                            fg_color=("#ffffff", "#1e293b"),
                            border_width=1, border_color=("#e2e8f0", "#334155"))
        card.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        card.grid_columnconfigure(0, weight=1)
        card.grid_columnconfigure(1, weight=1)

        title_row = ctk.CTkFrame(card, fg_color="transparent")
        title_row.grid(row=0, column=0, columnspan=2, sticky="ew", padx=20, pady=(16, 14))
        title_row.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(title_row, text="🔊  音频设备与增益",
                     font=ctk.CTkFont(family=FONT_FAMILY, size=14, weight="bold"),
                     text_color=TEXT_PRIMARY).grid(row=0, column=0, sticky="w")

        self._refresh_btn = ctk.CTkButton(
            title_row, text="↻ 刷新设备", width=90, height=28, corner_radius=6,
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
            fg_color="transparent", hover_color=("#eef2ff", "#334155"),
            text_color=ACCENT, border_width=1, border_color=ACCENT,
            command=self._refresh_devices
        )
        self._refresh_btn.grid(row=0, column=1, sticky="e")

        sep = ctk.CTkFrame(card, height=1, fg_color=("#e2e8f0", "#334155"))
        sep.grid(row=1, column=0, columnspan=2, sticky="ew", padx=20, pady=(0, 14))

        left_col = ctk.CTkFrame(card, fg_color="transparent")
        left_col.grid(row=2, column=0, sticky="nsew", padx=(20, 10), pady=(0, 18))

        ctk.CTkLabel(left_col, text="系统音频（Loopback）",
                     font=ctk.CTkFont(family=FONT_FAMILY, size=11),
                     text_color=TEXT_SECONDARY).pack(anchor="w", pady=(0, 6))
        self.speaker_combo = ctk.CTkComboBox(left_col, state="readonly",
                                             font=ctk.CTkFont(family=FONT_FAMILY, size=11),
                                             dropdown_font=ctk.CTkFont(family=FONT_FAMILY, size=11),
                                             corner_radius=8, height=36,
                                             border_color=("#d1d5db", "#475569"),
                                             button_color=ACCENT,
                                             button_hover_color=ACCENT_HOVER)
        self.speaker_combo.pack(fill="x", pady=(0, 14))

        ctk.CTkLabel(left_col, text="🎤  麦克风",
                     font=ctk.CTkFont(family=FONT_FAMILY, size=11),
                     text_color=TEXT_SECONDARY).pack(anchor="w", pady=(0, 6))
        self.mic_combo = ctk.CTkComboBox(left_col, state="readonly",
                                         font=ctk.CTkFont(family=FONT_FAMILY, size=11),
                                         dropdown_font=ctk.CTkFont(family=FONT_FAMILY, size=11),
                                         corner_radius=8, height=36,
                                         border_color=("#d1d5db", "#475569"),
                                         button_color=ACCENT,
                                         button_hover_color=ACCENT_HOVER)
        self.mic_combo.pack(fill="x")

        right_col = ctk.CTkFrame(card, fg_color="transparent")
        right_col.grid(row=2, column=1, sticky="nsew", padx=(10, 20), pady=(0, 18))

        ctk.CTkLabel(right_col, text="🔊  会议声音增益",
                     font=ctk.CTkFont(family=FONT_FAMILY, size=11),
                     text_color=TEXT_SECONDARY).pack(anchor="w", pady=(0, 6))

        spk_gain_row = ctk.CTkFrame(right_col, fg_color="transparent")
        spk_gain_row.pack(fill="x", pady=(0, 14))
        spk_gain_row.grid_columnconfigure(0, weight=1)

        self.spk_gain_var = tk.DoubleVar(value=1.0)
        self.spk_gain_scale = ctk.CTkSlider(spk_gain_row, from_=0.1, to=3.0,
                                            variable=self.spk_gain_var,
                                            command=self._on_spk_gain_change,
                                            height=18, corner_radius=9,
                                            button_color=ACCENT,
                                            button_hover_color=ACCENT_HOVER,
                                            progress_color=ACCENT)
        self.spk_gain_scale.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        self.spk_gain_label = ctk.CTkLabel(spk_gain_row, text="1.0x", width=48,
                                           font=ctk.CTkFont(family="Consolas", size=13, weight="bold"),
                                           text_color=TEXT_PRIMARY)
        self.spk_gain_label.grid(row=0, column=1)

        ctk.CTkLabel(right_col, text="🎤  麦克风增益",
                     font=ctk.CTkFont(family=FONT_FAMILY, size=11),
                     text_color=TEXT_SECONDARY).pack(anchor="w", pady=(0, 6))

        mic_gain_row = ctk.CTkFrame(right_col, fg_color="transparent")
        mic_gain_row.pack(fill="x")
        mic_gain_row.grid_columnconfigure(0, weight=1)

        self.mic_gain_var = tk.DoubleVar(value=1.0)
        self.mic_gain_scale = ctk.CTkSlider(mic_gain_row, from_=0.1, to=3.0,
                                            variable=self.mic_gain_var,
                                            command=self._on_mic_gain_change,
                                            height=18, corner_radius=9,
                                            button_color=ACCENT,
                                            button_hover_color=ACCENT_HOVER,
                                            progress_color=ACCENT)
        self.mic_gain_scale.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        self.mic_gain_label = ctk.CTkLabel(mic_gain_row, text="1.0x", width=48,
                                           font=ctk.CTkFont(family="Consolas", size=13, weight="bold"),
                                           text_color=TEXT_PRIMARY)
        self.mic_gain_label.grid(row=0, column=1)

    def _build_level_output_row(self, parent, row):
        self._build_level_card(parent, row, col=0)
        self._build_output_card(parent, row, col=1)

    def _build_level_card(self, parent, row, col):
        card = ctk.CTkFrame(parent, corner_radius=12,
                            fg_color=("#ffffff", "#1e293b"),
                            border_width=1, border_color=("#e2e8f0", "#334155"))
        card.grid(row=row, column=col, sticky="nsew", padx=(0 if col == 0 else 5, 5 if col == 0 else 0), pady=(0, 10))

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=20, pady=(16, 18))

        ctk.CTkLabel(inner, text="📊  实时电平",
                     font=ctk.CTkFont(family=FONT_FAMILY, size=14, weight="bold"),
                     text_color=TEXT_PRIMARY).pack(anchor="w", pady=(0, 14))

        spk_row = ctk.CTkFrame(inner, fg_color="transparent")
        spk_row.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(spk_row, text="会议声音", width=72,
                     font=ctk.CTkFont(family=FONT_FAMILY, size=11),
                     text_color=TEXT_SECONDARY, anchor="w").pack(side="left")
        self.spk_level_bar = LevelMeter(spk_row, height=12, bg_color="#ffffff")
        self.spk_level_bar.pack(side="left", fill="x", expand=True, padx=(10, 0))

        mic_row = ctk.CTkFrame(inner, fg_color="transparent")
        mic_row.pack(fill="x")
        ctk.CTkLabel(mic_row, text="麦克风", width=72,
                     font=ctk.CTkFont(family=FONT_FAMILY, size=11),
                     text_color=TEXT_SECONDARY, anchor="w").pack(side="left")
        self.mic_level_bar = LevelMeter(mic_row, height=12, bg_color="#ffffff")
        self.mic_level_bar.pack(side="left", fill="x", expand=True, padx=(10, 0))

    def _build_output_card(self, parent, row, col):
        card = ctk.CTkFrame(parent, corner_radius=12,
                            fg_color=("#ffffff", "#1e293b"),
                            border_width=1, border_color=("#e2e8f0", "#334155"))
        card.grid(row=row, column=col, sticky="nsew", padx=(0 if col == 0 else 5, 5 if col == 0 else 0), pady=(0, 10))

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=20, pady=(16, 18))

        ctk.CTkLabel(inner, text="📁  输出设置",
                     font=ctk.CTkFont(family=FONT_FAMILY, size=14, weight="bold"),
                     text_color=TEXT_PRIMARY).pack(anchor="w", pady=(0, 14))

        fmt_frame = ctk.CTkFrame(inner, fg_color="transparent")
        fmt_frame.pack(fill="x", pady=(0, 14))

        self.format_var = ctk.StringVar(value="wav")
        self._wav_radio = ctk.CTkRadioButton(
            fmt_frame, text="WAV 无损", variable=self.format_var, value="wav",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            text_color=TEXT_PRIMARY,
            fg_color=ACCENT, hover_color=ACCENT_HOVER,
            border_color=("#94a3b8", "#64748b")
        )
        self._wav_radio.pack(side="left", padx=(0, 28))
        self._mp3_radio = ctk.CTkRadioButton(
            fmt_frame, text="MP3 压缩", variable=self.format_var, value="mp3",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            text_color=TEXT_PRIMARY,
            fg_color=ACCENT, hover_color=ACCENT_HOVER,
            border_color=("#94a3b8", "#64748b")
        )
        self._mp3_radio.pack(side="left")

        dir_frame = ctk.CTkFrame(inner, fg_color="transparent")
        dir_frame.pack(fill="x")
        dir_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(dir_frame, text="保存位置",
                     font=ctk.CTkFont(family=FONT_FAMILY, size=11),
                     text_color=TEXT_SECONDARY).grid(row=0, column=0, sticky="w")

        self.dir_label = ctk.CTkLabel(dir_frame, text=self._shorten_path(self.output_dir),
                                      font=ctk.CTkFont(family=FONT_FAMILY, size=11),
                                      text_color=ACCENT, cursor="hand2")
        self.dir_label.grid(row=0, column=1, sticky="w", padx=(10, 0))
        self.dir_label.bind("<Button-1>", lambda e: self._choose_output_dir())

        self._change_dir_btn = ctk.CTkButton(
            dir_frame, text="更改…", width=64, height=28, corner_radius=6,
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
            fg_color=("#f1f5f9", "#334155"), hover_color=("#e2e8f0", "#475569"),
            text_color=TEXT_SECONDARY, border_width=0,
            command=self._choose_output_dir
        )
        self._change_dir_btn.grid(row=0, column=2, sticky="e")

    def _build_history_section(self, parent, row):
        card = ctk.CTkFrame(parent, corner_radius=12,
                            fg_color=("#ffffff", "#1e293b"),
                            border_width=1, border_color=("#e2e8f0", "#334155"))
        card.grid(row=row, column=0, columnspan=2, sticky="nsew", pady=(0, 4))

        header = ctk.CTkFrame(card, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(16, 10))
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(header, text="📝  录音记录",
                     font=ctk.CTkFont(family=FONT_FAMILY, size=14, weight="bold"),
                     text_color=TEXT_PRIMARY).grid(row=0, column=0, sticky="w")

        ctk.CTkButton(header, text="📂 打开文件夹", width=100, height=28, corner_radius=6,
                      font=ctk.CTkFont(family=FONT_FAMILY, size=11),
                      fg_color="transparent", hover_color=("#eef2ff", "#334155"),
                      text_color=ACCENT, border_width=1, border_color=ACCENT,
                      command=self._open_output_dir).grid(row=0, column=1, sticky="e")

        self._history_container = ctk.CTkFrame(card, fg_color="transparent")
        self._history_container.pack(fill="x", padx=20, pady=(0, 18))

        self._empty_label = ctk.CTkLabel(self._history_container, text="暂无录音记录",
                                         font=ctk.CTkFont(family=FONT_FAMILY, size=12),
                                         text_color=TEXT_MUTED)
        self._empty_label.pack(pady=20)

    def _shorten_path(self, path):
        home = os.path.expanduser("~")
        if path.startswith(home):
            return "~" + path[len(home):]
        return path

    def _on_spk_gain_change(self, val):
        gain = float(val)
        self.spk_gain_label.configure(text=f"{gain:.1f}x")
        self.recorder.speaker_gain = gain

    def _on_mic_gain_change(self, val):
        gain = float(val)
        self.mic_gain_label.configure(text=f"{gain:.1f}x")
        self.recorder.mic_gain = gain

    def _on_level_update(self, source, level):
        self.root.after(0, lambda: self._update_level_bar(source, level))

    def _update_level_bar(self, source, level):
        if source == 'speaker':
            self.spk_level_bar.set_level(level)
        else:
            self.mic_level_bar.set_level(level)

    def _refresh_devices(self):
        input_devices = self.recorder.get_input_devices()

        speaker_options = []
        mic_options = []
        speaker_values = []
        mic_values = []

        for idx, name in input_devices:
            display = f"[{idx}] {name}"
            name_lower = name.lower()
            if 'loopback' in name_lower or 'stereo mix' in name_lower or '立体声混音' in name_lower or 'wave out' in name_lower or 'what u hear' in name_lower:
                speaker_options.append(display)
                speaker_values.append(idx)
            else:
                mic_options.append(display)
                mic_values.append(idx)

        if not speaker_options:
            speaker_options = [f"[{idx}] {name}" for idx, name in input_devices]
            speaker_values = [idx for idx, _ in input_devices]

        self.speaker_combo.configure(values=speaker_options)
        self.mic_combo.configure(values=mic_options)

        self.speaker_values = speaker_values
        self.mic_values = mic_values

        if speaker_options:
            self.speaker_combo.set(speaker_options[0])
        if mic_options:
            try:
                default_mic = self.recorder.p.get_default_input_device_info()
                default_idx = default_mic['index']
                if default_idx in mic_values:
                    self.mic_combo.set(mic_options[mic_values.index(default_idx)])
                else:
                    self.mic_combo.set(mic_options[0])
            except Exception:
                self.mic_combo.set(mic_options[0])

    def _choose_output_dir(self):
        dir_path = filedialog.askdirectory(title="选择录音保存目录", initialdir=self.output_dir)
        if dir_path:
            self.output_dir = dir_path
            self.dir_label.configure(text=self._shorten_path(dir_path))

    def _open_output_dir(self):
        if os.path.exists(self.output_dir):
            os.startfile(self.output_dir)
        else:
            messagebox.showinfo("提示", "保存目录尚不存在")

    def _toggle_recording(self):
        if not self.is_recording:
            self._start_recording()
        else:
            self._stop_recording()

    def _start_recording(self):
        speaker_val = self.speaker_combo.get()
        mic_val = self.mic_combo.get()

        if not speaker_val or not mic_val:
            messagebox.showwarning("设备未选择", "请先选择系统音频设备和麦克风设备")
            return

        try:
            speaker_idx = self.speaker_combo.cget("values").index(speaker_val)
        except (ValueError, AttributeError):
            speaker_idx = -1
        try:
            mic_idx = self.mic_combo.cget("values").index(mic_val)
        except (ValueError, AttributeError):
            mic_idx = -1

        if speaker_idx < 0 or mic_idx < 0:
            messagebox.showwarning("设备未选择", "请先选择系统音频设备和麦克风设备")
            return

        speaker_device = self.speaker_values[speaker_idx]
        mic_device = self.mic_values[mic_idx]

        if not os.path.exists(self.output_dir):
            try:
                os.makedirs(self.output_dir)
            except Exception as e:
                messagebox.showerror("错误", f"无法创建保存目录:\n{e}")
                return

        self.recorder.speaker_gain = self.spk_gain_var.get()
        self.recorder.mic_gain = self.mic_gain_var.get()

        success = self.recorder.start_recording(speaker_device, mic_device)
        if not success:
            messagebox.showerror("错误", "启动录音失败")
            return

        self.is_recording = True
        self.record_btn.configure(text="■  停止录音", fg_color=DANGER, hover_color=DANGER_HOVER)
        self.spk_gain_scale.configure(state="disabled")
        self.mic_gain_scale.configure(state="disabled")
        self._update_status("录音中", DANGER)
        self._start_pulse()
        self._add_history_entry(f"开始录音 - 系统音频: [{speaker_device}], 麦克风: [{mic_device}]")

        self._start_time = datetime.now()
        self._update_timer()

    def _stop_recording(self):
        result = self.recorder.stop_recording()
        self.is_recording = False
        self.record_btn.configure(text="●  开始录音", fg_color=ACCENT, hover_color=ACCENT_HOVER)
        self.spk_gain_scale.configure(state="normal")
        self.mic_gain_scale.configure(state="normal")
        self._update_status("保存中", WARNING)
        self._stop_pulse()

        self.spk_level_bar.set_level(0)
        self.mic_level_bar.set_level(0)

        if result is None:
            self._update_status("就绪", SUCCESS)
            return

        frames_speaker, frames_mic = result

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        fmt = self.format_var.get()
        filename = f"meeting_{timestamp}.{fmt}"
        filepath = os.path.join(self.output_dir, filename)

        def save_thread():
            try:
                if fmt == 'wav':
                    success = self.recorder.save_mixed_wav(filepath, frames_speaker, frames_mic)
                else:
                    success = self.recorder.save_mixed_mp3(filepath, frames_speaker, frames_mic)
                self.root.after(0, lambda: self._on_save_complete(success, filepath))
            except Exception as e:
                self.root.after(0, lambda: self._on_save_error(str(e)))

        threading.Thread(target=save_thread, daemon=True).start()

    def _on_save_complete(self, success, filepath):
        if success:
            size_mb = os.path.getsize(filepath) / (1024 * 1024)
            self._update_status("就绪", SUCCESS)
            self._add_history_entry(f"已保存: {os.path.basename(filepath)} ({size_mb:.1f} MB)")
            self.time_label.configure(text="00:00:00", text_color=TEXT_MUTED)
        else:
            self._update_status("保存失败", DANGER)
            self._add_history_entry("保存失败")

    def _on_save_error(self, error_msg):
        self._update_status("保存失败", DANGER)
        self._add_history_entry(f"保存出错: {error_msg}")

    def _update_timer(self):
        if self.is_recording:
            elapsed = datetime.now() - self._start_time
            total_seconds = int(elapsed.total_seconds())
            hours = total_seconds // 3600
            minutes = (total_seconds % 3600) // 60
            seconds = total_seconds % 60
            self.time_label.configure(text=f"{hours:02d}:{minutes:02d}:{seconds:02d}",
                                      text_color=TEXT_PRIMARY)
            self.root.after(1000, self._update_timer)

    def _start_pulse(self):
        self._pulse_phase = 0
        self._pulse()

    def _pulse(self):
        if not self.is_recording:
            return
        self._pulse_phase = (self._pulse_phase + 1) % 40
        alpha = 0.5 + 0.5 * abs((self._pulse_phase % 20) - 10) / 10
        r, g, b = 239, 68, 68
        pr = int(r * alpha + 255 * (1 - alpha))
        pg = int(g * alpha + 255 * (1 - alpha))
        pb = int(b * alpha + 255 * (1 - alpha))
        self._status_indicator.configure(text_color=f"#{pr:02x}{pg:02x}{pb:02x}")
        self._pulse_id = self.root.after(80, self._pulse)

    def _stop_pulse(self):
        if self._pulse_id:
            self.root.after_cancel(self._pulse_id)
            self._pulse_id = None

    def _update_status(self, text, color):
        self._status_label.configure(text=text, text_color=color)
        self._status_indicator.configure(text_color=color)

    def _add_history_entry(self, message):
        timestamp = datetime.now().strftime("%H:%M:%S")
        entry_text = f"[{timestamp}] {message}"

        if hasattr(self, '_empty_label') and self._empty_label.winfo_exists():
            self._empty_label.pack_forget()

        entry_frame = ctk.CTkFrame(self._history_container,
                                   fg_color=("#f8fafc", "#0f172a"),
                                   corner_radius=8, height=36)
        entry_frame.pack(fill="x", pady=3)

        ctk.CTkLabel(entry_frame, text="●",
                     font=ctk.CTkFont(size=9),
                     text_color=ACCENT).pack(side="left", padx=(12, 8))
        ctk.CTkLabel(entry_frame, text=entry_text,
                     font=ctk.CTkFont(family="Consolas", size=11),
                     text_color=TEXT_SECONDARY, anchor="w").pack(side="left", fill="x", expand=True, pady=8)

        self.recording_history.append(entry_text)

    def _on_close(self):
        if self.is_recording:
            if messagebox.askyesno("确认退出", "正在录音中，确定要退出吗？"):
                self._stop_pulse()
                self.recorder.stop_recording()
                self.recorder.close()
                self.root.destroy()
        else:
            self.recorder.close()
            self.root.destroy()

    def run(self):
        self.root.mainloop()


def main():
    app = RecorderApp()
    app.run()


if __name__ == "__main__":
    main()
