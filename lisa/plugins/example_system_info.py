"""Example Lisa plugin: a read-only system report tool.

Copy this file to %LOCALAPPDATA%\\Lisa\\skills and set the plugins.install
permission to "allow" in Settings to load it.
"""

from __future__ import annotations

from backend.core.tools import Tool

PLUGIN_ID = 'example_system_info'
VERSION = '1.0.0'
DESCRIPTION = 'Read-only CPU, memory and battery report for Lisa.'
PERMISSIONS = ['apps.control']


def setup(ctx):
    def system_report(section: str = 'summary') -> str:
        import platform

        import psutil

        section = str(section or 'summary').lower()
        memory = psutil.virtual_memory()
        battery = psutil.sensors_battery()
        if section == 'cpu':
            return f'CPU: {psutil.cpu_percent(interval=0.4)}% on {platform.processor() or platform.machine()}.'
        if section == 'memory':
            return f'Memory: {memory.percent}% used ({memory.used / 1024**3:.1f} of {memory.total / 1024**3:.1f} GB).'
        if section == 'battery':
            if battery is None:
                return 'This machine has no battery telemetry.'
            return f'Battery: {battery.percent}% and {"plugged in" if battery.power_plugged else "on battery"}.'
        parts = [
            f'CPU {psutil.cpu_percent(interval=0.3)}%',
            f'RAM {memory.percent}%',
            f'{platform.system()} {platform.release()}',
        ]
        if battery is not None:
            parts.append(f'battery {battery.percent}%')
        return ', '.join(parts) + '.'

    return [
        Tool(
            'system_report',
            'Read CPU, memory, battery or a combined system report.',
            'apps.control',
            system_report,
            {'section': 'summary|cpu|memory|battery'},
        )
    ]
