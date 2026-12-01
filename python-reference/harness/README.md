# Frozen radial RPR workload and run support

This harness prepares and evaluates the declared **FiQA-24/512 validation cohort** for the recovered radial RPR reference. It imports no search engine in its preparation, evaluation, or tests. The native runner invokes only the exact engine driver and config included in the separately verified freeze.

## Collection selection and limits

The source archive is the public BEIR FiQA-2018 archive:

- URL: `https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/fiqa.zip`
- SHA-256: `32c7df99ed21252fdfb2cf3f5673502a8d245ee0c44c4a133570d92ce2b3ad02`
- Published MD5: `17918ed23cd04fb15047f73e6c3bd9d9`
- Original corpus: 57,638 records; official test split: 648 queries and 1,706 positive judgments.

The correctness-oriented radial reference has contact work proportional to the field size times the number of matches. The predeclared capacity for this run is **512 complete documents and 24 queries**, with top-k **10**. It is a bounded public validation workload; it does not establish full-corpus scaling.

First select the 24 test query IDs with the lowest SHA-256 of UTF-8 `andrew-radial-fiqa-v1-query`, a NUL byte, then the original query ID. Query selection does not use relevance values, judged document IDs, or engine outputs. The official test-query pool is obtained from the test split's query-ID membership.

The initial independent document sample retained only one of the selected queries' 53 positive judgments. This coverage-only fact was inspected before any engine timing. The declared final validation cohort therefore includes all **53 distinct positively judged documents** for the unchanged 24 selected queries, plus **459 distractors** chosen from all remaining documents by the lowest SHA-256 of UTF-8 `andrew-radial-fiqa-v1-doc`, NUL, then original document ID. Preserve original corpus order after selection. Digest ties use bytewise ID order.

**Qrels are used for validation-collection construction and evaluation only.** The engine receives `records.jsonl` containing exactly `id` and `text`; it does not receive relevance labels, qrels, or positive/distractor flags. No engine result influenced either selection. This cohort is easier than the full collection and its quality metrics **must not be compared with standard full-corpus FiQA scores**.

All selected source text is retained. Join a nonempty title and text with one ASCII space; otherwise use the original text. There is no truncation, control replacement, inert sentinel, or omitted empty source. The selected documents contain **425,244 UTF-8 bytes**, the longest contains **9,437 bytes**, and document `54960` is genuinely empty and remains empty. Index/field admission must retain all 512 records. `receipts/workload-pre-timing.json` records exact-text verification and byte-identical regeneration of all 15 data files.

The original public test judgments are preserved unchanged in `qrels-test-original.tsv`; `qrels-selected.tsv` retains every original judgment for the 24 queries, not just judgments encountered in returned results. Each selected query has at least one judged-positive document in the final index; all 53 positive pairs are present.

## Preparation

Reuse the already verified archive without network access:

```bash
python3 harness/prepare_inputs.py --archive /path/to/fiqa.zip --out data
```

Or download and verify that exact public archive:

```bash
python3 harness/prepare_inputs.py --out data
```

The output directory must not already exist. The recipe creates all full-text private inputs, identity/source-span maps, original and selected judgments, manifest, SHA-256 pins, and explicit query-order files. Public release should include the recipe and approved hash/selection manifest only, not the generated corpus passages or private engine/host records.

Warm-up is one full 24-query pass in bytewise query-ID order. Measured passes use fixed seeds **20261201, 20261202, 20261203, 20261204, 20261205**. The explicit order files and their hashes are authoritative on both hosts.

## Native execution

Root `freeze.json` must exist before running. Its `files` map pins every engine source, driver, harness, config and input manifest used; `input_manifest_sha256` pins the selected workload; optional `index_files` pins an already-built portable index. The engine and config selected by the runner must themselves appear in that freeze. Hash mismatches stop the attempt before search.

For an existing authorized native x86 Linux host:

```bash
python3 -S harness/run_native.py --expect-arch x86_64 --cpu auto --out results/x86-attempt-001
```

For an existing authorized native Arm Linux host with the saved x86 result tree available:

```bash
python3 -S harness/run_native.py --expect-arch aarch64 --cpu auto --out results/arm-attempt-001 --compare-to results/x86-attempt-001
```

Use an explicit allowed CPU number instead of `auto` if required. Each output directory must be new. Every failed or interrupted attempt remains on disk. The runner never installs software, rents a host, connects to another machine, calls a model, or interrupts an existing job. It recognizes Spark/training/serving processes and may stop only the new benchmark process group it created if protected work appears.

