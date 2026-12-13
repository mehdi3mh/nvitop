#!/usr/bin/env python3
"""WORKSTATION GUARDIAN // CYBER-OPS -- lightweight Tkinter monitor built on the nvitop API."""

# A Tk app, not library code: widgets and handlers are self-describing, and the window class is
# large by nature.
# pylint: disable=missing-function-docstring,missing-class-docstring,too-few-public-methods
# pylint: disable=too-many-locals,too-many-instance-attributes,too-many-arguments
# pylint: disable=too-many-positional-arguments,too-many-statements,too-many-public-methods
# pylint: disable=too-many-lines

from __future__ import annotations

import collections
import colorsys
import math
import os
import queue
import socket
import threading
import time
import tkinter as tk
from typing import Any

import guardian_alerts
import guardian_probe as probe
import psutil

from nvitop import NA, Device, GpuProcess


BG = '#05070A'
PANEL = '#0B1016'
SLATE = '#1E293B'
DIM = '#64748B'
TEXT = '#CBD5E1'
EMERALD = '#00E676'
CYAN = '#00F0FF'
AMBER = '#FFAB00'
CRIMSON = '#FF1744'
VIOLET = '#B388FF'
SEG_OFF = '#0E1620'

MONO = ('DejaVu Sans Mono', 10)
MONO_B = ('DejaVu Sans Mono', 10, 'bold')
TITLE = ('DejaVu Sans Mono', 13, 'bold')

REFRESH_MS = 1000
SCAN_SECONDS = 3.0  # process scan while Robotics or Environments is open
SCAN_IDLE_SECONDS = 6.0  # otherwise (the status strip and Gazebo alerts still update)
HISTORY = 120
RES_HISTORY = 60
TABS = ('Overview', 'Resources', 'Processes', 'Environments', 'Robotics', 'File Systems')
SMALL = ('DejaVu Sans Mono', 8)

# Gradient (start, end) for each meter, so a bar is recognizable by color alone.
PALETTES = {
    'CORE': ('#00C853', '#76FF03'),
    'VRAM': ('#0091EA', '#00F0FF'),
    'TEMP': ('#FF6D00', '#FF1744'),
    'POWER': ('#FFD600', '#FF9100'),
    'FAN': ('#2962FF', '#40C4FF'),
    'CPU': ('#00C853', '#76FF03'),
    'RAM': ('#7C4DFF', '#B388FF'),
}
KIND_ORDER = ('system', 'conda', 'ros', 'venv', 'pyenv', 'uv-tool', 'pipx')
KIND_TITLE = {
    'system': 'SYSTEM',
    'conda': 'CONDA',
    'ros': 'ROS 2',
    'venv': 'VIRTUALENV',
    'pyenv': 'PYENV',
    'uv-tool': 'UV TOOLS',
    'pipx': 'PIPX',
}
SOURCE_TAG = {'pip': 'cyan', 'conda': 'ok', 'ros': 'violet', 'system': 'head', 'user': 'warm'}


def blend(start, end, t):
    a = [int(start[i : i + 2], 16) for i in (1, 3, 5)]
    b = [int(end[i : i + 2], 16) for i in (1, 3, 5)]
    r, g, b = (round(x + (y - x) * t) for x, y in zip(a, b))
    return f'#{r:02x}{g:02x}{b:02x}'


def num(value, default=0.0):
    return default if value is NA or value is None else float(value)


def level_color(percent, base=EMERALD):
    if percent >= 90:
        return CRIMSON
    if percent >= 75:
        return AMBER
    return base


def temp_color(celsius):
    if celsius >= 90:
        return CRIMSON
    if celsius >= 75:
        return AMBER
    return EMERALD


def threat_level(devices_stats):
    score = max(
        (
            (2 if temp > 90 else 1 if temp > 75 else 0)
            + (2 if util > 90 else 1 if util > 75 else 0)
            + (2 if mem > 95 else 1 if mem > 80 else 0)
            for temp, util, mem in devices_stats
        ),
        default=0,
    )
    if score >= 4:
        return 'CRITICAL', CRIMSON
    if score >= 2:
        return 'ELEVATED', AMBER
    return 'NOMINAL', EMERALD


