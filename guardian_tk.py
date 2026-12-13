#!/usr/bin/env python3
"""WORKSTATION GUARDIAN // CYBER-OPS -- lightweight Tkinter monitor built on the nvitop API."""

from __future__ import annotations

import collections
import colorsys
import math
import socket
import time
import tkinter as tk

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

MONO = ('DejaVu Sans Mono', 10)
MONO_B = ('DejaVu Sans Mono', 10, 'bold')
TITLE = ('DejaVu Sans Mono', 13, 'bold')

REFRESH_MS = 1000
HISTORY = 120
RES_HISTORY = 60
TABS = ('Overview', 'Resources', 'Processes', 'File Systems')
SMALL = ('DejaVu Sans Mono', 8)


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
    """Horizontal meter: label, filled bar, value text."""

    def __init__(self, parent, label):
        self.percent = 0.0
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill='x', pady=2)
        tk.Label(row, text=label, width=6, anchor='w', bg=PANEL, fg=DIM, font=MONO).pack(side='left')
        self.value = tk.Label(row, text='', width=26, anchor='w', bg=PANEL, fg=TEXT, font=MONO)
        self.value.pack(side='right')
        self.canvas = tk.Canvas(row, width=120, height=14, bg=BG, highlightthickness=1,
                                highlightbackground=SLATE)
        self.canvas.pack(side='left', fill='x', expand=True, padx=6)
        self.fill = self.canvas.create_rectangle(0, 0, 0, 16, width=0, fill=EMERALD)
        self.canvas.bind('<Configure>', lambda _e: self._resize())

    def _resize(self):
        self.canvas.coords(self.fill, 0, 0, self.canvas.winfo_width() * self.percent / 100.0, 16)

    def set(self, percent, text, color):
        self.percent = max(0.0, min(percent, 100.0))
        self._resize()
        self.canvas.itemconfigure(self.fill, fill=color)
        self.value.configure(text=text, fg=color)


class Sparkline:
    def __init__(self, parent, height=60):
        self.height = height
        self.util_hist = self.mem_hist = ()
        self.canvas = tk.Canvas(parent, width=120, height=height, bg=BG, highlightthickness=1,
                                highlightbackground=SLATE)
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
        self.util_hist = collections.deque(maxlen=HISTORY)
        self.mem_hist = collections.deque(maxlen=HISTORY)

        self.frame = tk.Frame(parent, bg=PANEL, highlightthickness=1, highlightbackground=SLATE,
                              padx=12, pady=10)
        self.frame.pack(side='left', fill='both', expand=True, padx=6, pady=6)

        tk.Label(self.frame, text=f'[ GPU {device.index} // {device.name()} ]', bg=PANEL,
                 fg=CYAN, font=MONO_B, anchor='w').pack(fill='x')
        self.info = tk.Label(self.frame, text='', bg=PANEL, fg=DIM, font=MONO, anchor='w')
        self.info.pack(fill='x', pady=(2, 6))

        self.util = Bar(self.frame, 'CORE')
        self.mem = Bar(self.frame, 'VRAM')
        self.temp = Bar(self.frame, 'TEMP')
        self.power = Bar(self.frame, 'POWER')
        self.fan = Bar(self.frame, 'FAN')
        self.spark = Sparkline(self.frame)
        tk.Label(self.frame, text='— core   — vram   (last 2 min)', bg=PANEL, fg=DIM,
                 font=('DejaVu Sans Mono', 8), anchor='w').pack(fill='x')

    def refresh(self):
        d = self.device
        util = num(d.gpu_utilization())
        mem_pct = num(d.memory_percent())
        temp = num(d.temperature())
        power_w = num(d.power_usage()) / 1000.0
        limit_w = num(d.power_limit()) / 1000.0
        fan = num(d.fan_speed())

        self.util_hist.append(util)
        self.mem_hist.append(mem_pct)

        self.info.configure(text=f'driver {Device.driver_version()}  ·  '
                                 f'perf {d.performance_state()}  ·  bus {d.bus_id()}')
        self.util.set(util, f'{util:3.0f}%', level_color(util))
        self.mem.set(mem_pct, f'{d.memory_used_human()} / {d.memory_total_human()}',
                     level_color(mem_pct, CYAN))
        self.temp.set(temp, f'{temp:3.0f}°C', temp_color(temp))
        power_pct = 100.0 * power_w / limit_w if limit_w else 0.0
        self.power.set(power_pct, f'{power_w:.0f} / {limit_w:.0f} W', level_color(power_pct))
        self.fan.set(fan, f'{fan:3.0f}%' if d.fan_speed() is not NA else 'N/A', EMERALD)
        self.spark.update(self.util_hist, self.mem_hist)
        return temp, util, mem_pct


