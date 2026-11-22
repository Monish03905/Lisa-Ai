"""LibreHardwareMonitor — Remote Web Server (port 8085) sensor client."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import requests

from config import LHM_AUTO_START, LHM_EXE_PATH, LHM_URL

_GPU_HINTS = ('gpu', 'graphics', 'nvidia', 'amd', 'radeon', 'intel arc')
_CPU_HINTS = ('cpu', 'processor', 'package')
_TEMP = 'temperature'
_LOAD = 'load'


def lhm_available() -> bool:
    try:
        resp = requests.get(LHM_URL, timeout=2.5)
        return resp.status_code == 200
    except requests.RequestException:
        return False


def ensure_lhm_running() -> bool:
    if lhm_available():
        return True
    if not LHM_AUTO_START or not LHM_EXE_PATH:
        return False
    exe = Path(LHM_EXE_PATH)
    if not exe.is_file():
        return False
    try:
        subprocess.Popen(
            [str(exe)],
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        for _ in range(12):
            if lhm_available():
                return True
            __import__('time').sleep(0.5)
    except OSError:
        pass
    return lhm_available()


def _fetch_tree() -> dict | None:
    try:
        resp = requests.get(LHM_URL, timeout=4)
        resp.raise_for_status()
        return resp.json()
    except (requests.RequestException, ValueError):
        return None


def _walk(node: dict, path: str, out: list[dict[str, Any]]) -> None:
    label = (node.get('Text') or node.get('Name') or '').strip()
    branch = f'{path}/{label}' if path else label
    sensor_type = (node.get('SensorType') or node.get('Type') or '').lower()
    if 'Value' in node and sensor_type:
        raw = node.get('Value')
        try:
            value = float(raw)
        except (TypeError, ValueError):
            value = raw
        out.append(
            {
                'path': branch.lower(),
                'name': label,
                'sensor_type': sensor_type,
                'value': value,
            }
        )
    for child in node.get('Children') or []:
        if isinstance(child, dict):
            _walk(child, branch, out)


def list_sensors() -> list[dict[str, Any]]:
    tree = _fetch_tree()
    if not tree:
        return []
    sensors: list[dict[str, Any]] = []
    _walk(tree, '', sensors)
    return sensors


def _pick_temperature(paths: tuple[str, ...], prefer: tuple[str, ...] = ()) -> float | None:
    sensors = list_sensors()
    candidates: list[tuple[int, float]] = []
    for s in sensors:
        if _TEMP not in s['sensor_type']:
            continue
        path = s['path']
        if not any(h in path for h in paths):
            continue
        if not isinstance(s['value'], (int, float)):
            continue
        score = 0
        for i, key in enumerate(prefer):
            if key in path:
                score += 10 - i
        candidates.append((score, float(s['value'])))
    if not candidates:
        return None
    candidates.sort(key=lambda x: x[0], reverse=True)
    return candidates[0][1]


def _pick_load(paths: tuple[str, ...]) -> float | None:
    sensors = list_sensors()
    for s in sensors:
        if _LOAD not in s['sensor_type']:
            continue
        if any(h in s['path'] for h in paths) and isinstance(s['value'], (int, float)):
            return float(s['value'])
    return None


def get_lhm_gpu_stats() -> dict[str, Any] | None:
    if not lhm_available() and not ensure_lhm_running():
        return None
    temp = _pick_temperature(_GPU_HINTS, prefer=('gpu core', 'graphics core', 'hot spot', 'gpu'))
    load = _pick_load(_GPU_HINTS)
    if temp is None and load is None:
        return None
    name = 'GPU'
    for s in list_sensors():
        p = s['path']
        if any(h in p for h in _GPU_HINTS) and '/' in p:
            name = p.split('/')[1]
            break
    return {
        'vendor': 'libre_hardware_monitor',
        'name': name,
        'temperature_c': temp,
        'utilization_percent': load,
        'source': 'LibreHardwareMonitor',
    }


def get_lhm_cpu_temperature() -> float | None:
    if not lhm_available() and not ensure_lhm_running():
        return None
    return _pick_temperature(_CPU_HINTS, prefer=('cpu package', 'core average', 'cpu'))


def describe_lhm_snapshot() -> str:
    if not lhm_available() and not ensure_lhm_running():
        return (
            'LibreHardwareMonitor is not reachable. Install it, enable '
            'Options → Remote Web Server → Run, or set LHM_EXE_PATH in .env.'
        )
    gpu = get_lhm_gpu_stats()
    cpu_t = get_lhm_cpu_temperature()
    parts: list[str] = []
    if cpu_t is not None:
        parts.append(f'CPU {cpu_t:.0f}°C')
    if gpu and gpu.get('temperature_c') is not None:
        chunk = f"GPU {gpu['temperature_c']:.0f}°C"
        if gpu.get('utilization_percent') is not None:
            chunk += f" at {gpu['utilization_percent']:.0f}% load"
        parts.append(chunk)
    if not parts:
        return 'LibreHardwareMonitor is running but no CPU/GPU temperature sensors were found.'
    return '. '.join(parts) + '.'
