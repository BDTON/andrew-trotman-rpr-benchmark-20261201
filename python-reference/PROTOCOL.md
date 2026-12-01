# Radial RPR native validation protocol

Protocol identifier: `andrew-radial-rpr-fiqa-validation-512x24-v1`.

This is an isolated benchmark integration. Its ordinary MITRE document-search API uses the recovered geometric radial engine by default. There is no flag that enables RPR, no alternative-engine fallback, and no modification of the production application or website. The original reference files are retained byte for byte; the adapter and timing changes are separately identified and hashed.

## Workload fixed before measurement

Use the public BEIR FiQA archive with SHA-256 `32c7df99ed21252fdfb2cf3f5673502a8d245ee0c44c4a133570d92ce2b3ad02`. The manifest selects 24 official test queries by a fixed hash of their IDs. Keep all 53 distinct positively judged documents for those queries and add 459 fixed-hash distractors, for 512 complete documents. Preserve original document IDs, text, order and judgments. The one empty source remains empty. There is no truncation or hidden omission.

This collection tests correctness and bounded execution. It is easier than full FiQA and cannot establish full-corpus relevance or scaling. Relevance labels are used only to construct this declared collection and evaluate results. The engine receives only source IDs and text. Neither returned results nor latency influenced selection. The input recipe, selected IDs and premeasurement receipt record this choice.

Return at most ten hits. Preserve the reference's exact-score descending order and source-ID ascending tie rule. Compare ranked IDs, source references, source versions and content hashes exactly; compare scores rounded to four decimal places and separately count unrounded hexadecimal floating-point differences. Rounded values never determine rank or tie order.

## Implementation and execution

The selected implementation is the recovered geometric Python reference, with the original authoritative source store and full outward and return propagation. Original-fixture and adapter-equivalence receipts provide the evidence for its behavior. The newer structured C RPR research candidates have a different query contract and are recorded separately; the previous conventional text-search result is also separate. No conventional text ranker is substituted for radial RPR.

The immutable freeze records source, driver, configuration, harness, inputs and portable index hashes before native workload timing. Use the same SQLite index bytes where possible; copy the store into each attempt before opening it so the frozen original is not modified. Check canonical source and field identities as well as byte hashes. A different Python, SQLite, libm or platform must be disclosed.

Use one native Linux interpreter thread pinned to one allowed CPU. Record executable ELF architecture, kernel CPU evidence, virtualization, Python/compiler/SQLite/zlib versions, affinity, RAM and cgroup limits, disk, load, governor availability and steal time. Reject an explicitly emulated or wrong-architecture environment. Do not install or rent resources, extend allocations, invoke a model, or interrupt existing work. The runner can stop only its own newly launched benchmark process if protected work appears.

Use Python `-S`, fixed `PYTHONHASHSEED=0`, disabled site packages and an explicitly limited import path. Preserve original floating-point and iteration behavior. An uninstrumented original-API sweep precedes a full 24-query warm-up. Run five full measured passes in the supplied orders, using seeds 20261201 through 20261205. Retain every START, DONE, failure and slow attempt. Do not select a fastest run or trim outliers.

## Clocks and evidence

Use `CLOCK_MONOTONIC_RAW` inside the engine. Prepare/tokenize the query before the search clock. `search_ns` is the sum of active engine spans up to ranked IDs and scores being available, paused around source fetching, decoding, validation and formatting; it is not one continuous request-latency interval. `ranked_output_ns` is the continuous elapsed interval through final ranked IDs. Exclude startup, query parsing, source passage fetching, payload/JSON decoding, source integrity checks, trace callbacks, formatting, file output and network from `search_ns`. Preserve the original fetch and validation operations, measuring them separately rather than replacing them with a cache. Instrumentation overhead remains in the relevant measured spans and is disclosed.

Record search computation, source fetch, complete radial propagation and final ranked-output availability separately. The first returning evidence is an early observation, not a final top-ten answer. The normal API must drain the admitted waves and revalidate evidence before final ranking; a first answer cannot terminate propagation. Record the difference between first evidence and completion. Nested decode and integrity clocks must not be summed as independent costs.

Outside timing, test the original fixtures and focused default-route, duplicate, missing, conflicting and early-answer/full-finish behavior. Audit actual source-payload compression and dispatch. If the measured path uses no compressed search decoder, state that explicitly. Do not mislabel a scalar path as SIMD or infer a runtime path from source code alone.

After warm-up, save `/proc/<pid>/smaps` from the actual engine process. Associate observable field/source allocation addresses with their mapping records. Report KernelPageSize, MMUPageSize and relevant huge-page counters. Distinguish partial Python-allocator observations from complete index attribution; a system default is not proof that the whole index uses those pages.

## Evaluation and reporting

Evaluate nDCG@10, mean Recall@10, MRR@10 and Precision@10 against the preserved public judgments independently of agreement. Failed or missing queries receive zero relevance credit. Report complete counts, differences and source-integrity failures.

For each clock report pooled and per-pass median, p95 and p99, plus minimum and maximum. Median is the mean of the two middle observations for even counts; p95 and p99 use nearest rank, `ceil(p*n)`. The prespecified descriptive p95 stability rule is maximum pass p95 divided by minimum pass p95 at most 1.10. Report instability without deleting runs. With 24 queries per pass, tail estimates are coarse and do not establish production tail latency.

Cross-architecture completion requires both native host receipts, the same freeze and inputs, canonical index equivalence, all five passes on both sides, and query-by-query result agreement. A one-host result remains incomplete. Shared or virtual-host speed is exploratory; differences cannot be attributed to the instruction set alone.

## Publication boundary

Publish only the clean, explicitly listed new harness, new fixtures, input download recipe and hashes, and sanitized evidence/results. Keep recovered original engine code and derived instrumentation private until exact-file redistribution and public-disclosure clearance is established. The public evidence package must say that a fresh engine run requires that separate authorized package. No private repository history, correspondence, host credentials or addresses, partner data, model weights, or unrelated private files are public assets.
