# Stopwatch

TLDR: Pretty much the windows 10 stopwatch with some added functionality

A dark Windows desktop stopwatch built with Python and PySide6. Each watch
has its own title, elapsed time, controls and lap history. All data stays in
memory. **Closing the app clears every stopwatch, lap and window position.**

[**Download Stopwatch-v1.1.0-Windows.zip**](https://github.com/galvesbuddy/stopwatch/releases/download/v1.1.0/Stopwatch-v1.1.0-Windows.zip)

![Coding and Reading stopwatches with independent controls](assets/screenshots/multiple.png)

## Additional features

- Run multiple stopwatches simultaneously.
- Assign custom titles to individual stopwatches.
- Add, subtract, or manually set elapsed time.
- Expand individual stopwatches and collapse lap tables.
- Display multiple stopwatches in compact mode.
- Choose which stopwatches appear in compact mode.
- Remember the compact window’s position and size throughout the session.
- Select and delete multiple stopwatches at once.

## Screenshots

| Compact mode | Adjust time |
| --- | --- |
| ![Three stopwatches in the always-on-top window](assets/screenshots/compact.png) | ![Subtracting five minutes from the Reading stopwatch](assets/screenshots/adjust.png) |

### Lap history

![Four laps with the fastest and slowest marked](assets/screenshots/laps.png)

### Selection mode

![Two of three stopwatches selected for deletion](assets/screenshots/selection.png)

## Using the app

- Click a title to rename it. Use **New stopwatch** to add another.
- In **All stopwatches**, click **Select** and click anywhere on each row
  you want to remove, or use **Select all**. **Delete** shows the count
  and asks for confirmation. Running watches keep counting until deleted.
  **Cancel** or **Esc** exits selection. Deleting every watch leaves one
  fresh stopwatch.
- Press Play or Pause, the flag to mark a lap, or Reset to clear that watch.
  Click **Laps** to fold the table. Each row shows the lap duration and total
  elapsed time, newest first.
- The diagonal arrows focus one stopwatch. **All stopwatches** returns to
  the list. Watches outside the current view keep running. When one stopwatch
  is visible, the clock, controls and column headers stay in place. Scroll
  anywhere in the main panel to move through the laps. In the stacked view,
  each table scrolls independently once it has more than six laps. Scroll
  outside the table to move between watches.
- Click the time in the main window or the pencil beside Reset in compact
  mode to subtract, add or set a duration. You can also use the main
  window's **… → Adjust time** menu. To correct an
  extra hour, choose **Subtract**, enter 1 in **Hours**, then click **Apply**.
  Click a number to replace it, or use the chevrons, arrow keys or mouse
  wheel. Cleared fields become zero when you leave them. Each **Apply**
  takes effect immediately and leaves the dialog open. **New time** previews
  the next click. **Close** keeps the changes. The app asks before removing
  any lap later than the corrected time.
- Use the window icon in the top bar to keep the selected watches on top.
  The window icon beside an individual title selects only that watch.
  In compact mode, use **…** to change the selection, drag the background
  to move the window and click the upper-left arrows to return. The next
  visit restores the compact position and size. **×** exits the whole app.
- Drag a compact window edge or corner to resize it between 168 × 160 and
  500 × 500 pixels. A larger single-watch window also displays lap history
  when there is space. Double-click empty space or choose **… → Reset size**
  to return to automatic sizing.

Timing uses Python's monotonic performance counter. Running watches include
time spent asleep on Windows. Display updates stop when the main window is
minimized or when all watches in the current view are paused.

## Run from source

Tested on Windows 10 with Python 3.13. From the repository folder in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

## Tests and local build

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe build.py
```

Open `dist\Stopwatch\Stopwatch.exe`. Keep the entire `dist\Stopwatch` folder
together. The executable depends on the adjacent `_internal` directory.
