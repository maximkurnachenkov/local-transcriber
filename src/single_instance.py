"""Защита от одновременного запуска нескольких очередей."""

from __future__ import annotations

import os

_mutex_handle = None


def acquire_queue_instance() -> bool:
    """Возвращает False, если очередь уже работает у этого пользователя."""
    global _mutex_handle
    if os.name != "nt":
        return True
    import ctypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = kernel32.CreateMutexW(None, False, "Local\\LocalTranscriberQueue")
    if not handle:
        return True  # Не мешаем запуску, если Windows не дала создать защиту.
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        kernel32.CloseHandle(handle)
        return False
    _mutex_handle = handle
    return True
