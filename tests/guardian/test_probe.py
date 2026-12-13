"""Tests for guardian_probe: argv handling, ROS 2 / Gazebo detection and environments."""

# pylint: disable=protected-access,missing-function-docstring

import os

import guardian_probe as probe


# ---- argv and process kinds ----------------------------------------------------------------


def test_args_resplits_a_rewritten_title(make_info):
    info = make_info('ruby', ['gz sim -s -r empty.sdf'])
    assert probe._args(info) == ['gz', 'sim', '-s', '-r', 'empty.sdf']


def test_args_keeps_normal_argv(make_info):
    info = make_info('python3', ['/usr/bin/python3', 'my script.py'])
    assert probe._args(info) == ['/usr/bin/python3', 'my script.py']


def test_is_python(make_info):
    assert probe._is_python(make_info('python3.12', ['x']))
    assert probe._is_python(make_info('foo', ['/home/u/venv/bin/python', 'app.py']))
    assert not probe._is_python(make_info('pythonista', ['pythonista']))
    assert not probe._is_python(make_info('bash', []))


def test_gazebo_roles(make_info):
    def role(name, cmd):
        info = make_info(name, cmd)
        return probe._gazebo_role(info, probe._args(info))

    assert role('ruby', ['gz sim -s -r empty.sdf']) == 'server'
    assert role('ruby', ['gz', 'sim', '-g']) == 'gui'
    assert role('ruby', ['gz', 'sim', 'shapes.sdf']) == 'server + gui'
    assert role('gzserver', ['gzserver', 'w.world']) == 'classic server'
    assert role('gz-sim-server', ['gz-sim-server']) == 'server'
    assert role('python3', ['python3', 'train.py']) is None


# ---- ROS 2 and Gazebo ----------------------------------------------------------------------


def test_robotics_status_finds_nodes_and_gazebo(make_info):
    ros_env = {
        'ROS_DISTRO': 'jazzy',
        'ROS_DOMAIN_ID': '7',
        'RMW_IMPLEMENTATION': 'rmw_fastrtps_cpp',
    }
    infos = [
        make_info(
            'python3',
            ['/usr/bin/python3', '/opt/ros/jazzy/bin/ros2', 'run', 'demo_nodes_cpp', 'talker'],
            ros_env,
            pid=1,
        ),
        make_info(
            'talker',
            ['/opt/ros/jazzy/lib/demo_nodes_cpp/talker', '--ros-args', '-r', '__node:=chatter_pub'],
            ros_env,
            pid=2,
        ),
        make_info('ruby', ['gz sim -s -r empty.sdf'], {'GZ_VERSION': '8'}, pid=3),
        # A shell whose command line mentions gz must not count as Gazebo.
        make_info('bash', ['bash', '-c', 'gz sim -s -r empty.sdf'], pid=4),
        make_info('firefox', ['/usr/bin/firefox'], pid=5),
    ]
    nodes, gazebo = probe.robotics_status(infos)

    by_pid = {n['info'].pid: n for n in nodes}
    assert set(by_pid) == {1, 2}
    assert (by_pid[1]['kind'], by_pid[1]['package'], by_pid[1]['node']) == (
        'run',
        'demo_nodes_cpp',
        'demo_nodes_cpp talker',
    )
    assert (by_pid[2]['kind'], by_pid[2]['package'], by_pid[2]['node']) == (
        'node',
        'demo_nodes_cpp',
        'chatter_pub',
    )
    assert by_pid[2]['distro'] == 'jazzy'
    assert by_pid[2]['env']['ROS_DOMAIN_ID'] == '7'

    assert [(g['info'].pid, g['role'], g['world']) for g in gazebo] == [(3, 'server', 'empty.sdf')]
    assert gazebo[0]['env'] == {'GZ_VERSION': '8'}


def test_robotics_status_distro_from_path_without_env(make_info):
    info = make_info('listener', ['/opt/ros/humble/lib/demo_nodes_py/listener', '--ros-args'])
    nodes, _ = probe.robotics_status([info])
    assert nodes[0]['distro'] == 'humble'


# ---- environments --------------------------------------------------------------------------


def _make_venv(root, python='3.12', packages=(('requests', '2.32.0'),)):
    site = root / 'lib' / f'python{python}' / 'site-packages'
    site.mkdir(parents=True)
    (root / 'bin').mkdir()
    (root / 'pyvenv.cfg').write_text(f'home = /usr/bin\nversion = {python}.3\n')
    for name, version in packages:
        dist = site / f'{name}-{version}.dist-info'
        dist.mkdir()
        (dist / 'METADATA').write_text(f'Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n')
    return root


def _make_conda(prefix, python='3.11.5', packages=(('numpy', '1.26.4'),)):
    meta = prefix / 'conda-meta'
    meta.mkdir(parents=True)
    (meta / f'python-{python}-h955ad1f_0.json').write_text('{}')
    for name, version in packages:
        (meta / f'{name}-{version}-py311_0.json').write_text('{}')
    (prefix / 'lib' / f'python{python.rsplit(".", 1)[0]}' / 'site-packages').mkdir(parents=True)
    return prefix


