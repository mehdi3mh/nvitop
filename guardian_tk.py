#!/usr/bin/env python3
"""WORKSTATION GUARDIAN // CYBER-OPS -- lightweight Tkinter monitor built on the nvitop API."""

from __future__ import annotations

import collections
import socket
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

    def __init__(self, parent, label, width=260):
        self.width = width
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill='x', pady=2)
        tk.Label(row, text=label, width=6, anchor='w', bg=PANEL, fg=DIM, font=MONO).pack(side='left')
        self.canvas = tk.Canvas(row, width=width, height=14, bg=BG, highlightthickness=1,
                                highlightbackground=SLATE)
        self.canvas.pack(side='left', padx=6)
        self.fill = self.canvas.create_rectangle(0, 0, 0, 14, width=0, fill=EMERALD)
        self.value = tk.Label(row, text='', anchor='w', bg=PANEL, fg=TEXT, font=MONO)
        self.value.pack(side='left', fill='x', expand=True)

    def set(self, percent, text, color):
        percent = max(0.0, min(percent, 100.0))
        self.canvas.coords(self.fill, 0, 0, self.width * percent / 100.0, 16)
        self.canvas.itemconfigure(self.fill, fill=color)
        self.value.configure(text=text, fg=color)


class Sparkline:
    def __init__(self, parent, width=360, height=46):
        self.width, self.height = width, height
        self.canvas = tk.Canvas(parent, width=width, height=height, bg=BG, highlightthickness=1,
                                highlightbackground=SLATE)
        self.canvas.pack(pady=(6, 2), anchor='w')
        for frac in (0.25, 0.5, 0.75):
            y = height * frac
            self.canvas.create_line(0, y, width, y, fill='#0F172A')
        self.util_line = self.canvas.create_line(0, 0, 0, 0, fill=EMERALD, width=2)
        self.mem_line = self.canvas.create_line(0, 0, 0, 0, fill=CYAN, width=1)

    def _points(self, series):
        if len(series) < 2:
            return [0, self.height, 0, self.height]
        step = self.width / (HISTORY - 1)
        start = HISTORY - len(series)
        pts = []
        for i, v in enumerate(series):
            pts += [(start + i) * step, self.height - 2 - (self.height - 4) * v / 100.0]
        return pts

    def update(self, util_hist, mem_hist):
        self.canvas.coords(self.util_line, *self._points(util_hist))
        self.canvas.coords(self.mem_line, *self._points(mem_hist))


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


class GuardianApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title('Workstation Guardian')
        root.configure(bg=BG)
        root.minsize(820, 560)

        header = tk.Frame(root, bg=BG, padx=14, pady=10)
        header.pack(fill='x')
        tk.Label(header, text='WORKSTATION GUARDIAN // CYBER-OPS TELEMETRY', bg=BG, fg=EMERALD,
                 font=TITLE).pack(side='left')
        self.threat = tk.Label(header, text='', bg=BG, font=TITLE)
        self.threat.pack(side='right')
        tk.Label(header, text=f'NODE: {socket.gethostname()}   ', bg=BG, fg=DIM,
                 font=MONO).pack(side='right')
        tk.Frame(root, bg=SLATE, height=1).pack(fill='x')

        self.devices = Device.all()
        gpu_row = tk.Frame(root, bg=BG)
        gpu_row.pack(fill='x', padx=8, pady=4)
        self.cards = [GpuCard(gpu_row, d) for d in self.devices]
        if not self.cards:
            tk.Label(gpu_row, text='No NVIDIA GPU detected', bg=BG, fg=CRIMSON,
                     font=TITLE).pack(pady=30)

        host = tk.Frame(root, bg=PANEL, highlightthickness=1, highlightbackground=SLATE,
                        padx=12, pady=8)
        host.pack(fill='x', padx=14, pady=4)
        tk.Label(host, text='[ HOST ]', bg=PANEL, fg=CYAN, font=MONO_B, anchor='w').pack(fill='x')
        self.cpu = Bar(host, 'CPU', width=420)
        self.ram = Bar(host, 'RAM', width=420)

        procs = tk.Frame(root, bg=PANEL, highlightthickness=1, highlightbackground=SLATE,
                         padx=12, pady=8)
        procs.pack(fill='both', expand=True, padx=14, pady=(4, 6))
        tk.Label(procs, text='[ ACTIVE PROCESS SENTINEL ]', bg=PANEL, fg=CYAN, font=MONO_B,
                 anchor='w').pack(fill='x')
        self.proc_text = tk.Text(procs, bg=PANEL, fg=TEXT, font=MONO, height=10, bd=0,
                                 highlightthickness=0, wrap='none', cursor='arrow')
        self.proc_text.pack(fill='both', expand=True)
        for tag, color in (('head', DIM), ('hot', CRIMSON), ('warm', AMBER), ('ok', EMERALD)):
            self.proc_text.tag_configure(tag, foreground=color)

        self.hotkeys = tk.Label(root, text='', bg=BG, fg=DIM, font=MONO, anchor='w')
        self.hotkeys.pack(fill='x', padx=14, pady=(0, 6))
        root.bind('<q>', lambda _e: root.destroy())
        root.bind('<Q>', lambda _e: root.destroy())
        root.bind('<r>', lambda _e: self.refresh(reschedule=False))
        root.bind('<t>', lambda _e: self.set_topmost(not self.topmost))
        root.bind('<T>', lambda _e: self.set_topmost(not self.topmost))
        self.set_topmost(True)

        psutil.cpu_percent()
        self.refresh()

    def set_topmost(self, on):
        self.topmost = on
        self.root.attributes('-topmost', on)
        state = 'ON' if on else 'OFF'
        self.hotkeys.configure(text=f'[Q] Exit   [R] Refresh now   [T] Always on top: {state}')

    def refresh_processes(self):
        processes = {}
        for d in self.devices:
            processes.update(d.processes())
        snaps = GpuProcess.take_snapshots(processes.values(), failsafe=True)
        snaps.sort(key=lambda p: num(p.gpu_memory), reverse=True)

        t = self.proc_text
        t.configure(state='normal')
        t.delete('1.0', 'end')
        t.insert('end', f'{"GPU":>3} {"PID":>8} {"USER":<12} {"VRAM":>10} {"SM":>5}  '
                        f'{"BADGE":<15} COMMAND\n', 'head')
        if not snaps:
            t.insert('end', '  no GPU processes\n', 'ok')
        for p in snaps[:30]:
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
            t.insert('end', f'{str(p.command)[:120]}\n')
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
        self.refresh_processes()

        if reschedule:
            self.root.after(REFRESH_MS, self.refresh)


def main():
    root = tk.Tk()
    GuardianApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
