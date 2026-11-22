"""Disk, GPU, CPU — LibreHardwareMonitor first, then NVIDIA."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from typing import Any

import psutil

from backend.skills.libre_hardware import (
    describe_lhm_snapshot,
    get_lhm_cpu_temperature,
    get_lhm_gpu_stats,
    lhm_available,
)


def _default_disk_path() -> str:
    if platform.system() == 'Windows':
        drive = os.environ.get('SystemDrive', 'C:')
        return drive if drive.endswith('\\') else f'{drive}\\'
    return '/'


def get_disk_summary(path: str | None = None) -> dict[str, Any]:
    if path is None:
        path = _default_disk_path()
    usage = psutil.disk_usage(path)
    free_gb = usage.free / (1024**3)
    total_gb = usage.total / (1024**3)
    used_gb = usage.used / (1024**3)
    return {
        'path': path,
        'total_gb': round(total_gb, 1),
        'used_gb': round(used_gb, 1),
        'free_gb': round(free_gb, 1),
        'percent_used': usage.percent,
    }


def describe_disk(path: str | None = None) -> str:
    info = get_disk_summary(path)
    return (
        f"Drive {info['path']}: {info['free_gb']} gigabytes free of {info['total_gb']} "
        f"({info['percent_used']}% used)."
    )


def _nvidia_gpu_stats() -> dict[str, Any] | None:
    if not shutil.which('nvidia-smi'):
        return None
    try:
        raw = subprocess.check_output(
            [
                'nvidia-smi',
                '--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total,power.draw',
                '--format=csv,noheader,nounits',
            ],
            text=True,
            timeout=8,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        ).strip()
        if not raw:
            return None
        line = raw.splitlines()[0]
        parts = [p.strip() for p in line.split(',')]
        if len(parts) < 5:
            return None
        name, temp, util, mem_used, mem_total = parts[:5]
        power = parts[5] if len(parts) > 5 else None

        def _num(value: str):
            try:
                return float(value)
            except (TypeError, ValueError):
                return value

        return {
            'vendor': 'nvidia',
            'name': name,
            'temperature_c': _num(temp),
            'utilization_percent': _num(util),
            'memory_used_mb': _num(mem_used),
            'memory_total_mb': _num(mem_total),
            'power_watts': _num(power) if power else None,
        }
    except (subprocess.SubprocessError, ValueError, OSError):
        return None


def get_gpu_stats() -> dict[str, Any] | None:
    lhm = get_lhm_gpu_stats()
    if lhm:
        nvidia = _nvidia_gpu_stats()
        if nvidia:
            if lhm.get('temperature_c') is None:
                lhm['temperature_c'] = nvidia.get('temperature_c')
            if lhm.get('utilization_percent') is None:
                lhm['utilization_percent'] = nvidia.get('utilization_percent')
            if lhm.get('memory_used_mb') is None:
                lhm['memory_used_mb'] = nvidia.get('memory_used_mb')
                lhm['memory_total_mb'] = nvidia.get('memory_total_mb')
            if lhm.get('name') == 'GPU':
                lhm['name'] = nvidia.get('name', lhm['name'])
        return lhm
    return _nvidia_gpu_stats()


def describe_gpu() -> str:
    stats = get_gpu_stats()
    if stats:
        temp = stats.get('temperature_c')
        util = stats.get('utilization_percent')
        name = stats.get('name', 'GPU')
        mem_used = stats.get('memory_used_mb')
        mem_total = stats.get('memory_total_mb')
        chunks = [f'{name}:']
        if temp is not None:
            chunks.append(f'{temp}°C')
        if util is not None:
            chunks.append(f'{util}% load')
        if mem_used is not None and mem_total is not None:
            chunks.append(f'VRAM {mem_used}/{mem_total} MB')
        return ' '.join(chunks) + '.'

    if lhm_available():
        return describe_lhm_snapshot()
    return (
        'No GPU telemetry. Run LibreHardwareMonitor with Remote Web Server enabled, '
        'or install NVIDIA drivers for nvidia-smi.'
    )


def describe_cpu_temp() -> str:
    temp = get_lhm_cpu_temperature()
    if temp is not None:
        return f'CPU temperature is {temp:.0f} degrees.'
    return 'CPU temperature needs LibreHardwareMonitor with Remote Web Server running.'


def disk_from_command(command: str) -> str | None:
    lowered = command.lower()
    triggers = (
        'disk space',
        'check disk',
        'check storage',
        'storage space',
        'how much space',
        'free space',
        'drive space',
    )
    if not any(t in lowered for t in triggers):
        return None
    return describe_disk()


def gpu_from_command(command: str) -> str | None:
    lowered = command.lower()
    triggers = (
        'gpu temp',
        'gpu temperature',
        'graphics temp',
        'graphics temperature',
        'video card temp',
        'how hot is the gpu',
        'check gpu',
        'gpu status',
        'vram',
    )
    if not any(t in lowered for t in triggers):
        return None
    return describe_gpu()


def cpu_from_command(command: str) -> str | None:
    lowered = command.lower()
    if not any(
        t in lowered
        for t in ('cpu temp', 'cpu temperature', 'processor temp', 'how hot is the cpu')
    ):
        return None
    return describe_cpu_temp()


def system_temps_from_command(command: str) -> str | None:
    lowered = command.lower()
    if not any(
        t in lowered
        for t in ('system temp', 'hardware temp', 'pc temp', 'temperature status', 'system status')
    ):
        return None
    return describe_lhm_snapshot()
