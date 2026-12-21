(() => {
  const STORAGE_KEY = "simple-time-tracker-v1";
  const DEFAULT_CATEGORIES = [
    "Deep work",
    "Meetings",
    "Email",
    "Admin",
    "Learning",
    "Planning",
    "Other",
  ];
  const CHART_COLORS = [
    "#0f6b52",
    "#1e4d78",
    "#9a4d12",
    "#7a2e2e",
    "#3f6b4a",
    "#6b4c7a",
    "#b0893e",
    "#3d5a6c",
  ];

  const els = {
    workDayClock: document.getElementById("work-day-clock"),
    dayStatus: document.getElementById("day-status"),
    dayNote: document.getElementById("day-note"),
    endDayBtn: document.getElementById("end-day-btn"),
    navBtns: [...document.querySelectorAll(".nav-btn")],
    screens: {
      main: document.getElementById("screen-main"),
      tasks: document.getElementById("screen-tasks"),
      reports: document.getElementById("screen-reports"),
    },
    taskForm: document.getElementById("task-form"),
    taskInput: document.getElementById("task-input"),
    suggestions: document.getElementById("task-suggestions"),
    categorySelect: document.getElementById("category-select"),
    newCategory: document.getElementById("new-category"),
    addCategoryBtn: document.getElementById("add-category-btn"),
    startBtn: document.getElementById("start-btn"),
    activeTask: document.getElementById("active-task"),
    activeStatus: document.getElementById("active-status"),
    activeName: document.getElementById("active-name"),
    activeCategory: document.getElementById("active-category"),
    activeTimer: document.getElementById("active-timer"),
    pauseBtn: document.getElementById("pause-btn"),
    completeBtn: document.getElementById("complete-btn"),
    statTracked: document.getElementById("stat-tracked"),
    statUnassigned: document.getElementById("stat-unassigned"),
    statCount: document.getElementById("stat-count"),
    todayDate: document.getElementById("today-date"),
    todayLog: document.getElementById("today-log"),
    todayEmpty: document.getElementById("today-empty"),
    taskViewBtns: [...document.querySelectorAll("[data-task-view]")],
    viewRecent: document.getElementById("view-recent"),
    viewAll: document.getElementById("view-all"),
    recentGroups: document.getElementById("recent-groups"),
    recentEmpty: document.getElementById("recent-empty"),
    taskSearch: document.getElementById("task-search"),
    allTasksBody: document.getElementById("all-tasks-body"),
    allEmpty: document.getElementById("all-empty"),
    reportSelect: document.getElementById("report-select"),
    reportRange: document.getElementById("report-range"),
    reportWork: document.getElementById("report-work"),
    reportTracked: document.getElementById("report-tracked"),
    reportUnassigned: document.getElementById("report-unassigned"),
    chart: document.getElementById("report-chart"),
    chartCaption: document.getElementById("chart-caption"),
    chartLegend: document.getElementById("chart-legend"),
    reportEmpty: document.getElementById("report-empty"),
  };

  let state = loadState();
  let currentScreen = "main";
  let taskView = "recent";
  let suggestionIndex = -1;

  ensureTodaySession();
  renderAll();
  bindEvents();
  setInterval(tick, 250);

  function defaultState() {
    return {
      categories: [...DEFAULT_CATEGORIES],
      days: {},
      active: null,
    };
  }

  function loadState() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return defaultState();
      const parsed = JSON.parse(raw);
      return {
        categories: Array.isArray(parsed.categories) && parsed.categories.length
          ? parsed.categories
          : [...DEFAULT_CATEGORIES],
        days: parsed.days && typeof parsed.days === "object" ? parsed.days : {},
        active: parsed.active || null,
      };
    } catch {
      return defaultState();
    }
  }

  function persist() {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  }

  function todayKey(date = new Date()) {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");
    return `${year}-${month}-${day}`;
  }

  function formatDate(key) {
    const [year, month, day] = key.split("-");
    return `${month}/${day}/${year}`;
  }

  function wholeSeconds(ms) {
    return Math.max(0, Math.floor(ms / 1000));
  }

  function formatSeconds(totalSeconds) {
    const hours = Math.floor(totalSeconds / 3600);
    const minutes = Math.floor((totalSeconds % 3600) / 60);
    const seconds = totalSeconds % 60;
    return [hours, minutes, seconds].map((part) => String(part).padStart(2, "0")).join(":");
  }

  function formatDuration(ms) {
    return formatSeconds(wholeSeconds(ms));
  }

  function displayedUnassigned(workMs, trackedMs) {
    return formatSeconds(Math.max(0, wholeSeconds(workMs) - wholeSeconds(trackedMs)));
  }

  function getDay(key = todayKey()) {
    if (!state.days[key]) {
      state.days[key] = { sessions: [], completed: [] };
    }
    if (!Array.isArray(state.days[key].sessions)) state.days[key].sessions = [];
    if (!Array.isArray(state.days[key].completed)) state.days[key].completed = [];
    return state.days[key];
  }

  function currentSession(day = getDay()) {
    return day.sessions[day.sessions.length - 1] || null;
  }

  function isDayOpen(day = getDay()) {
    const session = currentSession(day);
    return Boolean(session && session.endedAt == null);
  }

  function ensureTodaySession() {
    const day = getDay();
    if (day.sessions.length === 0) {
      day.sessions.push({ startedAt: Date.now(), endedAt: null });
      persist();
    }
  }

  function startSessionIfNeeded() {
    const day = getDay();
    if (!isDayOpen(day)) {
      day.sessions.push({ startedAt: Date.now(), endedAt: null });
    }
  }

  function sessionDuration(session, now = Date.now()) {
    if (!session) return 0;
    const end = session.endedAt == null ? now : session.endedAt;
    return Math.max(0, end - session.startedAt);
  }

  function workTimeForDay(key, now = Date.now()) {
    const day = state.days[key];
    if (!day) return 0;
    return day.sessions.reduce((sum, session) => sum + sessionDuration(session, now), 0);
  }

  function activeElapsed(now = Date.now()) {
    if (!state.active) return 0;
    const running = state.active.runningSince == null ? 0 : now - state.active.runningSince;
    return state.active.accumulatedMs + Math.max(0, running);
  }

  function trackedTimeForDay(key, now = Date.now()) {
    const day = state.days[key];
    const completed = day ? day.completed.reduce((sum, task) => sum + task.durationMs, 0) : 0;
    const live = key === todayKey() ? activeElapsed(now) : 0;
    return completed + live;
  }

  function unassignedTime(workMs, trackedMs) {
    return Math.max(0, workMs - trackedMs);
  }

  function normalizeName(name) {
    return name.trim().replace(/\s+/g, " ").toLowerCase();
  }

  function allCompletedTasks() {
    return Object.entries(state.days).flatMap(([date, day]) =>
      (day.completed || []).map((task) => ({ ...task, date }))
    );
  }

  function uniqueTaskRecords() {
    const groups = new Map();
    for (const task of allCompletedTasks()) {
      const key = normalizeName(task.name);
      if (!groups.has(key)) {
        groups.set(key, {
          name: task.name,
          durations: [],
          lastCompletedAt: 0,
        });
      }
      const group = groups.get(key);
      group.durations.push(task.durationMs);
      if (task.completedAt >= group.lastCompletedAt) {
        group.lastCompletedAt = task.completedAt;
        group.name = task.name;
      }
    }
    return [...groups.values()]
      .map((group) => {
        const total = group.durations.reduce((sum, value) => sum + value, 0);
        return {
          name: group.name,
          count: group.durations.length,
          averageMs: total / group.durations.length,
          shortestMs: Math.min(...group.durations),
        };
      })
      .sort((a, b) => a.name.localeCompare(b.name));
  }

  function suggestionPool() {
    const seen = new Set();
    const names = [];
    const tasks = allCompletedTasks().sort((a, b) => b.completedAt - a.completedAt);
    for (const task of tasks) {
      const key = normalizeName(task.name);
      if (seen.has(key)) continue;
      seen.add(key);
      names.push(task.name);
    }
    return names;
  }

  function lastCategoryFor(name) {
    const key = normalizeName(name);
    const match = allCompletedTasks()
      .filter((task) => normalizeName(task.name) === key)
      .sort((a, b) => b.completedAt - a.completedAt)[0];
    return match ? match.category : null;
  }

  function datesBack(count) {
    const keys = [];
    const cursor = new Date();
    cursor.setHours(12, 0, 0, 0);
    for (let i = 0; i < count; i += 1) {
      keys.push(todayKey(cursor));
      cursor.setDate(cursor.getDate() - 1);
    }
    return keys;
  }

  function rangeKeys(range) {
    if (range === "today") return [todayKey()];
    if (range === "5days") return datesBack(5);
    return Object.keys(state.days).sort();
  }

  function tasksInRange(range) {
    const keys = new Set(rangeKeys(range));
    return allCompletedTasks().filter((task) => keys.has(task.date));
  }

  function workAndTracked(range, now = Date.now()) {
    const keys = rangeKeys(range);
    const work = keys.reduce((sum, key) => sum + workTimeForDay(key, now), 0);
    const tracked = keys.reduce((sum, key) => sum + trackedTimeForDay(key, now), 0);
    return { work, tracked, unassigned: unassignedTime(work, tracked) };
  }

  function bindEvents() {
    els.navBtns.forEach((btn) => {
      btn.addEventListener("click", () => showScreen(btn.dataset.screen));
    });

    els.taskViewBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        taskView = btn.dataset.taskView;
        renderTasksScreen();
      });
    });

    els.taskForm.addEventListener("submit", (event) => {
      event.preventDefault();
      startTask();
    });

    els.taskInput.addEventListener("input", () => {
      suggestionIndex = -1;
      renderSuggestions();
    });
    els.taskInput.addEventListener("focus", renderSuggestions);
    els.taskInput.addEventListener("keydown", onSuggestionKey);
    els.taskInput.addEventListener("blur", () => {
      setTimeout(hideSuggestions, 120);
    });

    els.addCategoryBtn.addEventListener("click", addCategory);
    els.pauseBtn.addEventListener("click", togglePause);
    els.completeBtn.addEventListener("click", completeTask);
    els.endDayBtn.addEventListener("click", endDay);
    els.taskSearch.addEventListener("input", renderAllTasks);
    els.reportSelect.addEventListener("change", renderReports);
    els.reportRange.addEventListener("change", renderReports);

    window.addEventListener("pagehide", persist);
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "hidden") persist();
    });
  }

  function showScreen(screen) {
    currentScreen = screen;
    els.navBtns.forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.screen === screen);
    });
    Object.entries(els.screens).forEach(([name, node]) => {
      const active = name === screen;
      node.hidden = !active;
      node.classList.toggle("is-active", active);
    });
    renderAll();
  }

  function renderAll() {
    renderCategories();
    renderMain();
    if (currentScreen === "tasks") renderTasksScreen();
    if (currentScreen === "reports") renderReports();
    updateLiveClocks();
  }

  function renderCategories() {
    const selected = els.categorySelect.value || state.categories[0];
    els.categorySelect.replaceChildren(
      ...state.categories.map((category) => {
        const option = document.createElement("option");
        option.value = category;
        option.textContent = category;
        return option;
      })
    );
    if (state.categories.includes(selected)) els.categorySelect.value = selected;
  }

  function renderMain() {
    const hasActive = Boolean(state.active);
    els.taskForm.hidden = hasActive;
    els.activeTask.hidden = !hasActive;
    els.startBtn.disabled = hasActive;

    if (state.active) {
      els.activeName.textContent = state.active.name;
      els.activeCategory.textContent = state.active.category;
      const paused = state.active.runningSince == null;
      els.activeStatus.textContent = paused ? "Paused" : "Running";
      els.pauseBtn.textContent = paused ? "Resume task" : "Pause task";
    }

    const day = getDay();
    const open = isDayOpen(day);
    els.dayStatus.textContent = open ? "Open" : "Ended";
    els.dayStatus.classList.toggle("is-ended", !open);
    els.dayNote.hidden = open;
    els.endDayBtn.disabled = !open;
    els.endDayBtn.textContent = open ? "End day" : "Day ended";
    els.todayDate.textContent = formatDate(todayKey());

    els.todayLog.replaceChildren(
      ...day.completed.map((task) => {
        const item = document.createElement("li");
        const left = document.createElement("div");
        const name = document.createElement("strong");
        const meta = document.createElement("div");
        name.textContent = task.name;
        meta.className = "task-meta";
        meta.textContent = task.category;
        left.append(name, meta);
        const time = document.createElement("span");
        time.textContent = formatDuration(task.durationMs);
        item.append(left, time);
        return item;
      })
    );
    els.todayEmpty.hidden = day.completed.length > 0;
    els.statCount.textContent = String(day.completed.length);
  }

  function renderTasksScreen() {
    els.taskViewBtns.forEach((btn) => {
      const active = btn.dataset.taskView === taskView;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-selected", String(active));
    });
    els.viewRecent.hidden = taskView !== "recent";
    els.viewAll.hidden = taskView !== "all";
    if (taskView === "recent") renderRecentDays();
    else renderAllTasks();
  }

  function renderRecentDays() {
    const groups = datesBack(5)
      .map((key) => ({ key, tasks: (state.days[key] && state.days[key].completed) || [] }))
      .filter((group) => group.tasks.length > 0);

    els.recentGroups.replaceChildren(
      ...groups.map((group) => {
        const section = document.createElement("section");
        section.className = "day-group";
        const heading = document.createElement("h3");
        heading.textContent = formatDate(group.key);
        const list = document.createElement("ol");
        group.tasks.forEach((task) => {
          const item = document.createElement("li");
          const left = document.createElement("div");
          const name = document.createElement("strong");
          const meta = document.createElement("div");
          name.textContent = task.name;
          meta.className = "task-meta";
          meta.textContent = task.category;
          left.append(name, meta);
          const time = document.createElement("span");
          time.textContent = formatDuration(task.durationMs);
          item.append(left, time);
          list.append(item);
        });
        section.append(heading, list);
        return section;
      })
    );
    els.recentEmpty.hidden = groups.length > 0;
  }

  function renderAllTasks() {
    const query = els.taskSearch.value.trim().toLowerCase();
    const records = uniqueTaskRecords().filter((record) =>
      record.name.toLowerCase().includes(query)
    );
    els.allTasksBody.replaceChildren(
      ...records.map((record) => {
        const row = document.createElement("tr");
        [record.name, String(record.count), formatDuration(record.averageMs), formatDuration(record.shortestMs)].forEach(
          (value) => {
            const cell = document.createElement("td");
            cell.textContent = value;
            row.append(cell);
          }
        );
        return row;
      })
    );
    els.allEmpty.hidden = records.length > 0;
    els.allEmpty.textContent = query
      ? "No tasks match that search."
      : "No completed tasks yet.";
  }

  function renderSuggestions() {
    if (state.active) {
      hideSuggestions();
      return;
    }
    const query = els.taskInput.value.trim().toLowerCase();
    const matches = suggestionPool()
      .filter((name) => !query || name.toLowerCase().includes(query))
      .slice(0, 6);
    if (matches.length === 0) {
      hideSuggestions();
      return;
    }
    els.suggestions.replaceChildren(
      ...matches.map((name, index) => {
        const item = document.createElement("li");
        item.setAttribute("role", "option");
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = name;
        button.classList.toggle("is-active", index === suggestionIndex);
        button.addEventListener("mousedown", (event) => {
          event.preventDefault();
          applySuggestion(name);
        });
        item.append(button);
        return item;
      })
    );
    els.suggestions.hidden = false;
    els.taskInput.setAttribute("aria-expanded", "true");
  }

  function hideSuggestions() {
    els.suggestions.hidden = true;
    els.suggestions.replaceChildren();
    els.taskInput.setAttribute("aria-expanded", "false");
    suggestionIndex = -1;
  }

  function onSuggestionKey(event) {
    const buttons = [...els.suggestions.querySelectorAll("button")];
    if (els.suggestions.hidden || buttons.length === 0) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      suggestionIndex = (suggestionIndex + 1) % buttons.length;
      renderSuggestions();
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      suggestionIndex = (suggestionIndex - 1 + buttons.length) % buttons.length;
      renderSuggestions();
    } else if (event.key === "Enter") {
      event.preventDefault();
      const choice = suggestionIndex >= 0 ? buttons[suggestionIndex] : buttons[0];
      applySuggestion(choice.textContent);
    } else if (event.key === "Escape") {
      hideSuggestions();
    }
  }

  function applySuggestion(name) {
    els.taskInput.value = name;
    const category = lastCategoryFor(name);
    if (category && state.categories.includes(category)) {
      els.categorySelect.value = category;
    }
    hideSuggestions();
    els.taskInput.focus();
  }

  function addCategory() {
    const name = els.newCategory.value.trim().replace(/\s+/g, " ");
    if (!name) return;
    const exists = state.categories.some(
      (category) => category.toLowerCase() === name.toLowerCase()
    );
    if (!exists) state.categories.push(name);
    els.categorySelect.value = exists
      ? state.categories.find((category) => category.toLowerCase() === name.toLowerCase())
      : name;
    els.newCategory.value = "";
    persist();
    renderCategories();
    els.categorySelect.value = state.categories.find(
      (category) => category.toLowerCase() === name.toLowerCase()
    );
  }

  function startTask() {
    if (state.active) return;
    const name = els.taskInput.value.trim().replace(/\s+/g, " ");
    const category = els.categorySelect.value;
    if (!name || !category) {
      els.taskInput.focus();
      return;
    }
    startSessionIfNeeded();
    const now = Date.now();
    state.active = {
      name,
      category,
      accumulatedMs: 0,
      runningSince: now,
      startedAt: now,
    };
    els.taskInput.value = "";
    hideSuggestions();
    persist();
    renderAll();
  }

  function togglePause() {
    if (!state.active) return;
    const now = Date.now();
    if (state.active.runningSince == null) {
      startSessionIfNeeded();
      state.active.runningSince = now;
    } else {
      state.active.accumulatedMs += Math.max(0, now - state.active.runningSince);
      state.active.runningSince = null;
    }
    persist();
    renderAll();
  }

  function completeTask() {
    if (!state.active) return;
    const now = Date.now();
    if (state.active.runningSince != null) {
      state.active.accumulatedMs += Math.max(0, now - state.active.runningSince);
    }
    const day = getDay();
    day.completed.push({
      id: `${now}-${Math.random().toString(16).slice(2)}`,
      name: state.active.name,
      category: state.active.category,
      durationMs: state.active.accumulatedMs,
      completedAt: now,
    });
    state.active = null;
    persist();
    renderAll();
  }

  function endDay() {
    const day = getDay();
    if (!isDayOpen(day)) return;
    if (state.active && state.active.runningSince != null) {
      const now = Date.now();
      state.active.accumulatedMs += Math.max(0, now - state.active.runningSince);
      state.active.runningSince = null;
    }
    currentSession(day).endedAt = Date.now();
    persist();
    renderAll();
  }

  function tick() {
    updateLiveClocks();
    if (currentScreen === "reports") updateReportTotals();
  }

  function updateLiveClocks() {
    const now = Date.now();
    const work = workTimeForDay(todayKey(), now);
    const tracked = trackedTimeForDay(todayKey(), now);
    els.workDayClock.textContent = formatDuration(work);
    els.statTracked.textContent = formatDuration(tracked);
    els.statUnassigned.textContent = displayedUnassigned(work, tracked);
    if (state.active) els.activeTimer.textContent = formatDuration(activeElapsed(now));
  }

  function updateReportTotals() {
    const totals = workAndTracked(els.reportRange.value);
    els.reportWork.textContent = formatDuration(totals.work);
    els.reportTracked.textContent = formatDuration(totals.tracked);
    els.reportUnassigned.textContent = displayedUnassigned(totals.work, totals.tracked);
  }

  function renderReports() {
    updateReportTotals();
    const report = els.reportSelect.value;
    const range = els.reportRange.value;
    const drawing = buildReport(report, range);
    els.chartCaption.textContent = drawing.caption;
    els.reportEmpty.hidden = drawing.hasData;
    els.chart.hidden = !drawing.hasData;
    els.chartLegend.replaceChildren(
      ...drawing.legend.map((item) => {
        const li = document.createElement("li");
        const swatch = document.createElement("span");
        swatch.className = "swatch";
        swatch.style.background = item.color;
        const label = document.createElement("span");
        label.textContent = item.label;
        li.append(swatch, label);
        return li;
      })
    );
    if (drawing.hasData) drawChart(drawing);
    else clearChart();
  }

  function buildReport(report, range) {
    const tasks = tasksInRange(range);
    const totals = workAndTracked(range);

    if (report === "category") {
      const slices = sumBy(tasks, (task) => task.category).map((item, index) => ({
        ...item,
        color: CHART_COLORS[index % CHART_COLORS.length],
      }));
      if (range === "today" && state.active) {
        addSlice(slices, state.active.category, activeElapsed());
      }
      return {
        type: "pie",
        caption: "Share of tracked time by category.",
        hasData: slices.some((slice) => slice.value > 0),
        slices,
        legend: slices.map((slice) => ({
          color: slice.color,
          label: `${slice.label}: ${formatDuration(slice.value)}`,
        })),
      };
    }

    if (report === "unassigned") {
      const slices = [
        { label: "Assigned", value: totals.tracked, color: CHART_COLORS[0] },
        { label: "Unassigned", value: totals.unassigned, color: CHART_COLORS[3] },
      ];
      return {
        type: "pie",
        caption: "Assigned task time compared with unassigned work-day time.",
        hasData: totals.work > 0,
        slices,
        legend: slices.map((slice) => ({
          color: slice.color,
          label: `${slice.label}: ${formatDuration(slice.value)}`,
        })),
      };
    }

    if (report === "longest" || report === "shortest") {
      const ranked = [...tasks].sort((a, b) =>
        report === "longest" ? b.durationMs - a.durationMs : a.durationMs - b.durationMs
      );
      const bars = ranked.slice(0, 8).map((task, index) => ({
        label: task.name,
        value: task.durationMs,
        color: CHART_COLORS[index % CHART_COLORS.length],
      }));
      return {
        type: "bar",
        caption:
          report === "longest"
            ? "Longest completed tasks in the selected range."
            : "Shortest completed tasks in the selected range.",
        hasData: bars.length > 0,
        bars,
        legend: bars.map((bar) => ({
          color: bar.color,
          label: `${bar.label}: ${formatDuration(bar.value)}`,
        })),
      };
    }

    if (report === "daily") {
      const keys = range === "today" ? datesBack(5).reverse() : rangeKeys(range).slice().reverse();
      const points = keys.map((key) => ({
        label: formatDate(key).slice(0, 5),
        value: trackedTimeForDay(key),
      }));
      return {
        type: "line",
        caption: "Tracked task time by day.",
        hasData: points.some((point) => point.value > 0),
        points,
        color: CHART_COLORS[1],
        legend: [{ color: CHART_COLORS[1], label: "Tracked time" }],
      };
    }

    const keys = (range === "today" ? datesBack(5) : rangeKeys(range)).slice().reverse();
    const categories = [...new Set(tasksInRange(range === "today" ? "5days" : range).map((task) => task.category))];
    const series = categories.map((category, index) => ({
      label: category,
      color: CHART_COLORS[index % CHART_COLORS.length],
      points: keys.map((key) => ({
        label: formatDate(key).slice(0, 5),
        value: ((state.days[key] && state.days[key].completed) || [])
          .filter((task) => task.category === category)
          .reduce((sum, task) => sum + task.durationMs, 0),
      })),
    }));
    return {
      type: "line",
      caption: "Category time across days.",
      hasData: series.some((item) => item.points.some((point) => point.value > 0)),
      series,
      legend: series.map((item) => ({ color: item.color, label: item.label })),
    };
  }

  function sumBy(tasks, keyFn) {
    const map = new Map();
    tasks.forEach((task) => {
      const key = keyFn(task);
      map.set(key, (map.get(key) || 0) + task.durationMs);
    });
    return [...map.entries()].map(([label, value]) => ({ label, value }));
  }

  function addSlice(slices, label, value) {
    const existing = slices.find((slice) => slice.label === label);
    if (existing) existing.value += value;
    else {
      slices.push({
        label,
        value,
        color: CHART_COLORS[slices.length % CHART_COLORS.length],
      });
    }
  }

  function clearChart() {
    const ctx = els.chart.getContext("2d");
    ctx.clearRect(0, 0, els.chart.width, els.chart.height);
  }

  function drawChart(drawing) {
    const canvas = els.chart;
    const ctx = canvas.getContext("2d");
    const width = canvas.width;
    const height = canvas.height;
    ctx.clearRect(0, 0, width, height);
    ctx.fillStyle = "#fffaf2";
    ctx.fillRect(0, 0, width, height);

    if (drawing.type === "pie") drawPie(ctx, drawing.slices, width, height);
    else if (drawing.type === "bar") drawBars(ctx, drawing.bars, width, height);
    else if (drawing.series) drawMultiLine(ctx, drawing.series, width, height);
    else drawLine(ctx, drawing.points, drawing.color, width, height);
  }

  function drawPie(ctx, slices, width, height) {
    const total = slices.reduce((sum, slice) => sum + slice.value, 0) || 1;
    const cx = width / 2;
    const cy = height / 2;
    const radius = Math.min(width, height) * 0.34;
    let angle = -Math.PI / 2;
    slices.forEach((slice) => {
      const next = angle + (slice.value / total) * Math.PI * 2;
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.arc(cx, cy, radius, angle, next);
      ctx.closePath();
      ctx.fillStyle = slice.color;
      ctx.fill();
      angle = next;
    });
    ctx.beginPath();
    ctx.arc(cx, cy, radius * 0.52, 0, Math.PI * 2);
    ctx.fillStyle = "#fffaf2";
    ctx.fill();
  }

  function drawBars(ctx, bars, width, height) {
    const left = 188;
    const right = 88;
    const top = 24;
    const bottom = 24;
    const max = Math.max(...bars.map((bar) => bar.value), 1);
    const gap = 12;
    const barHeight = Math.max(16, (height - top - bottom - gap * (bars.length - 1)) / bars.length);
    bars.forEach((bar, index) => {
      const y = top + index * (barHeight + gap);
      const barWidth = ((width - left - right) * bar.value) / max;
      ctx.fillStyle = "#6d6458";
      ctx.font = "13px Segoe UI, sans-serif";
      ctx.textAlign = "right";
      ctx.fillText(trimLabel(bar.label, 22), left - 10, y + barHeight * 0.68);
      ctx.fillStyle = bar.color;
      ctx.fillRect(left, y, Math.max(2, barWidth), barHeight);
      ctx.fillStyle = "#1d1914";
      ctx.textAlign = "left";
      ctx.fillText(formatDuration(bar.value), left + Math.max(2, barWidth) + 8, y + barHeight * 0.68);
    });
  }

  function drawLine(ctx, points, color, width, height) {
    const max = maxPointValue(points);
    drawAxes(ctx, width, height, max);
    plotSeries(ctx, points, color, width, height, max);
  }

  function drawMultiLine(ctx, series, width, height) {
    const max = Math.max(
      1,
      ...series.flatMap((item) => item.points.map((point) => point.value))
    );
    drawAxes(ctx, width, height, max);
    series.forEach((item) => plotSeries(ctx, item.points, item.color, width, height, max));
  }

  function drawAxes(ctx, width, height, max) {
    const left = 64;
    const top = 20;
    const bottom = height - 36;
    ctx.strokeStyle = "#d8ccba";
    ctx.beginPath();
    ctx.moveTo(left, top);
    ctx.lineTo(left, bottom);
    ctx.lineTo(width - 20, bottom);
    ctx.stroke();
    ctx.fillStyle = "#6d6458";
    ctx.font = "11px Segoe UI, sans-serif";
    ctx.textAlign = "right";
    [0, 0.5, 1].forEach((fraction) => {
      const y = bottom - (bottom - top) * fraction;
      ctx.fillText(formatDuration(max * fraction), left - 8, y + 4);
    });
  }

  function plotSeries(ctx, points, color, width, height, max) {
    if (points.length === 0) return;
    const left = 64;
    const right = width - 20;
    const top = 20;
    const bottom = height - 36;
    const step = points.length === 1 ? 0 : (right - left) / (points.length - 1);
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    points.forEach((point, index) => {
      const x = left + step * index;
      const y = bottom - ((bottom - top) * point.value) / max;
      if (index === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();
    ctx.font = "12px Segoe UI, sans-serif";
    ctx.textAlign = "center";
    ctx.fillStyle = "#6d6458";
    points.forEach((point, index) => {
      const x = left + step * index;
      const y = bottom - ((bottom - top) * point.value) / max;
      ctx.beginPath();
      ctx.fillStyle = color;
      ctx.arc(x, y, 4, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#6d6458";
      ctx.fillText(point.label, x, height - 14);
    });
    ctx.lineWidth = 1;
  }

  function maxPointValue(points) {
    return Math.max(1, ...points.map((point) => point.value));
  }

  function trimLabel(label, max) {
    return label.length > max ? `${label.slice(0, max - 1)}…` : label;
  }
})();
