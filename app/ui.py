"""Petite fenêtre de contrôle. Seul le fil principal manipule Tk."""
import math
from queue import SimpleQueue
from threading import Thread
import time
import tkinter as tk

from winrt import runtime
from . import main

BG = "#10151c"
PANEL = "#1c2531"
TEXT = "#f3f6fa"
MUTED = "#a8b7c8"
ORANGE = "#ffa641"
GREEN = "#62ddac"
RED = "#ff8989"


def monitor(events):
    def report(state, message, deadline=None):
        events.put((state, message, deadline))

    try:
        runtime.init_apartment(runtime.MTA)
        try:
            main.run(report)
        finally:
            runtime.uninit_apartment()
    except KeyboardInterrupt:
        report("Stopped", "Return to Starport Services before restarting.")
    except Exception as error:
        report("Error", str(error) or type(error).__name__)
    finally:
        events.put(None)


class Window:
    def __init__(self, root):
        self.root = root
        self.events = SimpleQueue()
        self.running = self.closing = False
        self.deadline = None
        root.title("EDAuto50M")
        root.resizable(False, False)
        root.configure(bg=BG, padx=18, pady=16)
        root.protocol("WM_DELETE_WINDOW", self.close)

        def label(parent, text, size, color, weight="normal", **options):
            return tk.Label(parent, text=text, fg=color, bg=parent["bg"],
                            font=("Segoe UI", size, weight), **options)

        header = tk.Frame(root, bg=BG)
        header.pack(fill="x")
        label(header, "Mining missions", 14, TEXT, "bold").pack(side="left")
        label(header, "50M CR", 12, ORANGE, "bold").pack(side="right")
        label(root, "Gold  ·  Silver  ·  Bertrandite  ·  Gallite  ·  Indite",
              10, MUTED).pack(anchor="w", pady=(1, 14))
        panel = tk.Frame(root, bg=PANEL, padx=12, pady=10)
        panel.pack(fill="x")
        self.timer = tk.Label(panel, text="--:--", font=("Consolas", 17, "bold"),
                              fg=TEXT, bg=PANEL)
        self.timer.pack(side="right")
        self.status = label(panel, "●  Ready", 11, MUTED, "bold")
        self.status.pack(side="left")
        self.info = label(root, "Auto-accept is enabled up to 20/20 missions. Click Start, then switch to Elite Dangerous.",
                          10, TEXT, justify="left", anchor="w", wraplength=336)
        self.info.pack(fill="x", pady=12)
        self.button = tk.Button(root, text="Start", bg=ORANGE, fg=BG,
                                activebackground="#ffc276", relief="flat", bd=0,
                                font=("Segoe UI", 11, "bold"), cursor="hand2",
                                pady=7, command=self.toggle)
        self.button.pack(fill="x")
        label(root, "8–25 min intervals     •     6 h max     •     F8 to stop",
              9, MUTED).pack(pady=(9, 0))
        self.poll()

    def toggle(self):
        if self.running:
            main.stop_requested.set()
            self.button.configure(state="disabled", text="Stopping…")
            return
        main.stop_requested.clear()
        main.user.GetAsyncKeyState(0x77)  # efface les frappes antérieures au démarrage
        self.running = True
        self.button.configure(text="Stop", bg=RED)
        self.display("Starting", "Loading text recognition…")
        Thread(target=monitor, args=(self.events,)).start()

    def display(self, state, message, deadline=None):
        self.deadline = deadline
        color = {"Error": RED, "Stopped": MUTED, "Mission accepted": GREEN, "Limit reached": GREEN,
                 "Scanning": GREEN}.get(state, ORANGE)
        self.status.configure(text="●  " + state, fg=color)
        self.info.configure(text=message)
        self.timer.configure(text="--:--")

    def poll(self):
        while not self.events.empty():
            event = self.events.get()
            if event is None:
                self.running = False
                self.button.configure(text="Start", state="normal", bg=ORANGE)
            else:
                self.display(*event)
        if self.closing and not self.running:
            self.root.destroy()
            return
        if self.deadline is not None:
            seconds = max(0, math.ceil(self.deadline - time.monotonic()))
            self.timer.configure(text=f"{seconds // 60:02d}:{seconds % 60:02d}")
        self.root.after(100, self.poll)

    def close(self):
        self.closing = True
        if self.running:
            main.stop_requested.set()
        self.root.withdraw()


if __name__ == "__main__":
    window = tk.Tk()
    Window(window)
    window.mainloop()

