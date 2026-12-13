"""Tests for guardian_alerts: thresholds, GPU alerts and Gazebo stop alerts."""

# pylint: disable=missing-function-docstring

import guardian_alerts as ga


def make_alerts(now=1000.0):
    sent = []
    clock = {'now': now}
    alerts = ga.Alerts(notify=lambda *msg: sent.append(msg), clock=lambda: clock['now'])
    return alerts, sent, clock


def test_threshold_hysteresis():
    t = ga.Threshold(on=85, off=80)
    assert [t.update(v) for v in (70, 85, 90, 84, 86, 79, 85)] == [
        False,
        True,
        False,
        False,
        False,
        False,
        True,
    ]


def test_hot_gpu_notifies_once_until_it_cools():
    alerts, sent, _ = make_alerts()
    for temp in (70, 86, 88, 83, 87):
        alerts.check_gpu(0, 'RTX A4000', temp, 10)
    assert len(sent) == 1
    title, body, urgency = sent[0]
    assert title == 'GPU 0 is running hot: 86 °C'
    assert 'RTX A4000' in body
    assert urgency == 'critical'

    alerts.check_gpu(0, 'RTX A4000', 75, 10)  # cooled below 80 °C: re-armed
    alerts.check_gpu(0, 'RTX A4000', 90, 10)
    assert len(sent) == 2


def test_full_vram_and_gpus_are_tracked_separately():
    alerts, sent, _ = make_alerts()
    alerts.check_gpu(0, 'A', 50, 96)
    alerts.check_gpu(1, 'B', 50, 96)
    alerts.check_gpu(0, 'A', 50, 97)
    assert [s[0] for s in sent] == [
        'GPU 0 memory is almost full: 96%',
        'GPU 1 memory is almost full: 96%',
    ]


def test_disabled_alerts_stay_quiet_and_do_not_fire_on_reenable():
    alerts, sent, _ = make_alerts()
    alerts.enabled = False
    alerts.check_gpu(0, 'A', 95, 10)
    alerts.enabled = True
    alerts.check_gpu(0, 'A', 95, 10)
    assert not sent


def test_gazebo_stop_is_reported_after_the_first_scan():
    alerts, sent, clock = make_alerts(now=1000.0)
    alerts.check_gazebo([(10, 'server', 'empty.sdf', 900.0)])  # already running at start
    assert not sent
    clock['now'] = 1042.0
    alerts.check_gazebo([])
    assert sent == [('Gazebo server stopped', 'empty.sdf · PID 10 · ran 2:22', 'normal')]


def test_gazebo_not_running_at_start_and_short_runs_are_ignored():
    alerts, sent, clock = make_alerts(now=1000.0)
    alerts.check_gazebo([])
    alerts.check_gazebo([(11, 'server', 'w.sdf', 998.0)])
    clock['now'] = 1003.0
    alerts.check_gazebo([])  # ran 5 s: ignored
    assert not sent


def test_notify_send_without_binary_is_silent(monkeypatch):
    monkeypatch.setattr(ga.shutil, 'which', lambda _name: None)
    ga.notify_send('title', 'body')  # must not raise