class Bar:
    """Segmented LED meter: label, gradient segments in the meter's own palette, value text."""

    SEG, GAP, HEIGHT = 6, 2, 16

    def __init__(self, parent, label, palette=None):
        self.percent = 0.0
        self.lit = -1
        self.palette = palette or PALETTES.get(label, (EMERALD, EMERALD))
        self.segments = []
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill='x', pady=3)
        tk.Label(
            row,
            text=label,
            width=6,
            anchor='w',
            bg=PANEL,
            fg=self.palette[1],
            font=MONO_B,
        ).pack(side='left')
        self.value = tk.Label(row, text='', width=26, anchor='w', bg=PANEL, fg=TEXT, font=MONO_B)
        self.value.pack(side='right')
        self.canvas = tk.Canvas(row, width=120, height=self.HEIGHT, bg=BG, highlightthickness=0)
        self.canvas.pack(side='left', fill='x', expand=True, padx=6)
        self.canvas.bind('<Configure>', lambda _e: self._build())

    def _build(self):
        c = self.canvas
        c.delete('all')
        width = c.winfo_width()
        count = max(1, (width + self.GAP) // (self.SEG + self.GAP))
        self.segments = []
        for i in range(count):
            x = i * (self.SEG + self.GAP)
            color = blend(self.palette[0], self.palette[1], i / max(count - 1, 1))
            rect = c.create_rectangle(x, 2, x + self.SEG, self.HEIGHT - 2, width=0, fill=SEG_OFF)
            self.segments.append((rect, color))
        self.lit = -1
        self._paint()

    def _paint(self):
        lit = round(len(self.segments) * self.percent / 100.0)
        if self.percent > 0:
            lit = max(lit, 1)
        if lit == self.lit:
            return
        for i, (rect, color) in enumerate(self.segments):
            self.canvas.itemconfigure(rect, fill=color if i < lit else SEG_OFF)
        self.lit = lit

    def set(self, percent, text, color):
        self.percent = max(0.0, min(percent, 100.0))
        self._paint()
        self.value.configure(text=text, fg=color)


class Sparkline:
    def __init__(self, parent, height=60):
        self.height = height
        self.util_hist = self.mem_hist = ()
        self.canvas = tk.Canvas(
            parent,
            width=120,
            height=height,
            bg=BG,
            highlightthickness=1,
            highlightbackground=SLATE,
        )
        self.canvas.pack(pady=(6, 2), fill='x')
        self.grid = [self.canvas.create_line(0, 0, 0, 0, fill='#0F172A') for _ in range(3)]
        self.util_line = self.canvas.create_line(0, 0, 0, 0, fill=EMERALD, width=2)
        self.mem_line = self.canvas.create_line(0, 0, 0, 0, fill=CYAN, width=1)
        self.canvas.bind('<Configure>', lambda _e: self.update(self.util_hist, self.mem_hist))

    def _points(self, series, width):
        if len(series) < 2:
            return [0, self.height, 0, self.height]
        step = width / (HISTORY - 1)
        start = HISTORY - len(series)
        pts = []
        for i, v in enumerate(series):
            pts += [(start + i) * step, self.height - 2 - (self.height - 4) * v / 100.0]
        return pts

    def update(self, util_hist, mem_hist):
        self.util_hist, self.mem_hist = util_hist, mem_hist
        width = self.canvas.winfo_width()
        for line, frac in zip(self.grid, (0.25, 0.5, 0.75)):
            self.canvas.coords(line, 0, self.height * frac, width, self.height * frac)
        self.canvas.coords(self.util_line, *self._points(util_hist, width))
        self.canvas.coords(self.mem_line, *self._points(mem_hist, width))


class GpuCard:
    def __init__(self, parent, device: Device):
        self.device = device
        self.util_hist: collections.deque[float] = collections.deque(maxlen=HISTORY)
        self.mem_hist: collections.deque[float] = collections.deque(maxlen=HISTORY)

        self.frame = tk.Frame(
            parent,
            bg=PANEL,
            highlightthickness=1,
            highlightbackground=SLATE,
            padx=12,
            pady=10,
        )
        self.frame.pack(side='left', fill='both', expand=True, padx=6, pady=6)

        self.name = device.name()
        self.static_info = (
            f'driver {Device.driver_version()}  ·  perf {{}}  ·  bus {device.bus_id()}'
        )
        tk.Label(
            self.frame,
            text=f'[ GPU {device.index} // {self.name} ]',
            bg=PANEL,
            fg=CYAN,
            font=MONO_B,
            anchor='w',
        ).pack(fill='x')
        self.info = tk.Label(self.frame, text='', bg=PANEL, fg=DIM, font=MONO, anchor='w')
        self.info.pack(fill='x', pady=(2, 6))

        self.util = Bar(self.frame, 'CORE')
        self.mem = Bar(self.frame, 'VRAM')
        self.temp = Bar(self.frame, 'TEMP')
        self.power = Bar(self.frame, 'POWER')
        self.fan = Bar(self.frame, 'FAN')
        self.spark = Sparkline(self.frame)
        tk.Label(
            self.frame,
            text='— core   — vram   (last 2 min)',
            bg=PANEL,
            fg=DIM,
            font=('DejaVu Sans Mono', 8),
            anchor='w',
        ).pack(fill='x')

    def refresh(self):
        d = self.device
        util = num(d.gpu_utilization())
        mem_pct = num(d.memory_percent())
        temp = num(d.temperature())
        power_w = num(d.power_usage()) / 1000.0
        limit_w = num(d.power_limit()) / 1000.0
        fan_raw = d.fan_speed()
        fan = num(fan_raw)

        self.util_hist.append(util)
        self.mem_hist.append(mem_pct)

        self.info.configure(text=self.static_info.format(d.performance_state()))
        self.util.set(util, f'{util:3.0f}%', level_color(util))
        self.mem.set(
            mem_pct,
            f'{d.memory_used_human()} / {d.memory_total_human()}',
            level_color(mem_pct, CYAN),
        )
        self.temp.set(temp, f'{temp:3.0f}°C', temp_color(temp))
        power_pct = 100.0 * power_w / limit_w if limit_w else 0.0
        self.power.set(power_pct, f'{power_w:.0f} / {limit_w:.0f} W', level_color(power_pct))
        self.fan.set(fan, f'{fan:3.0f}%' if fan_raw is not NA else 'N/A', PALETTES['FAN'][1])
        self.spark.update(self.util_hist, self.mem_hist)
        return temp, util, mem_pct


def percent_text(value):
    return f'{value:g} %'


def on_off_text(flag):
    return 'ON' if flag else 'OFF'


def elide_middle(text, width):
    if len(text) <= width:
        return text
    keep = width - 1
    return text[: keep // 2] + '…' + text[-(keep - keep // 2) :]


def level_tag(percent):
    return 'hot' if percent >= 90 else 'warm' if percent >= 50 else 'ok'


def core_colors(n):
    return [
        '#{:02x}{:02x}{:02x}'.format(
            *(round(255 * c) for c in colorsys.hsv_to_rgb(i / max(n, 1), 0.6, 1.0)),
        )
        for i in range(n)
    ]


def rate_bits(bytes_per_s):
    value = bytes_per_s * 8
    for unit in ('bit/s', 'kbit/s', 'Mbit/s', 'Gbit/s'):
        if value < 1000 or unit == 'Gbit/s':
            return f'{value:.1f} {unit}'
        value /= 1000
    return ''


def human_bytes(value, suffix=''):
    for unit in ('B', 'KiB', 'MiB', 'GiB', 'TiB'):
        if value < 1024 or unit == 'TiB':
            return f'{value:.1f} {unit}{suffix}'
        value /= 1024
    return ''


class LineGraph:
    """Scrolling multi-series line chart in the style of GNOME System Monitor."""

    AXIS_WIDTH = 96

    PERCENT_STEPS = (10, 20, 25, 50, 75, 100)

    def __init__(self, parent, series, fmt, cap=100.0, floor=10.0, height=40, base=10):
        """`cap` set: percent graph, axis grows in PERCENT_STEPS up to `cap`.
        `cap` None: rate graph, axis grows without limit in round numbers of `base`.
        """
        self.fmt = fmt
        self.base = base
        self.cap = cap
        self.floor = floor
        self.data: list[collections.deque[float]] = [
            collections.deque(maxlen=RES_HISTORY) for _ in series
        ]
        self.canvas = tk.Canvas(
            parent,
            height=height,
            bg=BG,
            highlightthickness=1,
            highlightbackground=SLATE,
        )
        self.canvas.pack(fill='both', expand=True)
        self.lines = [
            self.canvas.create_line(0, 0, 0, 0, fill=color, width=1, smooth=True)
            for _name, color in series
        ]
        self.canvas.bind('<Configure>', lambda _e: self.draw())

    def push(self, values):
        for series, value in zip(self.data, values):
            series.append(value)

    def scale_max(self):
        peak = max((max(series) for series in self.data if series), default=0.0)
        top = max(peak * 1.15, self.floor)
        if self.cap:
            return next((s for s in self.PERCENT_STEPS if top <= s <= self.cap), self.cap)
        if self.base == 1024:
            magnitude = 1024 ** math.floor(math.log(top, 1024))
            steps = (1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024)
        else:
            magnitude = 10 ** math.floor(math.log10(top))
            steps = (1, 2, 2.5, 5, 10)
        return next(m * magnitude for m in steps if m * magnitude >= top)

    def draw(self):
        c = self.canvas
        width, height = c.winfo_width(), c.winfo_height()
        if width < 100 or height < 30:
            return
        c.delete('grid')
        plot_w = width - self.AXIS_WIDTH
        top, bottom = 6, height - 16
        ymax = self.scale_max()
        ticks = 4 if bottom - top >= 80 else 2
        for i in range(ticks + 1):
            y = bottom - (bottom - top) * i / ticks
            c.create_line(0, y, plot_w, y, fill='#141c27', tags='grid')
            c.create_text(
                plot_w + 6,
                y,
                text=self.fmt(ymax * i / ticks),
                anchor='w',
                fill=DIM,
                font=SMALL,
                tags='grid',
            )
        for i, secs in enumerate((60, 45, 30, 15)):
            x = plot_w * i / 4
            c.create_line(x, top, x, bottom, fill='#141c27', tags='grid')
            c.create_text(
                x + 3,
                bottom + 8,
                text=f'{secs} secs',
                anchor='w',
                fill=DIM,
                font=SMALL,
                tags='grid',
            )
        c.tag_lower('grid')

        step = plot_w / (RES_HISTORY - 1)
        for line, series in zip(self.lines, self.data):
            if len(series) < 2:
                c.coords(line, 0, 0, 0, 0)
                continue
            offset = RES_HISTORY - len(series)
            points = []
            for i, value in enumerate(series):
                points += [(offset + i) * step, bottom - (bottom - top) * min(value, ymax) / ymax]
            c.coords(line, *points)


class Legend:
    """Color swatch + name + live value, laid out in columns."""

    def __init__(self, parent, series, columns):
        frame = tk.Frame(parent, bg=PANEL)
        frame.pack(fill='x', pady=(4, 0))
        self.values = []
        for i, (name, color) in enumerate(series):
            row, col = divmod(i, columns)
            cell = tk.Frame(frame, bg=PANEL)
            cell.grid(row=row, column=col, sticky='w', padx=(0, 18))
            tk.Label(cell, bg=color, width=2, height=1, font=SMALL).pack(side='left', padx=(0, 6))
            tk.Label(cell, text=name, bg=PANEL, fg=TEXT, font=MONO).pack(side='left')
            value = tk.Label(cell, text='', bg=PANEL, fg=TEXT, font=MONO, width=40, anchor='w')
            value.pack(side='left', padx=(6, 0))
            self.values.append(value)
        for col in range(columns):
            frame.grid_columnconfigure(col, weight=1)

    def set(self, texts):
        for label, text in zip(self.values, texts):
            label.configure(text=text)


def section(parent, title, expand=True):
    frame = tk.Frame(
        parent,
        bg=PANEL,
        highlightthickness=1,
        highlightbackground=SLATE,
        padx=12,
        pady=6,
    )
    frame.pack(fill='both', expand=expand, padx=14, pady=3)
    tk.Label(frame, text=f'[ {title} ]', bg=PANEL, fg=CYAN, font=MONO_B, anchor='w').pack(
        fill='x',
        pady=(0, 3),
    )
    return frame


class GuardianApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title('Workstation Guardian')
        root.configure(bg=BG)
        root.minsize(900, 700)
        root.geometry('1000x840')

        header = tk.Frame(root, bg=BG, padx=14, pady=10)
        header.pack(fill='x')
        tk.Label(
            header,
            text='WORKSTATION GUARDIAN // CYBER-OPS TELEMETRY',
            bg=BG,
            fg=EMERALD,
            font=TITLE,
        ).pack(side='left')
        self.threat = tk.Label(header, text='', bg=BG, font=TITLE)
        self.threat.pack(side='right')
        tk.Label(header, text=f'NODE: {socket.gethostname()}   ', bg=BG, fg=DIM, font=MONO).pack(
            side='right',
        )

        self.strip = tk.Frame(root, bg=BG, padx=14)
        self.strip.pack(fill='x', pady=(0, 6))
        self.chips = {}
        for key in ('ROS 2', 'GAZEBO', 'PYTHON'):
            chip = tk.Frame(
                self.strip,
                bg=PANEL,
                highlightthickness=1,
                highlightbackground=SLATE,
                padx=8,
                pady=2,
            )
            chip.pack(side='left', padx=(0, 8))
            dot = tk.Label(chip, text='●', bg=PANEL, fg=DIM, font=MONO_B)
            dot.pack(side='left')
            tk.Label(chip, text=key, bg=PANEL, fg=CYAN, font=MONO_B).pack(side='left', padx=(4, 6))
            text = tk.Label(chip, text='scanning…', bg=PANEL, fg=DIM, font=MONO)
            text.pack(side='left')
            target = 'Environments' if key == 'PYTHON' else 'Robotics'
            for widget in (chip, dot, text):
                widget.bind('<Button-1>', self.page_opener(target))
            self.chips[key] = (dot, text)

        tabbar = tk.Frame(root, bg=BG)
        tabbar.pack(fill='x')
        inner = tk.Frame(tabbar, bg=BG)
        inner.pack()
        self.tabs = {}
        for i, name in enumerate(TABS, start=1):
            cell = tk.Frame(inner, bg=BG)
            cell.pack(side='left', padx=2)
            tab = tk.Label(
                cell,
                text=f'{i} {name}',
                bg=BG,
                fg=DIM,
                font=MONO_B,
                padx=10,
                pady=4,
                cursor='hand2',
            )
            tab.pack()
            underline = tk.Frame(cell, bg=BG, height=2)
            underline.pack(fill='x')
            tab.bind('<Button-1>', self.page_opener(name))
            self.tabs[name] = (tab, underline)
        tk.Frame(root, bg=SLATE, height=1).pack(fill='x')

        pages = tk.Frame(root, bg=BG)
        pages.pack(fill='both', expand=True)
        pages.grid_rowconfigure(0, weight=1)
        pages.grid_columnconfigure(0, weight=1)
        self.pages = {}
        for name in TABS:
            frame = tk.Frame(pages, bg=BG)
            frame.grid(row=0, column=0, sticky='nsew')
            self.pages[name] = frame

        self.devices = Device.all()
        self.envs: list[probe.PyEnv] = []
        self.env_rows: list[probe.PyEnv | None] = []  # listbox rows; None for group headers
        self.env_selected: probe.PyEnv | None = None
        self.package_cache: dict[str, list[probe.Package]] = {}
        self.procs_by_env: dict[str, list[probe.ProcInfo]] = {}
        self.ros_nodes: list[dict] = []
        self.gz_procs: list[dict] = []
        self.ros_installed: list[dict] = []
        self.gz_installed: list[dict] = []
        self.jobs: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.alerts = guardian_alerts.Alerts()
        self.scan_now = threading.Event()  # wakes the process scan early
        self.topmost = True

        self.build_overview(self.pages['Overview'])
        self.build_resources(self.pages['Resources'])
        self.proc_full = self.process_text(self.pages['Processes'], '[ GPU PROCESSES ]', height=30)
        self.build_environments(self.pages['Environments'])
        self.build_robotics(self.pages['Robotics'])
        self.fs_text = self.process_text(self.pages['File Systems'], '[ FILE SYSTEMS ]', height=20)

        self.hotkeys = tk.Label(root, text='', bg=BG, fg=DIM, font=MONO, anchor='w')
        self.hotkeys.pack(fill='x', padx=14, pady=(2, 6))
        self.bind_key('q', root.destroy)
        self.bind_key('r', lambda: self.refresh(reschedule=False))
        self.bind_key('t', lambda: self.set_topmost(not self.topmost))
        self.bind_key('e', self.rescan_envs)
        self.bind_key('n', self.toggle_alerts)
        for i, name in enumerate(TABS, start=1):
            self.bind_key(str(i), lambda n=name: self.show_page(n))
        root.bind('<slash>', lambda _e: self.focus_search(), add='+')
        root.bind('<Escape>', lambda _e: root.focus_set(), add='+')
        self.set_topmost(True)

        psutil.cpu_percent()
        psutil.cpu_percent(percpu=True)
        self.last_sample = time.monotonic()
        self.last_net = self.net_totals()
        self.last_disk = self.disk_totals()
        self.page = 'Overview'
        self.show_page('Overview')

        self.run_in_background('installs', lambda: (probe.ros_installs(), probe.gazebo_installs()))
        self.rescan_envs()
        threading.Thread(target=self.scan_processes_forever, daemon=True).start()
        self.poll_jobs()
        self.refresh()

    # ---- layout ---------------------------------------------------------------------------

    def build_overview(self, page):
        gpu_row = tk.Frame(page, bg=BG)
        gpu_row.pack(fill='x', padx=8, pady=4)
        self.cards = [GpuCard(gpu_row, d) for d in self.devices]
        if not self.cards:
            tk.Label(gpu_row, text='No NVIDIA GPU detected', bg=BG, fg=CRIMSON, font=TITLE).pack(
                pady=30,
            )

        host = tk.Frame(
            page,
            bg=PANEL,
            highlightthickness=1,
            highlightbackground=SLATE,
            padx=12,
            pady=8,
        )
        host.pack(fill='x', padx=14, pady=4)
        tk.Label(host, text='[ HOST ]', bg=PANEL, fg=CYAN, font=MONO_B, anchor='w').pack(fill='x')
        self.cpu = Bar(host, 'CPU')
        self.ram = Bar(host, 'RAM')

        self.proc_text = self.process_text(page, '[ ACTIVE PROCESS SENTINEL ]', height=10)

    def process_text(self, page, title, height):
        frame = tk.Frame(
            page,
            bg=PANEL,
            highlightthickness=1,
            highlightbackground=SLATE,
            padx=12,
            pady=8,
        )
        frame.pack(fill='both', expand=True, padx=14, pady=(4, 6))
        tk.Label(frame, text=title, bg=PANEL, fg=CYAN, font=MONO_B, anchor='w').pack(fill='x')
        text = tk.Text(
            frame,
            bg=PANEL,
            fg=TEXT,
            font=MONO,
            height=height,
            bd=0,
            highlightthickness=0,
            wrap='none',
            cursor='arrow',
        )
        text.pack(fill='both', expand=True)
        for tag, color in (
            ('head', DIM),
            ('hot', CRIMSON),
            ('warm', AMBER),
            ('ok', EMERALD),
            ('cyan', CYAN),
        ):
            text.tag_configure(tag, foreground=color)
        return text

    @staticmethod
    def scroll_text(parent, height):
        holder = tk.Frame(parent, bg=PANEL)
        holder.pack(fill='both', expand=True)
        scrollbar = tk.Scrollbar(
            holder,
            orient='vertical',
            bg=SLATE,
            troughcolor=BG,
            activebackground=CYAN,
            highlightthickness=0,
            bd=0,
            width=10,
        )
        text = tk.Text(
            holder,
            bg=PANEL,
            fg=TEXT,
            font=MONO,
            height=height,
            bd=0,
            highlightthickness=0,
            wrap='none',
            cursor='arrow',
            yscrollcommand=scrollbar.set,
            selectbackground=SLATE,
        )
        scrollbar.configure(command=text.yview)
        scrollbar.pack(side='right', fill='y')
        text.pack(side='left', fill='both', expand=True)
        for tag, color in (
            ('head', DIM),
            ('hot', CRIMSON),
            ('warm', AMBER),
            ('ok', EMERALD),
            ('cyan', CYAN),
            ('violet', VIOLET),
            ('text', TEXT),
        ):
            text.tag_configure(tag, foreground=color)
        text.tag_configure('title', foreground=CYAN, font=MONO_B)
        text.configure(state='disabled')
        return text

    @staticmethod
    def write(text, chunks):
        """Replace a read-only Text's content with (string, tag) chunks, keeping the scroll."""
        top = text.yview()[0]
        text.configure(state='normal')
        text.delete('1.0', 'end')
        for chunk, tag in chunks:
            text.insert('end', chunk, tag)
        text.configure(state='disabled')
        text.yview_moveto(top)

    def build_environments(self, page):
        body = tk.Frame(page, bg=BG)
        body.pack(fill='both', expand=True, padx=8, pady=4)

        left = tk.Frame(
            body,
            bg=PANEL,
            highlightthickness=1,
            highlightbackground=SLATE,
            padx=10,
            pady=8,
            width=330,
        )
        left.pack(side='left', fill='y', padx=6, pady=4)
        left.pack_propagate(False)
        head = tk.Frame(left, bg=PANEL)
        head.pack(fill='x')
        tk.Label(
            head,
            text='[ PYTHON ENVIRONMENTS ]',
            bg=PANEL,
            fg=CYAN,
            font=MONO_B,
            anchor='w',
        ).pack(side='left')
        rescan = tk.Label(head, text='⟳ rescan', bg=PANEL, fg=DIM, font=MONO, cursor='hand2')
        rescan.pack(side='right')
        rescan.bind('<Button-1>', lambda _e: self.rescan_envs())
        self.env_count = tk.Label(left, text='scanning…', bg=PANEL, fg=DIM, font=SMALL, anchor='w')
        self.env_count.pack(fill='x', pady=(2, 6))
        holder = tk.Frame(left, bg=PANEL)
        holder.pack(fill='both', expand=True)
        scrollbar = tk.Scrollbar(
            holder,
            orient='vertical',
            bg=SLATE,
            troughcolor=BG,
            activebackground=CYAN,
            highlightthickness=0,
            bd=0,
            width=10,
        )
        self.env_list = tk.Listbox(
            holder,
            bg=PANEL,
            fg=TEXT,
            font=MONO,
            bd=0,
            highlightthickness=0,
            activestyle='none',
            selectmode='browse',
            selectbackground=SLATE,
            selectforeground=EMERALD,
            yscrollcommand=scrollbar.set,
            exportselection=False,
        )
        scrollbar.configure(command=self.env_list.yview)
        scrollbar.pack(side='right', fill='y')
        self.env_list.pack(side='left', fill='both', expand=True)
        self.env_list.bind('<<ListboxSelect>>', lambda _e: self.on_env_select())

        right = tk.Frame(body, bg=BG)
        right.pack(side='left', fill='both', expand=True)

        details = tk.Frame(
            right,
            bg=PANEL,
            highlightthickness=1,
            highlightbackground=SLATE,
            padx=12,
            pady=8,
        )
        details.pack(fill='x', padx=6, pady=4)
        self.env_title = tk.Label(
            details,
            text='[ SELECT AN ENVIRONMENT ]',
            bg=PANEL,
            fg=CYAN,
            font=MONO_B,
            anchor='w',
        )
        self.env_title.pack(fill='x')
        self.env_info = tk.Text(
            details,
            bg=PANEL,
            fg=TEXT,
            font=MONO,
            height=5,
            bd=0,
            highlightthickness=0,
            wrap='none',
            cursor='arrow',
        )
        self.env_info.pack(fill='x', pady=(4, 0))
        for tag, color in (('head', DIM), ('ok', EMERALD), ('cyan', CYAN), ('warm', AMBER)):
            self.env_info.tag_configure(tag, foreground=color)
        self.env_info.configure(state='disabled')

        pkgs = tk.Frame(
            right,
            bg=PANEL,
            highlightthickness=1,
            highlightbackground=SLATE,
            padx=12,
            pady=8,
        )
        pkgs.pack(fill='both', expand=True, padx=6, pady=4)
        row = tk.Frame(pkgs, bg=PANEL)
        row.pack(fill='x', pady=(0, 4))
        tk.Label(row, text='[ INSTALLED PACKAGES ]', bg=PANEL, fg=CYAN, font=MONO_B).pack(
            side='left',
        )
        self.pkg_count = tk.Label(row, text='', bg=PANEL, fg=DIM, font=MONO)
        self.pkg_count.pack(side='left', padx=8)
        self.search = tk.StringVar()
        self.search.trace_add('write', lambda *_: self.render_packages())
        entry = tk.Entry(
            row,
            textvariable=self.search,
            bg=BG,
            fg=EMERALD,
            font=MONO,
            insertbackground=EMERALD,
            relief='flat',
            highlightthickness=1,
            highlightbackground=SLATE,
            highlightcolor=EMERALD,
            width=20,
        )
        entry.pack(side='right', ipady=2)
        self.search_entry = entry
        tk.Label(row, text='⌕', bg=PANEL, fg=EMERALD, font=MONO_B).pack(side='right', padx=6)
        self.pkg_text = self.scroll_text(pkgs, height=14)

        running = tk.Frame(
            right,
            bg=PANEL,
            highlightthickness=1,
            highlightbackground=SLATE,
            padx=12,
            pady=8,
        )
        running.pack(fill='x', padx=6, pady=4)
        tk.Label(
            running,
            text='[ RUNNING IN THIS ENVIRONMENT ]',
            bg=PANEL,
            fg=CYAN,
            font=MONO_B,
            anchor='w',
        ).pack(fill='x')
        self.env_procs = self.scroll_text(running, height=5)

    def build_robotics(self, page):
        frame = section(page, 'ROS 2 // INSTALLED DISTRIBUTIONS', expand=False)
        self.ros_text = self.scroll_text(frame, height=4)
        frame = section(page, 'GAZEBO // SIMULATION', expand=False)
        self.gz_text = self.scroll_text(frame, height=9)
        frame = section(page, 'ROS 2 // RUNNING PROCESSES')
        self.nodes_text = self.scroll_text(frame, height=10)

    # ---- background work ------------------------------------------------------------------

    def page_opener(self, name):
        return lambda _event: self.show_page(name)

    def bind_key(self, key, action):
        """Bind a hotkey that stays quiet while the user is typing in an entry."""

        def handler(_event):
            if isinstance(self.root.focus_get(), tk.Entry):
                return None
            action()
            return 'break'

        for k in dict.fromkeys((key, key.upper())):
            self.root.bind(k, handler)

    def focus_search(self):
        if self.page != 'Environments':
            self.show_page('Environments')
        self.search_entry.focus_set()

    def run_in_background(self, tag, fn):
        def work():
            try:
                self.jobs.put((tag, fn()))
            except Exception as ex:  # noqa: BLE001 # pylint: disable=broad-exception-caught
                # shown in the UI rather than lost
                self.jobs.put((tag, ex))

        threading.Thread(target=work, daemon=True).start()

    def scan_processes_forever(self):
        while True:
            try:
                infos = probe.snapshot_processes()
                nodes, gazebo = probe.robotics_status(infos)
                by_env = probe.python_processes_by_env(infos, self.envs)
                self.jobs.put(('procs', (nodes, gazebo, by_env)))
            except Exception as ex:  # noqa: BLE001 # pylint: disable=broad-exception-caught
                self.jobs.put(('procs', ex))
            busy = self.page in ('Robotics', 'Environments')
            self.scan_now.wait(SCAN_SECONDS if busy else SCAN_IDLE_SECONDS)
            self.scan_now.clear()

    def poll_jobs(self):
        try:
            while True:
                tag, result = self.jobs.get_nowait()
                if isinstance(result, Exception):
                    self.chips['PYTHON'][1].configure(text=f'error: {result}', fg=CRIMSON)
                    continue
                if tag == 'envs':
                    self.on_envs(result)
                elif tag == 'installs':
                    self.ros_installed, self.gz_installed = result
                    self.render_robotics()
                elif tag == 'procs':
                    self.ros_nodes, self.gz_procs, self.procs_by_env = result
                    self.alerts.check_gazebo(
                        [
                            (g['info'].pid, g['role'], g['world'], g['info'].started)
                            for g in self.gz_procs
                            if 'server' in g['role']
                        ],
                    )
                    self.render_robotics()
                    self.render_env_list()
                    self.render_env_procs()
                elif tag.startswith('pkgs:'):
                    self.package_cache[tag[5:]] = result
                    if self.env_selected is not None and self.env_selected.key == tag[5:]:
                        self.render_packages()
        except queue.Empty:
            pass
        self.root.after(150, self.poll_jobs)

    # ---- environments ---------------------------------------------------------------------

    def rescan_envs(self):
        self.env_count.configure(text='scanning…')
        self.package_cache.clear()
        self.run_in_background('envs', probe.discover_envs)

    def on_envs(self, envs):
        order = {kind: i for i, kind in enumerate(KIND_ORDER)}
        self.envs = sorted(envs, key=lambda e: (order.get(e.kind, 99), e.name.lower()))
        self.scan_now.set()  # match running processes to the new list right away
        kinds = collections.Counter(e.kind for e in self.envs)
        self.env_count.configure(
            text=f'{len(self.envs)} found  ·  '
            + '  '.join(f'{KIND_TITLE[k].lower()} {n}' for k, n in kinds.items()),
        )
        self.render_env_list()
        if self.env_selected is None and self.envs:
            self.select_env(self.envs[0])
        elif self.env_selected is not None:
            match = next((e for e in self.envs if e.key == self.env_selected.key), None)
            if match:
                self.select_env(match)

    def render_env_list(self):
        lb = self.env_list
        selected = self.env_selected.key if self.env_selected else None
        top = lb.yview()[0]
        lb.delete(0, 'end')
        self.env_rows = []
        kind = None
        for env in self.envs:
            if env.kind != kind:
                kind = env.kind
                if self.env_rows:
                    lb.insert('end', '')
                    self.env_rows.append(None)
                lb.insert('end', f'▸ {KIND_TITLE.get(kind, kind.upper())}')
                lb.itemconfigure('end', fg=CYAN, selectforeground=CYAN, selectbackground=PANEL)
                self.env_rows.append(None)
            busy = len(self.procs_by_env.get(env.key, ()))
            dot = '●' if busy else '·'
            lb.insert('end', f' {dot} {elide_middle(env.name, 22):<22} {env.version:>8}')
            if busy:
                lb.itemconfigure('end', fg=EMERALD)
            self.env_rows.append(env)
            if env.key == selected:
                lb.selection_set('end')
        lb.yview_moveto(top)
        active = sum(1 for e in self.envs if self.procs_by_env.get(e.key))
        dot, text = self.chips['PYTHON']
        dot.configure(fg=EMERALD if active else DIM)
        text.configure(text=f'{len(self.envs)} envs · {active} active', fg=TEXT)

    def on_env_select(self):
        picked = self.env_list.curselection()
        if not picked:
            return
        env = self.env_rows[picked[0]]
        if env is None:
            self.env_list.selection_clear(0, 'end')
            if self.env_selected is not None and self.env_selected in self.env_rows:
                self.env_list.selection_set(self.env_rows.index(self.env_selected))
            return
        self.select_env(env)

    def select_env(self, env):
        self.env_selected = env
        if env in self.env_rows:
            self.env_list.selection_clear(0, 'end')
            self.env_list.selection_set(self.env_rows.index(env))
        self.env_title.configure(
            text=f'[ {KIND_TITLE.get(env.kind, env.kind.upper())} // {env.name} ]',
        )
        info = [
            ('python   ', 'head'),
            (f'{env.version}', 'ok'),
            (f'   {env.python}\n', 'head'),
            ('prefix   ', 'head'),
            (f'{env.prefix}\n', 'text'),
        ]
        for i, site in enumerate(env.site_dirs or ['(no site-packages found)']):
            info += [('site     ' if i == 0 else '         ', 'head'), (f'{site}\n', 'cyan')]
        if env.kind in ('venv', 'uv-tool', 'pipx'):
            info += [('activate ', 'head'), (f'source {env.prefix}/bin/activate\n', 'warm')]
        elif env.kind == 'conda':
            info += [('activate ', 'head'), (f'conda activate {env.prefix}\n', 'warm')]
        elif env.kind == 'ros':
            info += [('activate ', 'head'), (f'source {env.prefix}/setup.bash\n', 'warm')]
        self.env_info.configure(height=min(len(env.site_dirs), 4) + 3)
        self.env_info.tag_configure('text', foreground=TEXT)
        self.write(self.env_info, info)
        if env.key not in self.package_cache:
            self.pkg_count.configure(text='reading…')
            self.write(self.pkg_text, [('  reading package metadata…\n', 'head')])
            self.run_in_background(f'pkgs:{env.key}', lambda: probe.list_packages(env))
        else:
            self.render_packages()
        self.render_env_procs()

    def render_packages(self):
        env = self.env_selected
        if env is None or env.key not in self.package_cache:
            return
        pkgs = self.package_cache[env.key]
        needle = self.search.get().strip().lower()
        shown = [p for p in pkgs if needle in p.name.lower()] if needle else pkgs
        sources = collections.Counter(p.source for p in pkgs)
        self.pkg_count.configure(
            text=f'{len(shown)} of {len(pkgs)}'
            if needle
            else f'{len(pkgs)} · ' + ' · '.join(f'{n} {s}' for s, n in sources.most_common()),
        )
        chunks = [(f'{"PACKAGE":<40} {"VERSION":<24} SOURCE\n', 'head')]
        for p in shown:
            chunks += [
                (f'{p.name[:40]:<40} ', 'text'),
                (f'{p.version[:24]:<24} ', 'ok'),
                (f'{p.source}\n', SOURCE_TAG.get(p.source, 'head')),
            ]
        if not shown:
            chunks.append(
                ('  no matching packages\n' if needle else '  no packages found\n', 'head'),
            )
        self.write(self.pkg_text, chunks)

    def render_env_procs(self):
        env = self.env_selected
        if env is None:
            return
        procs = sorted(self.procs_by_env.get(env.key, []), key=lambda i: -i.cpu)
        chunks = [(f'{"PID":>8} {"USER":<10} {"CPU":>6} {"MEM":>9} {"UP":>9}  COMMAND\n', 'head')]
        for i in procs:
            chunks += [
                (f'{i.pid:>8} {i.username[:10]:<10} ', 'text'),
                (f'{i.cpu:>5.1f}% ', level_tag(i.cpu)),
                (f'{human_bytes(i.rss):>9} {i.uptime:>9}  ', 'text'),
                (f'{elide_middle(i.command, 140)}\n', 'cyan'),
            ]
        if not procs:
            chunks.append(('  nothing running from this environment\n', 'head'))
        self.write(self.env_procs, chunks)

    # ---- robotics -------------------------------------------------------------------------

    def render_robotics(self):
        running = collections.Counter(n['distro'] for n in self.ros_nodes if n['kind'] != 'daemon')
        chunks = [
            (
                (
                    f'{"DISTRO":<10} {"RCLCPP":<10} {"RCLPY":<9} {"PACKAGES":>8}  {"PYTHON":<11} '
                    f'{"ROS↔GZ":<7} STATUS\n'
                ),
                'head',
            ),
        ]
        for d in self.ros_installed:
            n = running.get(d['distro'], 0)
            chunks += [
                (f'{d["distro"]:<10} ', 'title'),
                (
                    f'{d["rclcpp"]:<10} {d["rclpy"]:<9} {d["packages"]:>8}  {d["python"]:<11} ',
                    'text',
                ),
                (f'{"yes" if d["gz_bridge"] else "-":<7} ', 'ok' if d['gz_bridge'] else 'head'),
                (f'● {n} running\n' if n else '○ idle\n', 'ok' if n else 'head'),
            ]
        if not self.ros_installed:
            chunks.append(('  no ROS 2 installation in /opt/ros\n', 'head'))
        self.write(self.ros_text, chunks)

        chunks = [('INSTALLED\n', 'head')]
        for g in self.gz_installed:
            chunks += [
                (f'  {g["product"]:<34} ', 'title'),
                (f'{g["version"]:<22} ', 'ok'),
                (f'{g["package"]}\n', 'head'),
            ]
        if not self.gz_installed:
            chunks.append(('  no Gazebo packages found\n', 'head'))
        chunks.append(
            (
                (
                    f'\nRUNNING\n    {"PID":>8} {"ROLE":<13} {"WORLD":<22} {"DISTRO":<8} '
                    f'{"CPU":>6} {"MEM":>9} {"UP":>9}\n'
                ),
                'head',
            ),
        )
        for g in self.gz_procs:
            i = g['info']
            chunks += [
                ('  ● ', 'ok'),
                (f'{i.pid:>8} ', 'text'),
                (f'{g["role"]:<13} ', 'warm'),
                (f'{g["world"][:22]:<22} ', 'cyan'),
                (f'{g["distro"] or "-":<8} ', 'violet'),
                (f'{i.cpu:>5.1f}% ', level_tag(i.cpu)),
                (f'{human_bytes(i.rss):>9} {i.uptime:>9}\n', 'text'),
            ]
            for key, value in g['env'].items():
                if key.startswith(('GZ', 'IGN')):
                    chunks += [
                        (f'{"":<13}{key} = ', 'head'),
                        (f'{elide_middle(value, 80)}\n', 'text'),
                    ]
        if not self.gz_procs:
            chunks.append(('  ○ Gazebo is not running\n', 'head'))
        self.write(self.gz_text, chunks)

        chunks = [
            (
                (
                    f'{"PID":>8} {"KIND":<7} {"PACKAGE":<18} {"NODE / TARGET":<24} {"DISTRO":<7} '
                    f'{"DOM":>3} {"RMW":<12} {"CPU":>6} {"MEM":>9} {"UP":>8}\n'
                ),
                'head',
            ),
        ]
        for n in sorted(self.ros_nodes, key=lambda n: (n['kind'] == 'daemon', -n['info'].cpu)):
            i, env = n['info'], n['env']
            chunks += [
                (f'{i.pid:>8} ', 'text'),
                (f'{n["kind"]:<7} ', 'warm' if n['kind'] in ('launch', 'run') else 'head'),
                (f'{n["package"][:18]:<18} ', 'cyan'),
                (f'{n["node"][:24]:<24} ', 'title'),
                (f'{n["distro"] or "-":<7} ', 'violet'),
                (f'{env.get("ROS_DOMAIN_ID", "0"):>3} ', 'text'),
                (
                    f'{env.get("RMW_IMPLEMENTATION", "default").removeprefix("rmw_")[:12]:<12} ',
                    'head',
                ),
                (f'{i.cpu:>5.1f}% ', level_tag(i.cpu)),
                (f'{human_bytes(i.rss):>9} {i.uptime:>8}\n', 'text'),
            ]
        if not self.ros_nodes:
            chunks.append(('  ○ no ROS 2 processes running\n', 'head'))
        self.write(self.nodes_text, chunks)

        dot, text = self.chips['ROS 2']
        live = [n for n in self.ros_nodes if n['kind'] != 'daemon']
        distros = sorted({n['distro'] for n in live if n['distro']})
        installed = ' '.join(d['distro'] for d in self.ros_installed) or 'not installed'
        dot.configure(fg=EMERALD if live else DIM)
        text.configure(
            text=f'{"/".join(distros)} · {len(live)} running' if live else f'{installed} · idle',
            fg=TEXT if live else DIM,
        )
        dot, text = self.chips['GAZEBO']
        gz = (
            self.gz_installed[0]['product'].split(' (')[0] if self.gz_installed else 'not installed'
        )
        if self.gz_procs:
            g = self.gz_procs[0]
            dot.configure(fg=EMERALD)
            text.configure(text=f'{gz} · {g["role"]} · {g["world"]}', fg=TEXT)
        else:
            dot.configure(fg=DIM)
            text.configure(text=f'{gz} · idle', fg=DIM)

    def build_resources(self, page):
        self.graphs = []

        gpu_series = []
        for d in self.devices:
            prefix = f'GPU{d.index} ' if len(self.devices) > 1 else ''
            gpu_series += [
                (f'{prefix}Core', EMERALD),
                (f'{prefix}VRAM', CYAN),
                (f'{prefix}Temp', CRIMSON),
            ]
        if gpu_series:
            frame = section(page, 'GPU')
            self.gpu_graph = LineGraph(frame, gpu_series, fmt=lambda v: f'{v:g}')
            self.gpu_legend = Legend(frame, gpu_series, columns=3)
            self.graphs.append(self.gpu_graph)

        ncores = psutil.cpu_count() or 1
        cpu_series = list(zip([f'CPU{i + 1}' for i in range(ncores)], core_colors(ncores)))
        frame = section(page, 'CPU')
        self.cpu_graph = LineGraph(frame, cpu_series, fmt=percent_text)
        self.cpu_legend = Legend(frame, cpu_series, columns=5)
        for label in self.cpu_legend.values:
            label.configure(width=7)

        mem_series = [('Memory', VIOLET), ('Swap', EMERALD)]
        frame = section(page, 'MEMORY AND SWAP')
        self.mem_graph = LineGraph(frame, mem_series, fmt=percent_text)
        self.mem_legend = Legend(frame, mem_series, columns=2)

        net_series = [('Receiving', CYAN), ('Sending', AMBER)]
        frame = section(page, 'NETWORK')
        self.net_graph = LineGraph(frame, net_series, fmt=rate_bits, cap=None, floor=1250)
        self.net_legend = Legend(frame, net_series, columns=2)

        disk_series = [('Reading', CYAN), ('Writing', AMBER)]
        frame = section(page, 'DISK')
        self.disk_graph = LineGraph(
            frame,
            disk_series,
            fmt=lambda v: human_bytes(v, '/s'),
            cap=None,
            floor=1024,
            base=1024,
        )
        self.disk_legend = Legend(frame, disk_series, columns=2)

        self.graphs += [self.cpu_graph, self.mem_graph, self.net_graph, self.disk_graph]

    # ---- behavior ------------------------------------------------------------------------

    def show_page(self, name):
        if name in ('Robotics', 'Environments') and self.page != name:
            self.scan_now.set()
        self.page = name
        self.pages[name].tkraise()
        for tab_name, (tab, underline) in self.tabs.items():
            active = tab_name == name
            tab.configure(bg=PANEL if active else BG, fg=EMERALD if active else DIM)
            underline.configure(bg=EMERALD if active else BG)
        if name == 'Resources':
            for graph in self.graphs:
                graph.draw()
        elif name == 'File Systems':
            self.refresh_filesystems()

    def set_topmost(self, on):
        self.topmost = on
        self.root.attributes('-topmost', on)
        self.render_hotkeys()

    def toggle_alerts(self):
        self.alerts.enabled = not self.alerts.enabled
        self.render_hotkeys()

    def render_hotkeys(self):
        self.hotkeys.configure(
            text=f'[1-6] Views   [/] Search   [E] Rescan envs   [R] Refresh   '
            f'[T] On top: {on_off_text(self.topmost)}   [N] Alerts: {on_off_text(self.alerts.enabled)}'
            f'   [Q] Exit',
        )

    @staticmethod
    def net_totals():
        counters = psutil.net_io_counters(pernic=True)
        rx = sum(c.bytes_recv for nic, c in counters.items() if nic != 'lo')
        tx = sum(c.bytes_sent for nic, c in counters.items() if nic != 'lo')
        return rx, tx

    @staticmethod
    def disk_totals():
        counters = psutil.disk_io_counters(perdisk=True) or {}
        disks = [c for name, c in counters.items() if not name.startswith(('loop', 'ram', 'zram'))]
        return sum(c.read_bytes for c in disks), sum(c.write_bytes for c in disks)

    def sample_resources(self, gpu_stats):
        now = time.monotonic()
        dt = now - self.last_sample
        if dt < 0.5:
            return
        self.last_sample = now

        if self.devices:
            values, texts = [], []
            for temp, util, mem in gpu_stats:
                values += [util, mem, temp]
                texts += [f'{util:.0f} %', f'{mem:.1f} %', f'{temp:.0f} °C']
            self.gpu_graph.push(values)
            self.gpu_legend.set(texts)

        cores = psutil.cpu_percent(percpu=True)
        self.cpu_graph.push(cores)
        self.cpu_legend.set([f'{v:.1f}%' for v in cores])

        vm, sw = psutil.virtual_memory(), psutil.swap_memory()
        self.mem_graph.push([vm.percent, sw.percent])
        self.mem_legend.set(
            [
                f'{vm.used / 2**30:.1f} GiB ({vm.percent:.1f}%) of {vm.total / 2**30:.1f} GiB',
                f'{sw.used / 2**30:.1f} GiB ({sw.percent:.1f}%) of {sw.total / 2**30:.1f} GiB',
            ],
        )

        rx, tx = self.net_totals()
        rx_rate, tx_rate = (rx - self.last_net[0]) / dt, (tx - self.last_net[1]) / dt
        self.last_net = (rx, tx)
        self.net_graph.push([rx_rate, tx_rate])
        self.net_legend.set(
            [
                f'{rate_bits(rx_rate)}  total {human_bytes(rx)}',
                f'{rate_bits(tx_rate)}  total {human_bytes(tx)}',
            ],
        )

        rd, wr = self.disk_totals()
        rd_rate, wr_rate = (rd - self.last_disk[0]) / dt, (wr - self.last_disk[1]) / dt
        self.last_disk = (rd, wr)
        self.disk_graph.push([rd_rate, wr_rate])
        self.disk_legend.set(
            [
                f'{human_bytes(rd_rate, "/s")}  total {human_bytes(rd)}',
                f'{human_bytes(wr_rate, "/s")}  total {human_bytes(wr)}',
            ],
        )

        if self.page == 'Resources':
            for graph in self.graphs:
                graph.draw()

    def refresh_processes(self):
        processes = {}
        for d in self.devices:
            processes.update(d.processes())
        snaps = GpuProcess.take_snapshots(processes.values(), failsafe=True)
        snaps.sort(key=lambda p: num(p.gpu_memory), reverse=True)

        for t, limit in ((self.proc_text, 30), (self.proc_full, 500)):
            t.configure(state='normal')
            t.delete('1.0', 'end')
            t.insert(
                'end',
                f'{"GPU":>3} {"PID":>8} {"USER":<12} {"VRAM":>10} {"SM":>5}  '
                f'{"BADGE":<15} COMMAND\n',
                'head',
            )
            if not snaps:
                t.insert('end', '  no GPU processes\n', 'ok')
            for p in snaps[:limit]:
                mem_gib = num(p.gpu_memory) / 2**30
                sm = num(p.gpu_sm_utilization)
                if mem_gib >= 8:
                    badge, tag = '[HIGH-VRAM]', 'hot'
                elif sm >= 75:
                    badge, tag = '[COMPUTE-HEAVY]', 'warm'
                elif p.username in ('root', 'gdm', 'Xorg') or 'Xorg' in str(p.name):
                    badge, tag = '[DAEMON]', 'head'
                else:
                    badge, tag = '', 'ok'
                t.insert(
                    'end',
                    f'{p.device.index:>3} {p.pid:>8} {str(p.username)[:12]:<12} '
                    f'{p.gpu_memory_human:>10} {sm:>4.0f}%  ',
                )
                t.insert('end', f'{badge:<15} ', tag)
                t.insert('end', f'{str(p.command)[:200]}\n')
            t.configure(state='disabled')

    def refresh_filesystems(self):
        t = self.fs_text
        t.configure(state='normal')
        t.delete('1.0', 'end')
        t.insert(
            'end',
            f'{"DEVICE":<16} {"DIRECTORY":<28} {"TYPE":<6} {"TOTAL":>10} '
            f'{"AVAILABLE":>10} {"USED":>10}  USAGE\n',
            'head',
        )
        for part in psutil.disk_partitions(all=False):
            if part.fstype in (
                'squashfs',
                'tmpfs',
                'devtmpfs',
                'overlay',
            ) or part.mountpoint.startswith('/snap'):
                continue
            try:
                usage = psutil.disk_usage(part.mountpoint)
            except OSError:
                continue
            filled = round(20 * usage.percent / 100)
            tag = 'hot' if usage.percent >= 90 else 'warm' if usage.percent >= 75 else 'cyan'
            t.insert(
                'end',
                f'{part.device[-16:]:<16} {elide_middle(part.mountpoint, 28):<28} '
                f'{part.fstype[:6]:<6} {human_bytes(usage.total):>10} '
                f'{human_bytes(usage.free):>10} {human_bytes(usage.used):>10}  ',
            )
            t.insert('end', '█' * filled, tag)
            t.insert('end', '░' * (20 - filled), 'head')
            t.insert('end', f' {usage.percent:4.1f}%\n')
        t.configure(state='disabled')

    def refresh(self, reschedule=True):
        stats = [card.refresh() for card in self.cards]
        label, color = threat_level(stats)
        for card, (temp, _util, mem) in zip(self.cards, stats):
            self.alerts.check_gpu(card.device.index, card.name, temp, mem)
        self.threat.configure(text=f'THREAT LEVEL: {label}', fg=color)

        cpu = psutil.cpu_percent()
        vm = psutil.virtual_memory()
        self.cpu.set(cpu, f'{cpu:3.0f}%  ({psutil.cpu_count()} threads)', level_color(cpu))
        self.ram.set(
            vm.percent,
            f'{vm.used / 2**30:.1f} / {vm.total / 2**30:.1f} GiB',
            level_color(vm.percent, VIOLET),
        )
        self.sample_resources(stats)
        self.refresh_processes()
        if self.page == 'File Systems':
            self.refresh_filesystems()

        if reschedule:
            self.root.after(REFRESH_MS, self.refresh)


ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets')


def set_window_icon(root):
    """Give the window its own icon; the desktop entry matches it via WM_CLASS."""
    icons = []
    for size in (256, 64):
        path = os.path.join(ICON_DIR, f'guardian-{size}.png')
        if os.path.exists(path):
            try:
                icons.append(tk.PhotoImage(master=root, file=path))
            except tk.TclError:
                pass
    if icons:
        root.iconphoto(True, *icons)
        root.guardian_icons = icons  # keep references alive


def main():
    # className sets WM_CLASS, which the dock uses to find guardian.desktop.
    root = tk.Tk(className='Workstationguardian')
    set_window_icon(root)
    GuardianApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
