"""Shared fixtures for the Workstation Guardian tests."""

# pylint: disable=missing-function-docstring

import contextlib
import os
import sys

import pytest  # pylint: disable=import-error  # not installed in the Lint job


sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import guardian_probe as probe  # pylint: disable=wrong-import-position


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
    # pylint: disable-next=too-many-arguments,too-many-positional-arguments
    def make(name, cmdline, environ=None, exe='', pid=1000, started=1.0):
        return probe.ProcInfo(pid, name, list(cmdline), started, FakeProc(environ, exe))

    return make
