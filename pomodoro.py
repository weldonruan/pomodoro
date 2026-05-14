#!/usr/bin/env python3
"""
Pomodoro Timer - 桌面番茄钟
A desktop Pomodoro timer built with customtkinter.
"""

import json
import platform
import subprocess
import os
from datetime import datetime
from dataclasses import dataclass, asdict
from typing import Optional

import customtkinter as ctk

# ── Configuration ──────────────────────────────────────────────────────────────

CONFIG_DIR = os.path.expanduser("~/.config/pomodoro")
CONFIG_FILE = os.path.join(CONFIG_DIR, "settings.json")
STATS_FILE = os.path.join(CONFIG_DIR, "stats.json")

DEFAULT_SETTINGS = {
    "work_minutes": 25,
    "short_break_minutes": 5,
    "long_break_minutes": 15,
    "long_break_interval": 4,
    "auto_start_break": False,
    "auto_start_pomodoro": False,
    "sound_enabled": True,
    "notification_enabled": True,
    "theme": "Dark",
    "color_theme": "green",
}

COLOR_THEMES = {
    "green": {"primary": "#2ecc71", "bg": "#1a1a2e"},
    "red": {"primary": "#e74c3c", "bg": "#2e1a1a"},
    "blue": {"primary": "#3498db", "bg": "#1a1a2e"},
    "purple": {"primary": "#9b59b6", "bg": "#1e1a2e"},
    "orange": {"primary": "#e67e22", "bg": "#2e221a"},
}


@dataclass
class DailyStats:
    date: str
    completed_pomodoros: int = 0
    total_focus_minutes: int = 0


# ── Timer State Machine ────────────────────────────────────────────────────────

class TimerState:
    IDLE = "idle"
    WORKING = "working"
    SHORT_BREAK = "short_break"
    LONG_BREAK = "long_break"
    PAUSED = "paused"


# ── Application ────────────────────────────────────────────────────────────────

class PomodoroApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        # Load config
        self.settings = self._load_settings()
        self.stats = self._load_stats()

        # Timer state
        self.state = TimerState.IDLE
        self.remaining_seconds = self.settings["work_minutes"] * 60
        self.total_seconds = self.remaining_seconds
        self.current_session = 0  # pomodoros completed in current cycle
        self._timer_id: Optional[str] = None
        self._on_top = False
        self._focus_mode = False
        self._normal_timer_font = ("Helvetica", 64, "bold")
        self._focus_timer_font = ("Helvetica", 96, "bold")

        # Setup window
        self.title("🍅 番茄钟")
        self.geometry("480x620")
        self.minsize(420, 560)
        self.resizable(False, False)

        # Apply theme
        ctk.set_appearance_mode(self.settings.get("theme", "Dark"))
        ctk.set_default_color_theme(self.settings.get("color_theme", "green"))

        # Center window
        self._center_window()

        # Build UI
        self._build_ui()

        # Bind close event
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # Keyboard shortcuts
        self.bind("<space>", lambda e: self._space_shortcut())
        self.bind("<Escape>", lambda e: self._reset())

        # Update display
        self._update_display()
        self._update_stats_display()

    # ── Config Persistence ──────────────────────────────────────────────────

    def _load_settings(self) -> dict:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r") as f:
                    saved = json.load(f)
                    return {**DEFAULT_SETTINGS, **saved}
            except (json.JSONDecodeError, OSError):
                pass
        return dict(DEFAULT_SETTINGS)

    def _save_settings(self):
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(CONFIG_FILE, "w") as f:
            json.dump(self.settings, f, indent=2)

    def _load_stats(self) -> DailyStats:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        today = datetime.now().strftime("%Y-%m-%d")
        data = {}
        if os.path.exists(STATS_FILE):
            try:
                with open(STATS_FILE, "r") as f:
                    data = json.load(f)
            except (json.JSONDecodeError, OSError):
                pass
        if data.get("date") == today:
            return DailyStats(**data)
        return DailyStats(date=today)

    def _save_stats(self):
        with open(STATS_FILE, "w") as f:
            json.dump(asdict(self.stats), f, indent=2)

    def _center_window(self):
        self.update_idletasks()
        w, h = 480, 620
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = (sw - w) // 2
        y = (sh - h) // 2
        self.geometry(f"{w}x{h}+{x}+{y}")

    # ── UI Building ─────────────────────────────────────────────────────────

    def _build_ui(self):
        # Main container
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ── Title + Toolbar ──
        self.title_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.title_frame.grid(row=0, column=0, pady=(30, 10))

        self.title_label = ctk.CTkLabel(
            self.title_frame, text="🍅 番茄钟", font=("Helvetica", 28, "bold")
        )
        self.title_label.pack(side="left", padx=5)

        self.toolbar_btn_frame = ctk.CTkFrame(self.title_frame, fg_color="transparent")
        self.toolbar_btn_frame.pack(side="left", padx=5)

        self.pin_btn = ctk.CTkButton(
            self.toolbar_btn_frame, text="📌", width=38, height=32,
            font=("Helvetica", 13), command=self._toggle_on_top,
            fg_color="transparent", hover_color="#2a2a2a",
        )
        self.pin_btn.pack(side="left", padx=2)

        self.focus_btn = ctk.CTkButton(
            self.toolbar_btn_frame, text="🔍", width=38, height=32,
            font=("Helvetica", 13), command=self._toggle_focus_mode,
            fg_color="transparent", hover_color="#2a2a2a",
        )
        self.focus_btn.pack(side="left", padx=2)

        # ── Timer Display ──
        self.timer_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.timer_frame.grid(row=1, column=0, pady=(10, 5))

        self.timer_label = ctk.CTkLabel(
            self.timer_frame,
            text="25:00",
            font=("Helvetica", 64, "bold"),
        )
        self.timer_label.pack()

        # State label
        self.state_label = ctk.CTkLabel(
            self.timer_frame,
            text="准备开始",
            font=("Helvetica", 16),
            text_color="gray",
        )
        self.state_label.pack(pady=(5, 0))

        # ── Progress Bar ──
        self.progress_bar = ctk.CTkProgressBar(self, height=8, corner_radius=4)
        self.progress_bar.grid(row=2, column=0, padx=60, pady=(15, 5))
        self.progress_bar.set(1.0)

        # ── Control Buttons ──
        self.btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.btn_frame.grid(row=3, column=0, pady=(20, 10))

        self.btn_frame.grid_columnconfigure((0, 1, 2), weight=1, uniform="btn")

        self.start_btn = ctk.CTkButton(
            self.btn_frame,
            text="▶ 开始",
            width=110,
            height=40,
            font=("Helvetica", 14, "bold"),
            command=self._toggle_start,
            fg_color="#2ecc71",
            hover_color="#27ae60",
        )
        self.start_btn.grid(row=0, column=0, padx=6)

        self.pause_btn = ctk.CTkButton(
            self.btn_frame,
            text="⏸ 暂停",
            width=110,
            height=40,
            font=("Helvetica", 14, "bold"),
            command=self._toggle_pause,
            state="disabled",
            fg_color="#f39c12",
            hover_color="#e67e22",
        )
        self.pause_btn.grid(row=0, column=1, padx=6)

        self.reset_btn = ctk.CTkButton(
            self.btn_frame,
            text="↺ 重置",
            width=110,
            height=40,
            font=("Helvetica", 14, "bold"),
            command=self._reset,
            fg_color="#e74c3c",
            hover_color="#c0392b",
        )
        self.reset_btn.grid(row=0, column=2, padx=6)

        # Quick mode buttons
        self.mode_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.mode_frame.grid(row=4, column=0, pady=(10, 5))

        self.focus_mode_btn = ctk.CTkButton(
            self.mode_frame,
            text="专注",
            width=80,
            height=32,
            font=("Helvetica", 12),
            command=lambda: self._switch_mode("work"),
            fg_color="#2ecc71",
            hover_color="#27ae60",
        )
        self.focus_mode_btn.pack(side="left", padx=4)

        self.short_break_mode_btn = ctk.CTkButton(
            self.mode_frame,
            text="短休息",
            width=80,
            height=32,
            font=("Helvetica", 12),
            command=lambda: self._switch_mode("short_break"),
            fg_color="#3498db",
            hover_color="#2980b9",
        )
        self.short_break_mode_btn.pack(side="left", padx=4)

        self.long_break_mode_btn = ctk.CTkButton(
            self.mode_frame,
            text="长休息",
            width=80,
            height=32,
            font=("Helvetica", 12),
            command=lambda: self._switch_mode("long_break"),
            fg_color="#9b59b6",
            hover_color="#8e44ad",
        )
        self.long_break_mode_btn.pack(side="left", padx=4)

        # ── Stats ──
        self.stats_frame = ctk.CTkFrame(self)
        self.stats_frame.grid(row=5, column=0, padx=40, pady=(15, 5), sticky="ew")

        self.stats_frame.grid_columnconfigure((0, 1, 2), weight=1)

        self.stats_label_title = ctk.CTkLabel(
            self.stats_frame, text="📊 今日统计", font=("Helvetica", 14, "bold")
        )
        self.stats_label_title.grid(row=0, column=0, columnspan=3, pady=(10, 5))

        self.pomo_count_label = ctk.CTkLabel(
            self.stats_frame, text="完成番茄: 0", font=("Helvetica", 13)
        )
        self.pomo_count_label.grid(row=1, column=0, pady=(0, 10))

        self.focus_time_label = ctk.CTkLabel(
            self.stats_frame, text="专注时间: 0 分", font=("Helvetica", 13)
        )
        self.focus_time_label.grid(row=1, column=1, pady=(0, 10))

        self.session_label = ctk.CTkLabel(
            self.stats_frame, text="当前轮: 0/4", font=("Helvetica", 13)
        )
        self.session_label.grid(row=1, column=2, pady=(0, 10))

        # ── Settings Section ──
        self.settings_frame = ctk.CTkFrame(self)
        self.settings_frame.grid(row=6, column=0, padx=40, pady=(5, 10), sticky="ew")
        self.settings_frame.grid_columnconfigure((0, 1, 2, 3), weight=1)

        settings_title = ctk.CTkLabel(
            self.settings_frame, text="⚙ 设置", font=("Helvetica", 14, "bold")
        )
        settings_title.grid(row=0, column=0, columnspan=4, pady=(10, 8))

        # Work time
        ctk.CTkLabel(self.settings_frame, text="专注", font=("Helvetica", 11)).grid(
            row=1, column=0
        )
        self.work_spin = ctk.CTkEntry(
            self.settings_frame, width=55, height=30, justify="center", font=("Helvetica", 12)
        )
        self.work_spin.insert(0, str(self.settings["work_minutes"]))
        self.work_spin.grid(row=2, column=0, padx=4, pady=(0, 10))
        self.work_spin.bind("<Return>", lambda e: self._apply_settings())

        # Short break
        ctk.CTkLabel(self.settings_frame, text="短休", font=("Helvetica", 11)).grid(
            row=1, column=1
        )
        self.short_spin = ctk.CTkEntry(
            self.settings_frame, width=55, height=30, justify="center", font=("Helvetica", 12)
        )
        self.short_spin.insert(0, str(self.settings["short_break_minutes"]))
        self.short_spin.grid(row=2, column=1, padx=4, pady=(0, 10))
        self.short_spin.bind("<Return>", lambda e: self._apply_settings())

        # Long break
        ctk.CTkLabel(self.settings_frame, text="长休", font=("Helvetica", 11)).grid(
            row=1, column=2
        )
        self.long_spin = ctk.CTkEntry(
            self.settings_frame, width=55, height=30, justify="center", font=("Helvetica", 12)
        )
        self.long_spin.insert(0, str(self.settings["long_break_minutes"]))
        self.long_spin.grid(row=2, column=2, padx=4, pady=(0, 10))
        self.long_spin.bind("<Return>", lambda e: self._apply_settings())

        # Long break interval
        ctk.CTkLabel(self.settings_frame, text="轮数", font=("Helvetica", 11)).grid(
            row=1, column=3
        )
        self.interval_spin = ctk.CTkEntry(
            self.settings_frame, width=55, height=30, justify="center", font=("Helvetica", 12)
        )
        self.interval_spin.insert(0, str(self.settings["long_break_interval"]))
        self.interval_spin.grid(row=2, column=3, padx=4, pady=(0, 10))
        self.interval_spin.bind("<Return>", lambda e: self._apply_settings())

        # Apply button
        self.apply_btn = ctk.CTkButton(
            self.settings_frame,
            text="应用",
            width=60,
            height=28,
            font=("Helvetica", 11),
            command=self._apply_settings,
        )
        self.apply_btn.grid(row=3, column=0, columnspan=4, pady=(0, 10))

    # ── Timer Logic ─────────────────────────────────────────────────────────

    def _toggle_start(self):
        if self.state == TimerState.IDLE:
            self._start_timer()
        elif self.state in (TimerState.SHORT_BREAK, TimerState.LONG_BREAK):
            self._start_timer()

    def _start_timer(self):
        self.state = TimerState.WORKING
        self.remaining_seconds = self.settings["work_minutes"] * 60
        self.total_seconds = self.remaining_seconds
        self._update_buttons()
        self._update_state_label()
        self._tick()

    def _toggle_pause(self):
        if self.state == TimerState.PAUSED:
            self.state = self._saved_state
            self._update_buttons()
            self._update_state_label()
            self._tick()
        elif self.state in (TimerState.WORKING, TimerState.SHORT_BREAK, TimerState.LONG_BREAK):
            self._saved_state = self.state
            self.state = TimerState.PAUSED
            self._update_buttons()
            self._update_state_label()
            if self._timer_id:
                self.after_cancel(self._timer_id)
                self._timer_id = None

    def _reset(self):
        if self._timer_id:
            self.after_cancel(self._timer_id)
            self._timer_id = None

        if self.current_session >= self.settings["long_break_interval"]:
            self.current_session = 0

        self.state = TimerState.IDLE
        self.remaining_seconds = self.settings["work_minutes"] * 60
        self.total_seconds = self.remaining_seconds
        self._update_buttons()
        self._update_state_label()
        self._update_display()

    def _switch_mode(self, mode: str):
        if self._timer_id:
            self.after_cancel(self._timer_id)
            self._timer_id = None

        if mode == "work":
            self.state = TimerState.IDLE
            self.remaining_seconds = self.settings["work_minutes"] * 60
            self.total_seconds = self.remaining_seconds
            self.state_label.configure(text="准备开始")
        elif mode == "short_break":
            self.state = TimerState.SHORT_BREAK
            self.remaining_seconds = self.settings["short_break_minutes"] * 60
            self.total_seconds = self.remaining_seconds
            self.state_label.configure(text="☕ 短休息")
        elif mode == "long_break":
            self.state = TimerState.LONG_BREAK
            self.remaining_seconds = self.settings["long_break_minutes"] * 60
            self.total_seconds = self.remaining_seconds
            self.state_label.configure(text="🌴 长休息")

        self._update_buttons()
        self._update_display()

    def _tick(self):
        if self.state == TimerState.PAUSED:
            return

        if self.remaining_seconds <= 0:
            self._on_timer_complete()
            return

        self.remaining_seconds -= 1
        self._update_display()

        # Check if window is focused; if not, update title with remaining time
        self._update_window_title()

        self._timer_id = self.after(1000, self._tick)

    def _on_timer_complete(self):
        self._timer_id = None

        if self.state == TimerState.WORKING:
            # Pomodoro completed
            self.stats.completed_pomodoros += 1
            self.stats.total_focus_minutes += self.settings["work_minutes"]
            self._save_stats()
            self._update_stats_display()
            self.current_session += 1

            self._notify("🍅 太棒了！", "专注时间结束，休息一下吧！")

            # Auto-start break or wait
            if self.current_session >= self.settings["long_break_interval"]:
                self.state = TimerState.LONG_BREAK
                self.remaining_seconds = self.settings["long_break_minutes"] * 60
                self.total_seconds = self.remaining_seconds
                self.current_session = 0
                self.state_label.configure(text="🌴 长休息")
            else:
                self.state = TimerState.SHORT_BREAK
                self.remaining_seconds = self.settings["short_break_minutes"] * 60
                self.total_seconds = self.remaining_seconds
                self.state_label.configure(text="☕ 短休息")

            if self.settings.get("auto_start_break", False):
                self._start_break_timer()
            else:
                self._update_buttons()
                self._update_display()

        elif self.state in (TimerState.SHORT_BREAK, TimerState.LONG_BREAK):
            self._notify("🍅 休息结束！", "准备开始下一轮专注！")

            if self.settings.get("auto_start_pomodoro", False):
                self.state = TimerState.WORKING
                self.remaining_seconds = self.settings["work_minutes"] * 60
                self.total_seconds = self.remaining_seconds
                self.state_label.configure(text="🎯 专注中")
                self._tick()
                self._update_buttons()
            else:
                self.state = TimerState.IDLE
                self.remaining_seconds = self.settings["work_minutes"] * 60
                self.total_seconds = self.remaining_seconds
                self.state_label.configure(text="准备开始")
                self._update_buttons()
                self._update_display()

    def _start_break_timer(self):
        self._tick()
        self._update_buttons()

    def _update_display(self):
        mins, secs = divmod(self.remaining_seconds, 60)
        self.timer_label.configure(text=f"{mins:02d}:{secs:02d}")
        if self.total_seconds > 0:
            progress = self.remaining_seconds / self.total_seconds
            self.progress_bar.set(progress)

    def _update_window_title(self):
        mins, secs = divmod(self.remaining_seconds, 60)
        self.title(f"🍅 {mins:02d}:{secs:02d} - 番茄钟")

    def _update_buttons(self):
        if self.state == TimerState.IDLE:
            self.start_btn.configure(state="normal", text="▶ 开始")
            self.pause_btn.configure(state="disabled", text="⏸ 暂停")
            self.title("🍅 番茄钟")
        elif self.state == TimerState.WORKING:
            self.start_btn.configure(state="disabled", text="▶ 开始")
            self.pause_btn.configure(state="normal", text="⏸ 暂停")
        elif self.state == TimerState.SHORT_BREAK:
            self.start_btn.configure(state="disabled", text="▶ 开始")
            self.pause_btn.configure(state="normal", text="⏸ 暂停")
        elif self.state == TimerState.LONG_BREAK:
            self.start_btn.configure(state="disabled", text="▶ 开始")
            self.pause_btn.configure(state="normal", text="⏸ 暂停")
        elif self.state == TimerState.PAUSED:
            self.start_btn.configure(state="disabled", text="▶ 开始")
            self.pause_btn.configure(state="normal", text="▶ 继续")
        else:
            self.start_btn.configure(state="normal", text="▶ 开始")
            self.pause_btn.configure(state="disabled", text="⏸ 暂停")

    def _update_state_label(self):
        labels = {
            TimerState.IDLE: "准备开始",
            TimerState.WORKING: "🎯 专注中",
            TimerState.SHORT_BREAK: "☕ 短休息",
            TimerState.LONG_BREAK: "🌴 长休息",
            TimerState.PAUSED: "⏸ 已暂停",
        }
        self.state_label.configure(text=labels.get(self.state, ""))

    def _update_stats_display(self):
        self.pomo_count_label.configure(
            text=f"完成番茄: {self.stats.completed_pomodoros}"
        )
        self.focus_time_label.configure(
            text=f"专注时间: {self.stats.total_focus_minutes} 分"
        )
        session_display = self.current_session % self.settings["long_break_interval"]
        if session_display == 0:
            session_display = self.settings["long_break_interval"]
        self.session_label.configure(
            text=f"当前轮: {session_display}/{self.settings['long_break_interval']}"
        )

    def _space_shortcut(self):
        """Space bar: start if idle/break, pause if running, resume if paused."""
        if self.state == TimerState.PAUSED:
            self._toggle_pause()
        elif self.state in (TimerState.WORKING, TimerState.SHORT_BREAK, TimerState.LONG_BREAK):
            self._toggle_pause()
        else:
            self._toggle_start()

    # ── Window Controls ─────────────────────────────────────────────────────

    def _toggle_on_top(self):
        self._on_top = not self._on_top
        self.attributes("-topmost", self._on_top)
        self.pin_btn.configure(fg_color="#2a6df4" if self._on_top else "transparent")

    def _toggle_focus_mode(self):
        self._focus_mode = not self._focus_mode
        if self._focus_mode:
            self.mode_frame.grid_remove()
            self.stats_frame.grid_remove()
            self.settings_frame.grid_remove()
            self.title_frame.grid_remove()
            self.timer_label.configure(font=self._focus_timer_font)
            self.focus_btn.configure(fg_color="#e74c3c", text="✕", width=38)
        else:
            self.mode_frame.grid()
            self.stats_frame.grid()
            self.settings_frame.grid()
            self.title_frame.grid()
            self.timer_label.configure(font=self._normal_timer_font)
            self.focus_btn.configure(fg_color="transparent", text="🔍", width=38)

    # ── Settings ────────────────────────────────────────────────────────────

    def _apply_settings(self):
        try:
            work = int(self.work_spin.get())
            short_break = int(self.short_spin.get())
            long_break = int(self.long_spin.get())
            interval = int(self.interval_spin.get())

            if work < 1 or short_break < 1 or long_break < 1 or interval < 1:
                raise ValueError("Values must be positive")

            self.settings["work_minutes"] = work
            self.settings["short_break_minutes"] = short_break
            self.settings["long_break_minutes"] = long_break
            self.settings["long_break_interval"] = interval
            self._save_settings()

            # Reset timer if idle
            if self.state == TimerState.IDLE:
                self.remaining_seconds = work * 60
                self.total_seconds = self.remaining_seconds
                self._update_display()

            self._update_stats_display()

        except ValueError:
            pass  # Invalid input, ignore

    # ── Notifications ───────────────────────────────────────────────────────

    def _notify(self, title: str, message: str):
        if self.settings.get("notification_enabled", True):
            self._send_notification(title, message)
        if self.settings.get("sound_enabled", True):
            self._play_sound()

    def _send_notification(self, title: str, message: str):
        system = platform.system()
        try:
            if system == "Darwin":  # macOS
                subprocess.run(
                    [
                        "osascript",
                        "-e",
                        f'display notification "{message}" with title "{title}"',
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=3,
                )
            elif system == "Linux":
                subprocess.run(
                    ["notify-send", title, message],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=3,
                )
            elif system == "Windows":
                import ctypes

                ctypes.windll.user32.MessageBoxW(0, message, title, 0)
        except Exception:
            pass

    def _play_sound(self):
        system = platform.system()
        try:
            if system == "Darwin":
                subprocess.run(
                    ["afplay", "/System/Library/Sounds/Ping.aiff"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=3,
                )
            elif system == "Linux":
                print("\a", end="", flush=True)
            elif system == "Windows":
                import winsound

                winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS)
        except Exception:
            pass  # Sound failed, proceed silently

    # ── App Lifecycle ───────────────────────────────────────────────────────

    def _on_close(self):
        if self._timer_id:
            self.after_cancel(self._timer_id)
        self._save_settings()
        self._save_stats()
        self.destroy()


# ── Entry Point ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app = PomodoroApp()
    app.mainloop()
