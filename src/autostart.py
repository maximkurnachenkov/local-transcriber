"""Автозапуск очереди только для текущего пользователя Windows."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_VALUE_NAME = "LocalTranscriberQueue"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def startup_command() -> str:
    """Команда, которая запускает именно эту копию программы в режиме очереди."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --queue'
    project = Path(__file__).resolve().parents[1]
    launcher = project / "Запуск очереди при входе Windows.vbs"
    wscript = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "wscript.exe"
    # Run не задаёт рабочую папку. Отдельный VBS-файл делает это сам и запускает
    # pythonw без консольного окна, поэтому команда одинакова после перезагрузки.
    return f'"{wscript}" "{launcher}"'


def set_autostart(enabled: bool) -> None:
    if os.name != "nt":
        return
    import winreg

    # При выключенной галочке вообще не обращаемся к реестру. Это важно для
    # рабочих компьютеров, где запись автозапуска запрещена политикой Windows.
    if not enabled:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
                existing, _ = winreg.QueryValueEx(key, APP_VALUE_NAME)
        except FileNotFoundError:
            return
        if existing != startup_command():
            return
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, APP_VALUE_NAME)
        return

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, APP_VALUE_NAME, 0, winreg.REG_SZ, startup_command())


def is_autostart_enabled() -> bool:
    if os.name != "nt":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, APP_VALUE_NAME)
            return value == startup_command()
    except FileNotFoundError:
        return False
