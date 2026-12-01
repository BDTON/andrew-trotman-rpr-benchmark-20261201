#!/usr/bin/env python3
"""Run the frozen radial RPR validation workload on this authorized native host.

No remote access, package installation, emulation, model call, or external job
termination. The engine and config are selected only from the verified freeze.
All run attempts, including incomplete or slow ones, get separate directories.
"""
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


def own_child(command, stdout_path, stderr_path, cpu):
    jobs = protected_jobs()
    if jobs:
        raise RuntimeError('Protected work is active; nothing was interrupted: ' + json.dumps(jobs))
    def pin():
        os.sched_setaffinity(0, {cpu})
        os.nice(5)
    stopped = None
    with stdout_path.open('w') as stdout, stderr_path.open('w') as stderr:
        child = subprocess.Popen(command, stdout=stdout, stderr=stderr, env=isolated_environment(),
                                 preexec_fn=pin, start_new_session=True)
        try:
            while child.poll() is None:
                jobs = protected_jobs()
                if jobs:
                    stopped = {'reason': 'Protected work appeared; stopped only this new benchmark process group', 'jobs': jobs}
                    os.killpg(child.pid, signal.SIGTERM)
                    try:
                        child.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        os.killpg(child.pid, signal.SIGKILL)
                        child.wait()
                    break
                time.sleep(.5)
        except BaseException:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait()
            raise
    return {'command': command, 'returncode': child.returncode, 'stopped': stopped}


def verify_freeze(path, driver, config):
    freeze = json.loads(path.read_text())
    verified = []
    for name, expected in freeze['files'].items():
        file = ROOT / name
        actual = sha(file)
        if actual != expected:
            raise RuntimeError('Frozen file hash mismatch: ' + name)
        verified.append({'path': name, 'sha256': actual})
    for required in (driver, config, Path(__file__).resolve(), ROOT / 'harness/evaluate.py', ROOT / 'data/input-manifest.json'):
        relative = str(required.relative_to(ROOT))
        if relative not in freeze['files']:
            raise RuntimeError('Requested engine/config/harness/input is not in the freeze: ' + relative)
    if sha(ROOT / 'data/input-manifest.json') != freeze['input_manifest_sha256']:
        raise RuntimeError('Input manifest differs from freeze')
    for line in (ROOT / 'data/SHA256SUMS').read_text().splitlines():
        expected, name = line.split('  ', 1)
        if sha(ROOT / 'data' / name) != expected:
            raise RuntimeError('Frozen input mismatch: ' + name)
    return freeze, verified


