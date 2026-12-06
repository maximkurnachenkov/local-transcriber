"""Окно настройки автоматической очереди."""

from __future__ import annotations

import os
import tkinter as tk
from pathlib import Path
from typing import Callable
from tkinter import filedialog, messagebox, ttk

from src.logging_setup import log_directory
from src.queue_controller import QueueController

INTERVALS = (1, 5, 10, 15, 30, 60)


class QueueSettingsWindow:
    def __init__(
        self,
        root: tk.Tk,
        controller: QueueController,
        on_hide: Callable[[], None] | None = None,
        can_hide_to_tray: bool = True,
    ) -> None:
        self.controller = controller
        self.on_hide = on_hide or (lambda: None)
        self.can_hide_to_tray = can_hide_to_tray
        self._shown_status: str | None = None
        self.window = tk.Toplevel(root)
        self.window.title("Настройки очереди")
        self.window.resizable(True, False)
        self.window.protocol("WM_DELETE_WINDOW", self.hide)
        data = controller.settings()
        self.base_dir = tk.StringVar(value=str(data["queue_base_dir"]))
        self.paths = {
            "queue_input_dir": tk.StringVar(value=str(data["queue_input_dir"])),
            "queue_output_dir": tk.StringVar(value=str(data["queue_output_dir"])),
            "queue_processed_dir": tk.StringVar(value=str(data["queue_processed_dir"])),
            "queue_errors_dir": tk.StringVar(value=str(data["queue_errors_dir"])),
        }
        if controller.sessions_enabled:
            self.paths["queue_sessions_dir"] = tk.StringVar(value=str(data["queue_sessions_dir"]))
        self.test_mode = tk.BooleanVar(value=bool(data["queue_test_mode"]))
        self.autostart = tk.BooleanVar(value=bool(data["queue_autostart"]))
        self.interval = tk.IntVar(value=int(data["queue_interval_minutes"]))
        self.status = tk.StringVar(value=controller.status.text)
        frame = ttk.Frame(self.window, padding=16)
        frame.grid(sticky="nsew")
        self.window.columnconfigure(0, weight=1)
        frame.columnconfigure(1, weight=1)
        ttk.Label(frame, text="Основной каталог:").grid(row=0, column=0, sticky="w", pady=(0, 8))
        ttk.Entry(frame, textvariable=self.base_dir, width=52).grid(row=0, column=1, sticky="ew", padx=8, pady=(0, 8))
        ttk.Button(frame, text="Выбрать…", command=self.choose_base_folder).grid(row=0, column=2, pady=(0, 8))
        ttk.Label(frame, text="При выборе создаются стандартные подпапки. Ниже их можно изменить отдельно.", foreground="#555555").grid(row=1, column=1, columnspan=2, sticky="w", padx=8, pady=(0, 10))
        labels = (
            ("queue_input_dir", "Входящие:"),
            ("queue_sessions_dir", "Сессии 1-на-1:"),
            ("queue_output_dir", "Результаты:"),
            ("queue_processed_dir", "Транскрибированные:"),
            ("queue_errors_dir", "Ошибки:"),
        )
        for row, (key, label) in enumerate(labels, start=2):
            if key not in self.paths:
                continue
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=4)
            ttk.Entry(frame, textvariable=self.paths[key], width=52).grid(row=row, column=1, sticky="ew", padx=8, pady=4)
            ttk.Button(frame, text="Выбрать…", command=lambda item=key: self.choose_folder(item)).grid(row=row, column=2, pady=4)
        if controller.sessions_enabled:
            ttk.Label(frame, text="Файлы отсюда обрабатываются с разделением двух говорящих.", foreground="#555555").grid(row=7, column=1, columnspan=2, sticky="w", padx=8, pady=(0, 6))
        ttk.Checkbutton(frame, text="Тестовый режим: только первые 6 минут", variable=self.test_mode).grid(row=8, column=0, columnspan=3, sticky="w", pady=(12, 2))
        ttk.Checkbutton(frame, text="Запускать очередь при входе в Windows", variable=self.autostart).grid(row=9, column=0, columnspan=3, sticky="w", pady=2)
        ttk.Label(frame, text="Проверять папку каждые:").grid(row=10, column=0, sticky="w", pady=(12, 4))
        ttk.Combobox(frame, state="readonly", values=INTERVALS, width=7, textvariable=self.interval).grid(row=10, column=1, sticky="w", padx=8, pady=(12, 4))
        ttk.Label(frame, text="минут").grid(row=10, column=1, sticky="w", padx=(78, 0), pady=(12, 4))
        ttk.Separator(frame).grid(row=11, column=0, columnspan=3, sticky="ew", pady=10)
        ttk.Label(frame, text="Состояние:").grid(row=12, column=0, sticky="nw")
        ttk.Label(frame, textvariable=self.status, wraplength=430).grid(row=12, column=1, columnspan=2, sticky="w", padx=8)
        buttons = ttk.Frame(frame)
        buttons.grid(row=13, column=0, columnspan=3, sticky="e", pady=(16, 0))
        ttk.Button(buttons, text="Открыть журнал", command=self.open_log).grid(row=0, column=0, padx=5)
        ttk.Button(buttons, text="Остановить очередь", command=self.stop).grid(row=0, column=1, padx=5)
        ttk.Button(buttons, text="Сохранить и запустить", command=self.save_and_start).grid(row=0, column=2, padx=5)
        self.refresh_status()

    def show(self) -> None:
        """Показывает настройки только по явному запросу пользователя."""
        self.window.deiconify()
        self.window.lift()
        self.window.focus_force()

    def hide(self) -> None:
        """Закрытие окна означает сворачивание приложения в трей."""
        if not self.can_hide_to_tray:
            messagebox.showwarning(
                "Значок возле часов недоступен",
                "Программа не смогла показать значок возле часов. Поэтому окно "
                "оставлено открытым, чтобы очередь оставалась доступной.",
                parent=self.window,
            )
            return
        self.window.withdraw()
        self.on_hide()

    def exists(self) -> bool:
        try:
            return bool(self.window.winfo_exists())
        except tk.TclError:
            return False

    def choose_folder(self, key: str) -> None:
        selected = filedialog.askdirectory(parent=self.window, title="Выберите папку")
        if selected:
            self.paths[key].set(selected)

    def choose_base_folder(self) -> None:
        selected = filedialog.askdirectory(parent=self.window, title="Выберите основной каталог очереди")
        if not selected:
            return
        base = Path(selected)
        self.base_dir.set(str(base))
        standard = {
            "queue_input_dir": base / "Входящие",
            "queue_sessions_dir": base / "Сессии",
            "queue_output_dir": base / "Результаты",
            "queue_processed_dir": base / "Транскрибированные",
            "queue_errors_dir": base / "Ошибки",
        }
        for key in self.paths:
            folder = standard[key]
            folder.mkdir(parents=True, exist_ok=True)
            self.paths[key].set(str(folder))

    def values(self) -> dict[str, str | bool | int]:
        return {**{key: item.get().strip() for key, item in self.paths.items()}, "queue_base_dir": self.base_dir.get().strip(), "queue_test_mode": self.test_mode.get(), "queue_autostart": self.autostart.get(), "queue_interval_minutes": self.interval.get()}

    def save_and_start(self) -> None:
        values = self.values()
        if not all(str(values[key]).strip() for key in self.paths):
            messagebox.showerror("Не выбраны папки", "Выберите все папки, указанные в окне настроек.", parent=self.window)
            return
        try:
            self.controller.save(values, wake=False)
            self.controller.check_now()
            self.update_status()
        except Exception as error:
            messagebox.showerror("Не удалось запустить очередь", str(error), parent=self.window)

    def stop(self) -> None:
        self.controller.stop()
        self.update_status()

    def open_log(self) -> None:
        directory = log_directory()
        directory.mkdir(parents=True, exist_ok=True)
        os.startfile(directory)  # type: ignore[attr-defined]

    def refresh_status(self) -> None:
        self.update_status()
        if self.window.winfo_exists():
            self.window.after(1000, self.refresh_status)

    def update_status(self) -> None:
        """Показывает только состояние, полученное от очереди."""
        text = self.status_text()
        # Tcl/Tk перерисовывает метку даже при записи точно такого же текста.
        # Не трогаем окно, пока очередь действительно не сообщила новое состояние.
        if text != self._shown_status:
            self.status.set(text)
            self._shown_status = text

    def status_text(self) -> str:
        current = self.controller.status
        if current.current_file:
            return f"{current.text}\n{current.current_file.name}"
        return current.text
