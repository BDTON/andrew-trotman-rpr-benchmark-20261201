"""Native host guard reused from this task's newly authored harness; no engine import."""

import argparse

import datetime

import hashlib

import json

import os

from pathlib import Path

import platform

import re

import shutil

import signal

import struct

import subprocess

import sys

import time

ROOT = Path(__file__).resolve().parents[1]

MIN_HEADROOM = 1024**3

PROTECTED = {'llama-server', 'llama-server-cuda', 'sft_lora.py', 'bench_run.py', 'gen_run.py',
             'train_lora.py', 'sft.py', 'train.py', 'spark-submit', 'spark-class', 'pyspark'}

def stamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + '\n')

def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()

def read_file(path):
    try:
        return Path(path).read_text()
    except OSError as exc:
        return 'UNAVAILABLE: ' + str(exc)

def capture(argv):
    try:
        r = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=15)
        return {'argv': argv, 'returncode': r.returncode, 'output': r.stdout}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {'argv': argv, 'error': str(exc)}

def protected_jobs():
    result = []
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit() or int(proc.name) == os.getpid():
            continue
        try:
            args = [v.decode('utf-8', 'replace') for v in proc.joinpath('cmdline').read_bytes().split(b'\0')]
            names = {os.path.basename(v) for v in args[:6]}
            kinds = names & PROTECTED
            if any('org.apache.spark.' in arg for arg in args):
                kinds.add('org.apache.spark')
            if kinds:
                result.append({'pid': int(proc.name), 'kinds': sorted(kinds)})
        except OSError:
            continue
    return result

def memory_budget():
    text = read_file('/proc/meminfo')
    match = re.search(r'^MemAvailable:\s*(\d+)\s+kB', text, re.M)
    physical = int(match[1]) * 1024 if match else None
    groups = read_file('/proc/self/cgroup')
    limits = []
    v2 = next((s.split(':', 2)[2] for s in groups.splitlines() if s.startswith('0::')), None)
    if v2 is not None:
        base = Path('/sys/fs/cgroup')
        current = base / v2.lstrip('/')
        if not current.exists():
            current = base
        names = ('memory.max', 'memory.current')
    else:
        relative = next((s.split(':', 2)[2] for s in groups.splitlines() if ':' in s and 'memory' in s.split(':')[1].split(',')), None)
        base = Path('/sys/fs/cgroup/memory')
        current = base / relative.lstrip('/') if relative is not None else base
        names = ('memory.limit_in_bytes', 'memory.usage_in_bytes')
    while current == base or base in current.parents:
        if (current / names[0]).exists() and (current / names[1]).exists():
            raw = (current / names[0]).read_text().strip()
            used = int((current / names[1]).read_text().strip())
            limit = int(raw) if raw.isdigit() and int(raw) < 2**60 else None
            limits.append({'path': str(current), 'limit': raw, 'used_bytes': used,
                           'headroom_bytes': max(0, limit - used) if limit is not None else None})
        if current == base:
            break
        current = current.parent
    budgets = [v for v in [physical] + [row['headroom_bytes'] for row in limits] if v is not None]
    return {'physical_available_bytes': physical, 'cgroup_limits': limits,
            'effective_available_bytes': min(budgets) if budgets else None}

def elf_identity():
    with Path('/proc/self/exe').open('rb') as f:
        h = f.read(64)
    if h[:4] != b'\x7fELF' or h[4] != 2:
        raise RuntimeError('A native 64-bit ELF Python executable is required')
    return {'machine': struct.unpack_from('<H' if h[5] == 1 else '>H', h, 18)[0],
            'little_endian': h[5] == 1, 'executable': os.readlink('/proc/self/exe'),
            'sha256': sha(Path('/proc/self/exe'))}

def ticks():
    result = {}
    for line in Path('/proc/stat').read_text().splitlines():
        if re.match(r'^cpu\d+ ', line):
            cpu, *values = line.split()
            result[int(cpu[3:])] = list(map(int, values))
    return result

def quiet_cpu(requested):
    allowed = sorted(os.sched_getaffinity(0))
    candidates = allowed if requested == 'auto' else [int(requested)]
    if any(c not in allowed for c in candidates):
        raise RuntimeError('Selected CPU is outside allowed affinity')
    samples = {cpu: [] for cpu in candidates}
    for _ in range(2):
        before = ticks()
        time.sleep(1)
        after = ticks()
        for cpu in candidates:
            a, b = before[cpu], after[cpu]
            total = sum(b[:8]) - sum(a[:8])
            busy = total - (b[3] - a[3]) - (b[4] - a[4])
            samples[cpu].append({'busy_fraction': busy / total if total else None,
                                 'total_ticks': total, 'steal_ticks': b[7] - a[7]})
    eligible = [cpu for cpu in candidates if all(s['busy_fraction'] is not None and s['busy_fraction'] <= .10 and s['steal_ticks'] == 0 for s in samples[cpu])]
    if not eligible:
        raise RuntimeError('Selected CPUs are not quiet (<=10% busy and zero steal required): ' + json.dumps(samples))
    selected = min(eligible, key=lambda c: (max(s['busy_fraction'] for s in samples[c]), c))
    return selected, {'captured_utc': stamp(), 'selected_cpu': selected, 'samples': samples,
                       'scope': 'Short guest-CPU samples; does not establish dedicated physical hardware or no later interference'}

def machine(cpu, out):
    paths = ['/proc/cpuinfo', '/proc/meminfo', '/proc/version', '/proc/stat', '/proc/loadavg',
             '/proc/self/status', '/proc/self/cgroup', '/proc/sys/kernel/random/boot_id', '/etc/os-release',
             '/sys/kernel/mm/transparent_hugepage/enabled', '/sys/kernel/mm/transparent_hugepage/defrag',
             f'/sys/devices/system/cpu/cpu{cpu}/cpufreq/scaling_governor',
             f'/sys/devices/system/cpu/cpu{cpu}/cpufreq/scaling_cur_freq',
             f'/sys/devices/system/cpu/cpu{cpu}/topology/thread_siblings_list']
    return {'captured_utc': stamp(), 'architecture': platform.machine(), 'hostname': platform.node(),
            'platform': platform.platform(), 'python_version': sys.version, 'python_executable': elf_identity(),
            'selected_cpu': cpu, 'allowed_cpus': sorted(os.sched_getaffinity(0)),
            'files': {p: read_file(p) for p in paths}, 'memory': memory_budget(),
            'bundle_disk_free_bytes': shutil.disk_usage(ROOT).free, 'output_disk_free_bytes': shutil.disk_usage(out).free,
            'commands': [capture(['uname', '-a']), capture(['lscpu']), capture(['ldd', '--version']),
                         capture(['systemd-detect-virt']), capture(['ps', '-eo', 'pid,ppid,comm,pcpu,pmem', '--sort=-pcpu'])],
            'protected_jobs': protected_jobs(), 'speed_qualification': 'Exploratory; physical exclusivity not established'}

def isolated_environment():
    env = os.environ.copy()
    for name in ('PYTHONPATH', 'PYTHONHOME', 'PYTHONSTARTUP', 'PYTHONINSPECT', 'PYTHONUSERBASE', 'PYTHONSAFEPATH'):
        env.pop(name, None)
    env.update(PYTHONHASHSEED='0', PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1', LC_ALL='C', LANG='C')
    for name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS', 'MITRE_WORKERS'):
        env[name] = '1'
    return env
