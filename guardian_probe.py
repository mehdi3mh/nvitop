"""Discovery for Workstation Guardian: Python environments, their packages, and the ROS / Gazebo
stack. No Tk here, so every function can be run and tested from a plain shell.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring
# pylint: disable=too-many-instance-attributes,too-many-locals

from __future__ import annotations

import dataclasses
import glob
import os
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from importlib import metadata

import psutil


HOME = os.path.expanduser('~')
CONDA_ROOTS = ('miniconda3', 'anaconda3', 'miniforge3', 'mambaforge', 'micromamba')
SKIP_DIRS = {
    'node_modules',
    '.git',
    '.cache',
    '__pycache__',
    'site-packages',
    'dist-packages',
    'snap',
    '.npm',
    '.cargo',
    '.rustup',
    '.mozilla',
    '.config',
    '.vscode',
    '.vscode-server',
    'Trash',
    *CONDA_ROOTS,
}
WALK_DEPTH = 6


@dataclasses.dataclass
class PyEnv:
    kind: str  # system | conda | venv | uv-tool | pipx | pyenv | ros
    name: str
    prefix: str
    python: str  # interpreter path
    version: str = '?'
    site_dirs: list = dataclasses.field(default_factory=list)

    @property
    def key(self):
        return f'{self.kind}:{self.prefix}:{self.python}'


@dataclasses.dataclass
class Package:
    name: str
    version: str
    source: str  # pip | conda | ros | system


# ---- environment discovery -----------------------------------------------------------------


def _python_version(python):
    try:
        out = subprocess.run(
            [python, '-c', 'import platform; print(platform.python_version())'],
            capture_output=True,
            check=False,
            text=True,
            timeout=3,
        )
        return out.stdout.strip() or '?'
    except (OSError, subprocess.SubprocessError):
        return '?'


def _lib_site_dirs(prefix):
    return sorted(glob.glob(os.path.join(prefix, 'lib', 'python3*', 'site-packages')))


def _system_envs():
    envs, seen = [], set()
    for python in sorted(glob.glob('/usr/bin/python3.*') + glob.glob('/usr/local/bin/python3.*')):
        if not re.fullmatch(r'python3\.\d+', os.path.basename(python)):
            continue
        real = os.path.realpath(python)
        if real in seen:
            continue
        seen.add(real)
        minor = os.path.basename(python)[len('python') :]
        prefix = os.path.dirname(os.path.dirname(python))
        site = [
            f'{HOME}/.local/lib/python{minor}/site-packages',
            f'/usr/local/lib/python{minor}/dist-packages',
            f'/usr/lib/python{minor}/dist-packages',
            '/usr/lib/python3/dist-packages',
        ]
        envs.append(
            PyEnv(
                'system',
                f'python{minor}',
                prefix,
                python,
                _python_version(python),
                [d for d in site if os.path.isdir(d)],
            ),
        )
    return envs


def _conda_version(prefix):
    for meta in glob.glob(os.path.join(prefix, 'conda-meta', 'python-3*.json')):
        return os.path.basename(meta).split('-')[1]
    return '?'


def _conda_envs():
    prefixes = []
    for root in CONDA_ROOTS:
        base = os.path.join(HOME, root)
        if os.path.isdir(os.path.join(base, 'conda-meta')):
            prefixes.append(base)
            prefixes += sorted(glob.glob(os.path.join(base, 'envs', '*')))
    listed = os.path.join(HOME, '.conda', 'environments.txt')
    if os.path.isfile(listed):
        with open(listed, encoding='utf-8') as f:
            prefixes += [line.strip() for line in f if line.strip()]

    envs, seen = [], set()
    for prefix in prefixes:
        prefix = os.path.realpath(prefix)
        if prefix in seen or not os.path.isdir(os.path.join(prefix, 'conda-meta')):
            continue
        seen.add(prefix)
        parent = os.path.dirname(prefix)
        if os.path.basename(parent) == 'envs':
            name = os.path.basename(prefix)
        elif os.path.basename(prefix) in CONDA_ROOTS:
            name = f'base ({os.path.basename(prefix)})'
        else:
            name = f'{os.path.basename(parent)}/{os.path.basename(prefix)}'
        envs.append(
            PyEnv(
                'conda',
                name,
                prefix,
                os.path.join(prefix, 'bin', 'python'),
                _conda_version(prefix),
                _lib_site_dirs(prefix),
            ),
        )
    return envs


def _read_pyvenv_cfg(path):
    cfg = {}
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            if '=' in line:
                key, value = line.split('=', 1)
                cfg[key.strip()] = value.strip()
    return cfg


def _walk_for_venvs(top, depth):
    found = []
    for dirpath, dirnames, filenames in os.walk(top):
        level = dirpath[len(top) :].count(os.sep)
        if 'pyvenv.cfg' in filenames:
            found.append(dirpath)
            dirnames[:] = []
            continue
        if level >= depth:
            dirnames[:] = []
            continue
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
    return found


def _venv_kind(prefix):
    if '/uv/tools/' in prefix:
        return 'uv-tool'
    if '/pipx/venvs/' in prefix:
        return 'pipx'
    return 'venv'


def _venv_name(prefix):
    base = os.path.basename(prefix)
    parent = os.path.basename(os.path.dirname(prefix))
    if base in ('venv', '.venv', 'env', '.env', 'penv') or base.startswith(('.venv', 'venv')):
        return f'{parent}/{base}'
    return base


def _venvs():
    roots = [HOME] + [d for d in ('/opt',) if os.path.isdir(d)]
    prefixes = []
    for root in roots:
        prefixes += _walk_for_venvs(root, WALK_DEPTH if root == HOME else 3)
    envs = []
    for prefix in sorted(set(prefixes)):
        cfg = _read_pyvenv_cfg(os.path.join(prefix, 'pyvenv.cfg'))
        version = cfg.get('version') or cfg.get('version_info') or '?'
        envs.append(
            PyEnv(
                _venv_kind(prefix),
                _venv_name(prefix),
                prefix,
                os.path.join(prefix, 'bin', 'python'),
                version,
                _lib_site_dirs(prefix),
            ),
        )
    return envs


def _pyenv_envs():
    envs = []
    for prefix in sorted(glob.glob(os.path.join(HOME, '.pyenv', 'versions', '*'))):
        name = os.path.basename(prefix)
        envs.append(
            PyEnv(
                'pyenv',
                name,
                prefix,
                os.path.join(prefix, 'bin', 'python'),
                name if re.match(r'\d', name) else '?',
                _lib_site_dirs(prefix),
            ),
        )
    return envs


def _ros_envs():
    envs = []
    for distro_dir in sorted(glob.glob('/opt/ros/*')):
        site = sorted(
            glob.glob(os.path.join(distro_dir, 'lib', 'python3*', 'site-packages'))
            + glob.glob(os.path.join(distro_dir, 'local', 'lib', 'python3*', 'dist-packages')),
        )
        if not site:
            continue
        found = re.search(r'python(3\.\d+)', site[0])
        if found is None:
            continue
        minor = found.group(1)
        python = f'/usr/bin/python{minor}'
        envs.append(
            PyEnv(
                'ros',
                f'ROS 2 {os.path.basename(distro_dir)}',
                distro_dir,
                python,
                _python_version(python) if os.path.exists(python) else minor,
                site,
            ),
        )
    return envs


def discover_envs():
    """Every Python environment found on this machine. Takes about a second (walks $HOME)."""
    envs = _system_envs() + _conda_envs() + _ros_envs() + _pyenv_envs() + _venvs()
    unique: dict[tuple[str, str, str], PyEnv] = {}
    for env in envs:
        unique.setdefault(
            (env.kind, os.path.realpath(env.prefix), os.path.realpath(env.python)),
            env,
        )
    return list(unique.values())


# ---- packages ------------------------------------------------------------------------------


def _conda_packages(prefix):
    pkgs = {}
    for meta in glob.glob(os.path.join(prefix, 'conda-meta', '*.json')):
        try:
            name, version, _build = os.path.basename(meta)[:-5].rsplit('-', 2)
        except ValueError:
            continue
        pkgs[name.lower()] = Package(name, version, 'conda')
    return pkgs


def list_packages(env: PyEnv):
    """Installed packages read straight from the environment's metadata (no interpreter run)."""
    pkgs = _conda_packages(env.prefix) if env.kind == 'conda' else {}
    source = {'ros': 'ros', 'system': 'system'}.get(env.kind, 'pip')
    for site in env.site_dirs:
        try:
            dists = list(metadata.distributions(path=[site]))
        except OSError:
            continue
        for dist in dists:
            name = dist.metadata['Name'] if dist.metadata else None
            if not name:
                continue
            key = name.lower().replace('_', '-')
            src = source
            if env.kind == 'system' and site.startswith(HOME):
                src = 'user'
            if key in pkgs and pkgs[key].source == 'conda':
                continue
            pkgs.setdefault(key, Package(name, dist.version or '?', src))
    return sorted(pkgs.values(), key=lambda p: p.name.lower())


