#!/usr/bin/env python3
"""Recompute public judgment quality, exact result agreement and raw latency.

Reads saved benchmark files only. No engine imports, requests, or search calls.
The selected validation cohort preserves positives but is not full-corpus FiQA.
"""
import argparse
import collections
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics

REQUIRED_CLOCKS = ('search_ns', 'fetch_ns', 'wave_completion_ns', 'ranked_output_ns')
OPTIONAL_CLOCKS = ('integrity_ns', 'fetch_verify_ns', 'payload_decode_ns', 'json_decode_ns')


def jlines(path):
    with path.open() as f:
        return [json.loads(line) for line in f if line.strip()]


def write(path, obj):
    path.write_text(json.dumps(obj, sort_keys=True, indent=2) + '\n')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def successful(row):
    return row.get('status') == 'complete' and row.get('complete') is True


def metrics(ids, qrels, k=10):
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate IDs cannot contribute to quality')
    grades = [qrels.get(doc, 0) for doc in ids[:k]]
    positives = [g for g in qrels.values() if g > 0]
    relevant = sum(g > 0 for g in grades)
    dcg = sum((2**g - 1) / math.log2(i + 2) for i, g in enumerate(grades))
    ideal = sum((2**g - 1) / math.log2(i + 2) for i, g in enumerate(sorted(positives, reverse=True)[:k]))
    return {'ndcg_at_10': dcg / ideal if ideal else 0.0,
            'recall_at_10': relevant / len(positives) if positives else 0.0,
            'mrr_at_10': next((1 / (i + 1) for i, g in enumerate(grades) if g > 0), 0.0),
            'precision_at_10': relevant / k, 'relevant_hits': relevant,
            'relevant_total': len(positives)}


def self_test():
    rank_two = metrics(['wrong', 'right'], {'right': 1})
    assert abs(rank_two['ndcg_at_10'] - 0.6309297535714575) < 1e-14
    assert rank_two['mrr_at_10'] == .5 and rank_two['recall_at_10'] == 1 and rank_two['precision_at_10'] == .1
    graded = metrics(['lower', 'higher'], {'higher': 2, 'lower': 1})
    assert abs(graded['ndcg_at_10'] - 0.7967075809905066) < 1e-14
    assert metrics([], {'right': 1})['ndcg_at_10'] == 0
    try:
        metrics(['right', 'right'], {'right': 1})
        raise AssertionError('Duplicate IDs were accepted')
    except ValueError:
        pass
    return {'status': 'PASS', 'checks': ['known binary rank-two example', 'known graded relevance example', 'empty response', 'duplicate rejection']}


def distribution(values):
    values = sorted(values)
    return {'n': len(values), 'median_ns': statistics.median(values) if values else None,
            'p95_ns': values[math.ceil(.95 * len(values)) - 1] if values else None,
            'p99_ns': values[math.ceil(.99 * len(values)) - 1] if values else None,
            'min_ns': min(values) if values else None, 'max_ns': max(values) if values else None}


def keyed(rows, group):
    result = {}
    for row in rows:
        if row['qid'] in result:
            raise ValueError('Duplicate query in ' + group + ': ' + row['qid'])
        result[row['qid']] = row
    return result


def normalize(row, documents):
    if not successful(row):
        return None, ['incomplete_or_failed_query']
    hits = row.get('hits', [])
    errors = []
    if len(hits) > 10 or len({str(h['id']) for h in hits}) != len(hits):
        errors.append('invalid_top_k_or_duplicate_ids')
    normalized = []
    for hit in hits:
        doc_id = str(hit['id'])
        expected = documents.get(doc_id)
        if expected is None:
            errors.append('unknown_id:' + doc_id)
            continue
        score = float(hit['score'])
        if not math.isfinite(score):
            errors.append('nonfinite_score:' + doc_id)
        if hit.get('source_hash') != expected['text_sha256']:
            errors.append('content_hash:' + doc_id)
        if hit.get('source_ref') != expected['source_ref']:
            errors.append('source_reference:' + doc_id)
        if hit.get('score_hex') != score.hex():
            errors.append('float_hex:' + doc_id)
        if hit.get('version') != 1:
            errors.append('source_version:' + doc_id)
        if 'text' in hit and hashlib.sha256(hit['text'].encode()).hexdigest() != expected['text_sha256']:
            errors.append('fetched_text_integrity:' + doc_id)
        normalized.append({'id': doc_id, 'source_ref': hit.get('source_ref'),
                           'source_hash': hit.get('source_hash'), 'version': hit.get('version'),
                           'score4': format(score, '.4f'), 'score_hex': hit.get('score_hex'), 'score': score})
    order = [(h['score'], h['id']) for h in normalized]
    if order != sorted(order, key=lambda value: (-value[0], value[1])):
        errors.append('declared_score_descending_id_ascending_tie_order')
    return normalized, errors


