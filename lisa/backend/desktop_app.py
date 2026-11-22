"""Native Windows chat and voice companion; no browser frontend or local web server."""
from __future__ import annotations

import threading
import queue
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from config import ADDRESS_TITLE, ASSISTANT_NAME


class LisaWindow:
    def __init__(self, *, tray: bool = True, minimized: bool = False) -> None:
        self.tray = tray
        self.root = tk.Tk()
        self.root.title(f"{ASSISTANT_NAME} — Desktop Assistant")
        self.root.geometry("760x620")
        self.root.minsize(560, 440)
        self.root.configure(bg="#07111e")
        self._ui_queue: queue.Queue = queue.Queue()
        self._build()
        self.assistant = None
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        if minimized:
            self.root.iconify()
        self.root.after(0, self._start_services)
        self.root.after(50, self._drain_ui_queue)

    def _build(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TButton", font=("Segoe UI", 10), padding=(12, 8))
        header = tk.Frame(self.root, bg="#0b1c2c", padx=20, pady=16)
        header.pack(fill="x")
        tk.Label(header, text=ASSISTANT_NAME.upper(), font=("Segoe UI Semibold", 19), fg="#8eeaff", bg="#0b1c2c").pack(side="left")
        self.status = tk.Label(header, text="Starting…", font=("Segoe UI", 10), fg="#9ab0c4", bg="#0b1c2c")
        self.status.pack(side="right")

        self.log = tk.Text(self.root, state="disabled", wrap="word", bg="#07111e", fg="#e6f0f8",
                           insertbackground="white", relief="flat", padx=20, pady=16,
                           font=("Segoe UI", 11), spacing1=5, spacing3=10)
        self.log.pack(fill="both", expand=True)
        self.log.tag_configure("boss", foreground="#8eeaff", font=("Segoe UI Semibold", 10))
        self.log.tag_configure("lisa", foreground="#e6f0f8")
        self._append(ASSISTANT_NAME, f"Ready, {ADDRESS_TITLE}. Say ‘Hey {ASSISTANT_NAME}’ or type a request below.")

        footer = tk.Frame(self.root, bg="#0b1c2c", padx=14, pady=14)
        footer.pack(fill="x")
        self.entry = tk.Entry(footer, font=("Segoe UI", 11), bg="#102338", fg="white",
                              insertbackground="white", relief="flat")
        self.entry.pack(side="left", fill="x", expand=True, ipady=11, padx=(0, 10))
        self.entry.bind("<Return>", lambda _event: self.submit())
        ttk.Button(footer, text="Send", command=self.submit).pack(side="right")
        bottom = tk.Label(self.root, text=f"Say ‘Hey {ASSISTANT_NAME}’ · Ctrl+Shift+Space starts dictation in the focused app · Speech recognition uses Google Speech Recognition.",
                          font=("Segoe UI", 8), fg="#6f879a", bg="#07111e", pady=6)
        bottom.pack(fill="x")

    def _append(self, speaker: str, message: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", f"{speaker}\n", "boss" if speaker == ADDRESS_TITLE else "lisa")
        self.log.insert("end", f"{message}\n\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _from_assistant(self, speaker: str, message: str) -> None:
        self._ui_queue.put(("message", speaker, message))

    def _start_services(self) -> None:
        def start():
            try:
                from backend.integrated_app import prepare_desktop_services
                prepare_desktop_services(tray=self.tray)
                from backend.speaker_auth import enrolled
                if not enrolled():
                    self._set_status("Dictation ready — enroll for voice commands")
                from backend.assistant import LisaAssistant
                self.assistant = LisaAssistant(
                    on_message=self._from_assistant,
                    on_status=self._set_status,
                )
                if enrolled():
                    self._set_status("Starting voice services…")
                self.assistant.run()
            except Exception as exc:
                error = str(exc)
                self._set_status(f"Voice offline: {error}")
                self._from_assistant(ASSISTANT_NAME, f"Microphone startup failed: {error}. You can still type commands here.")
        threading.Thread(target=start, name="lisa-services", daemon=True).start()

    def _set_status(self, status: str) -> None:
        self._ui_queue.put(("status", status))

    def _drain_ui_queue(self) -> None:
        try:
            while True:
                item = self._ui_queue.get_nowait()
                if item[0] == "status":
                    self.status.configure(text=item[1])
                elif item[0] == "message":
                    self._append(item[1], item[2])
                elif item[0] == "confirm":
                    _, decision, answer = item
                    answer["yes"] = messagebox.askyesno(
                        "Confirm system action",
                        "This may close open work. Continue?",
                    )
                    decision.set()
        except queue.Empty:
            pass
        if self.root.winfo_exists():
            self.root.after(50, self._drain_ui_queue)

    def submit(self) -> None:
        command = self.entry.get().strip()
        if not command:
            return
        self.entry.delete(0, "end")
        self._append(ADDRESS_TITLE, command)

        def run_command():
            try:
                from backend.commands import process_command
                from backend.voice import speak_text
                result = process_command(command)
                if result.get("action") == "confirmation_required":
                    decision = threading.Event()
                    answer = {"yes": False}
                    self._ui_queue.put(("confirm", decision, answer))
                    decision.wait(timeout=120)
                    if answer["yes"]:
                        result = process_command(command, confirm_destructive=True)
                    else:
                        result = {"response": "Cancelled.", "action": "cancelled"}
                response = result.get("response", "Done.")
                if not response.lower().startswith(ADDRESS_TITLE.lower()):
                    response = f"{ADDRESS_TITLE}, {response}"
                self._from_assistant(ASSISTANT_NAME, response)
                speak_text(response)
            except Exception as exc:
                self._from_assistant(ASSISTANT_NAME, f"I couldn't complete that: {exc}")
        threading.Thread(target=run_command, name="lisa-ui-command", daemon=True).start()

    def close(self) -> None:
        if self.assistant is not None and hasattr(self.assistant, "stop_event"):
            self.assistant.stop_event.set()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def run_app(*, tray: bool = True, minimized: bool = False) -> None:
    LisaWindow(tray=tray, minimized=minimized).run()