def elide_middle(text, width):
    if len(text) <= width:
        return text
    keep = width - 1
    return text[:keep // 2] + '…' + text[-(keep - keep // 2):]


def core_colors(n):
    return [
        '#%02x%02x%02x' % tuple(round(255 * c) for c in colorsys.hsv_to_rgb(i / max(n, 1), 0.6, 1.0))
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
        `cap` None: rate graph, axis grows without limit in round numbers of `base`."""
        self.fmt = fmt
        self.base = base
        self.cap = cap
        self.floor = floor
        self.data = [collections.deque(maxlen=RES_HISTORY) for _ in series]
        self.canvas = tk.Canvas(parent, height=height, bg=BG, highlightthickness=1,
                                highlightbackground=SLATE)
        self.canvas.pack(fill='both', expand=True)
        self.lines = [self.canvas.create_line(0, 0, 0, 0, fill=color, width=1, smooth=True)
                      for _name, color in series]
        self.canvas.bind('<Configure>', lambda _e: self.draw())

    def push(self, values):
        for series, value in zip(self.data, values):
            series.append(value)

    def scale_max(self):
        peak = max((max(series) for series in self.data if series), default=0.0)
        top = max(peak * 1.15, self.floor)
        if self.cap:
            return next((s for s in self.PERCENT_STEPS if s >= top and s <= self.cap), self.cap)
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
            c.create_text(plot_w + 6, y, text=self.fmt(ymax * i / ticks), anchor='w', fill=DIM,
                          font=SMALL, tags='grid')
        for i, secs in enumerate((60, 45, 30, 15)):
            x = plot_w * i / 4
            c.create_line(x, top, x, bottom, fill='#141c27', tags='grid')
            c.create_text(x + 3, bottom + 8, text=f'{secs} secs', anchor='w', fill=DIM,
                          font=SMALL, tags='grid')
        c.tag_lower('grid')

        step = plot_w / (RES_HISTORY - 1)
        for line, series in zip(self.lines, self.data):
            if len(series) < 2:
                c.coords(line, 0, 0, 0, 0)
                continue
            offset = RES_HISTORY - len(series)
            points = []
            for i, value in enumerate(series):
                points += [(offset + i) * step,
                           bottom - (bottom - top) * min(value, ymax) / ymax]
            c.coords(line, *points)


class Legend:
    """Colour swatch + name + live value, laid out in columns."""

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


def section(parent, title):
    frame = tk.Frame(parent, bg=PANEL, highlightthickness=1, highlightbackground=SLATE,
                     padx=12, pady=6)
    frame.pack(fill='both', expand=True, padx=14, pady=3)
    tk.Label(frame, text=f'[ {title} ]', bg=PANEL, fg=CYAN, font=MONO_B,
             anchor='w').pack(fill='x', pady=(0, 3))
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
        tk.Label(header, text='WORKSTATION GUARDIAN // CYBER-OPS TELEMETRY', bg=BG, fg=EMERALD,
                 font=TITLE).pack(side='left')
        self.threat = tk.Label(header, text='', bg=BG, font=TITLE)
        self.threat.pack(side='right')
        tk.Label(header, text=f'NODE: {socket.gethostname()}   ', bg=BG, fg=DIM,
                 font=MONO).pack(side='right')

        tabbar = tk.Frame(root, bg=BG)
        tabbar.pack(fill='x')
        inner = tk.Frame(tabbar, bg=BG)
        inner.pack(pady=(0, 6))
        self.tabs = {}
        for i, name in enumerate(TABS, start=1):
            tab = tk.Label(inner, text=f' {i}  {name} ', bg=BG, fg=DIM, font=MONO_B,
                           padx=12, pady=4, cursor='hand2')
            tab.pack(side='left', padx=3)
            tab.bind('<Button-1>', lambda _e, n=name: self.show_page(n))
            self.tabs[name] = tab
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
        self.build_overview(self.pages['Overview'])
        self.build_resources(self.pages['Resources'])
        self.proc_full = self.process_text(self.pages['Processes'], '[ GPU PROCESSES ]', height=30)
        self.fs_text = self.process_text(self.pages['File Systems'], '[ FILE SYSTEMS ]', height=20)

        self.hotkeys = tk.Label(root, text='', bg=BG, fg=DIM, font=MONO, anchor='w')
        self.hotkeys.pack(fill='x', padx=14, pady=(2, 6))
        root.bind('<q>', lambda _e: root.destroy())
        root.bind('<Q>', lambda _e: root.destroy())
        root.bind('<r>', lambda _e: self.refresh(reschedule=False))
        root.bind('<t>', lambda _e: self.set_topmost(not self.topmost))
        root.bind('<T>', lambda _e: self.set_topmost(not self.topmost))
        for i, name in enumerate(TABS, start=1):
            root.bind(str(i), lambda _e, n=name: self.show_page(n))
        self.set_topmost(True)

        psutil.cpu_percent()
        psutil.cpu_percent(percpu=True)
        self.last_sample = time.monotonic()
        self.last_net = self.net_totals()
        self.last_disk = self.disk_totals()
        self.page = 'Overview'
        self.show_page('Overview')
        self.refresh()

    # ---- layout ---------------------------------------------------------------------------

    def build_overview(self, page):
        gpu_row = tk.Frame(page, bg=BG)
        gpu_row.pack(fill='x', padx=8, pady=4)
        self.cards = [GpuCard(gpu_row, d) for d in self.devices]
        if not self.cards:
            tk.Label(gpu_row, text='No NVIDIA GPU detected', bg=BG, fg=CRIMSON,
                     font=TITLE).pack(pady=30)

        host = tk.Frame(page, bg=PANEL, highlightthickness=1, highlightbackground=SLATE,
                        padx=12, pady=8)
        host.pack(fill='x', padx=14, pady=4)
        tk.Label(host, text='[ HOST ]', bg=PANEL, fg=CYAN, font=MONO_B, anchor='w').pack(fill='x')
        self.cpu = Bar(host, 'CPU')
        self.ram = Bar(host, 'RAM')

        self.proc_text = self.process_text(page, '[ ACTIVE PROCESS SENTINEL ]', height=10)

    def process_text(self, page, title, height):
        frame = tk.Frame(page, bg=PANEL, highlightthickness=1, highlightbackground=SLATE,
                         padx=12, pady=8)
        frame.pack(fill='both', expand=True, padx=14, pady=(4, 6))
        tk.Label(frame, text=title, bg=PANEL, fg=CYAN, font=MONO_B, anchor='w').pack(fill='x')
        text = tk.Text(frame, bg=PANEL, fg=TEXT, font=MONO, height=height, bd=0,
                       highlightthickness=0, wrap='none', cursor='arrow')
        text.pack(fill='both', expand=True)
        for tag, color in (('head', DIM), ('hot', CRIMSON), ('warm', AMBER), ('ok', EMERALD),
                           ('cyan', CYAN)):
            text.tag_configure(tag, foreground=color)
        return text

    def build_resources(self, page):
        percent = lambda v: f'{v:g} %'  # noqa: E731
        self.graphs = []

        gpu_series = []
        for d in self.devices:
            prefix = f'GPU{d.index} ' if len(self.devices) > 1 else ''
            gpu_series += [(f'{prefix}Core', EMERALD), (f'{prefix}VRAM', CYAN),
                           (f'{prefix}Temp', AMBER)]
        if gpu_series:
            frame = section(page, 'GPU')
            self.gpu_graph = LineGraph(frame, gpu_series, fmt=lambda v: f'{v:g}')
            self.gpu_legend = Legend(frame, gpu_series, columns=3)
            self.graphs.append(self.gpu_graph)

        ncores = psutil.cpu_count() or 1
        cpu_series = list(zip([f'CPU{i + 1}' for i in range(ncores)], core_colors(ncores)))
        frame = section(page, 'CPU')
        self.cpu_graph = LineGraph(frame, cpu_series, fmt=percent)
        self.cpu_legend = Legend(frame, cpu_series, columns=5)
        for label in self.cpu_legend.values:
            label.configure(width=7)

        mem_series = [('Memory', CRIMSON), ('Swap', EMERALD)]
        frame = section(page, 'MEMORY AND SWAP')
        self.mem_graph = LineGraph(frame, mem_series, fmt=percent)
        self.mem_legend = Legend(frame, mem_series, columns=2)

        net_series = [('Receiving', CYAN), ('Sending', AMBER)]
        frame = section(page, 'NETWORK')
        self.net_graph = LineGraph(frame, net_series, fmt=rate_bits, cap=None, floor=1250)
        self.net_legend = Legend(frame, net_series, columns=2)

        disk_series = [('Reading', CYAN), ('Writing', AMBER)]
        frame = section(page, 'DISK')
        self.disk_graph = LineGraph(frame, disk_series, fmt=lambda v: human_bytes(v, '/s'),
                                    cap=None, floor=1024, base=1024)
        self.disk_legend = Legend(frame, disk_series, columns=2)

        self.graphs += [self.cpu_graph, self.mem_graph, self.net_graph, self.disk_graph]

    # ---- behaviour ------------------------------------------------------------------------

    def show_page(self, name):
        self.page = name
        self.pages[name].tkraise()
        for tab_name, tab in self.tabs.items():
            active = tab_name == name
            tab.configure(bg=SLATE if active else BG, fg=TEXT if active else DIM)
        if name == 'Resources':
            for graph in self.graphs:
                graph.draw()
        elif name == 'File Systems':
            self.refresh_filesystems()

    def set_topmost(self, on):
        self.topmost = on
        self.root.attributes('-topmost', on)
        state = 'ON' if on else 'OFF'
        self.hotkeys.configure(
            text=f'[1-4] Views   [Q] Exit   [R] Refresh now   [T] Always on top: {state}')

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
        self.mem_legend.set([f'{vm.used / 2**30:.1f} GiB ({vm.percent:.1f}%) of {vm.total / 2**30:.1f} GiB',
                             f'{sw.used / 2**30:.1f} GiB ({sw.percent:.1f}%) of {sw.total / 2**30:.1f} GiB'])

        rx, tx = self.net_totals()
        rx_rate, tx_rate = (rx - self.last_net[0]) / dt, (tx - self.last_net[1]) / dt
        self.last_net = (rx, tx)
        self.net_graph.push([rx_rate, tx_rate])
        self.net_legend.set([f'{rate_bits(rx_rate)}  total {human_bytes(rx)}',
                             f'{rate_bits(tx_rate)}  total {human_bytes(tx)}'])

        rd, wr = self.disk_totals()
        rd_rate, wr_rate = (rd - self.last_disk[0]) / dt, (wr - self.last_disk[1]) / dt
        self.last_disk = (rd, wr)
        self.disk_graph.push([rd_rate, wr_rate])
        self.disk_legend.set([f'{human_bytes(rd_rate, "/s")}  total {human_bytes(rd)}',
                              f'{human_bytes(wr_rate, "/s")}  total {human_bytes(wr)}'])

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
            t.insert('end', f'{"GPU":>3} {"PID":>8} {"USER":<12} {"VRAM":>10} {"SM":>5}  '
                            f'{"BADGE":<15} COMMAND\n', 'head')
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
                t.insert('end', f'{p.device.index:>3} {p.pid:>8} {str(p.username)[:12]:<12} '
                                f'{p.gpu_memory_human:>10} {sm:>4.0f}%  ')
                t.insert('end', f'{badge:<15} ', tag)
                t.insert('end', f'{str(p.command)[:200]}\n')
            t.configure(state='disabled')

    def refresh_filesystems(self):
        t = self.fs_text
        t.configure(state='normal')
        t.delete('1.0', 'end')
        t.insert('end', f'{"DEVICE":<16} {"DIRECTORY":<28} {"TYPE":<6} {"TOTAL":>10} '
                        f'{"AVAILABLE":>10} {"USED":>10}  USAGE\n', 'head')
        for part in psutil.disk_partitions(all=False):
            if part.fstype in ('squashfs', 'tmpfs', 'devtmpfs', 'overlay') \
                    or part.mountpoint.startswith('/snap'):
                continue
            try:
                usage = psutil.disk_usage(part.mountpoint)
            except OSError:
                continue
            filled = round(20 * usage.percent / 100)
            tag = 'hot' if usage.percent >= 90 else 'warm' if usage.percent >= 75 else 'cyan'
            t.insert('end', f'{part.device[-16:]:<16} {elide_middle(part.mountpoint, 28):<28} '
                            f'{part.fstype[:6]:<6} {human_bytes(usage.total):>10} '
                            f'{human_bytes(usage.free):>10} {human_bytes(usage.used):>10}  ')
            t.insert('end', '█' * filled, tag)
            t.insert('end', '░' * (20 - filled), 'head')
            t.insert('end', f' {usage.percent:4.1f}%\n')
        t.configure(state='disabled')

    def refresh(self, reschedule=True):
        stats = [card.refresh() for card in self.cards]
        label, color = threat_level(stats)
        self.threat.configure(text=f'THREAT LEVEL: {label}', fg=color)

        cpu = psutil.cpu_percent()
        vm = psutil.virtual_memory()
        self.cpu.set(cpu, f'{cpu:3.0f}%  ({psutil.cpu_count()} threads)', level_color(cpu))
        self.ram.set(vm.percent, f'{vm.used / 2**30:.1f} / {vm.total / 2**30:.1f} GiB',
                     level_color(vm.percent, CYAN))
        self.sample_resources(stats)
        self.refresh_processes()
        if self.page == 'File Systems':
            self.refresh_filesystems()

        if reschedule:
            self.root.after(REFRESH_MS, self.refresh)


def main():
    root = tk.Tk()
    GuardianApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