def compare(label, left, right, qids, documents):
    count = {'label': label, 'expected_queries': len(qids), 'successful_pairs': 0,
             'ranked_id_source_matches': 0, 'four_decimal_score_matches': 0,
             'semantic_matches': 0, 'mismatches': 0, 'missing_queries': 0,
             'failed_or_invalid_pairs': 0, 'full_score_hex_drift_queries': 0,
             'unexpected_left': sorted(set(left) - set(qids)), 'unexpected_right': sorted(set(right) - set(qids))}
    differences = []
    for qid in qids:
        if qid not in left or qid not in right:
            count['missing_queries'] += 1
            differences.append({'comparison': label, 'qid': qid, 'reason': 'missing_query', 'left_present': qid in left, 'right_present': qid in right})
            continue
        a, ae = normalize(left[qid], documents)
        b, be = normalize(right[qid], documents)
        if ae or be:
            count['failed_or_invalid_pairs'] += 1
            differences.append({'comparison': label, 'qid': qid, 'reason': 'failure_or_reference_integrity', 'left_errors': ae, 'right_errors': be})
            continue
        count['successful_pairs'] += 1
        identity = lambda hits: [(h['id'], h['source_ref'], h['source_hash'], h['version']) for h in hits]
        ids_same = identity(a) == identity(b)
        score_same = [h['score4'] for h in a] == [h['score4'] for h in b]
        count['ranked_id_source_matches'] += ids_same
        count['four_decimal_score_matches'] += score_same
        count['semantic_matches'] += ids_same and score_same
        count['mismatches'] += not (ids_same and score_same)
        if not (ids_same and score_same):
            differences.append({'comparison': label, 'qid': qid, 'reason': 'rank_or_four_decimal_score_mismatch', 'left': a, 'right': b})
        if ids_same and [h['score_hex'] for h in a] != [h['score_hex'] for h in b]:
            count['full_score_hex_drift_queries'] += 1
            differences.append({'comparison': label, 'qid': qid, 'reason': 'full_score_hex_drift', 'left': a, 'right': b})
    count['status'] = 'PASS' if count['semantic_matches'] == len(qids) and not count['unexpected_left'] and not count['unexpected_right'] else 'INCOMPLETE' if count['missing_queries'] else 'FAIL'
    return count, differences


