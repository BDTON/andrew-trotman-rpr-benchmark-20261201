#!/usr/bin/env python3
"""Freeze a bounded, relevance-preserving FiQA validation workload for radial RPR.

Downloads the exact public archive only if --archive is absent. Does not import
or run an engine. Full selected source texts stay in generated private run inputs;
public release should include this recipe and manifest, not corpus passages.
"""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import random
import tempfile
import urllib.request
import zipfile

URL = 'https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/fiqa.zip'
ARCHIVE_SHA256 = '32c7df99ed21252fdfb2cf3f5673502a8d245ee0c44c4a133570d92ce2b3ad02'
ARCHIVE_MD5 = '17918ed23cd04fb15047f73e6c3bd9d9'
DOC_COUNT = 512
QUERY_COUNT = 24
DOC_SALT = 'andrew-radial-fiqa-v1-doc'
QUERY_SALT = 'andrew-radial-fiqa-v1-query'
SEEDS = [20261201, 20261202, 20261203, 20261204, 20261205]
PROTOCOL = 'andrew-radial-rpr-fiqa-validation-512x24-v1'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + '\n', encoding='utf-8')


def select(ids, salt, count):
    return set(sorted(ids, key=lambda value: (digest(salt.encode() + b'\0' + value.encode()), value.encode()))[:count])