# ---- processes -----------------------------------------------------------------------------

_procs: dict[tuple, psutil.Process] = {}
_cmdlines: dict[tuple, list] = {}
_envs_of: dict[tuple, tuple[list, PyEnv | None]] = {}
CMDLINE_SETTLE = 10.0  # seconds; programs such as gz rewrite their title just after starting


def _environ(proc):
    try:
        return proc.environ()
    except (psutil.Error, OSError):
        return {}


@dataclasses.dataclass
class ProcInfo:
    pid: int
    name: str
    cmdline: list
    started: float
    proc: psutil.Process
    exe: str = ''
    username: str = ''
    cpu: float = 0.0
    rss: int = 0
    enriched: bool = False

    def enrich(self):
        """Fill the costly fields; only done for the few processes that get displayed."""
        if self.enriched:
            return self
        self.enriched = True
        try:
            with self.proc.oneshot():
                self.cpu = self.proc.cpu_percent()
                self.rss = self.proc.memory_info().rss
                self.username = self.proc.username()
                self.exe = self.proc.exe()
        except (psutil.Error, OSError):
            pass
        return self

    @property
    def uptime(self):
        secs = int(time.time() - self.started)
        h, rem = divmod(secs, 3600)
        return f'{h}:{rem // 60:02d}:{rem % 60:02d}' if h else f'{rem // 60}:{rem % 60:02d}'

    @property
    def command(self):
        return ' '.join(self.cmdline) or self.name


