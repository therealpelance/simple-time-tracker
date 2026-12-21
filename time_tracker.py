#!/usr/bin/env python3
"""Lightweight standalone time tracker."""

from __future__ import annotations

import json
import os
import sys
import time
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
import tkinter as tk
from tkinter import ttk

DEFAULT_CATEGORIES = [
    "Deep work",
    "Meetings",
    "Email",
    "Admin",
    "Learning",
    "Planning",
    "Other",
]
CHART_COLORS = [
    "#0f6b52",
    "#1e4d78",
    "#9a4d12",
    "#7a2e2e",
    "#3f6b4a",
    "#6b4c7a",
    "#b0893e",
    "#3d5a6c",
]
BG = "#efe8dc"
PAPER = "#fffaf2"
INK = "#1d1914"
MUTED = "#6d6458"
LINE = "#d8ccba"
START = "#0f6b52"
PAUSE = "#9a4d12"
COMPLETE = "#1e4d78"
END = "#7a2e2e"


def now_ms() -> int:
    return int(time.time() * 1000)


def today_key(day: date | None = None) -> str:
    current = day or date.today()
    return current.isoformat()


def format_date(key: str) -> str:
    year, month, day = key.split("-")
    return f"{month}/{day}/{year}"


def whole_seconds(ms: float) -> int:
    return max(0, int(ms // 1000))


def format_seconds(total_seconds: int) -> str:
    hours, rem = divmod(total_seconds, 3600)
    minutes, seconds = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def format_duration(ms: float) -> str:
    return format_seconds(whole_seconds(ms))


def displayed_unassigned(work_ms: float, tracked_ms: float) -> str:
    return format_seconds(max(0, whole_seconds(work_ms) - whole_seconds(tracked_ms)))


def normalize_name(name: str) -> str:
    return " ".join(name.strip().split()).lower()


def clean_name(name: str) -> str:
    return " ".join(name.strip().split())


def data_file() -> Path:
    if sys.platform == "win32":
        root = Path(os.environ.get("APPDATA", Path.home()))
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support"
    else:
        root = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return root / "simple-time-tracker" / "records.json"


class TrackerStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or data_file()
        self.state = self._load()

    def _default(self) -> dict:
        return {"categories": list(DEFAULT_CATEGORIES), "days": {}, "active": None}

    def _load(self) -> dict:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return self._default()
        categories = raw.get("categories")
        days = raw.get("days")
        return {
            "categories": categories if isinstance(categories, list) and categories else list(DEFAULT_CATEGORIES),
            "days": days if isinstance(days, dict) else {},
            "active": raw.get("active") or None,
        }

    def persist(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.state, separators=(",", ":")), encoding="utf-8")
        temporary.replace(self.path)

    def day(self, key: str | None = None) -> dict:
        key = key or today_key()
        record = self.state["days"].setdefault(key, {"sessions": [], "completed": []})
        record.setdefault("sessions", [])
        record.setdefault("completed", [])
        return record

    def current_session(self, day: dict | None = None) -> dict | None:
        sessions = (day or self.day())["sessions"]
        return sessions[-1] if sessions else None

    def is_day_open(self, day: dict | None = None) -> bool:
        session = self.current_session(day)
        return bool(session and session.get("endedAt") is None)

    def ensure_today_session(self) -> None:
        day = self.day()
        if not day["sessions"]:
            day["sessions"].append({"startedAt": now_ms(), "endedAt": None})
            self.persist()

    def start_session_if_needed(self) -> None:
        if not self.is_day_open():
            self.day()["sessions"].append({"startedAt": now_ms(), "endedAt": None})

    def session_duration(self, session: dict, now: int | None = None) -> int:
        now = now_ms() if now is None else now
        end = now if session.get("endedAt") is None else session["endedAt"]
        return max(0, end - session["startedAt"])

    def work_time_for_day(self, key: str, now: int | None = None) -> int:
        record = self.state["days"].get(key)
        if not record:
            return 0
        return sum(self.session_duration(session, now) for session in record.get("sessions", []))

    def active_elapsed(self, now: int | None = None) -> int:
        active = self.state["active"]
        if not active:
            return 0
        now = now_ms() if now is None else now
        running = 0 if active.get("runningSince") is None else now - active["runningSince"]
        return int(active.get("accumulatedMs", 0) + max(0, running))

    def tracked_time_for_day(self, key: str, now: int | None = None) -> int:
        record = self.state["days"].get(key) or {}
        completed = sum(task["durationMs"] for task in record.get("completed", []))
        live = self.active_elapsed(now) if key == today_key() else 0
        return completed + live

    def all_completed(self) -> list[dict]:
        tasks = []
        for key, record in self.state["days"].items():
            for task in record.get("completed", []):
                item = dict(task)
                item["date"] = key
                tasks.append(item)
        return tasks

    def unique_records(self) -> list[dict]:
        groups: dict[str, dict] = {}
        for task in self.all_completed():
            key = normalize_name(task["name"])
            group = groups.setdefault(key, {"name": task["name"], "durations": [], "last": 0})
            group["durations"].append(task["durationMs"])
            if task["completedAt"] >= group["last"]:
                group["last"] = task["completedAt"]
                group["name"] = task["name"]
        records = []
        for group in groups.values():
            durations = group["durations"]
            records.append(
                {
                    "name": group["name"],
                    "count": len(durations),
                    "averageMs": sum(durations) / len(durations),
                    "shortestMs": min(durations),
                }
            )
        records.sort(key=lambda item: item["name"].lower())
        return records

    def suggestion_pool(self) -> list[str]:
        seen = set()
        names = []
        for task in sorted(self.all_completed(), key=lambda item: item["completedAt"], reverse=True):
            key = normalize_name(task["name"])
            if key in seen:
                continue
            seen.add(key)
            names.append(task["name"])
        return names

    def last_category_for(self, name: str) -> str | None:
        key = normalize_name(name)
        matches = [task for task in self.all_completed() if normalize_name(task["name"]) == key]
        if not matches:
            return None
        matches.sort(key=lambda item: item["completedAt"], reverse=True)
        return matches[0]["category"]

    def dates_back(self, count: int) -> list[str]:
        cursor = date.today()
        keys = []
        for _ in range(count):
            keys.append(today_key(cursor))
            cursor -= timedelta(days=1)
        return keys

    def range_keys(self, range_name: str) -> list[str]:
        if range_name == "today":
            return [today_key()]
        if range_name == "5days":
            return self.dates_back(5)
        return sorted(self.state["days"])

    def tasks_in_range(self, range_name: str) -> list[dict]:
        keys = set(self.range_keys(range_name))
        return [task for task in self.all_completed() if task["date"] in keys]

    def work_and_tracked(self, range_name: str, now: int | None = None) -> dict:
        keys = self.range_keys(range_name)
        work = sum(self.work_time_for_day(key, now) for key in keys)
        tracked = sum(self.tracked_time_for_day(key, now) for key in keys)
        return {"work": work, "tracked": tracked, "unassigned": max(0, work - tracked)}

    def add_category(self, name: str) -> str | None:
        cleaned = clean_name(name)
        if not cleaned:
            return None
        for category in self.state["categories"]:
            if category.lower() == cleaned.lower():
                return category
        self.state["categories"].append(cleaned)
        self.persist()
        return cleaned

    def start_task(self, name: str, category: str) -> bool:
        cleaned = clean_name(name)
        if self.state["active"] or not cleaned or not category:
            return False
        self.start_session_if_needed()
        started = now_ms()
        self.state["active"] = {
            "name": cleaned,
            "category": category,
            "accumulatedMs": 0,
            "runningSince": started,
            "startedAt": started,
        }
        self.persist()
        return True

    def toggle_pause(self) -> None:
        active = self.state["active"]
        if not active:
            return
        current = now_ms()
        if active.get("runningSince") is None:
            self.start_session_if_needed()
            active["runningSince"] = current
        else:
            active["accumulatedMs"] += max(0, current - active["runningSince"])
            active["runningSince"] = None
        self.persist()

    def complete_task(self) -> None:
        active = self.state["active"]
        if not active:
            return
        current = now_ms()
        if active.get("runningSince") is not None:
            active["accumulatedMs"] += max(0, current - active["runningSince"])
        self.day()["completed"].append(
            {
                "id": f"{current}-{uuid.uuid4().hex[:8]}",
                "name": active["name"],
                "category": active["category"],
                "durationMs": active["accumulatedMs"],
                "completedAt": current,
            }
        )
        self.state["active"] = None
        self.persist()

    def end_day(self) -> None:
        day = self.day()
        if not self.is_day_open(day):
            return
        active = self.state["active"]
        current = now_ms()
        if active and active.get("runningSince") is not None:
            active["accumulatedMs"] += max(0, current - active["runningSince"])
            active["runningSince"] = None
        session = self.current_session(day)
        if session:
            session["endedAt"] = current
        self.persist()


class TimeTrackerApp:
    def __init__(self, root: tk.Tk, store: TrackerStore) -> None:
        self.root = root
        self.store = store
        self.screen = "main"
        self.task_view = "recent"
        self.suggestion_index = -1
        self.suggestions: list[str] = []
        self.last_report_second = -1
        self.suppress_suggestions = False

        root.title("Time Tracker")
        root.configure(bg=BG)
        root.minsize(760, 620)
        root.geometry("940x720")
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        self._build()
        self.store.ensure_today_session()
        self.refresh()
        self.tick()

    def _build(self) -> None:
        header = tk.Frame(self.root, bg=PAPER, highlightbackground=LINE, highlightthickness=1)
        header.pack(fill="x", padx=16, pady=(16, 8))

        left = tk.Frame(header, bg=PAPER)
        left.pack(side="left", padx=16, pady=12)
        tk.Label(left, text="LOCAL TIME TRACKER", bg=PAPER, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w")
        tk.Label(left, text="Today's work", bg=PAPER, fg=INK, font=("Palatino", 22)).pack(anchor="w")

        right = tk.Frame(header, bg=PAPER)
        right.pack(side="right", padx=16, pady=12)
        clock_box = tk.Frame(right, bg=PAPER)
        clock_box.pack(side="left", padx=(0, 12))
        tk.Label(clock_box, text="WORK DAY", bg=PAPER, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="e")
        self.work_clock = tk.Label(clock_box, text="00:00:00", bg=PAPER, fg=INK, font=("Segoe UI", 16, "bold"))
        self.work_clock.pack(anchor="e")
        self.day_status = tk.Label(clock_box, text="Open", bg=PAPER, fg=START, font=("Segoe UI", 10))
        self.day_status.pack(anchor="e")
        self.day_note = tk.Label(
            clock_box,
            text="Starting a task opens a new session.",
            bg=PAPER,
            fg=MUTED,
            font=("Segoe UI", 8),
        )
        self.end_day_btn = tk.Button(
            right,
            text="End day",
            command=self.end_day,
            bg=END,
            fg="white",
            activebackground=END,
            activeforeground="white",
            relief="flat",
            padx=12,
            pady=8,
        )
        self.end_day_btn.pack(side="left")

        nav = tk.Frame(self.root, bg=BG)
        nav.pack(fill="x", padx=16, pady=4)
        self.nav_buttons = {}
        for key, label in (("main", "Track"), ("tasks", "Tasks"), ("reports", "Reports")):
            button = tk.Button(
                nav,
                text=label,
                command=lambda screen=key: self.show_screen(screen),
                relief="flat",
                padx=14,
                pady=6,
            )
            button.pack(side="left", padx=(0, 6))
            self.nav_buttons[key] = button
            button.configure(highlightthickness=0)

        self.body = tk.Frame(self.root, bg=BG)
        self.body.pack(fill="both", expand=True, padx=16, pady=(4, 16))
        self.screens = {
            "main": self._build_main(),
            "tasks": self._build_tasks(),
            "reports": self._build_reports(),
        }
        self.show_screen("main")

    def _card(self, parent: tk.Widget) -> tk.Frame:
        return tk.Frame(parent, bg=PAPER, highlightbackground=LINE, highlightthickness=1)

    def _build_main(self) -> tk.Frame:
        frame = tk.Frame(self.body, bg=BG)
        self.form_card = self._card(frame)
        self.form_card.pack(fill="x", pady=(0, 10))

        form = tk.Frame(self.form_card, bg=PAPER)
        form.pack(fill="x", padx=14, pady=14)
        tk.Label(form, text="Current task", bg=PAPER, fg=INK).grid(row=0, column=0, sticky="w")
        tk.Label(form, text="Category", bg=PAPER, fg=INK).grid(row=0, column=1, sticky="w", padx=(10, 0))
        tk.Label(form, text="New category", bg=PAPER, fg=INK).grid(row=0, column=2, sticky="w", padx=(10, 0))

        self.task_var = tk.StringVar()
        self.task_entry = tk.Entry(form, textvariable=self.task_var, font=("Segoe UI", 11))
        self.task_entry.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        self.task_entry.bind("<KeyRelease>", self.on_task_key)
        self.task_entry.bind("<FocusIn>", lambda _event: self.show_suggestions())
        self.task_entry.bind("<Down>", self.move_suggestion)
        self.task_entry.bind("<Up>", self.move_suggestion)
        self.task_entry.bind("<Return>", self.on_task_return)
        self.task_entry.bind("<Escape>", lambda _event: self.hide_suggestions())
        self.task_entry.bind("<FocusOut>", self.on_task_blur)
        self.task_entry.bind("<Control-a>", self.select_all)
        self.task_entry.bind("<Control-A>", self.select_all)

        self.category_var = tk.StringVar()
        self.category_menu = ttk.Combobox(form, textvariable=self.category_var, state="readonly")
        self.category_menu.grid(row=1, column=1, sticky="ew", padx=(10, 0), pady=(4, 0))

        add_row = tk.Frame(form, bg=PAPER)
        add_row.grid(row=1, column=2, sticky="ew", padx=(10, 0), pady=(4, 0))
        self.new_category_var = tk.StringVar()
        tk.Entry(add_row, textvariable=self.new_category_var).pack(side="left", fill="x", expand=True)
        tk.Button(add_row, text="Add", command=self.add_category, relief="flat", bg="#efe4d4").pack(side="left", padx=(6, 0))

        self.start_btn = tk.Button(
            form,
            text="Start task",
            command=self.start_task,
            bg=START,
            fg="white",
            activebackground=START,
            activeforeground="white",
            relief="flat",
            padx=12,
            pady=6,
        )
        self.start_btn.grid(row=1, column=3, padx=(10, 0), pady=(4, 0))
        form.columnconfigure(0, weight=3)
        form.columnconfigure(1, weight=2)
        form.columnconfigure(2, weight=2)

        self.suggestion_list = tk.Listbox(self.form_card, height=5, activestyle="dotbox", exportselection=False)
        self.suggestion_list.bind("<ButtonRelease-1>", self.choose_suggestion)
        self.suggestion_list.bind("<FocusOut>", self.on_task_blur)

        self.active_card = self._card(frame)
        active = tk.Frame(self.active_card, bg=PAPER)
        active.pack(fill="x", padx=14, pady=14)
        self.active_status = tk.Label(active, text="Running", bg=PAPER, fg=MUTED, font=("Segoe UI", 9))
        self.active_status.pack(anchor="w")
        name_row = tk.Frame(active, bg=PAPER)
        name_row.pack(fill="x")
        name_left = tk.Frame(name_row, bg=PAPER)
        name_left.pack(side="left", fill="x", expand=True)
        self.active_name = tk.Label(name_left, text="", bg=PAPER, fg=INK, font=("Segoe UI", 16, "bold"))
        self.active_name.pack(anchor="w")
        self.active_category = tk.Label(name_left, text="", bg=PAPER, fg=MUTED)
        self.active_category.pack(anchor="w")
        self.active_timer = tk.Label(name_row, text="00:00:00", bg=PAPER, fg=INK, font=("Palatino", 26))
        self.active_timer.pack(side="right")
        actions = tk.Frame(active, bg=PAPER)
        actions.pack(anchor="w", pady=(10, 0))
        self.pause_btn = tk.Button(
            actions,
            text="Pause task",
            command=self.toggle_pause,
            bg=PAUSE,
            fg="white",
            activebackground=PAUSE,
            activeforeground="white",
            relief="flat",
            padx=12,
            pady=6,
        )
        self.pause_btn.pack(side="left")
        tk.Button(
            actions,
            text="Complete task",
            command=self.complete_task,
            bg=COMPLETE,
            fg="white",
            activebackground=COMPLETE,
            activeforeground="white",
            relief="flat",
            padx=12,
            pady=6,
        ).pack(side="left", padx=(8, 0))

        stats = tk.Frame(frame, bg=BG)
        stats.pack(fill="x", pady=(0, 10))
        self.stat_labels = {}
        for key, label in (("tracked", "Tracked"), ("unassigned", "Unassigned"), ("count", "Completed")):
            card = self._card(stats)
            card.pack(side="left", fill="x", expand=True, padx=(0, 8))
            tk.Label(card, text=label.upper(), bg=PAPER, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", padx=12, pady=(10, 0))
            value = tk.Label(card, text="0", bg=PAPER, fg=INK, font=("Segoe UI", 14, "bold"))
            value.pack(anchor="w", padx=12, pady=(0, 10))
            self.stat_labels[key] = value

        log_card = self._card(frame)
        log_card.pack(fill="both", expand=True)
        log_head = tk.Frame(log_card, bg=PAPER)
        log_head.pack(fill="x", padx=14, pady=(12, 6))
        tk.Label(log_head, text="Completed today", bg=PAPER, fg=INK, font=("Segoe UI", 13, "bold")).pack(side="left")
        self.today_date = tk.Label(log_head, text="", bg=PAPER, fg=MUTED)
        self.today_date.pack(side="right")
        self.today_log = tk.Listbox(log_card, activestyle="none", highlightthickness=0, borderwidth=0, bg=PAPER, fg=INK)
        self.today_log.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        self.today_empty = tk.Label(log_card, text="No tasks completed yet today.", bg=PAPER, fg=MUTED)
        return frame

    def _build_tasks(self) -> tk.Frame:
        frame = tk.Frame(self.body, bg=BG)
        tk.Label(frame, text="Task records", bg=BG, fg=INK, font=("Segoe UI", 14, "bold")).pack(anchor="w", pady=(0, 8))
        toggle = tk.Frame(frame, bg=BG)
        toggle.pack(anchor="w", pady=(0, 8))
        self.view_buttons = {}
        for key, label in (("recent", "Past 5 days"), ("all", "All tasks")):
            button = tk.Button(toggle, text=label, command=lambda view=key: self.show_task_view(view), relief="flat", padx=12, pady=5, highlightthickness=0)
            button.pack(side="left", padx=(0, 6))
            self.view_buttons[key] = button

        self.recent_card = self._card(frame)
        self.recent_text = tk.Text(self.recent_card, wrap="word", bg=PAPER, fg=INK, relief="flat", height=18)
        self.recent_text.pack(fill="both", expand=True, padx=12, pady=12)
        self.recent_text.configure(state="disabled")

        self.all_card = self._card(frame)
        search_row = tk.Frame(self.all_card, bg=PAPER)
        search_row.pack(fill="x", padx=12, pady=(12, 6))
        tk.Label(search_row, text="Search tasks", bg=PAPER, fg=INK).pack(anchor="w")
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_args: self.render_all_tasks())
        tk.Entry(search_row, textvariable=self.search_var).pack(fill="x", pady=(4, 0))
        columns = ("task", "times", "average", "shortest")
        self.records_tree = ttk.Treeview(self.all_card, columns=columns, show="headings", height=12)
        self.records_tree.heading("task", text="Task")
        self.records_tree.heading("times", text="Times")
        self.records_tree.heading("average", text="Average")
        self.records_tree.heading("shortest", text="Shortest")
        self.records_tree.column("task", width=320)
        self.records_tree.column("times", width=80, anchor="center")
        self.records_tree.column("average", width=120, anchor="center")
        self.records_tree.column("shortest", width=120, anchor="center")
        self.records_tree.pack(fill="both", expand=True, padx=12, pady=(0, 6))
        self.all_empty = tk.Label(self.all_card, text="", bg=PAPER, fg=MUTED)
        self.all_empty.pack(anchor="w", padx=12, pady=(0, 12))
        return frame

    def _build_reports(self) -> tk.Frame:
        frame = tk.Frame(self.body, bg=BG)
        head = tk.Frame(frame, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text="Visual reports", bg=BG, fg=INK, font=("Segoe UI", 14, "bold")).pack(side="left")
        tk.Label(head, text="Totals use work-day time from open until End day.", bg=BG, fg=MUTED).pack(side="right")

        controls = tk.Frame(frame, bg=BG)
        controls.pack(fill="x", pady=8)
        tk.Label(controls, text="Report", bg=BG, fg=INK).grid(row=0, column=0, sticky="w")
        tk.Label(controls, text="Range", bg=BG, fg=INK).grid(row=0, column=1, sticky="w", padx=(10, 0))
        self.report_var = tk.StringVar(value="Time spent per category")
        self.range_var = tk.StringVar(value="Today")
        self.report_menu = ttk.Combobox(
            controls,
            textvariable=self.report_var,
            state="readonly",
            values=[
                "Time spent per category",
                "Assigned and unassigned time",
                "Longest tasks",
                "Shortest tasks",
                "Time tracked by day",
                "Category time by day",
            ],
        )
        self.range_menu = ttk.Combobox(
            controls,
            textvariable=self.range_var,
            state="readonly",
            values=["Today", "Past 5 days", "All time"],
        )
        self.report_menu.grid(row=1, column=0, sticky="ew")
        self.range_menu.grid(row=1, column=1, sticky="ew", padx=(10, 0))
        self.report_menu.bind("<<ComboboxSelected>>", lambda _event: self.render_reports())
        self.range_menu.bind("<<ComboboxSelected>>", lambda _event: self.render_reports())
        controls.columnconfigure(0, weight=1)
        controls.columnconfigure(1, weight=1)

        totals = tk.Frame(frame, bg=BG)
        totals.pack(fill="x", pady=(0, 8))
        self.report_totals = {}
        for key, label in (("work", "Work time"), ("tracked", "Tracked"), ("unassigned", "Unassigned")):
            card = self._card(totals)
            card.pack(side="left", fill="x", expand=True, padx=(0, 8))
            tk.Label(card, text=label.upper(), bg=PAPER, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", padx=12, pady=(10, 0))
            value = tk.Label(card, text="00:00:00", bg=PAPER, fg=INK, font=("Segoe UI", 14, "bold"))
            value.pack(anchor="w", padx=12, pady=(0, 10))
            self.report_totals[key] = value

        chart_card = self._card(frame)
        chart_card.pack(fill="both", expand=True)
        self.chart_caption = tk.Label(chart_card, text="", bg=PAPER, fg=MUTED)
        self.chart_caption.pack(anchor="w", padx=12, pady=(10, 0))
        self.legend = tk.Frame(chart_card, bg=PAPER)
        self.legend.pack(fill="x", padx=12, pady=(6, 0))
        self.chart = tk.Canvas(chart_card, bg=PAPER, highlightthickness=0, height=260)
        self.chart.pack(fill="both", expand=True, padx=8, pady=8)
        self.chart_size = (0, 0)
        self.chart.bind("<Configure>", self.on_chart_resize)
        self.report_empty = tk.Label(chart_card, text="No data for this report yet.", bg=PAPER, fg=MUTED)
        return frame

    def show_screen(self, screen: str) -> None:
        self.screen = screen
        self.hide_suggestions()
        for name, frame in self.screens.items():
            frame.pack_forget()
        self.screens[screen].pack(fill="both", expand=True)
        for name, button in self.nav_buttons.items():
            self.style_toggle(button, name == screen)
        self.refresh()

    def show_task_view(self, view: str) -> None:
        self.task_view = view
        self.render_tasks()

    def refresh(self) -> None:
        self.render_categories()
        self.render_main()
        if self.screen == "tasks":
            self.render_tasks()
        if self.screen == "reports":
            self.render_reports()
        self.update_clocks()

    def render_categories(self) -> None:
        categories = self.store.state["categories"]
        current = self.category_var.get()
        self.category_menu["values"] = categories
        if current in categories:
            self.category_var.set(current)
        elif categories:
            self.category_var.set(categories[0])

    def render_main(self) -> None:
        active = self.store.state["active"]
        if active:
            self.form_card.pack_forget()
            self.active_card.pack(fill="x", pady=(0, 10), before=self.stat_labels["tracked"].master.master)
            self.active_name.configure(text=active["name"])
            self.active_category.configure(text=active["category"])
            paused = active.get("runningSince") is None
            self.active_status.configure(text="Paused" if paused else "Running")
            self.pause_btn.configure(text="Resume task" if paused else "Pause task")
            self.hide_suggestions()
        else:
            self.active_card.pack_forget()
            self.form_card.pack(fill="x", pady=(0, 10), before=self.stat_labels["tracked"].master.master)

        open_day = self.store.is_day_open()
        self.day_status.configure(text="Open" if open_day else "Ended", fg=START if open_day else END)
        if open_day:
            self.day_note.pack_forget()
        else:
            self.day_note.pack(anchor="e")
        self.end_day_btn.configure(
            state="normal" if open_day else "disabled",
            text="End day" if open_day else "Day ended",
        )
        self.today_date.configure(text=format_date(today_key()))

        completed = self.store.day()["completed"]
        self.today_log.delete(0, "end")
        for task in completed:
            self.today_log.insert("end", f"{task['name']}  ·  {task['category']}  ·  {format_duration(task['durationMs'])}")
        if completed:
            self.today_empty.pack_forget()
            self.today_log.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        else:
            self.today_log.pack_forget()
            self.today_empty.pack(anchor="w", padx=14, pady=(0, 12))
        self.stat_labels["count"].configure(text=str(len(completed)))

    def render_tasks(self) -> None:
        for name, button in self.view_buttons.items():
            self.style_toggle(button, name == self.task_view)
        if self.task_view == "recent":
            self.all_card.pack_forget()
            self.recent_card.pack(fill="both", expand=True)
            self.render_recent()
        else:
            self.recent_card.pack_forget()
            self.all_card.pack(fill="both", expand=True)
            self.render_all_tasks()

    def render_recent(self) -> None:
        lines = []
        for key in self.store.dates_back(5):
            tasks = (self.store.state["days"].get(key) or {}).get("completed") or []
            if not tasks:
                continue
            lines.append(format_date(key))
            for task in tasks:
                lines.append(f"  {task['name']}  ·  {task['category']}  ·  {format_duration(task['durationMs'])}")
            lines.append("")
        self.recent_text.configure(state="normal")
        self.recent_text.delete("1.0", "end")
        self.recent_text.insert("1.0", "\n".join(lines) if lines else "No completed tasks in the past 5 days.")
        self.recent_text.configure(state="disabled")

    def render_all_tasks(self) -> None:
        query = self.search_var.get().strip().lower()
        records = [record for record in self.store.unique_records() if query in record["name"].lower()]
        for item in self.records_tree.get_children():
            self.records_tree.delete(item)
        for record in records:
            self.records_tree.insert(
                "",
                "end",
                values=(
                    record["name"],
                    record["count"],
                    format_duration(record["averageMs"]),
                    format_duration(record["shortestMs"]),
                ),
            )
        if records:
            self.all_empty.configure(text="")
        elif query:
            self.all_empty.configure(text="No tasks match that search.")
        else:
            self.all_empty.configure(text="No completed tasks yet.")

    def show_suggestions(self) -> None:
        if self.suppress_suggestions or self.store.state["active"]:
            self.hide_suggestions()
            return
        query = self.task_var.get().strip().lower()
        self.suggestions = [
            name for name in self.store.suggestion_pool() if not query or query in name.lower()
        ][:6]
        self.suggestion_list.delete(0, "end")
        if not self.suggestions:
            self.hide_suggestions()
            return
        for name in self.suggestions:
            self.suggestion_list.insert("end", name)
        if self.suggestion_index >= len(self.suggestions):
            self.suggestion_index = -1
        if self.suggestion_index >= 0:
            self.suggestion_list.selection_set(self.suggestion_index)
            self.suggestion_list.activate(self.suggestion_index)
        self.suggestion_list.pack(fill="x", padx=14, pady=(0, 12))

    def hide_suggestions(self) -> None:
        self.suggestion_list.pack_forget()
        self.suggestion_index = -1

    def on_task_blur(self, _event: tk.Event) -> None:
        self.root.after(120, self.hide_suggestions_if_unfocused)

    def hide_suggestions_if_unfocused(self) -> None:
        focused = self.root.focus_get()
        if focused not in {self.task_entry, self.suggestion_list}:
            self.hide_suggestions()

    def select_all(self, event: tk.Event) -> str:
        event.widget.select_range(0, "end")
        event.widget.icursor("end")
        return "break"

    def style_toggle(self, button: tk.Button, active: bool) -> None:
        bg = INK if active else PAPER
        fg = PAPER if active else MUTED
        button.configure(bg=bg, fg=fg, activebackground=bg, activeforeground=fg)

    def on_task_key(self, event: tk.Event) -> None:
        if event.keysym in {"Up", "Down", "Return", "Escape"}:
            return
        self.suggestion_index = -1
        self.show_suggestions()

    def move_suggestion(self, event: tk.Event) -> str:
        if not self.suggestions or not self.suggestion_list.winfo_ismapped():
            self.show_suggestions()
        if not self.suggestions:
            return "break"
        if event.keysym == "Down":
            self.suggestion_index = (self.suggestion_index + 1) % len(self.suggestions)
        else:
            self.suggestion_index = (self.suggestion_index - 1) % len(self.suggestions)
        self.show_suggestions()
        return "break"

    def on_task_return(self, _event: tk.Event) -> str:
        if self.suggestion_list.winfo_ismapped() and self.suggestions:
            index = self.suggestion_index if self.suggestion_index >= 0 else 0
            self.apply_suggestion(self.suggestions[index])
            return "break"
        self.start_task()
        return "break"

    def choose_suggestion(self, _event: tk.Event) -> None:
        selection = self.suggestion_list.curselection()
        if selection:
            self.apply_suggestion(self.suggestions[selection[0]])

    def apply_suggestion(self, name: str) -> None:
        self.task_var.set(name)
        category = self.store.last_category_for(name)
        if category and category in self.store.state["categories"]:
            self.category_var.set(category)
        self.hide_suggestions()
        self.suppress_suggestions = True
        self.task_entry.focus_set()
        self.task_entry.icursor("end")
        self.root.after_idle(self.clear_suggestion_suppression)

    def clear_suggestion_suppression(self) -> None:
        self.suppress_suggestions = False

    def add_category(self) -> None:
        chosen = self.store.add_category(self.new_category_var.get())
        if not chosen:
            return
        self.new_category_var.set("")
        self.render_categories()
        self.category_var.set(chosen)

    def start_task(self) -> None:
        if self.store.start_task(self.task_var.get(), self.category_var.get()):
            self.task_var.set("")
            self.hide_suggestions()
            self.refresh()
        else:
            self.task_entry.focus_set()

    def toggle_pause(self) -> None:
        self.store.toggle_pause()
        self.refresh()

    def complete_task(self) -> None:
        self.store.complete_task()
        self.refresh()

    def end_day(self) -> None:
        self.store.end_day()
        self.refresh()

    def update_clocks(self) -> None:
        now = now_ms()
        work = self.store.work_time_for_day(today_key(), now)
        tracked = self.store.tracked_time_for_day(today_key(), now)
        self.work_clock.configure(text=format_duration(work))
        self.stat_labels["tracked"].configure(text=format_duration(tracked))
        self.stat_labels["unassigned"].configure(text=displayed_unassigned(work, tracked))
        if self.store.state["active"]:
            self.active_timer.configure(text=format_duration(self.store.active_elapsed(now)))

    def tick(self) -> None:
        self.update_clocks()
        if self.screen == "reports":
            second = whole_seconds(self.store.work_time_for_day(today_key()))
            if second != self.last_report_second:
                self.last_report_second = second
                self.update_report_totals()
        self.root.after(250, self.tick)

    def render_legend(self, items: list[dict]) -> None:
        for child in self.legend.winfo_children():
            child.destroy()
        for item in items:
            row = tk.Frame(self.legend, bg=PAPER)
            row.pack(side="left", padx=(0, 14), pady=2)
            color = item.get("color", MUTED)
            swatch = tk.Canvas(row, width=12, height=12, bg=PAPER, highlightthickness=0)
            swatch.pack(side="left", padx=(0, 6))
            swatch.create_rectangle(1, 1, 11, 11, fill=color, outline=color)
            tk.Label(row, text=item["label"], bg=PAPER, fg=MUTED).pack(side="left")

    def report_range_key(self) -> str:
        return {"Today": "today", "Past 5 days": "5days", "All time": "all"}[self.range_var.get()]

    def update_report_totals(self) -> None:
        totals = self.store.work_and_tracked(self.report_range_key())
        self.report_totals["work"].configure(text=format_duration(totals["work"]))
        self.report_totals["tracked"].configure(text=format_duration(totals["tracked"]))
        self.report_totals["unassigned"].configure(text=displayed_unassigned(totals["work"], totals["tracked"]))

    def on_chart_resize(self, event: tk.Event) -> None:
        size = (event.width, event.height)
        if size == self.chart_size or self.screen != "reports":
            return
        self.chart_size = size
        self.render_reports()

    def render_reports(self) -> None:
        self.update_report_totals()
        drawing = self.build_report()
        self.chart_caption.configure(text=drawing["caption"])
        self.render_legend(drawing["legend"])
        self.chart.delete("all")
        if not drawing["hasData"]:
            self.report_empty.place(relx=0.5, rely=0.5, anchor="center")
            return
        self.report_empty.place_forget()
        width = max(self.chart.winfo_width(), 640)
        height = max(self.chart.winfo_height(), 280)
        if drawing["type"] == "pie":
            self.draw_pie(drawing["slices"], width, height)
        elif drawing["type"] == "bar":
            self.draw_bars(drawing["bars"], width, height)
        elif drawing.get("series"):
            self.draw_lines(drawing["series"], width, height)
        else:
            self.draw_lines([{"points": drawing["points"], "color": drawing["color"]}], width, height)

    def build_report(self) -> dict:
        report = self.report_var.get()
        range_name = self.report_range_key()
        tasks = self.store.tasks_in_range(range_name)
        totals = self.store.work_and_tracked(range_name)

        if report == "Time spent per category":
            totals_by_category: dict[str, int] = {}
            for task in tasks:
                totals_by_category[task["category"]] = totals_by_category.get(task["category"], 0) + task["durationMs"]
            if range_name == "today" and self.store.state["active"]:
                category = self.store.state["active"]["category"]
                totals_by_category[category] = totals_by_category.get(category, 0) + self.store.active_elapsed()
            slices = [
                {"label": label, "value": value, "color": CHART_COLORS[index % len(CHART_COLORS)]}
                for index, (label, value) in enumerate(totals_by_category.items())
            ]
            return {
                "type": "pie",
                "caption": "Share of tracked time by category.",
                "hasData": any(slice_["value"] > 0 for slice_ in slices),
                "slices": slices,
                "legend": [
                    {"label": f"{slice_['label']}: {format_duration(slice_['value'])}", "color": slice_["color"]}
                    for slice_ in slices
                ],
            }

        if report == "Assigned and unassigned time":
            slices = [
                {"label": "Assigned", "value": totals["tracked"], "color": CHART_COLORS[0]},
                {"label": "Unassigned", "value": totals["unassigned"], "color": CHART_COLORS[3]},
            ]
            return {
                "type": "pie",
                "caption": "Assigned task time compared with unassigned work-day time.",
                "hasData": totals["work"] > 0,
                "slices": slices,
                "legend": [
                    {"label": f"{slice_['label']}: {format_duration(slice_['value'])}", "color": slice_["color"]}
                    for slice_ in slices
                ],
            }

        if report in {"Longest tasks", "Shortest tasks"}:
            ranked = sorted(tasks, key=lambda task: task["durationMs"], reverse=report == "Longest tasks")
            bars = [
                {"label": task["name"], "value": task["durationMs"], "color": CHART_COLORS[index % len(CHART_COLORS)]}
                for index, task in enumerate(ranked[:8])
            ]
            return {
                "type": "bar",
                "caption": (
                    "Longest completed tasks in the selected range."
                    if report == "Longest tasks"
                    else "Shortest completed tasks in the selected range."
                ),
                "hasData": bool(bars),
                "bars": bars,
                "legend": [
                    {"label": f"{bar['label']}: {format_duration(bar['value'])}", "color": bar["color"]}
                    for bar in bars
                ],
            }

        if report == "Time tracked by day":
            keys = list(reversed(self.store.dates_back(5) if range_name == "today" else self.store.range_keys(range_name)))
            points = [{"label": format_date(key)[:5], "value": self.store.tracked_time_for_day(key)} for key in keys]
            return {
                "type": "line",
                "caption": "Tracked task time by day.",
                "hasData": any(point["value"] > 0 for point in points),
                "points": points,
                "color": CHART_COLORS[1],
                "legend": [{"label": "Tracked time", "color": CHART_COLORS[1]}],
            }

        keys = list(reversed(self.store.dates_back(5) if range_name == "today" else self.store.range_keys(range_name)))
        source = self.store.tasks_in_range("5days" if range_name == "today" else range_name)
        categories = []
        for task in source:
            if task["category"] not in categories:
                categories.append(task["category"])
        series = []
        for index, category in enumerate(categories):
            points = []
            for key in keys:
                value = sum(
                    task["durationMs"]
                    for task in (self.store.state["days"].get(key) or {}).get("completed", [])
                    if task["category"] == category
                )
                points.append({"label": format_date(key)[:5], "value": value})
            series.append({"label": category, "color": CHART_COLORS[index % len(CHART_COLORS)], "points": points})
        return {
            "type": "line",
            "caption": "Category time across days.",
            "hasData": any(point["value"] > 0 for item in series for point in item["points"]),
            "series": series,
            "legend": [{"label": item["label"], "color": item["color"]} for item in series],
        }

    def draw_pie(self, slices: list[dict], width: int, height: int) -> None:
        total = sum(slice_["value"] for slice_ in slices) or 1
        cx, cy = width / 2, height / 2
        radius = min(width, height) * 0.34
        start = 90
        for slice_ in slices:
            extent = -360 * slice_["value"] / total
            self.chart.create_arc(
                cx - radius,
                cy - radius,
                cx + radius,
                cy + radius,
                start=start,
                extent=extent,
                fill=slice_["color"],
                outline=PAPER,
            )
            start += extent
        hole = radius * 0.52
        self.chart.create_oval(cx - hole, cy - hole, cx + hole, cy + hole, fill=PAPER, outline=PAPER)

    def draw_bars(self, bars: list[dict], width: int, height: int) -> None:
        left, right, top, bottom = 180, 90, 16, 16
        maximum = max(bar["value"] for bar in bars) or 1
        gap = 10
        bar_height = max(16, (height - top - bottom - gap * (len(bars) - 1)) / max(len(bars), 1))
        for index, bar in enumerate(bars):
            y = top + index * (bar_height + gap)
            bar_width = (width - left - right) * bar["value"] / maximum
            label = bar["label"] if len(bar["label"]) <= 22 else bar["label"][:21] + "…"
            self.chart.create_text(left - 8, y + bar_height / 2, text=label, anchor="e", fill=MUTED)
            self.chart.create_rectangle(left, y, left + max(2, bar_width), y + bar_height, fill=bar["color"], outline="")
            self.chart.create_text(
                left + max(2, bar_width) + 8,
                y + bar_height / 2,
                text=format_duration(bar["value"]),
                anchor="w",
                fill=INK,
            )

    def draw_lines(self, series: list[dict], width: int, height: int) -> None:
        left, right, top, bottom = 72, 24, 16, 36
        points = [point for item in series for point in item["points"]]
        maximum = max([point["value"] for point in points] or [1]) or 1
        self.chart.create_line(left, top, left, height - bottom, fill=LINE)
        self.chart.create_line(left, height - bottom, width - right, height - bottom, fill=LINE)
        for fraction in (0, 0.5, 1):
            y = (height - bottom) - (height - bottom - top) * fraction
            self.chart.create_text(left - 8, y, text=format_duration(maximum * fraction), anchor="e", fill=MUTED)
        labels = series[0]["points"] if series else []
        count = max(len(labels), 1)
        step = 0 if count == 1 else (width - right - left) / (count - 1)
        for item in series:
            coords = []
            for index, point in enumerate(item["points"]):
                x = left + step * index
                y = (height - bottom) - (height - bottom - top) * point["value"] / maximum
                coords.extend((x, y))
                self.chart.create_oval(x - 4, y - 4, x + 4, y + 4, fill=item["color"], outline="")
            if len(coords) >= 4:
                self.chart.create_line(*coords, fill=item["color"], width=2)
        for index, point in enumerate(labels):
            x = left + step * index
            self.chart.create_text(x, height - 16, text=point["label"], fill=MUTED)

    def on_close(self) -> None:
        self.store.persist()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    TimeTrackerApp(root, TrackerStore())
    root.mainloop()


if __name__ == "__main__":
    main()
