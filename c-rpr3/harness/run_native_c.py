#!/usr/bin/env python3
"""Run the frozen C RPR3 workload on one already authorized native Linux host."""
import argparse
import json
import os
from pathlib import Path
import platform
import re
import signal
import struct
import subprocess
import sys
import time

import host_support as host

ROOT = Path(__file__).resolve().parents[1]
CONFIGURATIONS = ('native', 'portablecrypto')


def elf(path):
    header = path.read_bytes()[:64]
    if header[:4] != b'\x7fELF' or header[4:6] != bytes([2,1]):
        raise RuntimeError('Expected a native little-endian ELF64 binary: ' + path.name)
    return {'machine': struct.unpack_from('<H', header, 18)[0], 'sha256': host.sha(path)}


def check_freeze():
    freeze = json.loads((ROOT/'freeze.json').read_text())
    for name, expected in freeze['files'].items():
        if host.sha(ROOT/name) != expected:
            raise RuntimeError('Frozen file changed: ' + name)
    if host.sha(ROOT/'data/input-manifest.json') != freeze['input_manifest_sha256']:
        raise RuntimeError('Input manifest differs from source freeze')
    return freeze


def environment():
    env = host.isolated_environment()
    for key in list(env):
        if key.startswith('MITRE_'):
            env.pop(key)
    env.update(MITRE_REGISTRY=str(ROOT/'data/index/registry.tsv'), MITRE_INDEX='nest',
               MITRE_PACKED='1', MITRE_HASHCACHE='0', MITRE_COMPILED='0',
               MITRE_STREAM='0', MITRE_FASTCRYPTO='1')
    return env


