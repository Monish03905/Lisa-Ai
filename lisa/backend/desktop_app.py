"""Native Windows desktop UI for Lisa: chat, tasks, dashboard, memory and settings.

No browser frontend and no local web server. All work is delegated to the
shared AssistantContext so the UI, voice loop and scheduler share state.
"""

from __future__ import annotations

import math
import queue
import re
import threading
import time
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, simpledialog, ttk

from config import ADDRESS_TITLE, ASSISTANT_NAME, LISA_VERSION
from backend.voice import personality_names

PALETTES = {
    "dark": {
        "bg": "#07111e",
        "panel": "#0b1c2c",
        "panel2": "#102338",
        "fg": "#e6f0f8",
        "muted": "#8aa4b8",
        "accent": "#8eeaff",
        "accent2": "#38bdf8",
        "user": "#93c5fd",
        "system": "#fbbf24",
        "ok": "#4ade80",
        "danger": "#f87171",
        "code_bg": "#0f2233",
        "select": "#1d4ed8",
    },
    "light": {
        "bg": "#f2f6fa",
        "panel": "#ffffff",
        "panel2": "#e4edf5",
        "fg": "#0b1c2c",
        "muted": "#4b6478",
        "accent": "#0369a1",
        "accent2": "#38bdf8",
        "user": "#1d4ed8",
        "system": "#b45309",
        "ok": "#15803d",
        "danger": "#b91c1c",
        "code_bg": "#e8f1f8",
        "select": "#bfdbfe",
    },
}

MEMORY_KINDS = ("fact", "preference", "project", "note", "person")
TABS = ("Chat", "Tasks", "Dashboard", "Memory", "Security", "Settings")


