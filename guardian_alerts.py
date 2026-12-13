"""Desktop notifications for Workstation Guardian: a hot GPU, full VRAM, or a Gazebo simulation
that stops. No Tk here; the window feeds readings in and the notifier is swappable for tests.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

from __future__ import annotations

import dataclasses
import functools
import os
import shutil
import subprocess
import time


APP_NAME = 'Workstation Guardian'
ICON = 'workstation-guardian'


@functools.cache
def desktop_entry():
    """The installed desktop entry, so the notification shows the app's name and icon:
    workstation-guardian from the .deb, or guardian from a checkout set up by hand.
    """
    dirs = [os.path.expanduser('~/.local/share')]
    dirs += os.environ.get('XDG_DATA_DIRS', '/usr/local/share:/usr/share').split(':')
    for entry in ('workstation-guardian', 'guardian'):
        if any(os.path.isfile(os.path.join(d, 'applications', f'{entry}.desktop')) for d in dirs):
            return entry
    return None


def notify_send(title, body, urgency='normal'):
    """Show a desktop notification through notify-send; quietly does nothing without it."""
    exe = shutil.which('notify-send')
    if exe is None:
        return
    hints = ['-h', f'string:desktop-entry:{desktop_entry()}'] if desktop_entry() else []
    try:
        subprocess.Popen(  # pylint: disable=consider-using-with  # fire and forget
            [exe, '-a', APP_NAME, '-i', ICON, '-u', urgency, *hints, title, body],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        pass


@dataclasses.dataclass
class Threshold:
    """Fires once when a reading reaches `on`, and re-arms only after it falls below `off`, so a
    reading hovering around the limit does not raise a notification on every refresh.
    """

    on: float
    off: float
    active: bool = False

    def update(self, value):
        if not self.active and value >= self.on:
            self.active = True
            return True
        if self.active and value < self.off:
            self.active = False
        return False


class Alerts:
    TEMP_ON, TEMP_OFF = 85.0, 80.0  # °C
    VRAM_ON, VRAM_OFF = 95.0, 90.0  # % of total
    GAZEBO_MIN_UPTIME = 10.0  # s; ignore Gazebo runs shorter than this

    def __init__(self, notify=notify_send, clock=time.time):
        self.notify = notify
        self.clock = clock
        self.enabled = True
        self.gpu = {}  # index -> {'temp': Threshold, 'vram': Threshold}
        self.gazebo = None  # pid -> (role, world, started); None until the first scan

    def check_gpu(self, index, name, temp, vram_percent):
        limits = self.gpu.setdefault(
            index,
            {
                'temp': Threshold(self.TEMP_ON, self.TEMP_OFF),
                'vram': Threshold(self.VRAM_ON, self.VRAM_OFF),
            },
        )
        fired = []
        if limits['temp'].update(temp):
            fired.append(
                (
                    f'GPU {index} is running hot: {temp:.0f} °C',
                    f'{name} reached {temp:.0f} °C (alert at {self.TEMP_ON:.0f} °C).',
                    'critical',
                ),
            )
        if limits['vram'].update(vram_percent):
            fired.append(
                (
                    f'GPU {index} memory is almost full: {vram_percent:.0f}%',
                    f'{name} VRAM is {vram_percent:.0f}% used; new allocations may fail.',
                    'critical',
                ),
            )
        return self._send(fired)

    def check_gazebo(self, procs):
        """`procs` is the list of running Gazebo processes as (pid, role, world, started)."""
        now = {pid: (role, world, started) for pid, role, world, started in procs}
        fired = []
        if self.gazebo is not None:
            for pid, (role, world, started) in self.gazebo.items():
                if pid in now:
                    continue
                ran = self.clock() - started
                if ran < self.GAZEBO_MIN_UPTIME:
                    continue
                minutes, seconds = divmod(int(ran), 60)
                fired.append(
                    (
                        f'Gazebo {role} stopped',
                        f'{world} · PID {pid} · ran {minutes}:{seconds:02d}',
                        'normal',
                    ),
                )
        self.gazebo = now
        return self._send(fired)

    def _send(self, fired):
        if self.enabled:
            for title, body, urgency in fired:
                self.notify(title, body, urgency)
        return fired