The native checks record kernel/CPU identity, interpreter ELF, compiler/Python/runtime information, cgroup RAM headroom, disk, virtualization, governor/frequency availability, CPU affinity and quiet samples. One search thread is pinned to one core; native process evidence after warm-up must confirm it. These controls do not establish exclusive physical CPU ownership; timing remains exploratory on shared or virtual machines.

The engine runs under **Python `-S`, `PYTHONHASHSEED=0`, no `PYTHONPATH`/`PYTHONHOME`/startup injection, and no site packages**. The driver restricts its source path to the pinned engine and standard library. Do not substitute `-I`: it implies `-E`, which ignores `PYTHONHASHSEED=0` and would change the original frozenset-based summation behavior. The original engine's iteration and ranking semantics are preserved rather than silently sorted or changed.

If a frozen portable SQLite index is supplied, verify its bytes, then let the driver copy its store into that attempt's `working-store` before opening SQLite. The immutable original is checked again afterward. If no portable index is present, build from the identical full-text input and record that byte identity was not pre-established; compare canonical contents between hosts. No absent record or source text may be silently dropped or replaced.

## Result agreement, quality and clocks

The driver saves an untimed **original normal-API result sweep** for all 24 queries before warm-up. Compare each warm-up/measured query against that sweep and compare corresponding measured passes across hosts when available. Require exact ordered document IDs, source references, source hashes and version, with normalized scores compared at four decimals. Record exact `float.hex` drift separately. Preserve the original tie rule: exact numerical score descending, then original source ID ascending. Never reorder ties using rounded scores.

All warm-up and measured attempts have START/DONE events. The evaluator requires all **144 query attempts** and **288 event rows**, exact phase/pass/position/qid order, complete original-API coverage, all five measured passes, no duplicate/unknown references, and the expected top-k limit. Failed or missing attempts are retained and score zero for relevance.

Quality is separate from agreement: macro nDCG@10, Recall@10, MRR@10, and Precision@10 over all 24 selected queries, separately for each measured pass. Graded nDCG uses `(2^relevance - 1)/log2(rank + 1)`; Precision@10 uses a denominator of 10 even when fewer hits are returned. The attainable index ceiling and the cohort limitation are always included. Identical results alone are not evidence of relevant results.

The driver records separate monotonic clocks for **search**, **source fetching**, **wave completion**, and **ranked output availability**, plus decode/integrity subclocks. Its frozen instrumentation defines each boundary. `fetch_ns` sums original SQLite source-row reads and actual payload/JSON decoding; `integrity_ns` separately accounts for remaining authoritative verification, hashing and current-evidence validation. The larger `fetch_verify_ns` includes nested work and must not be added as an independent cost. All original source authority checks still execute outside the active search clock. Wave-completion and ranked-output elapsed times include that work. The frozen `ingest_batch` path stores canonical raw UTF-8 JSON payloads; the runtime audit must confirm actual payload counts and zero zlib decompression calls for this workload. There is **no compressed index decoder exercised here**, so a SIMD-versus-scalar decoder trial is not applicable. This does not claim the entire Python/SQLite/libc process is scalar. Event-model logical propagation times are not hardware latency measurements.

Report pooled and per-pass medians, p95, p99, minimum and maximum. Median averages the two middle values for even counts; p95/p99 use nearest rank `ceil(p*n)`. The predeclared descriptive stability check for each clock is `max(pass p95)/min(pass p95) <= 1.10`. Any failure is reported. No pass or slow observation is removed, and no adaptive rerun or fastest-pass selection is performed.

Run the saved-output evaluator independently:

```bash
python3 -S harness/evaluate.py --run results/x86-attempt-001/engine --data-dir data --out verification/x86-recalculated
```

Add `--compare-to results/arm-attempt-001/engine` to count cross-host results. The evaluator itself never infers native architectures from two result directories; machine/index/decoder/page evidence remains separate. Unlike host hardware or Python/libm/zlib/decoder/page paths must be disclosed before interpreting any timing difference.

## Meaningful tests without a benchmark run

```bash
python3 -S harness/evaluate.py --self-test
python3 -S harness/test_evaluator.py --out verification/evaluator-tests-new
```

The tests use hand-known binary/graded relevance examples and a hand-countable synthetic timing distribution. They reject a missing measured pass, an orphan START event, a wrong content hash, and missing second-host inputs. Two matching saved files must not claim native architecture completion. **All test timings are synthetic and are excluded from benchmark performance reporting.** The tests import no engine and execute no public search.
