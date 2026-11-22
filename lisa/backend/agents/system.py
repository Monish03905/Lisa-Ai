"""Desktop control agent."""

from __future__ import annotations

from backend.agents.base import Agent


class SystemAgent(Agent):
    name = 'system'
    label = 'System agent'
    tool_ids = [
        'answer',
        'open_application',
        'close_application',
        'list_windows',
        'window_control',
        'mouse_click',
        'keyboard_type',
        'press_key',
        'hotkey',
        'scroll',
        'screenshot',
        'read_screen',
        'ocr_screen',
        'clipboard_get',
        'clipboard_set',
        'system_stats',
        'disk_usage',
        'gpu_status',
        'volume',
        'brightness',
        'power_action',
        'run_shell',
        'git',
        'open_path',
        'get_time',
        'remember',
        'recall',
        'schedule_reminder',
    ]

    def instructions(self) -> str:
        return (
            'You operate this Windows computer. Prefer existing applications and windows over '
            'launching duplicates. Verify the result after acting (for example take a screenshot '
            'or list windows). Ask for approval before power actions or shell commands. Never try '
            'to bypass a blocked command; report the reason instead.'
        )
