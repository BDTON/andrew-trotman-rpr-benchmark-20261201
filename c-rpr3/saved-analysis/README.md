# Saved C RPR3 evidence and factual summary verifier

This directory lets a reader recompute the published C measurements and factual result summaries without the search engine or private question compiler. It contains a new verifier, newly labeled factual case constraints, source/page/hash records and sanitized saved outputs from two configurations on the same native x86 Linux host.

It does **not** rerun the engine, reconstruct the original natural-language questions, reimplement their compiler, or independently replay the complete original custom oracle. No original custom question/oracle file, compiler source, engine/port/binary, geometry coordinates, snapshot, registry, input signature or signing key is included. The original execution input manifest is identified by hash; the public factual projection has a separate manifest and identity.

## Recompute the saved evidence

From this directory, using Python 3 with its standard library:

```bash
python3 -S verify_saved_c.py \
  --facts inputs \
  --run results/x86-native/engine \
  --compare-to results/x86-portablecrypto/engine \
  --out verification/my-replay
```

The output directory must be new. This command reads the saved files and does not start a benchmark, access a host or use the network. It produces `verification.json`, `summary.json`, `case-scores.jsonl` and `differences.jsonl`.

`verification.json` reports **PASS** when the saved evidence and factual-summary recomputation agree. PASS does not mean every answer is correct. The separately reported factual failure remains `h051-two-edition-unchanged` in all five measured passes of each configuration. The full private evaluation identifies a caller-compilation wrong-row case; this public verifier checks the published expected row identities and does not independently re-execute that compiler.

## What is checked

The verifier checks the 100 saved original/prepared reference outputs, their byte equality and SHA-256 hashes, raw arrival IDs and integer ticks, accepted citation/source/version/text/span identities, claims and decision status, all query orders and START/DONE events, repeat agreement and native-versus-portable-crypto output agreement. It reconstructs each saved fetch from the verified EIA citation payloads and checks the concatenated byte count and SHA-256. In this saved workload, every required fetch payload was available for that check.

The factual inputs preserve **115 cases**. Each pass has **100 engine requests** and **15 recorded presearch clarifications** with no fabricated engine timing. Each measured pass has **99 factual matches and one factual mismatch** among the 100 requests. Clarifications are outside the correct-answer numerator: the figures are 99/100 compiled requests and 99/115 original case dispositions. These are structured row/claim checks, not IR nDCG or a full-corpus relevance score.

There are 500 measured search timings per configuration after a complete 100-request warm-up. No slow attempt was removed. Native search median/p95/p99 are **610/1,219/1,400 ns**; portable-crypto search figures are **620/1,230/1,480 ns**. Search p95 varies across passes by **18.79%** and **17.24%**, respectively, so both fail the predeclared 10% stability rule. These are two configurations on the same x86 host, not an x86/Arm comparison. The separate fetch clocks and all per-pass statistics are retained in the saved summary.

## Public projection and authentication boundary

`inputs/source-facts.jsonl` contains source IDs, opaque original slot IDs for tie ordering, source/page/PDF-hash locators, content hashes, byte lengths, copy/base identities and expected claim tokens. PDF row bounding boxes locate the public document source; they are not engine geometry coordinates. `inputs/case-facts.jsonl` uses newly written factual labels and required/excluded row identities. It contains no original question wording. The order file records only case positions and dispositions.

The retained packet MACs authenticate a **synthetic benchmark fixture**. They are not service credentials, and the fixture key and original input signatures are excluded. This verifier checks saved byte equality and content identities; it does not verify MAC cryptography. `EXPORT_RECEIPT.json` records the original and public hashes. Only the process ID and JSON whitespace were removed from runtime records; result, timing, event and original-output files were copied byte for byte. No original result was edited.

Native machine/binary identity, actual index pages and architecture completion require the separately published machine/index evidence. Matching saved files alone cannot establish those facts, and this verifier always reports `cross_architecture_complete: false`.
