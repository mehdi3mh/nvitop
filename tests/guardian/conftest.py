import contextlib
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import guardian_probe as probe  # noqa: E402


class FakeProc:
    """Stands in for psutil.Process: only what ProcInfo and the probe functions call."""

    def __init__(self, environ=None, exe=''):
        self._environ = environ or {}
        self._exe = exe

    @contextlib.contextmanager
    def oneshot(self):
        yield

    def cpu_percent(self):
        return 1.5

    def memory_info(self):
        return type('mem', (), {'rss': 64 * 2**20})()

    def username(self):
        return 'tester'

    def exe(self):
        return self._exe

    def environ(self):
        return self._environ


@pytest.fixture
def make_info():
    def make(name, cmdline, environ=None, exe='', pid=1000, started=1.0):
        return probe.ProcInfo(pid, name, list(cmdline), started, FakeProc(environ, exe))
    return make
