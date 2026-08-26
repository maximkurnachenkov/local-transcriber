"""Защита от одновременного запуска нескольких очередей."""

from __future__ import annotations

import os

_mutex_handle = None
_settings_event_handle = None
MUTEX_NAME = "Local\\LocalTranscriberQueue"
SETTINGS_EVENT_NAME = "Local\\LocalTranscriberQueueOpenSettings"


def acquire_queue_instance() -> bool:
    """Возвращает False, если очередь уже работает у этого пользователя."""
    global _mutex_handle, _settings_event_handle
    if os.name != "nt":
        return True
    import ctypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if not handle:
        return True  # Не мешаем запуску, если Windows не дала создать защиту.
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        kernel32.CloseHandle(handle)
        return False
    _mutex_handle = handle
    # Автоматически сбрасываемое событие: повторный клик по запускателю
    # попросит работающую очередь показать окно настроек.
    _settings_event_handle = kernel32.CreateEventW(None, False, False, SETTINGS_EVENT_NAME)
    return True


def request_queue_settings() -> None:
    """Просит уже работающую очередь показать окно настроек."""
    if os.name != "nt":
        return
    import ctypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    event = kernel32.OpenEventW(2, False, SETTINGS_EVENT_NAME)  # EVENT_MODIFY_STATE
    if event:
        kernel32.SetEvent(event)
        kernel32.CloseHandle(event)


def consume_queue_settings_request() -> bool:
    if os.name != "nt" or not _settings_event_handle:
        return False
    import ctypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    return kernel32.WaitForSingleObject(_settings_event_handle, 0) == 0  # WAIT_OBJECT_0