def run_child(command, out, cpu, label='run'):
    if host.protected_jobs():
        raise RuntimeError('Protected work is present; no existing job was touched')
    def pin():
        os.sched_setaffinity(0, {cpu})
        os.nice(5)
    with (out/(label+'.stdout.log')).open('w') as stdout, (out/(label+'.stderr.log')).open('w') as stderr:
        child = subprocess.Popen(command, cwd=ROOT, env=environment(), stdout=stdout,
                                 stderr=stderr, preexec_fn=pin, start_new_session=True)
        interrupted = None
        try:
            while child.poll() is None:
                jobs = host.protected_jobs()
                if jobs:
                    interrupted = {'reason':'Protected work appeared; stopped only the benchmark child', 'jobs':jobs}
                    os.killpg(child.pid, signal.SIGTERM)
                    try:
                        child.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        os.killpg(child.pid, signal.SIGKILL)
                        child.wait()
                    break
                time.sleep(.25)
        except BaseException:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait()
            raise
    record = {'command':command, 'returncode':child.returncode, 'interrupted':interrupted}
    host.save(out/(label+'-process.json'),record)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expect-arch', required=True, choices=('x86_64','aarch64'))
    parser.add_argument('--cpu',default='auto')
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--compare-to',type=Path)
    args=parser.parse_args()
    out=args.out.resolve()
    for name in ('data','port','original','harness','bin','receipts'):
        protected=ROOT/name
        if out==protected or protected in out.parents:
            parser.error('Output must not replace frozen source or input files')
    out.mkdir(parents=True,exist_ok=False)
    state={'status':'STARTED','started_utc':host.stamp(),'architecture':args.expect_arch,
           'benchmark_executed':False,'cross_architecture_complete':False,
           'engine':'recovered C RPR3 with benchmark-only Linux platform guards'}
    host.save(out/'attempt.json',state)
    try:
        if platform.system()!='Linux' or platform.machine()!=args.expect_arch or re.search('microsoft|wsl',platform.release(),re.I):
            raise RuntimeError('Matching native Linux architecture required; WSL and wrong-ISA execution excluded')
        identity=host.elf_identity()
        expected_machine={'x86_64':62,'aarch64':183}[args.expect_arch]
        if identity['machine']!=expected_machine or not identity['little_endian']:
            raise RuntimeError('Native interpreter ELF does not match kernel target')
        cpuinfo=host.read_file('/proc/cpuinfo')
        pattern=r'^vendor_id\s*:' if args.expect_arch=='x86_64' else r'^CPU implementer\s*:'
        if not re.search(pattern,cpuinfo,re.M):
            raise RuntimeError('Kernel CPU evidence does not match target architecture')
        virt=host.capture(['systemd-detect-virt'])
        if virt.get('output','').strip().lower() in ('qemu','bochs','uml'):
            raise RuntimeError('Emulation detected or cannot be excluded')
        if host.protected_jobs():
            raise RuntimeError('Protected existing work is active')
        memory=host.memory_budget()
        if (memory['effective_available_bytes'] or 0)<host.MIN_HEADROOM:
            raise RuntimeError('At least 1 GiB available RAM is required')
        import shutil
        if min(shutil.disk_usage(ROOT).free,shutil.disk_usage(out).free)<host.MIN_HEADROOM:
            raise RuntimeError('At least 1 GiB free disk is required')
        freeze=check_freeze()
        host.save(out/'verified-freeze.json',{'freeze_sha256':host.sha(ROOT/'freeze.json'),'files':freeze['files']})
        cpu,quiet=host.quiet_cpu(args.cpu)
        host.save(out/'quiet-before.json',quiet)
        host.save(out/'machine-before.json',host.machine(cpu,out))
        arch_suffix='arm64' if args.expect_arch=='aarch64' else 'x86_64'
        if args.expect_arch=='aarch64':
            build_out=out/'native-build';build_out.mkdir()
            built=run_child([sys.executable,'-S',str(ROOT/'build.py')],build_out,cpu)
            if built['returncode']:
                raise RuntimeError('Native C build failed; GCC, binutils and static libc development files are required; all build logs retained')
            shutil.copyfile(ROOT/'receipts/build-current.json',build_out/'build-receipt.json')
            check_freeze()
        index=ROOT/'data/index'
        paths=[str(index/name) for name in ('geometry.txt','geometry.txt.sig','snapshot.txt','snapshot.txt.sig','key.bin')]
        orders=[str(ROOT/'data/orders'/name) for name in ['warmup.tsv']+[f'pass-{p}.tsv' for p in range(1,6)]]
        configs={}
        for config in CONFIGURATIONS:
            selected=out/config;selected.mkdir()
            suffix='-' if config=='native' else '-portablecrypto-'
            binary=ROOT/'bin'/('rpr3-bench'+suffix+arch_suffix)
            binary_identity=elf(binary)
            if binary_identity['machine']!=expected_machine:
                raise RuntimeError('C binary instructions do not match native host')
            host.save(selected/'binary-identity.json',binary_identity)
            _,quiet=host.quiet_cpu(str(cpu));host.save(selected/'quiet-before.json',quiet)
            host.save(selected/'machine-before.json',host.machine(cpu,out))
            command=[str(binary),'--run',*paths,str(selected/'engine'),*orders]
            state['benchmark_executed']=True;host.save(out/'attempt.json',state)
            child=run_child(command,selected,cpu)
            host.save(selected/'machine-after.json',host.machine(cpu,out))
            engine=selected/'engine'
            required=('run.json','runtime.json','timings.csv','results.jsonl','attempt-events.jsonl',
                      'original-results.jsonl','original-equivalence.jsonl','original-events-proof.txt',
                      'smaps-after-warmup.txt','proc-status-after-warmup.txt','index-ranges.json')
            missing=[name for name in required if not (engine/name).is_file()]
            if child['returncode'] or missing:
                raise RuntimeError('C run failed or evidence is missing: '+json.dumps({'configuration':config,'missing':missing,'child':child}))
            runtime=json.loads((engine/'runtime.json').read_text())
            status=dict(line.split(':',1) for line in (engine/'proc-status-after-warmup.txt').read_text().splitlines() if ':' in line)
            if status.get('Threads','').strip()!='1' or status.get('Cpus_allowed_list','').strip()!=str(cpu) or runtime['affinity']!=[cpu]:
                raise RuntimeError('Actual warmed C process is not one thread on the selected CPU')
            if runtime['compiled_cache_hits']!=0 or runtime['compiled_answer_cache_enabled'] or not runtime['crypto_fast_selftest']:
                raise RuntimeError('Search was bypassed by cache or crypto self-test failed')
            if config=='portablecrypto' and runtime['crypto_sha_extensions']!=0:
                raise RuntimeError('Portable crypto configuration used architecture-specific SHA instructions')
            if runtime['records']!=8645 or runtime['geometry_points']!=22945 or runtime['compressed_decoder']:
                raise RuntimeError('Unexpected C workload size or decoder path')
            analysis=selected/'analysis'
            command=[sys.executable,'-S',str(ROOT/'harness/evaluate_c.py'),'--run',str(engine),
                     '--data-dir',str(ROOT/'data'),'--out',str(analysis)]
            if args.compare_to:
                command+=['--compare-to',str(args.compare_to.resolve()/config/'engine')]
            analyzed=run_child(command,selected,cpu,label='analysis')
            if analyzed['returncode']:
                raise RuntimeError('C result accounting/equivalence failed; quality failures are reported separately')
            verification=json.loads((analysis/'verification.json').read_text())
            if verification.get('status')!='PASS' or (args.compare_to and verification.get('cross_output_agreement')!='PASS'):
                raise RuntimeError('Evaluator did not explicitly verify all required accounting and result comparisons')
            configs[config]={'binary':binary_identity,'runtime':runtime,'analysis_returncode':analyzed['returncode'],
                             'verification':verification}
        config_check=out/'configuration-comparison';config_check.mkdir()
        command=[sys.executable,'-S',str(ROOT/'harness/evaluate_c.py'),
                 '--run',str(out/'native/engine'),'--data-dir',str(ROOT/'data'),
                 '--out',str(config_check/'analysis'),'--compare-to',str(out/'portablecrypto/engine')]
        checked=run_child(command,config_check,cpu,label='analysis')
        config_verification=json.loads((config_check/'analysis/verification.json').read_text())
        config_agreement=json.loads((config_check/'analysis/cross-output-agreement.json').read_text())
        if checked['returncode'] or config_verification.get('status')!='PASS' or config_verification.get('cross_output_agreement')!='PASS' or config_agreement.get('same_result_directory'):
            raise RuntimeError('Native and portable crypto output agreement failed on this host')
        host.save(out/'machine-after.json',host.machine(cpu,out))
        check_freeze()
        pair={'status':'NOT_RUN','reason':'Second native host absent'}
        if args.compare_to:
            other=args.compare_to.resolve()
            other_state=json.loads((other/'attempt.json').read_text())
            other_freeze=json.loads((other/'verified-freeze.json').read_text())
            if {other_state['architecture'],args.expect_arch}!={'x86_64','aarch64'} or not other_state['status'].startswith('VERIFIED_') or other_freeze['freeze_sha256']!=host.sha(ROOT/'freeze.json'):
                raise RuntimeError('Other host is not a verified opposite-architecture run of this freeze')
            for config in CONFIGURATIONS:
                left=configs[config]['runtime'];right=json.loads((other/config/'engine/runtime.json').read_text())
                for key in ('canonical_geometry_sha256','canonical_records_sha256','records','geometry_points','index_mode','compressed_decoder'):
                    if left[key]!=right[key]:
                        raise RuntimeError('Cross-host canonical input/configuration mismatch: '+config+'/'+key)
                prior_elf=json.loads((other/config/'binary-identity.json').read_text())
                if {prior_elf['machine'],configs[config]['binary']['machine']}!={62,183}:
                    raise RuntimeError('Cross-host C executable ISA pair not proven')
                prior_status=dict(line.split(':',1) for line in (other/config/'engine/proc-status-after-warmup.txt').read_text().splitlines() if ':' in line)
                if prior_status.get('Threads','').strip()!='1' or len(right['affinity'])!=1:
                    raise RuntimeError('Other C host lacks actual single-thread affinity evidence')
            pair={'status':'PASS','scope':'Result/index equivalence on two native ISAs; speed still depends on host and build differences'}
        host.save(out/'cross-host-evidence.json',pair)
        state.update(status='VERIFIED_ONE_HOST' if not args.compare_to else 'VERIFIED_PAIR_RESULTS',
                     configurations=configs,cross_architecture_complete=pair['status']=='PASS',
                     completed_utc=host.stamp(),quality_note='Read separate oracle results; source equivalence does not guarantee correct answers')
        host.save(out/'attempt.json',state)
        print(json.dumps({'status':state['status'],'output':str(out),'cross_architecture_complete':state['cross_architecture_complete']},indent=2))
        return 0
    except BaseException as exc:
        state.update(status='INCOMPLETE',error=str(exc),completed_utc=host.stamp())
        host.save(out/'attempt.json',state)
        print(json.dumps(state,indent=2),file=sys.stderr)
        return 1


if __name__=='__main__':
    raise SystemExit(main())