def _cmdline(proc):
    try:
        return proc.cmdline()
    except (psutil.Error, OSError):
        return []


def snapshot_processes():
    """A cheap pass over all processes (name, argv, start time). Process objects are kept between
    calls so that CPU% of the processes later enriched is measured since the previous scan.
    argv is read once per process (again while it is young), since it rarely changes.
    """
    seen, infos, now = set(), [], time.time()
    for proc in psutil.process_iter(['pid', 'name', 'create_time']):
        key = (proc.info['pid'], proc.info['create_time'])
        seen.add(key)
        cached = _procs.setdefault(key, proc)
        started = key[1] or now
        if key not in _cmdlines or now - started < CMDLINE_SETTLE:
            _cmdlines[key] = _cmdline(cached)
        infos.append(ProcInfo(key[0], proc.info['name'] or '', _cmdlines[key], started, cached))
    for cache in (_procs, _cmdlines, _envs_of):
        for key in [k for k in cache if k not in seen]:
            del cache[key]
    return infos


def _is_python(info):
    names = (info.name, os.path.basename(info.cmdline[0]) if info.cmdline else '')
    return any(re.fullmatch(r'python[\d.]*', n or '') for n in names)


def env_for_process(info, envs):
    """The environment a Python process runs in: VIRTUAL_ENV / CONDA_PREFIX first, then the
    interpreter path it was started with (bin/python in a venv resolves to the base interpreter,
    so argv[0] is checked before the real executable).
    """
    environ = _environ(info.proc)
    candidates = [environ.get('VIRTUAL_ENV'), environ.get('CONDA_PREFIX')]
    if info.cmdline and os.path.isabs(info.cmdline[0]):
        candidates.append(info.cmdline[0])
    candidates.append(info.exe)
    by_prefix = sorted((e for e in envs if e.kind != 'ros'), key=lambda e: -len(e.prefix))
    for path in filter(None, candidates):
        for env in by_prefix:
            if env.kind == 'system':
                if os.path.realpath(path) == os.path.realpath(env.python):
                    return env
            elif path == env.prefix or path.startswith(env.prefix + os.sep):
                return env
    return None


