**English** | [العربية](README.ar.md)

# Workstation Guardian

A fork of [nvitop](https://github.com/XuehaiPan/nvitop) that adds a dark "cyber-ops" look and a
live threat level to GPU monitoring. It comes in two forms:

- **`nvitop --cyber`**: nvitop's terminal monitor with heavy borders and a threat-level header.
- **`guardian_tk.py`**: a lightweight desktop window (Tkinter) that needs no terminal or browser.

Both read the GPU through nvitop's own NVML backend. Everything else in nvitop works as before; its
original documentation is in [`README.md`](../README.md).

## Install

Requires an NVIDIA GPU with its driver installed, and Python 3.8 or newer.

```bash
git clone https://github.com/mehdi3mh/nvitop.git guardian-nvitop
cd guardian-nvitop
python3 -m venv venv
venv/bin/pip install -e .
```

The desktop window also needs Tkinter. On Debian or Ubuntu, if it is missing:

```bash
sudo apt install python3-tk
```

## Terminal: `nvitop --cyber`

```bash
venv/bin/nvitop --cyber
```

```text
┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ WORKSTATION GUARDIAN // CYBER-OPS    Driver: 580.196.07    THREAT: ELEVATED ┃
┣━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━┫
┃ GPU  Name        Persistence-M┃ Bus-Id        Disp.A ┃ Volatile Uncorr. ECC ┃
┃ Fan  Temp  Perf  Pwr:Usage/Cap┃         Memory-Usage ┃ GPU-Util  Compute M. ┃
┣━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━╋━━━━━━━━━━━━━━━━━━━━━━╋━━━━━━━━━━━━━━━━━━━━━━┫
│   0  RTX A4000            Off │ 00000000:2D:00.0  On │                  N/A │
│ 70%   87C   P2    124W / 140W │   6076MiB / 16376MiB │     99%      Default │
╘═══════════════════════════════╧══════════════════════╧══════════════════════╛
```

- It works with all of nvitop's display modes: `-m auto`, `-m full`, `-m compact`.
- In monitor mode the threat level updates on every refresh.
- To make it the default, set `NVITOP_MONITOR_MODE=cyber`.
- Without `--cyber`, nvitop looks and behaves exactly like upstream.

## Desktop window: `guardian_tk.py`

```bash
venv/bin/python guardian_tk.py
```

The window refreshes every second. A tab bar at the top switches between six views; click a tab
or press its number. Above the tabs, a status strip shows at a glance whether ROS 2 and Gazebo are
running and how many Python environments have something running; click it to jump to the details.

**1 Overview:** segmented bars for each GPU (core load, VRAM, temperature, power, fan), each in its
own colour (temperature is orange to red), with a two-minute
history graph, bars for host CPU and RAM, and the active process sentinel.

![The Overview tab](assets/guardian-overview.png)

**2 Resources:** scrolling 60-second graphs in the style of GNOME System Monitor, for the GPU, each
CPU core, memory and swap, network and disk. The scale follows the data: a CPU idling under 20%
is drawn on a 0–25% axis, which grows to 100% only when the load does.

![The Resources tab](assets/guardian-resources.png)

*GPU and host readings in both screenshots are live; the process list shows example processes.*

**3 Processes:** the full GPU process list.

**4 Environments:** every Python environment on the machine, grouped by type: system Pythons,
conda base and envs (including those listed in `~/.conda/environments.txt`), the ROS 2 Python trees
under `/opt/ros`, pyenv versions, virtualenvs found under your home folder and `/opt`, uv tools and
pipx apps. A green dot marks an environment that has a process running from it. Select one to see
its interpreter, site-packages folders and the command that activates it, every installed package
with its version and where it came from (pip, conda, ROS, system or `~/.local`), and the processes
running from it. Type in the filter box, or press `/`, to search the packages. Packages are read
from the environment's metadata, so nothing is started in it.

**5 Robotics:** the ROS 2 distributions in `/opt/ros` with their `rclcpp` and `rclpy` versions,
package count, Python version and whether the ROS–Gazebo bridge is installed; the Gazebo releases
installed through apt; and what is running right now: Gazebo servers and GUIs with their world file,
and ROS 2 nodes, `ros2 run` and `ros2 launch` commands, with each one's package, distro,
`ROS_DOMAIN_ID`, RMW implementation, CPU, memory and uptime, read from the process itself.

**6 File Systems:** every mounted disk with its size, free and used space, and a usage bar.

The process lists mark each GPU process with a badge:

| Badge | When |
|-------|------|
| `[HIGH-VRAM]` | the process uses 8 GiB of VRAM or more |
| `[COMPUTE-HEAVY]` | its GPU SM utilization is 75% or more |
| `[DAEMON]` | it runs as `root` or `gdm`, or is the X server |

The window stays on top of other windows by default.

| Key | Action |
|-----|--------|
| `1`–`6` | Switch view |
| `/` | Search the packages of the selected environment |
| `Esc` | Leave the search box |
| `E` | Scan for Python environments again |
| `Q` | Close |
| `R` | Refresh now |
| `T` | Turn always-on-top off or on |

### Add it to the app menu

Create `~/.local/share/applications/guardian.desktop`, replacing `/path/to/guardian-nvitop` with
the folder you cloned into. Desktop entries don't expand `~` or `$HOME`, so use the full path.

```ini
[Desktop Entry]
Type=Application
Name=Workstation Guardian
Comment=Cyber-Ops GPU monitor
Exec=/path/to/guardian-nvitop/venv/bin/python /path/to/guardian-nvitop/guardian_tk.py
Path=/path/to/guardian-nvitop
Icon=utilities-system-monitor
Terminal=false
Categories=System;Monitor;
```

### Open it at login

Copy the same entry into the autostart folder:

```bash
mkdir -p ~/.config/autostart
cp ~/.local/share/applications/guardian.desktop ~/.config/autostart/
```

To stop it opening at login, delete `~/.config/autostart/guardian.desktop`.

## Threat level

Each GPU gets points from its current readings:

| Reading | +1 point | +2 points |
|---------|----------|-----------|
| Temperature | over 75 °C | over 90 °C |
| GPU utilization | over 75% | over 90% |
| Memory used | over 80% | over 95% |

The GPU with the most points sets the level: **NOMINAL** (0–1 points), **ELEVATED** (2–3) or
**CRITICAL** (4 or more). The thresholds are in `calculate_threat_level()` in
[`nvitop/tui/library/cyber_ops_theme.py`](../nvitop/tui/library/cyber_ops_theme.py) for the
terminal, and in `threat_level()` in [`guardian_tk.py`](../guardian_tk.py) for the desktop window.

## Keeping up with nvitop

```bash
git remote add upstream https://github.com/XuehaiPan/nvitop.git   # once
git pull upstream main
```

## License

Same as nvitop: the `nvitop` API is under the Apache License 2.0 ([`LICENSE`](../LICENSE)), and the
command-line and terminal interface are under the GNU GPL v3 ([`COPYING`](../COPYING)).