class LisaWindow:
    def __init__(self, *, tray: bool = True, minimized: bool = False) -> None:
        self.tray = tray
        self.services = None
        self.assistant = None
        self.root = tk.Tk()
        self.root.title(f"{ASSISTANT_NAME} — Desktop Assistant")
        self.root.geometry("1020x740")
        self.root.minsize(780, 580)
        self._ui_queue: queue.Queue = queue.Queue()
        self._chat_busy = False
        self._stream_open = False
        self._stream_start = "1.0"
        self._conv_map: dict[str, int] = {}
        self._theme = "dark"
        self._chrome: list[tuple[tk.Widget, str]] = []
        self._texts: list[tk.Text] = []
        self._entries: list[tk.Entry] = []

        self._build()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        if minimized:
            self.root.iconify()
        self.root.after(0, self._start_services)
        self.root.after(60, self._drain_ui_queue)
        self.root.after(80, self._animate_visualizer)
        self.root.after(5000, self._auto_refresh)

    # ==================================================================
    # BUILD
    # ==================================================================
    def _build(self) -> None:
        self.style = ttk.Style(self.root)
        self.style.theme_use("clam")

        self.header = tk.Frame(self.root, padx=18, pady=12)
        self.header.pack(fill="x")
        self._chrome.append((self.header, "panel"))

        title = tk.Label(self.header, text=ASSISTANT_NAME.upper(), font=("Segoe UI Semibold", 19))
        title.pack(side="left")
        self._chrome.append((title, "accent"))
        version = tk.Label(self.header, text=f"v{LISA_VERSION}", font=("Segoe UI", 9))
        version.pack(side="left", padx=(8, 16), pady=(6, 0))
        self._chrome.append((version, "muted"))

        self.visualizer = tk.Canvas(self.header, width=170, height=36, highlightthickness=0)
        self.visualizer.pack(side="left", padx=(4, 16))
        self._chrome.append((self.visualizer, "panel"))
        self._bars = [
            self.visualizer.create_rectangle(4 + i * 8, 18, 9 + i * 8, 18, outline="", fill="#38bdf8")
            for i in range(20)
        ]

        self.emergency_button = ttk.Button(self.header, text="EMERGENCY STOP", style="Danger.TButton", command=self._emergency)
        self.emergency_button.pack(side="right", padx=(6, 0))
        self.resume_button = ttk.Button(self.header, text="Resume", command=self._resume)
        self.resume_button.pack(side="right", padx=(6, 0))
        self.pause_button = ttk.Button(self.header, text="Pause voice", command=self._toggle_pause)
        self.pause_button.pack(side="right", padx=(6, 0))

        self.status_var = tk.StringVar(value="Starting…")
        self.status_label = tk.Label(self.header, textvariable=self.status_var, font=("Segoe UI", 9), anchor="e")
        self.status_label.pack(side="right", padx=(6, 10), fill="x", expand=True)
        self._chrome.append((self.status_label, "muted"))

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=14, pady=(0, 6))
        self.notebook.bind("<<NotebookTabChanged>>", lambda _e: self._on_tab_changed())

        self.chat_tab = ttk.Frame(self.notebook)
        self.tasks_tab = ttk.Frame(self.notebook)
        self.dash_tab = ttk.Frame(self.notebook)
        self.memory_tab = ttk.Frame(self.notebook)
        self.security_tab = ttk.Frame(self.notebook)
        self.settings_tab = ttk.Frame(self.notebook)
        for tab, name in zip(
            (self.chat_tab, self.tasks_tab, self.dash_tab, self.memory_tab, self.security_tab, self.settings_tab),
            TABS,
        ):
            self.notebook.add(tab, text=name)

        self._build_chat()
        self._build_tasks()
        self._build_dashboard()
        self._build_memory()
        self._build_security()
        self._build_settings()

        footer = tk.Frame(self.root, padx=16, pady=6)
        footer.pack(fill="x")
        self._chrome.append((footer, "bg"))
        footer_label = tk.Label(
            footer,
            text=f"Say ‘Hey {ASSISTANT_NAME}’ · Ctrl+Shift+Space dictates into the focused app · Emergency stop halts tasks and tools.",
            font=("Segoe UI", 8),
        )
        footer_label.pack(anchor="w")
        self._chrome.append((footer_label, "muted"))

        self._apply_theme(self._theme, save=False)

    # ------------------------------------------------------------------
    # Chat tab
    # ------------------------------------------------------------------
    def _build_chat(self) -> None:
        top = ttk.Frame(self.chat_tab, padding=(10, 10, 10, 4))
        top.pack(fill="x")
        ttk.Label(top, text="Conversation").pack(side="left")
        self.conv_box = ttk.Combobox(top, width=38, state="readonly")
        self.conv_box.pack(side="left", padx=(6, 4))
        ttk.Button(top, text="Load", command=self._load_selected_conversation).pack(side="left", padx=2)
        ttk.Button(top, text="New chat", command=self._new_conversation).pack(side="left", padx=2)
        self.chat_search = tk.Entry(top, width=18, relief="flat")
        self.chat_search.pack(side="right", padx=(4, 0))
        self.chat_search.bind("<KeyRelease>", lambda _e: self._refresh_conversations())
        ttk.Label(top, text="Search chats").pack(side="right")
        self._entries.append(self.chat_search)

        body = ttk.Frame(self.chat_tab, padding=(10, 0))
        body.pack(fill="both", expand=True)
        self.log = tk.Text(body, state="disabled", wrap="word", relief="flat", padx=16, pady=14,
                           font=("Segoe UI", 11), spacing1=3, spacing3=8, height=10)
        self._texts.append(self.log)
        scroll = ttk.Scrollbar(body, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        self.log.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        composer = ttk.Frame(self.chat_tab, padding=10)
        composer.pack(fill="x")
        self.entry = tk.Entry(composer, font=("Segoe UI", 11), relief="flat")
        self.entry.pack(side="left", fill="x", expand=True, ipady=10, padx=(0, 8))
        self.entry.bind("<Return>", lambda _e: self.submit())
        self._entries.append(self.entry)
        ttk.Button(composer, text="Attach file", command=self._attach_file).pack(side="right", padx=(6, 0))
        ttk.Button(composer, text="Send", style="Accent.TButton", command=self.submit).pack(side="right")

    # ------------------------------------------------------------------
    # Tasks tab
    # ------------------------------------------------------------------
    def _build_tasks(self) -> None:
        top = ttk.Frame(self.tasks_tab, padding=(10, 10, 10, 4))
        top.pack(fill="x")
        self.task_entry = tk.Entry(top, width=52, relief="flat")
        self.task_entry.pack(side="left", fill="x", expand=True, ipady=7, padx=(0, 6))
        self.task_entry.bind("<Return>", lambda _e: self._start_background_task())
        self._entries.append(self.task_entry)
        ttk.Button(top, text="Run in background", command=self._start_background_task).pack(side="left")
        ttk.Button(top, text="Cancel selected", command=self._cancel_task).pack(side="left", padx=4)
        ttk.Button(top, text="Refresh", command=self._refresh_tasks).pack(side="left")

        panes = ttk.Panedwindow(self.tasks_tab, orient="vertical")
        panes.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        tree_frame = ttk.Frame(panes)
        self.task_tree = ttk.Treeview(tree_frame, columns=("id", "status", "goal"), show="headings", height=9)
        for column, label, width in (("id", "ID", 50), ("status", "Status", 100), ("goal", "Goal", 640)):
            self.task_tree.heading(column, text=label)
            self.task_tree.column(column, width=width, anchor="w", stretch=column == "goal")
        tree_scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.task_tree.yview)
        self.task_tree.configure(yscrollcommand=tree_scroll.set)
        self.task_tree.pack(side="left", fill="both", expand=True)
        tree_scroll.pack(side="right", fill="y")
        self.task_tree.bind("<<TreeviewSelect>>", lambda _e: self._task_details())
        panes.add(tree_frame, weight=3)

        detail_frame = ttk.Frame(panes)
        self.task_detail = tk.Text(detail_frame, wrap="word", relief="flat", height=9, padx=10, pady=8,
                                   font=("Consolas", 9))
        self._texts.append(self.task_detail)
        detail_scroll = ttk.Scrollbar(detail_frame, orient="vertical", command=self.task_detail.yview)
        self.task_detail.configure(yscrollcommand=detail_scroll.set)
        self.task_detail.pack(side="left", fill="both", expand=True)
        detail_scroll.pack(side="right", fill="y")
        panes.add(detail_frame, weight=2)

    # ------------------------------------------------------------------
    # Dashboard tab
    # ------------------------------------------------------------------
    def _build_dashboard(self) -> None:
        top = ttk.Frame(self.dash_tab, padding=(10, 10, 10, 4))
        top.pack(fill="x")
        ttk.Button(top, text="Refresh", command=self._refresh_dashboard).pack(side="left")
        ttk.Button(top, text="Daily briefing", command=lambda: self._run("daily briefing")).pack(side="left", padx=6)
        ttk.Button(top, text="List tasks", command=lambda: self._run("list tasks")).pack(side="left")
        ttk.Button(top, text="List schedules", command=lambda: self._run("list schedules")).pack(side="left", padx=6)
        body = ttk.Frame(self.dash_tab, padding=(10, 0, 10, 10))
        body.pack(fill="both", expand=True)
        self.dash_text = tk.Text(body, wrap="word", relief="flat", padx=16, pady=12, font=("Consolas", 10))
        self._texts.append(self.dash_text)
        scroll = ttk.Scrollbar(body, orient="vertical", command=self.dash_text.yview)
        self.dash_text.configure(yscrollcommand=scroll.set)
        self.dash_text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.dash_text.tag_configure("head", font=("Segoe UI Semibold", 11))
        self.dash_text.tag_configure("ok", foreground=PALETTES["dark"]["ok"])
        self.dash_text.tag_configure("off", foreground=PALETTES["dark"]["danger"])
        self.dash_text.tag_configure("muted", foreground=PALETTES["dark"]["muted"])

    # ------------------------------------------------------------------
    # Memory tab
    # ------------------------------------------------------------------
    def _build_memory(self) -> None:
        top = ttk.Frame(self.memory_tab, padding=(10, 10, 10, 4))
        top.pack(fill="x")
        self.memory_kind = ttk.Combobox(top, values=MEMORY_KINDS, width=10, state="readonly")
        self.memory_kind.set("fact")
        self.memory_kind.pack(side="left")
        self.memory_entry = tk.Entry(top, relief="flat")
        self.memory_entry.pack(side="left", fill="x", expand=True, ipady=7, padx=6)
        self.memory_entry.bind("<Return>", lambda _e: self._add_memory())
        self._entries.append(self.memory_entry)
        ttk.Button(top, text="Remember", command=self._add_memory).pack(side="left")
        self.memory_search = tk.Entry(top, width=18, relief="flat")
        self.memory_search.pack(side="left", padx=(8, 4))
        self.memory_search.bind("<Return>", lambda _e: self._search_memories())
        self._entries.append(self.memory_search)
        ttk.Button(top, text="Search", command=self._search_memories).pack(side="left")
        ttk.Button(top, text="All", command=self._refresh_memories).pack(side="left", padx=4)
        ttk.Button(top, text="Edit", command=self._edit_memory).pack(side="left")
        ttk.Button(top, text="Delete", command=self._delete_memory).pack(side="left", padx=4)

        frame = ttk.Frame(self.memory_tab, padding=(10, 0, 10, 10))
        frame.pack(fill="both", expand=True)
        self.memory_tree = ttk.Treeview(frame, columns=("id", "kind", "importance", "content"), show="headings")
        for column, label, width in (("id", "ID", 50), ("kind", "Kind", 90), ("importance", "Weight", 70), ("content", "Memory", 720)):
            self.memory_tree.heading(column, text=label)
            self.memory_tree.column(column, width=width, anchor="w", stretch=column == "content")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.memory_tree.yview)
        self.memory_tree.configure(yscrollcommand=scroll.set)
        self.memory_tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

    # ------------------------------------------------------------------
    # Security tab
    # ------------------------------------------------------------------
    def _build_security(self) -> None:
        outer = ttk.Frame(self.security_tab, padding=12)
        outer.pack(fill="both", expand=True)

        owner = ttk.LabelFrame(outer, text="Owner identity", padding=10)
        owner.pack(fill="x")
        self.owner_var = tk.StringVar(value="Owner status: starting…")
        ttk.Label(owner, textvariable=self.owner_var, style="Muted.TLabel", justify="left").grid(
            row=0, column=0, columnspan=6, sticky="w"
        )
        ttk.Button(owner, text="Enroll my voice", command=self._security_enroll).grid(row=1, column=0, pady=(8, 0))
        ttk.Button(owner, text="Lock owner", command=self._security_lock).grid(row=1, column=1, padx=6, pady=(8, 0))
        ttk.Label(owner, text="PIN").grid(row=1, column=2, padx=(18, 4), pady=(8, 0))
        self.pin_entry = tk.Entry(owner, width=12, show="•", relief="flat")
        self.pin_entry.grid(row=1, column=3, pady=(8, 0))
        self._entries.append(self.pin_entry)
        ttk.Button(owner, text="Unlock", command=self._security_unlock).grid(row=1, column=4, padx=6, pady=(8, 0))
        ttk.Button(owner, text="Set PIN", command=self._security_set_pin).grid(row=1, column=5, pady=(8, 0))
        ttk.Label(
            owner,
            text="Voice verification is a convenience biometric, not proof against recordings; replay checks are heuristic.",
            style="Muted.TLabel",
        ).grid(row=2, column=0, columnspan=6, sticky="w", pady=(8, 0))

        risk = ttk.LabelFrame(outer, text="Authorization gateway (risk tiers)", padding=10)
        risk.pack(fill="x", pady=10)
        self.risk_text = tk.Text(risk, wrap="word", relief="flat", height=8, font=("Consolas", 9))
        self._texts.append(self.risk_text)
        self.risk_text.pack(fill="both", expand=True)

        audit = ttk.LabelFrame(outer, text="Recent security events", padding=10)
        audit.pack(fill="both", expand=True)
        self.security_text = tk.Text(audit, wrap="word", relief="flat", height=8, font=("Consolas", 9))
        self._texts.append(self.security_text)
        self.security_text.pack(fill="both", expand=True)
        ttk.Button(audit, text="Refresh", command=self._refresh_security).pack(anchor="e", pady=(6, 0))

    # ------------------------------------------------------------------
    # Settings tab
    # ------------------------------------------------------------------
    def _build_settings(self) -> None:
        outer = ttk.Frame(self.settings_tab, padding=12)
        outer.pack(fill="both", expand=True)

        voice = ttk.LabelFrame(outer, text="Voice & appearance", padding=10)
        voice.pack(fill="x")
        ttk.Label(voice, text="Personality").grid(row=0, column=0, sticky="w")
        self.personality_box = ttk.Combobox(voice, values=personality_names(), width=16, state="readonly")
        self.personality_box.grid(row=0, column=1, sticky="w", padx=8)
        self.personality_box.bind("<<ComboboxSelected>>", lambda _e: self._set_personality())
        ttk.Button(voice, text="Voice test", command=self._voice_test).grid(row=0, column=2, padx=6)
        ttk.Label(voice, text="Theme").grid(row=0, column=3, sticky="e", padx=(24, 0))
        self.theme_box = ttk.Combobox(voice, values=("dark", "light"), width=8, state="readonly")
        self.theme_box.set(self._theme)
        self.theme_box.grid(row=0, column=4, sticky="w", padx=8)
        self.theme_box.bind("<<ComboboxSelected>>", lambda _e: self._apply_theme(self.theme_box.get()))
        self.speak_replies = tk.BooleanVar(value=False)
        ttk.Checkbutton(voice, text="Speak chat replies aloud", variable=self.speak_replies,
                        command=self._save_speak_pref).grid(row=0, column=5, padx=(24, 0), sticky="w")
        self.voice_label = ttk.Label(voice, text="Voice engine: starting…", style="Muted.TLabel")
        self.voice_label.grid(row=1, column=0, columnspan=6, sticky="w", pady=(8, 0))

        perms = ttk.LabelFrame(outer, text="Permissions (allow / ask / deny — saved to data/policy.json)", padding=10)
        perms.pack(fill="x", pady=10)
        self.permission_boxes: dict[str, ttk.Combobox] = {}
        self._perms_frame = perms

        plugins = ttk.LabelFrame(outer, text="Plugins", padding=10)
        plugins.pack(fill="both", expand=True)
        self.plugin_text = tk.Text(plugins, wrap="word", relief="flat", height=6, font=("Consolas", 9))
        self._texts.append(self.plugin_text)
        self.plugin_text.pack(fill="both", expand=True)
        ttk.Button(plugins, text="Refresh", command=self._refresh_settings).pack(anchor="e", pady=(6, 0))

    # ==================================================================
    # THEME
    # ==================================================================
    def _c(self, role: str) -> str:
        return PALETTES[self._theme][role]

    def _apply_theme(self, name: str, *, save: bool = True) -> None:
        if name not in PALETTES:
            name = "dark"
        self._theme = name
        c = PALETTES[name]
        self.root.configure(bg=c["bg"])
        for widget, role in self._chrome:
            try:
                widget.configure(bg=c[role])
                if role == "accent" and isinstance(widget, tk.Label) and widget is self.status_label:
                    widget.configure(fg=c["muted"])
                elif role in ("accent", "muted"):
                    widget.configure(fg=c[role])
            except tk.TclError:
                pass
        for text in self._texts:
            try:
                text.configure(bg=c["panel"], fg=c["fg"], insertbackground=c["fg"],
                               selectbackground=c["select"])
            except tk.TclError:
                pass
        for entry in self._entries:
            try:
                entry.configure(bg=c["panel2"], fg=c["fg"], insertbackground=c["fg"])
            except tk.TclError:
                pass

        self.style.configure("TFrame", background=c["bg"])
        self.style.configure("TLabel", background=c["bg"], foreground=c["fg"])
        self.style.configure("Muted.TLabel", background=c["bg"], foreground=c["muted"])
        self.style.configure("TNotebook", background=c["bg"], borderwidth=0)
        self.style.configure("TNotebook.Tab", background=c["panel"], foreground=c["muted"], padding=(16, 8))
        self.style.map("TNotebook.Tab", background=[("selected", c["panel2"])], foreground=[("selected", c["accent"])])
        self.style.configure("TButton", font=("Segoe UI", 9), padding=(10, 6))
        self.style.configure("Accent.TButton", background=c["accent2"], foreground="#03111d")
        self.style.map("Accent.TButton", background=[("active", c["accent"])])
        self.style.configure("Danger.TButton", background=c["danger"], foreground="#1a0505")
        self.style.configure("TLabelframe", background=c["bg"], foreground=c["muted"])
        self.style.configure("TLabelframe.Label", background=c["bg"], foreground=c["accent"])
        self.style.configure("Treeview", background=c["panel"], fieldbackground=c["panel"],
                             foreground=c["fg"], rowheight=24, borderwidth=0)
        self.style.configure("Treeview.Heading", background=c["panel2"], foreground=c["accent"])
        self.style.map("Treeview", background=[("selected", c["select"])],
                       foreground=[("selected", c["fg"])])
        self.style.configure("TCombobox", fieldbackground=c["panel2"], foreground=c["fg"])
        self.style.configure("TCheckbutton", background=c["bg"], foreground=c["fg"])
        self.style.configure("TPanedwindow", background=c["bg"])

        self.log.tag_configure("speaker", foreground=c["accent"], font=("Segoe UI Semibold", 10))
        self.log.tag_configure("user", foreground=c["user"])
        self.log.tag_configure("lisa", foreground=c["fg"])
        self.log.tag_configure("system", foreground=c["system"], font=("Segoe UI", 9, "italic"))
        self.log.tag_configure("code", foreground=c["accent"], background=c["code_bg"], font=("Consolas", 9))
        self.task_detail.tag_configure("head", foreground=c["accent"], font=("Segoe UI Semibold", 10))
        self.dash_text.tag_configure("head", foreground=c["accent"])
        self.dash_text.tag_configure("ok", foreground=c["ok"])
        self.dash_text.tag_configure("off", foreground=c["danger"])
        self.dash_text.tag_configure("muted", foreground=c["muted"])

        if save and self.services is not None:
            self.services.set_preference("ui.theme", name)

    # ==================================================================
    # STARTUP
    # ==================================================================
    def _post(self, kind: str, payload=None) -> None:
        self._ui_queue.put((kind, payload))

    def _start_services(self) -> None:
        def boot():
            try:
                from backend.integrated_app import prepare_desktop_services

                prepare_desktop_services(tray=self.tray)
                from backend.core.services import AssistantContext
                from backend.assistant import LisaAssistant

                services = AssistantContext()
                assistant = LisaAssistant(
                    on_message=lambda speaker, message: self._post("append", (speaker, message)),
                    on_status=lambda status: self._post("status", status),
                    services=services,
                )
                services.approval_handler = self._approve_tool
                services.task_event_handler = lambda event: self._post("task", event)
                services.schedule_handler = self._schedule_fired
                services.stop_handler = lambda reason: self._post("status", f"Emergency stop: {reason}")
                self._post("ready", (services, assistant))
                assistant.run()
            except Exception as exc:
                self._post("error", f"Startup failed: {exc}")

        threading.Thread(target=boot, name="lisa-boot", daemon=True).start()

    def _on_ready(self, services, assistant) -> None:
        self.services = services
        self.assistant = assistant
        prefs = services.memory.preferences()
        self._theme = prefs.get("ui.theme", "dark") if prefs.get("ui.theme") in PALETTES else "dark"
        self.theme_box.set(self._theme)
        self._apply_theme(self._theme, save=False)
        personality = prefs.get("voice.personality", assistant.speech.personality)
        self.personality_box.set(personality)
        assistant.speech.set_personality(personality)
        self.speak_replies.set(prefs.get("ui.speak_replies", "0") == "1")
        self.voice_label.configure(text=f"Voice engine: {assistant.speech.describe()}")
        self._build_permission_rows()
        self._refresh_conversations()
        self._refresh_tasks()
        self._refresh_memories()
        self._refresh_settings()
        self._refresh_dashboard()
        self._refresh_security()
        self._append_system(
            f"Connected. {len(services.tools.all())} tools, {len(services.agents.names())} agents, "
            f"{len(services.plugins.list())} plugins. Say ‘Hey {ASSISTANT_NAME}’ or type below."
        )

    def _drain_ui_queue(self) -> None:
        try:
            while True:
                kind, payload = self._ui_queue.get_nowait()
                if kind == "status":
                    self.status_var.set(payload)
                elif kind == "append":
                    speaker, message = payload
                    self._append(speaker, message)
                elif kind == "stream":
                    self._stream(payload)
                elif kind == "final":
                    self._finalize(payload)
                elif kind == "idle":
                    self._chat_busy = False
                    self._refresh_conversations()
                elif kind == "confirm":
                    title, message, event, answer = payload
                    answer["yes"] = messagebox.askyesno(title, message, parent=self.root)
                    event.set()
                elif kind == "approve":
                    tool, args, event, answer = payload
                    description = getattr(tool, "description", None) or getattr(tool, "id", "action")
                    detail = f"{description}\n\nArguments: {args}\n\nContinue?"
                    answer["yes"] = messagebox.askyesno("Approve action", detail, parent=self.root)
                    event.set()
                elif kind == "ready":
                    self._on_ready(*payload)
                elif kind == "task":
                    self._on_task_event(payload)
                elif kind == "schedule":
                    self._append_system(payload)
                    if self.assistant is not None:
                        self.assistant.speech.speak(payload)
                elif kind == "dashboard":
                    self._show_dashboard(payload)
                elif kind == "error":
                    self.status_var.set(payload)
                    self._append_system(payload)
        except queue.Empty:
            pass
        if self.root.winfo_exists():
            self.root.after(60, self._drain_ui_queue)

    # ==================================================================
    # CHAT
    # ==================================================================
    def _append(self, speaker: str, message: str) -> None:
        self.log.configure(state="normal")
        tag = "user" if speaker == ADDRESS_TITLE else "lisa"
        self.log.insert("end", f"{speaker} · {datetime.now().strftime('%H:%M')}\n", "speaker")
        self._insert_markdown(message, tag)
        self.log.insert("end", "\n\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _append_system(self, message: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", f"— {message} —\n\n", "system")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _insert_markdown(self, text: str, tag: str) -> None:
        text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", str(text or ""))
        parts = re.split(r"(```[^\n]*\n.*?```)", text, flags=re.DOTALL)
        for part in parts:
            if not part:
                continue
            if part.startswith("```"):
                body = re.sub(r"^```[^\n]*\n?", "", part)
                body = re.sub(r"```\s*$", "", body).rstrip()
                self.log.insert("end", body + "\n", "code")
            else:
                self.log.insert("end", part, tag)

    def submit(self) -> None:
        text = self.entry.get().strip()
        if not text:
            return
        if self.services is None:
            self._append_system("Still starting — try again in a moment.")
            return
        self.entry.delete(0, "end")
        self._append(ADDRESS_TITLE, text)
        self._run(text)

    def _run(self, text: str) -> None:
        if self.services is None:
            return
        if self._chat_busy:
            self._append_system("One request at a time — wait for the current one to finish.")
            return
        self._chat_busy = True
        self._stream_open = False
        speak_reply = bool(self.speak_replies.get())

        def worker():
            from backend.commands import process_command

            try:
                result = process_command(text, use_ai=True, services=self.services, stream_cb=self._stream_token)
                if result.get("action") == "confirmation_required":
                    if self._ask_yes_no("Confirm system action", result.get("response", "") + "\n\nContinue?"):
                        result = process_command(text, use_ai=True, confirm_destructive=True,
                                                 services=self.services, stream_cb=self._stream_token)
                    else:
                        result = {"response": "Cancelled."}
                response = result.get("response", "Done.")
                self._post("final", response)
                if speak_reply and self.assistant is not None:
                    self.assistant.speech.speak(response)
            except Exception as exc:
                self._post("final", f"I couldn't complete that: {exc}")
            finally:
                self._post("idle")

        threading.Thread(target=worker, name="lisa-chat", daemon=True).start()

    def _stream_token(self, token: str) -> None:
        self._post("stream", token)

    def _stream(self, token: str) -> None:
        self.log.configure(state="normal")
        if not self._stream_open:
            self.log.insert("end", f"{ASSISTANT_NAME} · {datetime.now().strftime('%H:%M')}\n", "speaker")
            self._stream_start = self.log.index("end-1c")
            self._stream_open = True
        self.log.insert("end", token, "lisa")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _finalize(self, response: str) -> None:
        if self._stream_open:
            self.log.configure(state="normal")
            self.log.delete(self._stream_start, "end-1c")
            self._insert_markdown(response, "lisa")
            self.log.insert("end", "\n\n")
            self.log.see("end")
            self.log.configure(state="disabled")
            self._stream_open = False
        else:
            self._append(ASSISTANT_NAME, response)

    def _ask_yes_no(self, title: str, message: str) -> bool:
        event = threading.Event()
        answer = {"yes": False}
        self._post("confirm", (title, message, event, answer))
        event.wait(timeout=120)
        return bool(answer["yes"])

    def _approve_tool(self, tool, args) -> bool:
        event = threading.Event()
        answer = {"yes": False}
        self._post("approve", (tool, args, event, answer))
        event.wait(timeout=120)
        return bool(answer["yes"])

    def _schedule_fired(self, text: str) -> None:
        self._post("schedule", text)

    def _attach_file(self) -> None:
        path = filedialog.askopenfilename(parent=self.root, title="Attach a file for Lisa to read")
        if not path:
            return
        self._append_system(f"Reading {path}")
        self._run(f"summarize file {path}")

    # ==================================================================
    # CONVERSATIONS
    # ==================================================================
    def _refresh_conversations(self) -> None:
        if self.services is None:
            return
        needle = self.chat_search.get().strip().lower()
        mapping: dict[str, int] = {}
        for row in self.services.conversations(limit=100):
            label = f"#{row['id']} {row['title']}"[:60]
            if needle and needle not in label.lower():
                continue
            mapping[label] = int(row["id"])
        self._conv_map = mapping
        self.conv_box["values"] = list(mapping)
        for label, conv_id in mapping.items():
            if conv_id == self.services.conversation_id:
                self.conv_box.set(label)
                break

    def _load_selected_conversation(self) -> None:
        if self.services is None:
            return
        label = self.conv_box.get()
        conv_id = self._conv_map.get(label)
        if conv_id is None:
            return
        self.services.use_conversation(conv_id)
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        for message in self.services.store.messages(conv_id, limit=100):
            speaker = ADDRESS_TITLE if message["role"] == "user" else ASSISTANT_NAME
            self._append(speaker, message["content"])
        self._append_system(f"Loaded conversation #{conv_id}")

    def _new_conversation(self) -> None:
        if self.services is None:
            return
        self.services.new_conversation()
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self._append_system("New conversation started.")
        self._refresh_conversations()

    # ==================================================================
    # TASKS
    # ==================================================================
    def _refresh_tasks(self) -> None:
        if self.services is None:
            return
        selected = self.task_tree.selection()
        self.task_tree.delete(*self.task_tree.get_children())
        for row in self.services.task_rows(limit=40):
            status = str(row.get("status", ""))
            self.task_tree.insert("", "end", iid=str(row["id"]),
                                  values=(row["id"], status, str(row.get("goal", ""))[:160]))
        if selected:
            try:
                self.task_tree.selection_set(selected[0])
            except tk.TclError:
                pass

    def _task_details(self) -> None:
        if self.services is None:
            return
        selection = self.task_tree.selection()
        if not selection:
            return
        task_id = int(selection[0])
        task = self.services.store.get_task(task_id)
        self.task_detail.configure(state="normal")
        self.task_detail.delete("1.0", "end")
        if task is None:
            self.task_detail.insert("end", "Task not found.")
        else:
            self.task_detail.insert("end", f"Task #{task_id}: {task.get('status', '')}\n\n", "head")
            self.task_detail.insert("end", f"Goal: {task.get('goal', '')}\n\n")
            for step in self.services.store.steps_for(task_id):
                self.task_detail.insert(
                    "end",
                    f"{step.get('idx', 0) + 1}. [{step.get('status', '')}] {step.get('description', '')}"
                    f"  ({step.get('tool', '')})\n",
                )
                if step.get("output"):
                    self.task_detail.insert("end", f"   {str(step['output'])[:600]}\n")
                if step.get("error"):
                    self.task_detail.insert("end", f"   error: {step['error']}\n")
            if task.get("result"):
                self.task_detail.insert("end", f"\nResult:\n{task['result'][:4000]}\n")
            if task.get("error"):
                self.task_detail.insert("end", f"\nError: {task['error']}\n")
        self.task_detail.configure(state="disabled")

    def _start_background_task(self) -> None:
        text = self.task_entry.get().strip()
        if not text or self.services is None:
            return
        self.task_entry.delete(0, "end")
        task_id = self.services.submit_task(text)
        self._append_system(f"Started background task #{task_id}: {text}")
        self._refresh_tasks()

    def _cancel_task(self) -> None:
        if self.services is None:
            return
        selection = self.task_tree.selection()
        if not selection:
            return
        task_id = int(selection[0])
        if self.services.tasks.cancel(task_id):
            self._append_system(f"Cancelled task #{task_id}.")
        else:
            self._append_system(f"Task #{task_id} is not running.")
        self._refresh_tasks()

    def _on_task_event(self, event: dict) -> None:
        kind = event.get("event") or "task"
        task_id = event.get("task_id", "")
        if kind == "plan":
            detail = f"{len(event.get('steps', []))} steps planned"
        elif kind == "step_start":
            detail = f"step {int(event.get('index', 0)) + 1}: {event.get('tool', '')}"
        elif kind == "step_done":
            detail = f"step {int(event.get('index', 0)) + 1} finished: {event.get('tool', '')}"
            if event.get("error"):
                detail += f" (error: {event['error']})"
        elif kind == "blocked":
            detail = f"blocked {event.get('tool', '')}: {event.get('reason', '')}"
        elif kind == "done":
            detail = "failed" if event.get("failed") else "done"
        else:
            detail = str(event.get("text") or event.get("reason") or "")[:160]
        self._append_system(f"Task {task_id} · {kind} · {detail}".strip())
        if self.notebook.tab(self.notebook.select(), "text") == "Tasks":
            self._refresh_tasks()

    # ==================================================================
    # DASHBOARD
    # ==================================================================
    def _refresh_dashboard(self) -> None:
        if self.services is None:
            return

        def worker():
            try:
                self._post("dashboard", self._dashboard_report())
            except Exception as exc:
                self._post("dashboard", f"Dashboard unavailable: {exc}")

        threading.Thread(target=worker, name="lisa-dashboard", daemon=True).start()

    def _dashboard_report(self) -> str:
        status = self.services.status()
        usage = status.get("usage", {})
        today = usage.get("today", {})
        total = usage.get("total", {})
        lines = [f"Lisa {status.get('version')} — conversation #{status.get('conversation_id')}", ""]
        lines.append("Providers")
        for provider in status.get("providers", []):
            state = "OK " if provider.get("available") else "off"
            lines.append(f"  [{state}] {provider.get('id', ''):<10} {provider.get('model', '')}")
        lines += [
            "",
            f"Memories: {status.get('memories', 0)}   Running tasks: {status.get('tasks_running', 0)}"
            f"   Pending schedules: {status.get('schedules_pending', 0)}",
            f"Usage today: {today.get('calls', 0)} calls, "
            f"{int(today.get('prompt_tokens', 0)) + int(today.get('completion_tokens', 0))} tokens, "
            f"${float(today.get('cost_usd', 0.0)):.4f}",
            f"Usage total: {total.get('calls', 0)} calls, "
            f"{int(total.get('prompt_tokens', 0)) + int(total.get('completion_tokens', 0))} tokens, "
            f"${float(total.get('cost_usd', 0.0)):.4f}",
        ]
        emergency = status.get("emergency", {})
        lines.append(f"Emergency stop: {'ACTIVE' if emergency.get('active') else 'off'}")
        owner = status.get("owner", {})
        devices = status.get("devices", {})
        factory = status.get("factory", {})
        improve = status.get("self_improve", {})
        owner_state = "enrolled" if owner.get("enrolled") else "not enrolled"
        if owner.get("session_active"):
            owner_state += ", session active"
        if owner.get("locked"):
            owner_state += ", locked"
        lines += [
            "",
            f"Owner: {owner_state}   Devices paired: {len(devices.get('devices') or [])}"
            f"   Sandboxes: {factory.get('workspaces', 0)}   Self branches: {improve.get('branches', 0)}",
        ]
        lines += ["", "Permissions"]
        for permission, level in sorted(status.get("policy", {}).items()):
            lines.append(f"  {permission:<18} {level}")
        lines += ["", "Plugins", (status.get("plugin_notes") or "No plugins loaded.").strip(), "", "Recent audit"]
        for record in self.services.audit_rows(limit=12):
            stamp = datetime.fromtimestamp(record.get("ts", time.time())).strftime("%H:%M:%S")
            event = record.get("event", "?")
            extra = {k: v for k, v in record.items() if k not in ("ts", "event")}
            lines.append(f"  {stamp} {event} {extra if extra else ''}")
        return "\n".join(lines)

    def _show_dashboard(self, report: str) -> None:
        self.dash_text.configure(state="normal")
        self.dash_text.delete("1.0", "end")
        for line in report.splitlines():
            tag = ""
            if line and not line.startswith("  ") and not line.startswith("$") and ":" not in line[:14]:
                tag = "head"
            elif "[OK ]" in line:
                tag = "ok"
            elif "[off]" in line:
                tag = "off"
            self.dash_text.insert("end", line + "\n", tag)
        self.dash_text.configure(state="disabled")

    # ==================================================================
    # MEMORY
    # ==================================================================
    def _refresh_memories(self) -> None:
        if self.services is None:
            return
        rows = self.services.memory.list_memories(limit=500)
        self._fill_memory_tree(rows)

    def _fill_memory_tree(self, rows: list[dict]) -> None:
        self.memory_tree.delete(*self.memory_tree.get_children())
        for row in rows:
            self.memory_tree.insert(
                "", "end", iid=str(row["id"]),
                values=(row["id"], row.get("kind", ""), f"{float(row.get('importance', 0)):.2f}",
                        str(row.get("content", ""))[:300]),
            )

    def _search_memories(self) -> None:
        query = self.memory_search.get().strip()
        if not query or self.services is None:
            self._refresh_memories()
            return
        self._fill_memory_tree(self.services.memory.search(query, limit=30))

    def _add_memory(self) -> None:
        content = self.memory_entry.get().strip()
        if not content or self.services is None:
            return
        kind = self.memory_kind.get() or "fact"
        try:
            result = self.services.memory.remember(content, kind=kind)
        except ValueError as exc:
            self._append_system(str(exc))
            return
        self.memory_entry.delete(0, "end")
        self.services.audit.log("memory.add", kind=kind)
        self._append_system(result.get("message", "Remembered."))
        self._refresh_memories()

    def _selected_memory_id(self) -> int | None:
        selection = self.memory_tree.selection()
        return int(selection[0]) if selection else None

    def _edit_memory(self) -> None:
        memory_id = self._selected_memory_id()
        if memory_id is None or self.services is None:
            return
        current = self.services.memory.store.get_memory(memory_id)
        if current is None:
            return
        new_text = simpledialog.askstring(
            "Edit memory", "Memory content:", initialvalue=current["content"], parent=self.root,
        )
        if not new_text:
            return
        try:
            self.services.memory.edit(memory_id, content=new_text)
        except ValueError as exc:
            self._append_system(str(exc))
            return
        self.services.audit.log("memory.edit", memory_id=memory_id)
        self._refresh_memories()

    def _delete_memory(self) -> None:
        memory_id = self._selected_memory_id()
        if memory_id is None or self.services is None:
            return
        if not messagebox.askyesno("Delete memory", f"Permanently delete memory #{memory_id}?", parent=self.root):
            return
        result = self.services.memory.forget(memory_id)
        self.services.audit.log("memory.delete", memory_id=memory_id)
        self._append_system(result.get("message", "Deleted."))
        self._refresh_memories()

    # ==================================================================
    # SECURITY
    # ==================================================================
    def _refresh_security(self) -> None:
        if self.services is None:
            return
        try:
            status = self.services.owner_status()
            state = "locked" if status["locked"] else ("session active" if status["session_active"] else "locked (no session)")
            self.owner_var.set(
                f"Voice profile: {'enrolled' if status['enrolled'] else 'not enrolled'} · "
                f"Session: {state} · Threshold {status['threshold']} · "
                f"PIN {'set' if status['pin_set'] else 'not set'} · "
                f"Recovery {'set' if status['recovery_set'] else 'not set'}\n"
                f"Spoof detection: {status['spoof_detection']} · Failures {status['failures']}"
            )
        except Exception as exc:
            self.owner_var.set(f"Owner status unavailable: {exc}")

        try:
            from backend.security.gateway import RISK_TIERS

            self.risk_text.configure(state="normal")
            self.risk_text.delete("1.0", "end")
            for tier in ("high", "medium", "low"):
                names = sorted(name for name, level in RISK_TIERS.items() if level == tier)
                self.risk_text.insert("end", f"{tier.upper()}: {', '.join(names)}\n")
            self.risk_text.insert("end", "\nHIGH actions always need an owner session and explicit approval.")
            self.risk_text.configure(state="disabled")
        except Exception:
            pass

        try:
            rows = [row for row in self.services.audit_rows(120)
                    if str(row.get("event", "")).startswith(("owner.", "gateway.", "approval.", "policy."))]
            self.security_text.configure(state="normal")
            self.security_text.delete("1.0", "end")
            for row in rows[-40:]:
                stamp = row.get("ts") or row.get("time") or ""
                detail = {key: value for key, value in row.items() if key not in ("ts", "time", "event")}
                self.security_text.insert("end", f"{stamp} {row.get('event')} {detail}\n")
            self.security_text.configure(state="disabled")
        except Exception:
            pass

    def _security_lock(self) -> None:
        if self.services is None:
            return
        self.services.owner.lock()
        self._append_system("Owner session locked. High-risk actions need voice verification or your PIN.")
        self._refresh_security()

    def _security_unlock(self) -> None:
        if self.services is None:
            return
        pin = self.pin_entry.get().strip()
        if not pin:
            self._append_system("Enter your owner PIN first.")
            return
        if self.services.owner.verify_pin(pin):
            self.pin_entry.delete(0, "end")
            self._append_system("Owner verified with PIN.")
        else:
            self._append_system("PIN did not match. High-risk actions stay locked.")
        self._refresh_security()

    def _security_set_pin(self) -> None:
        if self.services is None:
            return
        if not self.services.owner.session_valid():
            self._append_system("Verify as owner first (voice or PIN), then set a new PIN.")
            return
        pin = simpledialog.askstring("Owner PIN", "New PIN (at least 4 digits):", parent=self.root, show="•")
        if not pin:
            return
        try:
            self.services.owner.set_pin(pin)
        except ValueError as exc:
            self._append_system(str(exc))
            return
        self._append_system("Owner PIN saved.")
        self._refresh_security()

    def _security_enroll(self) -> None:
        if self.services is None:
            return
        if self.services.owner.enrolled() and not self.services.owner.session_valid():
            self._append_system("Replacing an enrolled voice needs a verified owner session first.")
            return
        self._append_system("Voice enrollment started — speak each prompt for the microphone.")

        def worker():
            try:
                message = self.services.owner.enroll_from_microphone()
            except Exception as exc:
                message = f"Voice enrollment failed: {exc}"
            self._post("append", (ASSISTANT_NAME, message))
            self._post("status", "Enrollment finished" if "saved" in message else "Enrollment failed")

        threading.Thread(target=worker, name="lisa-enroll", daemon=True).start()

    # ==================================================================
    # SETTINGS
    # ==================================================================
    def _build_permission_rows(self) -> None:
        if self.services is None:
            return
        for child in self._perms_frame.winfo_children():
            child.destroy()
        self.permission_boxes.clear()
        policy = self.services.policy.to_dict()
        for index, permission in enumerate(sorted(policy)):
            row, column = divmod(index, 8)
            ttk.Label(self._perms_frame, text=permission).grid(row=row, column=column * 2, sticky="w",
                                                               padx=(0, 4), pady=2)
            box = ttk.Combobox(self._perms_frame, values=("allow", "ask", "deny"), width=7, state="readonly")
            box.set(policy[permission])
            box.grid(row=row, column=column * 2 + 1, sticky="w", padx=(0, 18), pady=2)
            box.bind("<<ComboboxSelected>>", lambda _e, p=permission, b=box: self._save_permission(p, b))
            self.permission_boxes[permission] = box

    def _save_permission(self, permission: str, box: ttk.Combobox) -> None:
        if self.services is None:
            return
        self.services.set_permission(permission, box.get())
        self._append_system(f"Permission {permission} set to {box.get()}.")

    def _set_personality(self) -> None:
        if self.assistant is not None:
            name = self.assistant.speech.set_personality(self.personality_box.get())
            self.personality_box.set(name)
        if self.services is not None:
            self.services.set_preference("voice.personality", self.personality_box.get())

    def _save_speak_pref(self) -> None:
        if self.services is not None:
            self.services.set_preference("ui.speak_replies", "1" if self.speak_replies.get() else "0")

    def _voice_test(self) -> None:
        if self.assistant is not None:
            self.assistant.speech.speak(
                f"Hi {ADDRESS_TITLE}, this is {ASSISTANT_NAME}. Personality and voice are working.",
            )

    def _refresh_settings(self) -> None:
        if self.services is None:
            return
        self.plugin_text.configure(state="normal")
        self.plugin_text.delete("1.0", "end")
        self.plugin_text.insert("end", self.services.plugins.describe() or "No plugins loaded.")
        self.plugin_text.configure(state="disabled")
        self._build_permission_rows()
        if self.assistant is not None:
            self.voice_label.configure(text=f"Voice engine: {self.assistant.speech.describe()}")

    # ==================================================================
    # CONTROLS
    # ==================================================================
    def _toggle_pause(self) -> None:
        if self.assistant is None:
            return
        if self.assistant.paused_event.is_set():
            self.assistant.paused_event.clear()
            self.pause_button.configure(text="Pause voice")
            self._append_system("Voice listening resumed.")
        else:
            self.assistant.paused_event.set()
            self.pause_button.configure(text="Resume voice")
            self._append_system("Voice listening paused — typed chat still works.")

    def _emergency(self) -> None:
        if self.services is None:
            return
        self.services.stop_everything("UI emergency stop button")
        if self.assistant is not None:
            self.assistant.speech.stop()
        self.status_var.set("EMERGENCY STOP — tasks cancelled, tools blocked")
        self._append_system("Emergency stop engaged. Say resume or use the Resume button to restore tools.")
        self._refresh_tasks()

    def _resume(self) -> None:
        if self.services is None:
            return
        self.services.resume()
        self.status_var.set("Resumed")
        self._append_system("Resumed. Tasks can run again and the scheduler is back on.")

    # ==================================================================
    # TIMERS
    # ==================================================================
    def _animate_visualizer(self) -> None:
        speaking = bool(self.assistant and self.assistant.speech.is_speaking)
        paused = bool(self.assistant and self.assistant.paused_event.is_set())
        now = time.monotonic()
        color = self._c("danger" if paused else "accent2")
        for index, bar in enumerate(self._bars):
            if speaking:
                amplitude = 13 * abs(math.sin(now * 5.5 + index * 0.55))
            elif paused:
                amplitude = 1.0
            else:
                amplitude = 3 * abs(math.sin(now * 1.4 + index * 0.4))
            top = 18 - amplitude
            bottom = 18 + amplitude
            self.visualizer.coords(bar, 4 + index * 8, top, 9 + index * 8, bottom)
            self.visualizer.itemconfigure(bar, fill=color)
        if self.root.winfo_exists():
            self.root.after(90, self._animate_visualizer)

    def _auto_refresh(self) -> None:
        if self.services is not None:
            tab = self.notebook.tab(self.notebook.select(), "text")
            if tab == "Dashboard":
                self._refresh_dashboard()
            elif tab == "Tasks":
                self._refresh_tasks()
            elif tab == "Security":
                self._refresh_security()
        if self.root.winfo_exists():
            self.root.after(5000, self._auto_refresh)

    def _on_tab_changed(self) -> None:
        tab = self.notebook.tab(self.notebook.select(), "text")
        if tab == "Tasks":
            self._refresh_tasks()
        elif tab == "Dashboard":
            self._refresh_dashboard()
        elif tab == "Memory":
            self._refresh_memories()
        elif tab == "Security":
            self._refresh_security()
        elif tab == "Settings":
            self._refresh_settings()

    # ==================================================================
    # LIFECYCLE
    # ==================================================================
    def close(self) -> None:
        if self.assistant is not None:
            self.assistant.stop_event.set()
            self.assistant.speech.stop()
        if self.services is not None:
            try:
                self.services.close()
            except Exception:
                pass
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def run_app(*, tray: bool = True, minimized: bool = False) -> None:
    LisaWindow(tray=tray, minimized=minimized).run()
