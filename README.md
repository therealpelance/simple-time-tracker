# Simple Time Tracker

A standalone desktop time tracker. Open the built app and it runs in its own window, with no browser and no terminal.

## Windows 11

Use the included Windows build:

1. Unzip `TimeTracker-windows.zip`.
2. Open `TimeTracker\TimeTracker.exe`.

Keep `TimeTracker.exe` and the `_internal` folder together.

To rebuild on Windows:

```bat
py -m pip install -r requirements.txt
py build_standalone.py
```

## Linux build

```bash
python3 -m pip install -r requirements.txt
python3 build_standalone.py
```

Then open `dist/TimeTracker/TimeTracker`.

Records are saved locally in the user data folder, and only when a task, category, or work day changes. On Windows that folder is `%APPDATA%\simple-time-tracker`. The work-day clock starts when the app is opened and stops when **End day** is clicked.