def test_discovers_venvs_and_conda(tmp_path, monkeypatch):
    monkeypatch.setattr(probe, 'HOME', str(tmp_path))
    _make_venv(tmp_path / 'proj' / '.venv')
    _make_venv(tmp_path / 'tools' / 'mytool')
    base = _make_conda(tmp_path / 'miniconda3')
    _make_conda(base / 'envs' / 'ml')
    (tmp_path / 'node_modules' / 'x').mkdir(parents=True)
    _make_venv(tmp_path / 'node_modules' / 'x' / 'venv')  # skipped folder

    venvs = {e.name: e for e in probe._venvs() if e.prefix.startswith(str(tmp_path))}
    assert set(venvs) == {'proj/.venv', 'mytool'}
    assert venvs['proj/.venv'].version == '3.12.3'
    assert venvs['proj/.venv'].python == str(tmp_path / 'proj' / '.venv' / 'bin' / 'python')

    conda = {e.name: e for e in probe._conda_envs()}
    assert set(conda) == {'base (miniconda3)', 'ml'}
    assert conda['ml'].version == '3.11.5'


def test_conda_environments_txt_names(tmp_path, monkeypatch):
    monkeypatch.setattr(probe, 'HOME', str(tmp_path))
    other = _make_conda(tmp_path / 'work' / '.conda')
    (tmp_path / '.conda').mkdir()
    (tmp_path / '.conda' / 'environments.txt').write_text(f'{other}\n{other}\n/does/not/exist\n')
    assert [e.name for e in probe._conda_envs()] == ['work/.conda']


def test_list_packages_prefers_conda_metadata(tmp_path):
    prefix = _make_conda(tmp_path / 'env', packages=(('numpy', '1.26.4'),))
    site = prefix / 'lib' / 'python3.11' / 'site-packages'
    for name, version in (('numpy', '1.26.4'), ('torch', '2.5.1')):
        dist = site / f'{name}-{version}.dist-info'
        dist.mkdir()
        (dist / 'METADATA').write_text(f'Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n')
    env = probe.PyEnv(
        'conda',
        'env',
        str(prefix),
        str(prefix / 'bin' / 'python'),
        '3.11.5',
        [str(site)],
    )
    pkgs = {p.name.lower(): p for p in probe.list_packages(env)}
    assert pkgs['numpy'].source == 'conda'
    assert (pkgs['torch'].version, pkgs['torch'].source) == ('2.5.1', 'pip')
    assert (pkgs['python'].version, pkgs['python'].source) == ('3.11.5', 'conda')


# ---- processes and environments ------------------------------------------------------------


def _envs(tmp_path):
    venv = probe.PyEnv(
        'venv',
        'proj/.venv',
        str(tmp_path / 'proj' / '.venv'),
        str(tmp_path / 'proj' / '.venv' / 'bin' / 'python'),
    )
    conda = probe.PyEnv(
        'conda',
        'ml',
        str(tmp_path / 'conda' / 'envs' / 'ml'),
        str(tmp_path / 'conda' / 'envs' / 'ml' / 'bin' / 'python'),
    )
    system = probe.PyEnv('system', 'python3', '/usr', os.path.realpath('/usr/bin/python3'))
    return venv, conda, system


def test_env_for_process_order(tmp_path, make_info):
    venv, conda, system = _envs(tmp_path)
    envs = [system, venv, conda]

    def info_for(*args, **kwargs):  # enriched, as the app calls it
        return make_info(*args, **kwargs).enrich()

    # VIRTUAL_ENV wins over the interpreter path.
    info = info_for('python', ['/usr/bin/python3', 'x.py'], {'VIRTUAL_ENV': venv.prefix})
    assert probe.env_for_process(info, envs) is venv
    # argv[0] inside an environment, even though the real executable is the base interpreter.
    info = info_for('python', [conda.python, 'train.py'], exe='/usr/bin/python3.11')
    assert probe.env_for_process(info, envs) is conda
    # The system interpreter, matched by its real path.
    info = info_for('python3', ['python3', 'x.py'], exe=os.path.realpath('/usr/bin/python3'))
    assert probe.env_for_process(info, envs) is system
    # Unknown interpreter.
    info = info_for('python3', ['python3'], exe='/somewhere/else/python3')
    assert probe.env_for_process(info, envs) is None


def test_python_processes_by_env_caches_per_env_list(tmp_path, make_info):
    venv, conda, _system = _envs(tmp_path)
    info = make_info('python', [venv.python, 'app.py'], pid=4242, started=123.0)
    probe._envs_of.clear()

    first = [venv]
    assert list(probe.python_processes_by_env([info], first)) == [venv.key]
    # Same env list: the cached answer is reused even if argv were to change.
    info.cmdline = [conda.python, 'app.py']
    assert list(probe.python_processes_by_env([info], first)) == [venv.key]
    # A new env list (after a rescan) is looked up again.
    assert list(probe.python_processes_by_env([info], [venv, conda])) == [conda.key]
    probe._envs_of.clear()


def test_snapshot_processes_sees_this_process():
    infos = probe.snapshot_processes()
    me = next(i for i in infos if i.pid == os.getpid())
    assert me.cmdline
    # A second pass reuses the cached argv and Process object.
    again = next(i for i in probe.snapshot_processes() if i.pid == os.getpid())
    assert again.proc is me.proc
