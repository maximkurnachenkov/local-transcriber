"""Простое графическое окно приложения."""

from __future__ import annotations

import logging
import os
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from src.settings import load_settings, save_settings
from src.exporters import output_path
from src.transcription import TranscriptionCancelled, gigaam_model_path, prepare_gigaam_model, transcribe_file

class TranscriberApp:
    def __init__(self, root: tk.Tk, initial_file: Path | None = None, open_queue_settings=None) -> None:
        self.root = root
        self.root.title("Локальный транскрибатор")
        self.root.minsize(560, 250)
        self.events: queue.Queue[tuple[str, object]] = queue.Queue()
        self.cancel_requested = threading.Event()
        self.is_running = False
        self.result_file: Path | None = None
        self.open_queue_settings = open_queue_settings
        settings = load_settings()

        self.file_var = tk.StringVar(value=str(initial_file) if initial_file else "")
        self.test_var = tk.BooleanVar(value=bool(settings["test_first_six_minutes"]))
        self.status_var = tk.StringVar(value="Выберите аудиофайл.")

        frame = ttk.Frame(root, padding=16)
        frame.grid(sticky="nsew")
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        frame.columnconfigure(1, weight=1)

        ttk.Label(frame, text="Аудиофайл:").grid(row=0, column=0, sticky="w", pady=(0, 10))
        ttk.Entry(frame, textvariable=self.file_var).grid(row=0, column=1, sticky="ew", padx=8, pady=(0, 10))
        self.choose_button = ttk.Button(frame, text="Выбрать…", command=self.choose_file)
        self.choose_button.grid(row=0, column=2, pady=(0, 10))

        ttk.Label(frame, text="Модель:").grid(row=1, column=0, sticky="w", pady=6)
        ttk.Label(frame, text="GigaAM v3 RNNT (русский язык)").grid(row=1, column=1, columnspan=2, sticky="w", padx=8, pady=6)

        self.test_checkbox = ttk.Checkbutton(
            frame,
            text="Тестовый режим: транскрибировать только первые 6 минут",
            variable=self.test_var,
        )
        self.test_checkbox.grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 0))

        self.progress = ttk.Progressbar(frame, mode="indeterminate")
        self.progress.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(14, 5))
        ttk.Label(frame, textvariable=self.status_var).grid(row=4, column=0, columnspan=3, sticky="w")

        buttons = ttk.Frame(frame)
        buttons.grid(row=5, column=0, columnspan=3, sticky="e", pady=(16, 0))
        self.open_button = ttk.Button(buttons, text="Открыть результат", command=self.open_result, state="disabled")
        self.open_button.grid(row=0, column=0, padx=6)
        self.start_button = ttk.Button(buttons, text="Транскрибировать", command=self.start)
        self.start_button.grid(row=0, column=1, padx=6)
        self.cancel_button = ttk.Button(buttons, text="Отмена", command=self.cancel, state="disabled")
        self.cancel_button.grid(row=0, column=2)
        if self.open_queue_settings:
            ttk.Button(buttons, text="Автоматическая очередь…", command=self.open_queue_settings).grid(row=0, column=3, padx=(6, 0))
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(100, self.consume_events)
        if not gigaam_model_path().is_file():
            self.is_running = True
            self.start_button.configure(state="disabled")
            self.cancel_button.configure(state="normal")
            self.status_var.set("Подготовка первой загрузки модели…")
            self.progress.start(10)
            threading.Thread(target=self._prepare_model, daemon=True).start()

    def _prepare_model(self) -> None:
        try:
            prepare_gigaam_model(self.cancel_requested.is_set, self._progress)
            self.events.put(("model_ready", None))
        except TranscriptionCancelled:
            self.events.put(("model_cancelled", None))
        except Exception as error:
            logging.exception("Initial model download failed")
            self.events.put(("model_error", str(error)))

    def choose_file(self) -> None:
        path = filedialog.askopenfilename(title="Выберите аудио или видео", filetypes=[("Аудио и видео", "*.mp3 *.wav *.m4a *.ogg *.flac *.mp4 *.aac *.wmv"), ("Все файлы", "*.*")])
        if path:
            self.file_var.set(path)

    def start(self) -> None:
        path = Path(self.file_var.get().strip())
        if not path.is_file():
            messagebox.showerror("Нет файла", "Выберите существующий аудио- или видеофайл.")
            return
        result = output_path(path, is_test=self.test_var.get())
        if result.exists() and not messagebox.askyesno("Файл уже существует", f"Перезаписать файл?\n{result.name}"):
            return
        self.is_running = True
        self.result_file = None
        self.cancel_requested.clear()
        self.start_button.configure(state="disabled")
        self.choose_button.configure(state="disabled")
        self.test_checkbox.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.open_button.configure(state="disabled")
        self.progress.start(10)
        self.status_var.set("Подготовка теста первых 6 минут…" if self.test_var.get() else "Подготовка…")
        test_mode = self.test_var.get()
        save_settings({"test_first_six_minutes": test_mode})
        threading.Thread(target=self._run, args=(path, test_mode), daemon=True).start()

    def _run(self, path: Path, test_mode: bool) -> None:
        try:
            result = transcribe_file(path, self.cancel_requested.is_set, self._progress, test_mode)
            self.events.put(("finished", result))
        except TranscriptionCancelled:
            self.events.put(("cancelled", None))
        except Exception as error:  # Сообщение пользователю; подробности пишутся в журнал.
            logging.exception("Transcription failed")
            self.events.put(("error", str(error)))

    def _progress(self, text: str, _fraction: float | None) -> None:
        self.events.put(("progress", text))

    def consume_events(self) -> None:
        try:
            while True:
                event, value = self.events.get_nowait()
                if event == "progress":
                    self.status_var.set(str(value))
                elif event == "model_ready":
                    self.finish()
                    self.status_var.set("Модель скачана. Можно начать расшифровку.")
                elif event == "model_cancelled":
                    self.finish()
                    self.status_var.set("Модель скачается при следующей расшифровке.")
                elif event == "model_error":
                    self.finish()
                    self.status_var.set("Нажмите «Транскрибировать», чтобы повторить загрузку.")
                    messagebox.showerror("Ошибка загрузки модели", str(value))
                elif event == "finished":
                    self.finish()
                    self.result_file = value if isinstance(value, Path) else None
                    self.status_var.set("Расшифровка готова.")
                    self.open_button.configure(state="normal")
                    messagebox.showinfo("Готово", f"Текст сохранён рядом с аудиофайлом.\n{self.result_file}")
                elif event == "cancelled":
                    self.finish()
                    self.status_var.set("Расшифровка отменена.")
                elif event == "error":
                    self.finish()
                    self.status_var.set("Не удалось выполнить расшифровку.")
                    messagebox.showerror("Ошибка", f"Не удалось расшифровать файл.\n\n{value}")
        except queue.Empty:
            pass
        self.root.after(100, self.consume_events)

    def finish(self) -> None:
        self.is_running = False
        self.progress.stop()
        self.start_button.configure(state="normal")
        self.choose_button.configure(state="normal")
        self.test_checkbox.configure(state="normal")
        self.cancel_button.configure(state="disabled")

    def cancel(self) -> None:
        self.cancel_requested.set()
        self.status_var.set("Отмена после текущего фрагмента…")
        self.cancel_button.configure(state="disabled")

    def open_result(self) -> None:
        if self.result_file and self.result_file.exists():
            os.startfile(self.result_file)  # type: ignore[attr-defined]

    def on_close(self) -> None:
        if self.is_running:
            if not messagebox.askyesno("Идёт обработка", "Отменить расшифровку и закрыть окно?"):
                return
            self.cancel()
        self.root.destroy()