def python_processes_by_env(infos, envs):
    """Python processes grouped by environment key. A process's environment cannot change, so it
    is looked up once per process (and again when the list of environments changes).
    """
    result: dict[str, list[ProcInfo]] = {}
    for info in infos:
        if not _is_python(info):
            continue
        key = (info.pid, info.started)
        cached = _envs_of.get(key)
        if cached is None or cached[0] is not envs:
            cached = _envs_of[key] = (envs, env_for_process(info.enrich(), envs))
        env = cached[1]
        if env is not None:
            result.setdefault(env.key, []).append(info.enrich())
    return result


# ---- ROS 2 and Gazebo ----------------------------------------------------------------------


def _package_xml_version(path):
    try:
        # package.xml files under /opt/ros come from the ROS distribution's own packages.
        return ET.parse(path).getroot().findtext('version') or '-'  # noqa: S314
    except (OSError, ET.ParseError):
        return '-'


def ros_installs():
    distros = []
    for distro_dir in sorted(glob.glob('/opt/ros/*')):
        share = os.path.join(distro_dir, 'share')
        if not os.path.isdir(share):
            continue
        name = os.path.basename(distro_dir)
        py = sorted(glob.glob(os.path.join(distro_dir, 'lib', 'python3*')))
        distros.append(
            {
                'distro': name,
                'rclcpp': _package_xml_version(os.path.join(share, 'rclcpp', 'package.xml')),
                'rclpy': _package_xml_version(os.path.join(share, 'rclpy', 'package.xml')),
                'packages': len(
                    [
                        d
                        for d in os.listdir(share)
                        if os.path.isfile(os.path.join(share, d, 'package.xml'))
                    ],
                ),
                'python': os.path.basename(py[0]) if py else '-',
                'gz_bridge': os.path.isdir(os.path.join(share, 'ros_gz_bridge')),
            },
        )
    return distros


GZ_RELEASES = {
    '5': 'Citadel',
    '6': 'Fortress',
    '7': 'Garden',
    '8': 'Harmonic',
    '9': 'Ionic',
    '10': 'Jetty',
}


