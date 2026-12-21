# Simple Time Tracker

A standalone desktop time tracker. Open the built app and it runs in its own window, with no browser and no terminal.

## Build the app

```bash
python3 -m pip install -r requirements.txt
python3 build_standalone.py
```

Then open `dist/TimeTracker/TimeTracker`. On Linux, a Time Tracker launcher is also added to the application menu.

Records are saved locally in the user data folder, and only when a task, category, or work day changes. The work-day clock starts when the app is opened and stops when **End day** is clicked.
