"""Optional background GPU/disk alerts while gaming or editing."""

from __future__ import annotations

import threading
import time

from config import GPU_ALERT_CELSIUS, GPU_MONITOR_INTERVAL_SEC, USER_NAME
from backend.skills.hardware import describe_gpu, get_gpu_stats
from backend.voice import speak_text

_stop = threading.Event()
_thread: threading.Thread | None = None


def _loop():
    last_alert = 0.0
    while not _stop.is_set():
        stats = get_gpu_stats()
        if stats and isinstance(stats.get('temperature_c'), (int, float)):
            temp = float(stats['temperature_c'])
            if temp >= GPU_ALERT_CELSIUS and (time.time() - last_alert) > 300:
                speak_text(
                    f'{USER_NAME}, your GPU is at {int(temp)} degrees. '
                    'Consider lowering settings or improving airflow.'
                )
                last_alert = time.time()
        _stop.wait(GPU_MONITOR_INTERVAL_SEC)


def start_gpu_monitor():
    global _thread
    if GPU_MONITOR_INTERVAL_SEC <= 0:
        return
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, name='lisa-gpu-monitor', daemon=True)
    _thread.start()


def stop_gpu_monitor():
    _stop.set()


def monitor_status() -> dict:
    stats = get_gpu_stats()
    return {
        'monitoring': GPU_MONITOR_INTERVAL_SEC > 0 and _thread is not None and _thread.is_alive(),
        'interval_sec': GPU_MONITOR_INTERVAL_SEC,
        'alert_celsius': GPU_ALERT_CELSIUS,
        'gpu': stats,
        'summary': describe_gpu(),
    }