def evaluate(run, data, out, other=None):
    manifest = json.loads((data / 'input-manifest.json').read_text())
    documents = {r['id']: r for r in jlines(data / 'documents.jsonl')}
    qids = manifest['selected_query_ids']
    passes = [1, 2, 3, 4, 5]
    raw = jlines(run / 'results.jsonl')
    baseline = keyed(jlines(run / 'normal-api-results.jsonl'), 'untimed original normal API')
    expected = []
    for p in [0] + passes:
        order = data / 'orders' / ('warmup.tsv' if p == 0 else f'pass-{p}.tsv')
        for position, line in enumerate(order.read_text().splitlines()):
            expected.append(('warmup' if p == 0 else 'measured', p, position, line.split('\t', 1)[0]))
    key = lambda r: (r['phase'], int(r['pass']), int(r['position']), str(r['qid']))
    with (run / 'timings.csv').open() as f:
        timings = list(csv.DictReader(f))
    events = jlines(run / 'attempt-events.jsonl')
    result_keys = {key(r): r for r in raw}
    accounting_checks = {
        'exact_result_order_and_count': [key(r) for r in raw] == expected,
        'exact_timing_order_and_count': [key(r) for r in timings] == expected,
        'exact_event_pairs_and_order': [(r['event'], key(r)) for r in events] == [(event, k) for k in expected for event in ('START', 'DONE')],
        'normal_api_all_queries_present': set(baseline) == set(qids),
        'expected_passes_only': sorted({int(r['pass']) for r in raw if r['phase'] == 'measured'}) == passes,
        'all_results_complete': all(successful(r) for r in raw),
        'all_fields_retain_expected_source_count': all(r.get('stats', {}).get('field_mites') == manifest['documents'] for r in raw),
        'all_completed_waves_quiescent': all(r.get('stats', {}).get('pending_events') == 0
            and isinstance(r.get('stats', {}).get('events_scheduled'), int)
            and r['stats']['events_scheduled'] == r['stats'].get('events_processed') for r in raw),
        'timing_status_matches_results': all(key(r) in result_keys
            and r.get('status') == result_keys[key(r)]['status']
            and r.get('complete', '').lower() in ('true', '1') for r in timings),
        'all_required_clocks_present': bool(timings) and all(all(name in r and r[name] != '' and int(r[name]) >= 0 for name in REQUIRED_CLOCKS) for r in timings),
    }
    groups = {p: keyed([r for r in raw if int(r['pass']) == p and r['phase'] == ('warmup' if p == 0 else 'measured')], f'pass {p}') for p in [0] + passes}
    all_diffs = []
    comparisons = []
    for p in [0] + passes:
        result, diffs = compare('original_normal_api_vs_' + ('warmup' if p == 0 else 'measured_pass_' + str(p)), baseline, groups[p], qids, documents)
        comparisons.append(result)
        all_diffs += diffs
    cross = {'status': 'NOT_RUN', 'reason': 'No second native host result set supplied'}
    if other is not None:
        other_raw = jlines(other / 'results.jsonl') if (other / 'results.jsonl').exists() else []
        other_baseline = keyed(jlines(other / 'normal-api-results.jsonl'), 'other normal API') if (other / 'normal-api-results.jsonl').exists() else {}
        cross, diffs = compare('cross_host_original_normal_api', baseline, other_baseline, qids, documents)
        all_diffs += diffs
        cross['measured_passes'] = []
        for p in passes:
            right = keyed([r for r in other_raw if r.get('phase') == 'measured' and int(r.get('pass', -1)) == p], f'other pass {p}')
            result, diffs = compare('cross_host_measured_pass_' + str(p), groups[p], right, qids, documents)
            cross['measured_passes'].append(result)
            all_diffs += diffs
        statuses = [cross['status']] + [r['status'] for r in cross['measured_passes']]
        cross['status'] = 'PASS' if all(s == 'PASS' for s in statuses) else 'INCOMPLETE' if 'INCOMPLETE' in statuses else 'FAIL'
    agreement = {'protocol': manifest['protocol'], 'score_rule': 'Exact ranked IDs, version, source references and content hashes; normalized scores compared at four decimals; exact float.hex drift counted separately',
                 'tie_rule': 'Original exact numeric score descending, source ID ascending; never resort rounded-score ties',
                 'within_host': comparisons, 'within_host_status': 'PASS' if all(c['status'] == 'PASS' for c in comparisons) else 'FAIL',
                 'cross_host': cross, 'difference_records': len(all_diffs)}
    write(out / 'agreement.json', agreement)
    (out / 'result-diffs.jsonl').write_text(''.join(json.dumps(d, sort_keys=True) + '\n' for d in all_diffs))

    qrels = collections.defaultdict(dict)
    with (data / 'qrels-selected.tsv').open() as f:
        for row in csv.DictReader(f, delimiter='\t'):
            qrels[row['query-id']][row['corpus-id']] = int(row['score'])
    rows, quality_passes = [], []
    metric_names = ('ndcg_at_10', 'recall_at_10', 'mrr_at_10', 'precision_at_10')
    for p in passes:
        current = []
        for qid in qids:
            record = groups[p].get(qid)
            if record is None:
                ranked, invalid = [], ['missing_query']
            else:
                normalized, invalid = normalize(record, documents)
                ranked = [h['id'] for h in normalized] if normalized is not None and not invalid else []
            value = {'pass': p, 'qid': qid, 'missing': record is None, 'failed': bool(invalid), **metrics(ranked, qrels[qid])}
            rows.append(value)
            current.append(value)
        quality_passes.append({'pass': p, 'queries_expected': len(qids), 'queries_present': len(groups[p]),
            'failed_or_missing': sum(r['failed'] for r in current), 'queries_with_relevant_hit': sum(r['relevant_hits'] > 0 for r in current),
            'relevant_hits_returned': sum(r['relevant_hits'] for r in current),
            **{name: statistics.mean(r[name] for r in current) for name in metric_names}})
    attainable = [metrics([doc for doc, grade in sorted(qrels[q].items(), key=lambda v: (-v[1], v[0])) if doc in documents], qrels[q]) for q in qids]
    quality = {'protocol': manifest['protocol'], 'top_k': 10, 'passes': quality_passes,
        'status': 'COMPLETE' if all(p['queries_present'] == len(qids) and p['failed_or_missing'] == 0 for p in quality_passes) else 'INCOMPLETE',
        'qrels_sha256': sha(data / 'qrels-selected.tsv'), 'original_public_test_qrels_sha256': sha(data / 'qrels-test-original.tsv'),
        'raw_results_sha256': sha(run / 'results.jsonl'), 'coverage': manifest['coverage_after_selection'],
        'attainable_index_ceiling': {name: statistics.mean(r[name] for r in attainable) for name in metric_names},
        'scope': 'Declared relevance-preserving FiQA-24/512 validation cohort. All positives plus deterministic distractors; easier than full FiQA and not comparable to standard full-corpus scores.',
        'failed_missing_queries_scored_zero': True, 'self_test': self_test()}
    write(out / 'quality.json', quality)
    with (out / 'quality-per-query.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    result_index = {key(r): r for r in raw}
    measured = [r for r in timings if r['phase'] == 'measured']
    good = [r for r in measured if key(r) in result_index and successful(result_index[key(r)])]
    clocks = list(REQUIRED_CLOCKS) + [c for c in OPTIONAL_CLOCKS if timings and c in timings[0]]
    latency = {'quantiles': 'Median averages two middle values for even n; p95/p99 nearest rank ceil(p*n)',
               'measured_attempts': len(measured), 'measured_successes': len(good), 'failures': len(measured) - len(good),
               'warmup_attempts': len(timings) - len(measured), 'unique_measured_queries': len({r['qid'] for r in measured}),
               'raw_attempts_removed': 0, 'pooled': {}, 'passes': [], 'stability': {},
               'note': 'All raw attempts retained. Nested decode/integrity subclocks are components of fetch verification, not additive independent intervals. Clock boundaries are specified by the frozen driver.'}
    for clock in clocks:
        latency['pooled'][clock] = distribution([int(r[clock]) for r in good])
    for p in passes:
        all_rows = [r for r in measured if int(r['pass']) == p]
        good_rows = [r for r in good if int(r['pass']) == p]
        latency['passes'].append({'pass': p, 'attempts': len(all_rows), 'failures': len(all_rows) - len(good_rows),
                                  **{clock: distribution([int(r[clock]) for r in good_rows]) for clock in clocks}})
    for clock in clocks:
        p95 = [r[clock]['p95_ns'] for r in latency['passes']]
        ratio = max(p95) / min(p95) if all(v is not None and v > 0 for v in p95) else None
        latency['stability'][clock] = {'per_pass_p95_ns': p95, 'max_min_ratio': ratio,
                                     'spread_percent': (ratio - 1) * 100 if ratio is not None else None,
                                     'within_ten_percent': ratio is not None and ratio <= 1.10,
                                     'prespecified_descriptive_rule': 'max(pass p95)/min(pass p95) <= 1.10; instability is reported, never trimmed'}
    write(out / 'latency-summary.json', latency)
    accounting = {'status': 'PASS' if all(accounting_checks.values()) else 'FAIL', 'checks': accounting_checks,
                  'expected_queries': len(qids), 'expected_measured_passes': passes, 'expected_attempts_including_warmup': len(expected),
                  'result_rows': len(raw), 'timing_rows': len(timings), 'event_rows': len(events),
                  'start_events': sum(e['event'] == 'START' for e in events), 'done_events': sum(e['event'] == 'DONE' for e in events)}
    write(out / 'accounting.json', accounting)
    ok = accounting['status'] == 'PASS' and quality['status'] == 'COMPLETE' and agreement['within_host_status'] == 'PASS' and (other is None or cross['status'] == 'PASS')
    verification = {'status': 'PASS' if ok else 'FAIL', 'result_sets': 1 if other is None else 2,
                    'cross_host_result_agreement_complete': other is not None and cross['status'] == 'PASS',
                    'cross_architecture_complete': False,
                    'native_host_identity_checked_here': False, 'note': 'Native architecture and machine/index/decoder/page evidence are separately checked by the runner/report; result comparison alone cannot prove different native hosts.',
                    'accounting': accounting['status'], 'quality': quality['status'], 'within_host_agreement': agreement['within_host_status'], 'cross_host_agreement': cross['status']}
    write(out / 'verification.json', verification)
    return verification


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--run', type=Path)
    parser.add_argument('--data-dir', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--compare-to', type=Path)
    args = parser.parse_args()
    if args.self_test:
        print(json.dumps(self_test(), indent=2))
        return 0
    if args.run is None or args.data_dir is None or args.out is None:
        parser.error('--run, --data-dir and --out are required')
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        result = evaluate(args.run, args.data_dir, args.out, args.compare_to)
    except Exception as exc:
        result = {'status': 'FAIL', 'error': str(exc), 'cross_architecture_complete': False}
        write(args.out / 'verification.json', result)
    print(json.dumps(result, indent=2))
    return 0 if result['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