def prepare(archive, out):
    payload = archive.read_bytes()
    if digest(payload) != ARCHIVE_SHA256 or hashlib.md5(payload).hexdigest() != ARCHIVE_MD5:
        raise ValueError('Archive differs from the predeclared official FiQA archive')
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        bad = z.testzip()
        if bad:
            raise ValueError('Archive CRC failed: ' + bad)
        corpus_bytes = z.read('fiqa/corpus.jsonl')
        query_bytes = z.read('fiqa/queries.jsonl')
        qrels_bytes = z.read('fiqa/qrels/test.tsv')
    corpus_lines = corpus_bytes.splitlines(keepends=True)
    corpus = [json.loads(line) for line in corpus_lines]
    queries = {str(r['_id']): r for r in map(json.loads, query_bytes.splitlines())}
    qrel_rows = list(csv.DictReader(io.StringIO(qrels_bytes.decode()), delimiter='\t'))
    # Only query-ID membership determines the official test pool; neither judged
    # document IDs nor relevance values participate in query selection.
    official_test_ids = {r['query-id'] for r in qrel_rows}
    all_doc_ids = [str(r['_id']) for r in corpus]
    if len(all_doc_ids) != len(set(all_doc_ids)) or len(corpus) != 57638 or len(official_test_ids) != 648:
        raise ValueError('Unexpected official dataset count/identity')
    selected_queries = select(official_test_ids, QUERY_SALT, QUERY_COUNT)
    # Declared validation cohort: preserve every judged-positive source for the
    # independently selected queries, then fill with deterministic distractors.
    # Relevance labels determine cohort membership only. The engine receives
    # records.jsonl containing exactly id/text, with no relevance metadata.
    required_docs = {r['corpus-id'] for r in qrel_rows
                     if r['query-id'] in selected_queries and int(r['score']) > 0}
    if not required_docs.issubset(set(all_doc_ids)) or len(required_docs) > DOC_COUNT:
        raise ValueError('Judged-positive documents missing or exceed fixed cohort capacity')
    distractor_ids = select(set(all_doc_ids) - required_docs, DOC_SALT, DOC_COUNT - len(required_docs))
    selected_docs = required_docs | distractor_ids
    qids = sorted(selected_queries, key=lambda q: q.encode())
    out.mkdir(parents=True, exist_ok=False)
    (out / 'orders').mkdir()
    record_lines, mapping_lines = [], []
    offset = 0
    selected_text_bytes = 0
    max_text_bytes = 0
    empty_documents = 0
    for original_row, (source_line, document) in enumerate(zip(corpus_lines, corpus), 1):
        doc_id = str(document['_id'])
        if doc_id in selected_docs:
            title = document.get('title', '')
            text = (title + ' ' if title else '') + document['text']
            encoded = text.encode('utf-8')
            selected_text_bytes += len(encoded)
            max_text_bytes = max(max_text_bytes, len(encoded))
            empty_documents += not text
            record_lines.append(canonical({'id': doc_id, 'text': text}) + '\n')
            mapping_lines.append(canonical({'id': doc_id, 'source_ref': 'beir://fiqa/corpus/' + doc_id,
                'original_jsonl_row': original_row, 'original_jsonl_byte_start': offset,
                'original_jsonl_byte_length': len(source_line), 'original_jsonl_row_sha256': digest(source_line),
                'text_sha256': digest(encoded), 'text_utf8_bytes': len(encoded),
                'title_join': 'title + one ASCII space + text if title is nonempty; otherwise text',
                'truncated': False, 'controls_replaced': False,
                'selection_sha256': digest(DOC_SALT.encode() + b'\0' + doc_id.encode())}) + '\n')
        offset += len(source_line)
    (out / 'records.jsonl').write_text(''.join(record_lines), encoding='utf-8')
    (out / 'documents.jsonl').write_text(''.join(mapping_lines), encoding='utf-8')
    query_rows = []
    for qid in qids:
        text = queries[qid]['text']
        if any(c in text for c in ('\t', '\r', '\n', '\0')):
            raise ValueError('Chosen query cannot be represented unchanged in TSV: ' + qid)
        query_rows.append({'qid': qid, 'query': text, 'source_ref': 'beir://fiqa/queries/' + qid,
                           'text_sha256': digest(text.encode()),
                           'selection_sha256': digest(QUERY_SALT.encode() + b'\0' + qid.encode())})
    (out / 'queries.jsonl').write_text(''.join(canonical(q) + '\n' for q in query_rows), encoding='utf-8')
    query_text = {r['qid']: r['query'] for r in query_rows}
    def write_order(path, order):
        path.write_text(''.join(qid + '\t' + query_text[qid] + '\n' for qid in order), encoding='utf-8')
    write_order(out / 'orders/warmup.tsv', qids)
    write_order(out / 'queries.tsv', qids)
    order_rows = []
    for pass_id, seed in enumerate(SEEDS, 1):
        order = qids.copy()
        random.Random(seed).shuffle(order)
        path = out / f'orders/pass-{pass_id}.tsv'
        write_order(path, order)
        order_rows.append({'pass': pass_id, 'seed': seed, 'path': str(path.relative_to(out)),
                           'sha256': digest(path.read_bytes()), 'query_count': QUERY_COUNT})
    (out / 'qrels-test-original.tsv').write_bytes(qrels_bytes)
    selected_qrels = [row for row in qrel_rows if row['query-id'] in selected_queries]
    with (out / 'qrels-selected.tsv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=['query-id', 'corpus-id', 'score'], delimiter='\t', lineterminator='\n')
        writer.writeheader()
        writer.writerows(selected_qrels)
    # Coverage verifies the declared cohort before any engine execution. It does
    # not inspect retrieval outputs and never changes the fixed query sample.
    positive = [row for row in selected_qrels if int(row['score']) > 0]
    reachable = [row for row in positive if row['corpus-id'] in selected_docs]
    coverage = {'selected_query_positive_judgments': len(positive),
                'selected_query_positive_judgments_in_index': len(reachable),
                'selected_query_positive_judgments_outside_index': len(positive) - len(reachable),
                'queries_with_at_least_one_judged_relevant_document_in_index': len({r['query-id'] for r in reachable}),
                'distinct_judged_relevant_documents_in_index': len(required_docs),
                'label_independent_distractor_documents': len(distractor_ids),
                'quality_interpretation': 'All public positives for the selected queries are preserved, with deterministic distractors. This validation collection is easier than full FiQA and its metrics are not comparable to standard full-corpus FiQA results.'}
    order_manifest = {'protocol': PROTOCOL, 'warmup_full_passes': 1, 'warmup_path': 'orders/warmup.tsv',
                      'warmup_sha256': digest((out / 'orders/warmup.tsv').read_bytes()),
                      'warmup_order': 'UTF-8-bytewise ascending query ID', 'measured_passes': order_rows,
                      'shuffle': 'Python random.Random(seed).shuffle; explicit files are authoritative'}
    write_json(out / 'query-order-manifest.json', order_manifest)
    selected_doc_ids_in_order = [json.loads(line)['id'] for line in record_lines]
    manifest = {'protocol': PROTOCOL, 'dataset': 'BEIR FiQA-2018', 'top_k': 10,
                'documents': DOC_COUNT, 'queries': QUERY_COUNT, 'full_source_documents': 57638,
                'full_official_test_queries': 648, 'warmup_full_passes': 1, 'measured_passes': 5,
                'selection': {'document_salt': DOC_SALT, 'query_salt': QUERY_SALT,
                    'query_algorithm': 'Lowest SHA256(UTF8(query_salt) || NUL || UTF8(original query ID)); bytewise ID breaks any digest tie',
                    'document_algorithm': 'Include all positively judged documents for selected queries; fill to512 from remaining documents by lowest SHA256(UTF8(document_salt) || NUL || UTF8(original document ID)); bytewise ID breaks any digest tie',
                    'document_order': 'Original corpus JSONL order after declared validation-cohort selection',
                    'query_pool': 'Official test query IDs only; qrel document IDs and relevance values do not influence selection',
                    'query_order': 'Bytewise ID warmup; explicit seeded measured files',
                    'judgments_used_for_document_selection': True,
                    'judgments_used_for_query_selection': False,
                    'judgments_used_only_for_collection_construction_and_evaluation': True,
                    'engine_outputs_used_for_selection': False,
                    'labels_or_relevance_metadata_exposed_to_engine': False,
                    'engine_input_fields': ['id', 'text'],
                    'standard_full_fiqa_score_comparable': False},
                'selected_document_ids_in_ingestion_order': selected_doc_ids_in_order, 'selected_query_ids': qids,
                'text': {'full_text_preserved': True, 'truncation_bytes': None, 'control_character_replacement': False,
                         'title_join': 'title + one ASCII space + text if title is nonempty; otherwise text',
                         'total_utf8_bytes': selected_text_bytes, 'max_document_utf8_bytes': max_text_bytes,
                         'empty_documents': empty_documents},
                'coverage_after_selection': coverage,
                'source': {'url': URL, 'archive_sha256': ARCHIVE_SHA256, 'archive_md5': ARCHIVE_MD5,
                           'archive_bytes': len(payload), 'corpus_sha256': digest(corpus_bytes),
                           'all_queries_sha256': digest(query_bytes), 'official_test_qrels_sha256': digest(qrels_bytes)},
                'release_boundary': 'Public recipe/manifest only; generated corpus/query passages and private engine/host artifacts excluded from public release',
                'files': []}
    for path in sorted(out.rglob('*')):
        if path.is_file():
            manifest['files'].append({'path': str(path.relative_to(out)), 'bytes': path.stat().st_size, 'sha256': digest(path.read_bytes())})
    write_json(out / 'input-manifest.json', manifest)
    checksums = [(row['path'], row['sha256']) for row in manifest['files']]
    checksums.append(('input-manifest.json', digest((out / 'input-manifest.json').read_bytes())))
    (out / 'SHA256SUMS').write_text(''.join(value + '  ' + name + '\n' for name, value in checksums), encoding='utf-8')
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Output directory must be new; existing frozen inputs are never overwritten')
    if args.archive is not None:
        manifest = prepare(args.archive, args.out)
    else:
        with tempfile.TemporaryDirectory(prefix='andrew-radial-fiqa-') as tmp:
            archive = Path(tmp) / 'fiqa.zip'
            with urllib.request.urlopen(URL, timeout=60) as response, archive.open('wb') as out:
                while block := response.read(1024 * 1024):
                    out.write(block)
            manifest = prepare(archive, args.out)
    print(json.dumps({'status': 'PREPARED', 'protocol': PROTOCOL, 'documents': manifest['documents'],
                      'queries': manifest['queries'], 'coverage_after_selection': manifest['coverage_after_selection'],
                      'manifest_sha256': digest((args.out / 'input-manifest.json').read_bytes())}, indent=2))


if __name__ == '__main__':
    main()