def index_hashes(index):
    return {str(p.relative_to(index)): sha(p) for p in sorted(index.rglob('*')) if p.is_file()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expect-arch', required=True, choices=['x86_64', 'aarch64'])
    parser.add_argument('--cpu', default='auto')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--engine', type=Path, default=ROOT / 'engine-private/engine_driver.py')
    parser.add_argument('--config', type=Path, default=ROOT / 'engine-private/default-config.json')
    parser.add_argument('--freeze', type=Path, default=ROOT / 'freeze.json')
    parser.add_argument('--compare-to', type=Path, help='Other native run root; never modifies its files')
    args = parser.parse_args()
    out = args.out.resolve()
    for protected in ('source', 'engine-private', 'harness', 'data', 'index', 'provenance'):
        target = ROOT / protected
        if out == target or target in out.parents:
            parser.error('Output must not replace frozen input/source/index content')
    out.mkdir(parents=True, exist_ok=False)
    state = {'status': 'STARTED', 'started_utc': stamp(), 'command': sys.argv,
             'benchmark_executed': False, 'cross_architecture_complete': False}
    save(out / 'attempt.json', state)
    try:
        if platform.system() != 'Linux' or platform.machine() != args.expect_arch:
            raise RuntimeError('A matching native Linux host is required; wrong architecture')
        if re.search('microsoft|wsl', platform.release(), re.I):
            raise RuntimeError('WSL is excluded from this native comparison')
        identity = elf_identity()
        if not identity['little_endian'] or identity['machine'] != {'x86_64': 62, 'aarch64': 183}[args.expect_arch]:
            raise RuntimeError('Running Python ELF instructions do not match the native target')
        cpuinfo = read_file('/proc/cpuinfo')
        pattern = r'^CPU implementer\s*:' if args.expect_arch == 'aarch64' else r'^vendor_id\s*:'
        if not re.search(pattern, cpuinfo, re.M):
            raise RuntimeError('Kernel CPU evidence does not match requested native ISA')
        virt = capture(['systemd-detect-virt'])
        if virt.get('output', '').strip().lower() in ('qemu', 'bochs', 'uml'):
            raise RuntimeError('Software emulation detected or cannot be excluded')
        if protected_jobs():
            raise RuntimeError('Protected active work is present; nothing was interrupted')
        memory = memory_budget()
        if memory['effective_available_bytes'] is None or memory['effective_available_bytes'] < MIN_HEADROOM:
            raise RuntimeError('Less than 1 GiB effective available RAM after cgroup limits: ' + json.dumps(memory))
        if min(shutil.disk_usage(ROOT).free, shutil.disk_usage(out).free) < MIN_HEADROOM:
            raise RuntimeError('Less than 1 GiB free disk for retained inputs/results; nothing deleted')
        driver, config = args.engine.resolve(), args.config.resolve()
        freeze, verified = verify_freeze(args.freeze.resolve(), driver, config)
        save(out / 'verified-freeze.json', {'freeze_sha256': sha(args.freeze.resolve()), 'files': verified})
        cpu, quiet = quiet_cpu(args.cpu)
        save(out / 'quiet-before-build.json', quiet)
        save(out / 'machine-before.json', machine(cpu, out))
        save(out / 'runtime-isolation.json', {'python_argument': '-S', 'PYTHONHASHSEED': '0',
            'site_packages_enabled': False, 'PYTHONPATH_and_PYTHONHOME_removed': True, 'threads': 1,
            'reason_not_using_minus_I': '-I implies -E and would ignore the required deterministic PYTHONHASHSEED=0',
            'engine_import_path_enforced_by_driver': True})
        index = ROOT / 'index'
        expected_index = freeze.get('index_files', {})
        if expected_index:
            before_index = index_hashes(index)
            if before_index != expected_index:
                raise RuntimeError('Portable frozen index bytes differ from the freeze')
            index_mode = 'identical frozen index input; driver copies store into attempt working directory before SQLite opens'
        else:
            index = out / 'built-index'
            command = [sys.executable, '-S', str(driver), '--build', str(ROOT / 'data/records.jsonl'), str(index), str(config)]
            build = own_child(command, out / 'index-build.stdout', out / 'index-build.stderr', cpu)
            save(out / 'index-build-attempt.json', build)
            if build['returncode']:
                raise RuntimeError('Index build failed; complete stdout/stderr retained')
            before_index = index_hashes(index)
            index_mode = 'built from identical frozen full-text inputs; byte identity not pre-established, canonical content comparison required'
        build_report = json.loads((index / 'index-build.json').read_text())
        if build_report.get('field_mites') != 512 or build_report.get('records_sha256') != sha(ROOT / 'data/records.jsonl'):
            raise RuntimeError('Index did not preserve all 512 frozen records, including the empty source')
        save(out / 'index-identity.json', {'mode': index_mode, 'input_files': before_index, 'build_report': build_report})
        selected, quiet = quiet_cpu(str(cpu))
        save(out / 'quiet-before-measurement.json', quiet)
        orders = [ROOT / 'data/orders/warmup.tsv'] + [ROOT / f'data/orders/pass-{i}.tsv' for i in range(1, 6)]
        command = [sys.executable, '-S', str(driver), '--run', str(index), str(config), '10', str(out / 'engine'), *[str(p) for p in orders]]
        state['benchmark_executed'] = True
        save(out / 'attempt.json', state)
        state['run'] = own_child(command, out / 'run.stdout', out / 'run.stderr', selected)
        save(out / 'machine-after.json', machine(selected, out))
        after_index = index_hashes(index)
        save(out / 'index-preservation.json', {'input_index_unchanged': before_index == after_index,
                                              'before': before_index, 'after': after_index})
        if before_index != after_index:
            raise RuntimeError('Engine changed input index; attempt retained and not declared comparable')
        engine = out / 'engine'
        analysis = out / 'analysis'
        if (engine / 'results.jsonl').exists() and (engine / 'timings.csv').exists():
            command = [sys.executable, '-S', str(ROOT / 'harness/evaluate.py'), '--run', str(engine), '--data-dir', str(ROOT / 'data'), '--out', str(analysis)]
            if args.compare_to:
                command += ['--compare-to', str(args.compare_to.resolve() / 'engine')]
            state['analysis'] = own_child(command, out / 'analysis.stdout', out / 'analysis.stderr', selected)
        if state['run']['returncode'] or state['run'].get('stopped'):
            raise RuntimeError('Engine run failed or yielded to protected work; all partial attempts retained')
        if not state.get('analysis') or state['analysis']['returncode']:
            raise RuntimeError('Result/quality/accounting verification failed; raw attempts and diffs retained')
        required_evidence = ['decoder-audit.json', 'smaps-after-warmup.txt', 'index-ranges.json', 'index-pages.json',
                             'proc-status-after-warmup.txt', 'runtime.json']
        absent = [name for name in required_evidence if not (engine / name).is_file()]
        if absent:
            raise RuntimeError('Missing runtime decoder/page/machine evidence: ' + ', '.join(absent))
        status = dict(line.split(':', 1) for line in (engine / 'proc-status-after-warmup.txt').read_text().splitlines() if ':' in line)
        if status.get('Threads', '').strip() != '1' or status.get('Cpus_allowed_list', '').strip() != str(selected):
            raise RuntimeError('Actual post-warmup process did not have one thread pinned to selected CPU')
        verification = json.loads((analysis / 'verification.json').read_text())
        if verification['status'] != 'PASS':
            raise RuntimeError('Post-run verification JSON failed despite command exit status')
        pair = {'status': 'NOT_RUN', 'reason': 'Second native host absent'}
        if args.compare_to:
            other = args.compare_to.resolve()
            other_machine = json.loads((other / 'machine-before.json').read_text())
            other_after = json.loads((other / 'machine-after.json').read_text())
            other_attempt = json.loads((other / 'attempt.json').read_text())
            other_freeze = json.loads((other / 'verified-freeze.json').read_text())
            other_status = dict(line.split(':', 1) for line in (other / 'engine/proc-status-after-warmup.txt').read_text().splitlines() if ':' in line)
            other_arch = other_machine['architecture']
            other_cpu_pattern = r'^CPU implementer\s*:' if other_arch == 'aarch64' else r'^vendor_id\s*:'
            native_pair = ({other_arch, args.expect_arch} == {'x86_64', 'aarch64'}
                and other_after['architecture'] == other_arch
                and other_machine['platform'].startswith('Linux-')
                and not re.search('microsoft|wsl', other_machine['platform'], re.I)
                and other_machine.get('python_executable', {}).get('machine') == {'x86_64': 62, 'aarch64': 183}.get(other_arch)
                and other_machine.get('python_executable', {}).get('little_endian') is True
                and bool(re.search(other_cpu_pattern, other_machine['files'].get('/proc/cpuinfo', ''), re.M))
                and other_status.get('Threads', '').strip() == '1'
                and other_status.get('Cpus_allowed_list', '').strip() == str(other_machine['selected_cpu']))
            verified_receipt = (other_attempt.get('status') in ('VERIFIED_ONE_HOST', 'VERIFIED_PAIR_RESULTS')
                                and other_attempt.get('run', {}).get('returncode') == 0
                                and other_attempt.get('analysis', {}).get('returncode') == 0
                                and other_freeze.get('freeze_sha256') == sha(args.freeze.resolve()))
            own_decoder = json.loads((engine / 'decoder-audit.json').read_text())
            other_decoder = json.loads((other / 'engine/decoder-audit.json').read_text())
            canonical_equal = all(own_decoder.get(key) is not None and own_decoder.get(key) == other_decoder.get(key)
                                  for key in ('canonical_sources_sha256', 'canonical_field_sha256'))
            other_index = json.loads((other / 'index-identity.json').read_text())
            portable_equal = (not expected_index or other_index.get('input_files') == before_index == expected_index)
            pairs = {key: {'this_host': own_decoder.get(key), 'other_host': other_decoder.get(key), 'equal': own_decoder.get(key) == other_decoder.get(key)} for key in ('canonical_sources_sha256', 'canonical_field_sha256', 'source_payload_counts', 'decoder_path', 'scalar_configuration')}
            agreement = json.loads((analysis / 'agreement.json').read_text())
            matched = agreement['cross_host']['status'] == 'PASS'
            pair = {'status': 'PASS' if native_pair and verified_receipt and canonical_equal and portable_equal and matched else 'FAIL',
                    'different_native_architecture_records': native_pair,
                    'other_verified_attempt_and_same_freeze': verified_receipt,
                    'canonical_source_and_field_contents_equal': canonical_equal,
                    'identical_packaged_portable_index_bytes': portable_equal if expected_index else 'NOT_PREESTABLISHED; canonical-content equality required',
                    'result_agreement': agreement['cross_host']['status'], 'decoder_and_index': pairs,
                    'this_host_pages': json.loads((engine / 'index-pages.json').read_text()),
                    'other_host_pages': json.loads((other / 'engine/index-pages.json').read_text()),
                    'speed_qualification': 'Unlike host hardware, Python/libm/zlib and actual page conditions are confounds; no ISA-only speed claim'}
            if pair['status'] != 'PASS':
                save(out / 'cross-host-evidence.json', pair)
                raise RuntimeError('Cross-host result or native/index gate failed')
        save(out / 'cross-host-evidence.json', pair)
        state.update(status='VERIFIED_ONE_HOST' if not args.compare_to else 'VERIFIED_PAIR_RESULTS',
                     cross_architecture_complete=pair['status'] == 'PASS', completed_utc=stamp(),
                     qualification='Capacity-bounded relevance-preserving validation cohort; physical exclusivity and complete allocator-page attribution remain separately reported limits')
        save(out / 'attempt.json', state)
        print(json.dumps({'status': state['status'], 'output': str(out), 'cross_architecture_complete': state['cross_architecture_complete']}, indent=2))
        return 0
    except BaseException as exc:
        state.update(status='INCOMPLETE', error=str(exc), completed_utc=stamp(), cross_architecture_complete=False)
        save(out / 'attempt.json', state)
        print(json.dumps(state, indent=2), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