def gazebo_installs():
    try:
        out = subprocess.run(
            [
                'dpkg-query',
                '-W',
                '-f',
                '${Package}\t${Version}\t${db:Status-Status}\n',
                'libgz-sim*',
                'libignition-gazebo*',
                'libgazebo*',
                'gazebo*',
            ],
            capture_output=True,
            check=False,
            text=True,
            timeout=5,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    installs = []
    for line in out.splitlines():
        pkg, version, status = [*line.split('\t'), '', ''][:3]
        if status != 'installed' or pkg.endswith(('-dev', '-plugins', '-doc', '-dbg', '-common')):
            continue
        if m := re.fullmatch(r'libgz-sim(\d+)(:.*)?', pkg):
            installs.append(
                {
                    'product': f'Gazebo {GZ_RELEASES.get(m.group(1), "")} (gz-sim {m.group(1)})',
                    'package': pkg,
                    'version': version,
                },
            )
        elif m := re.fullmatch(r'libignition-gazebo(\d+)(:.*)?', pkg):
            installs.append(
                {'product': f'Ignition Gazebo {m.group(1)}', 'package': pkg, 'version': version},
            )
        elif re.fullmatch(r'(lib)?gazebo\d+(:.*)?', pkg):
            installs.append({'product': 'Gazebo Classic', 'package': pkg, 'version': version})
    return installs


_ROS_PATH = re.compile(r'/opt/ros/([a-z]+)/')
_WORLD = re.compile(r'\.(sdf|world)$')
_ROS_ENV_KEYS = (
    'ROS_DISTRO',
    'ROS_DOMAIN_ID',
    'RMW_IMPLEMENTATION',
    'ROS_LOCALHOST_ONLY',
    'ROS_AUTOMATIC_DISCOVERY_RANGE',
)
_GZ_ENV_KEYS = ('GZ_VERSION', 'GZ_PARTITION', 'GZ_SIM_RESOURCE_PATH', 'IGN_GAZEBO_RESOURCE_PATH')
_SHELLS = {'bash', 'sh', 'dash', 'zsh', 'fish', 'tmux', 'screen', 'sudo', 'timeout', 'watch'}


def _args(info):
    """argv, split again when a program rewrote its title into one string (`gz` does)."""
    args = [a for a in info.cmdline if a]
    if len(args) == 1 and ' ' in args[0]:
        args = args[0].split()
    return args


def _gazebo_role(info, args):
    if info.name in ('gzserver', 'gzclient'):
        return 'classic ' + info.name[2:]
    if info.name.startswith(('gz-sim', 'ign-gazebo')):
        return 'server' if 'server' in info.name else 'gui'
    prog = os.path.basename(args[0]) if args else ''
    if prog in ('gz', 'ign') and len(args) > 1 and args[1] in ('sim', 'gazebo'):
        if '-s' in args or '--server' in args:
            return 'server'
        if '-g' in args or '--gui' in args:
            return 'gui'
        return 'server + gui'
    return None


def _after(args, word, count=2):
    return ' '.join(args[args.index(word) + 1 :][:count]) if word in args else ''


def robotics_status(infos):
    """Running ROS 2 nodes and Gazebo processes, with the settings read from their environment."""
    nodes, gazebo = [], []
    for info in infos:
        if info.name in _SHELLS:
            continue
        args = _args(info)
        role = _gazebo_role(info, args)
        joined = ' '.join(args)
        ros_cli = (
            bool(args)
            and len(args) > 1
            and os.path.basename(args[1] if _is_python(info) else args[0]) == 'ros2'
        )
        is_ros = (
            '--ros-args' in args
            or '/opt/ros/' in (args[0] if args else '')
            or ros_cli
            or info.name == '_ros2_daemon'
            or '_ros2_daemon' in joined
        )
        if role is None and not is_ros:
            continue

        info.enrich()
        environ = _environ(info.proc)
        m = _ROS_PATH.search(joined + ' ' + info.exe)
        distro = environ.get('ROS_DISTRO') or (m.group(1) if m else '')
        entry = {
            'info': info,
            'distro': distro,
            'env': {k: environ[k] for k in _ROS_ENV_KEYS + _GZ_ENV_KEYS if k in environ},
        }

        if role is not None:
            world = next((a for a in args if _WORLD.search(a)), '')
            entry.update(role=role, world=os.path.basename(world) or '-')
            gazebo.append(entry)
            continue

        if info.name == '_ros2_daemon' or '_ros2_daemon' in joined:
            kind, label, package = 'daemon', 'ros2 daemon', 'ros2cli'
        elif ros_cli and 'launch' in args:
            kind, label, package = 'launch', _after(args, 'launch'), _after(args, 'launch', 1)
        elif ros_cli and 'run' in args:
            kind, label, package = 'run', _after(args, 'run'), _after(args, 'run', 1)
        elif ros_cli:
            kind, label, package = 'cli', ' '.join(args[1:4]), 'ros2cli'
        else:
            kind = 'node'
            node = next((a.split(':=', 1)[1] for a in args if a.startswith('__node:=')), '')
            exe_path = args[0] if args else info.exe
            label = node or os.path.basename(exe_path)
            pkg = re.search(r'/lib/([^/]+)/[^/]+$', exe_path)
            package = pkg.group(1) if pkg else '-'
        entry.update(kind=kind, node=label, package=package)
        nodes.append(entry)
    return nodes, gazebo
