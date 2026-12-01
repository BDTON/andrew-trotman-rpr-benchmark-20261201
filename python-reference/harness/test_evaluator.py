#!/usr/bin/env python3
"""Hand-checkable saved-output fixtures; never imports or executes an engine.

All fixture timings are synthetic integers for percentile testing. They are not
benchmark measurements and must never appear in a performance report.
"""
import argparse
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    spec = importlib.util.spec_from_file_location('radial_evaluate', Path(__file__).with_name('evaluate.py'))
    evaluator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(evaluator)
    data, run = out / 'data', out / 'run'
    (data / 'orders').mkdir(parents=True)
    run.mkdir()
    qids = ['q' + str(i).zfill(2) for i in range(24)]
    docs = [{'id': name, 'text_sha256': hashlib.sha256(text.encode()).hexdigest(),
             'source_ref': 'fixture://' + name} for name, text in [('A', 'wrong'), ('B', 'right')]]
    (data / 'documents.jsonl').write_text(''.join(json.dumps(d) + '\n' for d in docs))
    manifest = {'protocol': 'SYNTHETIC_TEST_ONLY', 'selected_query_ids': qids, 'documents': 2,
                'coverage_after_selection': {'synthetic_fixture': True}}
    (data / 'input-manifest.json').write_text(json.dumps(manifest))
    qrels = 'query-id\tcorpus-id\tscore\n' + ''.join(q + '\tB\t1\n' for q in qids)
    (data / 'qrels-selected.tsv').write_text(qrels)
    (data / 'qrels-test-original.tsv').write_text(qrels)
    for pass_id in range(6):
        name = 'warmup.tsv' if pass_id == 0 else f'pass-{pass_id}.tsv'
        (data / 'orders' / name).write_text(''.join(q + '\tknown fixture query\n' for q in qids))
    def hits():
        return [{'id': d['id'], 'source_hash': d['text_sha256'], 'source_ref': d['source_ref'],
                 'version': 1, 'score': score, 'score_hex': score.hex()} for d, score in zip(docs, [1.0, .5])]
    baseline = [{'qid': q, 'status': 'complete', 'complete': True, 'hits': hits()} for q in qids]
    (run / 'normal-api-results.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in baseline))
    raw, timings, events = [], [], []
    for p in range(6):
        for pos, qid in enumerate(qids):
            common = {'phase': 'warmup' if p == 0 else 'measured', 'pass': p, 'position': pos, 'qid': qid}
            raw.append({**common, 'status': 'complete', 'complete': True, 'hits': hits(),
                        'stats': {'field_mites': 2, 'pending_events': 0, 'events_scheduled': 2, 'events_processed': 2}})
            value = p * 100 + pos + 1
            timings.append({**common, 'status': 'complete', 'complete': True, 'search_ns': value,
                            'fetch_ns': value * 2, 'wave_completion_ns': value * 3, 'ranked_output_ns': value * 4})
            events.extend([{**common, 'event': event} for event in ['START', 'DONE']])
    def save_run(target, rows, samples, event_rows):
        target.mkdir(exist_ok=True)
        (target / 'results.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows))
        (target / 'attempt-events.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in event_rows))
        shutil.copyfile(run / 'normal-api-results.jsonl', target / 'normal-api-results.jsonl') if target != run else None
        with (target / 'timings.csv').open('w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=list(timings[0]))
            writer.writeheader()
            writer.writerows(samples)
    save_run(run, raw, timings, events)
    checks = []
    def analyze(name, target, other=None):
        dest = out / name
        dest.mkdir()
        return evaluator.evaluate(target, data, dest, other), dest
    report, dest = analyze('positive', run)
    assert report['status'] == 'PASS' and not report['cross_architecture_complete']
    quality = json.loads((dest / 'quality.json').read_text())
    assert len(quality['passes']) == 5
    for row in quality['passes']:
        assert abs(row['ndcg_at_10'] - 0.6309297535714575) < 1e-14
        assert row['mrr_at_10'] == .5 and row['precision_at_10'] == .1 and row['recall_at_10'] == 1
    latency = json.loads((dest / 'latency-summary.json').read_text())
    assert latency['pooled']['search_ns'] == {'n': 120, 'median_ns': 312.5, 'p95_ns': 518, 'p99_ns': 523, 'min_ns': 101, 'max_ns': 524}
    assert [p['search_ns']['p95_ns'] for p in latency['passes']] == [123, 223, 323, 423, 523]
    checks.append('Known rank-two quality and independently hand-counted pooled/pass nearest-rank quantiles')
    report, _ = analyze('same-results-two-files', run, run)
    assert report['status'] == 'PASS' and report['cross_host_result_agreement_complete'] and not report['cross_architecture_complete']
    checks.append('Two equal saved result sets do not claim native architecture completion')
    missing = out / 'missing-pass'
    save_run(missing, [r for r in raw if r['pass'] != 5], [r for r in timings if r['pass'] != 5], [r for r in events if r['pass'] != 5])
    report, _ = analyze('missing-pass-analysis', missing)
    assert report['status'] == 'FAIL'
    checks.append('Missing final measured pass rejected')
    orphan = out / 'orphan-event'
    save_run(orphan, raw, timings, events[:-1])
    report, _ = analyze('orphan-analysis', orphan)
    assert report['status'] == 'FAIL'
    checks.append('Orphan START event rejected despite full timings/results')
    invalid = out / 'wrong-source-hash'
    bad = json.loads(json.dumps(raw))
    bad[24]['hits'][0]['source_hash'] = '0' * 64
    save_run(invalid, bad, timings, events)
    report, _ = analyze('hash-analysis', invalid)
    assert report['status'] == 'FAIL'
    checks.append('Source-content mismatch rejected')
    missing_second = out / 'absent-host'
    report, _ = analyze('missing-second-analysis', run, missing_second)
    assert report['status'] == 'FAIL' and report['cross_host_agreement'] == 'INCOMPLETE'
    checks.append('Missing second-host input cannot pass cross-host comparison')
    summary = {'status': 'PASS', 'checks': checks, 'benchmark_engine_imported': False,
               'benchmark_workload_executed': False, 'all_fixture_timings_are_synthetic': True,
               'evaluator_sha256': evaluator.sha(Path(__file__).with_name('evaluate.py')),
               'test_sha256': evaluator.sha(Path(__file__))}
    evaluator.write(out / 'self-test-summary.json', summary)
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
