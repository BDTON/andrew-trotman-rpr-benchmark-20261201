#!/usr/bin/env python3
"""Resolve saved C index allocation ranges against saved Linux smaps.

Pure saved-data analysis: no engine import, process attachment, or query execution.
The public report omits all addresses, PIDs, paths and allocation labels.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import re

HEADER = re.compile(r'^([0-9a-fA-F]+)-([0-9a-fA-F]+)\s+([rwxps-]{4})\s+([0-9a-fA-F]+)\s+(\S+)\s+(\d+)\s*(.*)$')
PAGE_FIELDS = ('KernelPageSize', 'MMUPageSize')
HUGE_FIELDS = ('AnonHugePages', 'FilePmdMapped', 'ShmemPmdMapped', 'Private_Hugetlb', 'Shared_Hugetlb')
LIMITATIONS = [
    'Page claims apply only to actual mappings overlapping recorded live index allocations.',
    'Recorded spans omit allocator metadata, libc-owned storage and query scratch; they are not a complete process allocation inventory.',
    'Registry spans cover active records and recorded lookup arrays; unused registry allocation capacity may be outside the recorded spans.',
    'Mapping-level huge-page counters describe the whole covering mapping, which can also contain unrelated allocations.',
    'This is one saved post-warm-up observation; it does not establish page sizes for another host or every later allocation.',
]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def parse_smaps(text):
    mappings = []
    for line_number, line in enumerate(text.splitlines(), 1):
        match = HEADER.fullmatch(line)
        if match:
            row = {'mapping_index': len(mappings), 'start': int(match[1], 16),
                   'end': int(match[2], 16), 'permissions': match[3],
                   'offset': int(match[4], 16), 'device': match[5],
                   'inode': int(match[6]), 'pathname': match[7], 'fields': {}}
            if row['end'] <= row['start'] or (mappings and row['start'] < mappings[-1]['end']):
                raise ValueError('Invalid or overlapping smaps mapping at line ' + str(line_number))
            mappings.append(row)
        elif line.strip():
            if not mappings or ':' not in line:
                raise ValueError('Unrecognized smaps content at line ' + str(line_number))
            key, value = line.split(':', 1)
            if key in mappings[-1]['fields']:
                raise ValueError('Duplicate smaps field at line ' + str(line_number))
            mappings[-1]['fields'][key] = value.strip()
    if not mappings:
        raise ValueError('No smaps mappings were saved')
    return mappings


def union_bytes(spans):
    total, begin, end = 0, None, None
    for a, b in sorted(spans):
        if begin is None:
            begin, end = a, b
        elif a > end:
            total += end - begin
            begin, end = a, b
        else:
            end = max(end, b)
    return total + (end - begin if begin is not None else 0)


def mapping_kind(mapping):
    name = mapping['pathname']
    return 'heap' if name == '[heap]' else 'anonymous' if not name else 'special' if name.startswith('[') else 'file_backed'


def analyze(range_document, mappings, *, proc_status=None, runtime=None):
    if not isinstance(range_document.get('ranges'), list):
        raise ValueError('The saved allocation receipt has no ranges list')
    evaluated, used = [], set()
    for index, original in enumerate(range_document['ranges']):
        row = {'range_index': index, 'label': original.get('label', ''),
               'start': original.get('start'), 'end': original.get('end'),
               'declared_bytes': original.get('bytes')}
        a, b, size = row['start'], row['end'], row['declared_bytes']
        valid = all(type(v) is int for v in (a, b, size)) and 0 <= a < b <= 2**64 and size == b-a
        row.update(valid=valid, overlaps=[], uncovered=[])
        if not valid:
            row.update(fully_covered=False, error='Invalid start/end/declared byte count')
            evaluated.append(row)
            continue
        cursor = a
        for mapping in mappings:
            low, high = max(a, mapping['start']), min(b, mapping['end'])
            if low >= high:
                continue
            if cursor < low:
                row['uncovered'].append({'start': cursor, 'end': low, 'bytes': low-cursor})
            row['overlaps'].append({'mapping_index': mapping['mapping_index'], 'start': low,
                                    'end': high, 'bytes': high-low})
            used.add(mapping['mapping_index'])
            cursor = max(cursor, high)
        if cursor < b:
            row['uncovered'].append({'start': cursor, 'end': b, 'bytes': b-cursor})
        row.update(fully_covered=not row['uncovered'], covered_bytes=sum(x['bytes'] for x in row['overlaps']),
                   uncovered_bytes=sum(x['bytes'] for x in row['uncovered']),
                   multiple_mappings=len(row['overlaps']) > 1)
        evaluated.append(row)
    covering = [m for m in mappings if m['mapping_index'] in used]
    invalid = sum(not r['valid'] for r in evaluated)
    uncovered = sum(r['valid'] and not r['fully_covered'] for r in evaluated)
    page_missing = sum(field not in m['fields'] for m in covering for field in PAGE_FIELDS)
    page_invalid = sum(field in m['fields'] and re.fullmatch(r'\d+ kB', m['fields'][field]) is None for m in covering for field in PAGE_FIELDS)
    def public_page_value(mapping, field):
        value = mapping['fields'].get(field)
        return 'UNREPORTED' if value is None else value if re.fullmatch(r'\d+ kB', value) else 'INVALID'
    identities = {'ranges_pid': range_document.get('pid')}
    if proc_status is not None:
        fields = dict(line.split(':', 1) for line in proc_status.splitlines() if ':' in line)
        identities['status_pid'] = int(fields['Pid']) if 'Pid' in fields else None
    if runtime is not None:
        identities['runtime_pid'] = runtime.get('pid')
    available_pids = [v for v in identities.values() if type(v) is int]
    pid_mismatch = len(set(available_pids)) > 1
    pid_check = 'mismatch' if pid_mismatch else 'consistent' if len(available_pids) > 1 else 'not_independently_checked'
    numeric_huge = {}
    for field in HUGE_FIELDS:
        values, absent, invalid_values = [], 0, 0
        for mapping in covering:
            value = mapping['fields'].get(field)
            if value is None:
                absent += 1
            else:
                match = re.fullmatch(r'(\d+) kB', value)
                if match:
                    values.append(int(match[1]))
                else:
                    invalid_values += 1
        numeric_huge[field] = {'reported_mapping_count': len(values), 'missing_mapping_count': absent,
                               'invalid_value_count': invalid_values,
                               'total_kb_across_covering_mappings': sum(values) if values else None,
                               'maximum_mapping_kb': max(values) if values else None}
    failure = invalid or uncovered or page_missing or page_invalid or pid_mismatch or not evaluated
    public = {'schema': 'rpr3-c-saved-index-pages-public-v1', 'status': 'INCOMPLETE' if failure else 'MAPPED',
              'saved_mapping_count': len(mappings), 'recorded_range_count': len(evaluated),
              'valid_range_count': len(evaluated)-invalid, 'invalid_range_count': invalid,
              'fully_covered_range_count': sum(r['fully_covered'] for r in evaluated),
              'uncovered_range_count': uncovered,
              'range_size_sum_bytes': sum(r['declared_bytes'] for r in evaluated if r['valid']),
              'unique_recorded_bytes': union_bytes((r['start'], r['end']) for r in evaluated if r['valid']),
              'unique_uncovered_bytes': union_bytes((s['start'], s['end']) for r in evaluated for s in r['uncovered']),
              'ranges_overlapping_multiple_mappings': sum(r.get('multiple_mappings', False) for r in evaluated),
              'covering_mapping_count': len(covering),
              'covering_mapping_kinds': dict(collections.Counter(map(mapping_kind, covering))),
              'process_identity_check': pid_check,
              'page_size_fields': {field: {'mapping_counts_by_value': dict(collections.Counter(public_page_value(m, field) for m in covering)),
                                           'missing_mapping_count': sum(field not in m['fields'] for m in covering),
                                           'invalid_mapping_count': sum(public_page_value(m, field) == 'INVALID' for m in covering)} for field in PAGE_FIELDS},
              'huge_page_fields': numeric_huge,
              'complete_allocator_inventory': False,
              'cross_host_page_equality_established': False,
              'limitations': LIMITATIONS}
    detailed = {'schema': 'rpr3-c-saved-index-pages-private-v1', 'status': public['status'],
                'process_identity': identities, 'input_note': range_document.get('note'),
                'ranges': evaluated, 'covering_mappings': covering, 'public_summary': public}
    return detailed, public


def public_markdown(summary):
    sizes = summary['page_size_fields']
    text = ['# C index pages after warm-up', '',
            f"Status: **{summary['status']}**. {summary['fully_covered_range_count']:,} of {summary['recorded_range_count']:,} recorded live index ranges are fully covered by {summary['covering_mapping_count']} actual saved Linux mappings. "
            f"There are {summary['uncovered_range_count']} uncovered ranges and {summary['invalid_range_count']} invalid range records.", '',
            '| Observed field | Mapping counts |', '|---|---|']
    for key in PAGE_FIELDS:
        values = ', '.join(f'{value}: {count}' for value, count in sorted(sizes[key]['mapping_counts_by_value'].items()))
        text.append(f'| {key} | {values or "No covering mappings"} |')
    text += ['', 'Huge-page values are totals for the complete covering mappings; those mappings can also contain unrelated allocations.', '',
             '| Counter | Sum in covering mappings | Missing mappings |', '|---|---:|---:|']
    for key in HUGE_FIELDS:
        row = summary['huge_page_fields'][key]
        value = row['total_kb_across_covering_mappings']
        text.append(f'| {key} | {str(value)+" kB" if value is not None else "Unknown"} | {row["missing_mapping_count"]} |')
    text += ['', 'These are actual recorded allocation mappings, not the machine’s default page setting. This is not a complete allocator inventory and does not establish page-size equality across hosts.', '']
    text += [f'- {line}' for line in LIMITATIONS]
    return '\n'.join(text)+'\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--engine-dir', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    engine = args.engine_dir
    range_bytes = (engine/'index-ranges.json').read_bytes()
    smaps_bytes = (engine/'smaps-after-warmup.txt').read_bytes()
    status_path, runtime_path = engine/'proc-status-after-warmup.txt', engine/'runtime.json'
    detail, public = analyze(json.loads(range_bytes), parse_smaps(smaps_bytes.decode()),
                             proc_status=status_path.read_text() if status_path.exists() else None,
                             runtime=json.loads(runtime_path.read_text()) if runtime_path.exists() else None)
    identity = {'index_ranges_sha256': digest(range_bytes), 'smaps_sha256': digest(smaps_bytes)}
    public['input_hashes'] = identity
    detail['input_hashes'] = identity
    args.out.mkdir(parents=True, exist_ok=True)
    for name, value in [('index-pages-private.json', detail), ('index-pages-public.json', public)]:
        with (args.out/name).open('x') as output:
            json.dump(value, output, indent=2, sort_keys=True)
            output.write('\n')
    with (args.out/'index-pages-public.md').open('x') as output:
        output.write(public_markdown(public))
    print(json.dumps({'status': public['status'], 'recorded_ranges': public['recorded_range_count'],
                      'covering_mappings': public['covering_mapping_count'],
                      'uncovered_ranges': public['uncovered_range_count']}))
    return 0 if public['status'] == 'MAPPED' else 1


if __name__ == '__main__':
    raise SystemExit(main())
