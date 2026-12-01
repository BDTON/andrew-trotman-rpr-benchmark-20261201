# Frozen native C RPR3 experiment

Frozen before any timing of this public workload on 2026-12-01. This is a benchmark-only Linux port of the recovered RPR3 C engine, not the Python radial or conventional text-search diagnostic. Production app/site are untouched. Original C source SHA-256: c27151137d74b763869a6c867b6478814facc199f52d6486d3a1dd371610e5cf. Port source: f0b873873b50873977a454164e4f8a91e297511584da47d771194d4dae53a8ea. The newer source was selected because its preserved 190-question reference fixtures match RPR2 exactly, including evidence, signed packets and full finish, and because its original public EIA input preparation and oracle were recovered. The older a759 reference remains a separate provenance anchor. No external comparator was agreed in the recovered email.

## Inputs and meaning

Public EIA electricity-table evidence, from four official PDFs. Exactly 8,645 indexed rows (8,585 distinct base rows plus 60 declared exact copies), 5,561 logical keys, 4,242,640 passage UTF-8 bytes and 22,945 logical geometry points. Full FiQA is not supported by this structured parser; no FiQA truncation or hidden ranker is used. Ten deliberate missing-evidence rows are excluded in the predeclared fixture, and all other rows are preserved. Every indexed passage is the original full extracted row projection, with source hash/page/bounding box. The input manifest records all source and derived hashes.

All 115 historical public cases remain: 100 compile to engine requests and 15 require clarification before search. The latter receive no fabricated timing. Known prior oracle failure h051 (July question compiled to Total row) is preserved without a workaround. Its outcome will be scored as an incorrect answer even if engine/reference equivalence passes.

This engine returns structured evidence, not relevance-scored general IR top-k. Preserve the original packet contract: up to 64 distinct accepted claim/citation entries, no new top-k cutoff. Raw matching arrivals are ordered by exact integer arrival tick, then geometry slot; no floating-score rounding or relevance-score invention. Accepted citations retain original admission order; claims retain original parameter/value sorting. Duplicate/missing/conflicting/denied evidence follows original PRISM admission. The independent exact public oracle scores source/row/edition/value/status, separately from engine agreement.

## Execution and clocks

One native Linux thread pinned to one quiet CPU. Compiled answer and hash caches disabled. Same nested index, packed text allocation, immutable input bytes, query orders and random seeds on each host. One full 100-query warmup, then five complete 100-query measured passes; seeds 20261201 through 20261205. Configuration order is native crypto then portable crypto. All attempts/failures retained. No best-run selection or rerun to improve timings.

Inside C, CLOCK_MONOTONIC_RAW brackets prepared-query candidate collection, eligibility/matching, analytical radial return computation and ordered IDs/ticks only. Parsing, authentication, startup/loading, formatting, packet output, logging and transport are outside search. A second clock covers original evidence admission; continuous RPR completion spans search plus admission. Resident passage copying of all raw arrivals into a preallocated buffer is measured separately; fetched-content hashing is outside that clock. This is resident-memory fetch, not disk/network document retrieval. Original C computes the pruned logical wave analytically. Logical first-arrival/completion ticks are not wall-clock first-answer timings.

All original engine requests are separately replayed untimed outside measurement, using its normal RPR3 request entry point with no RPR-enabling flag. The prepared adapter must match complete original EVIDENCE bytes and signed packet bytes for the same query identity. Across repetitions/configurations/hosts compare all raw IDs, source references, integer ticks and full accepted packet semantics; ignore only per-attempt run IDs and corresponding authentication MAC in cross-attempt comparisons.

Record every raw nanosecond timing; use nearest-rank p95/p99, median, min/max and per-pass spread. Declare p95 stable only if (max pass p95 - min pass p95) / min pass p95 <= 10 percent; 100 queries per pass gives a coarse tail estimate. Shared KVM/unknown physical exclusivity makes speed exploratory. Never attribute a machine difference to ISA alone.

## Decoder, pages and provenance

There is no compressed postings decoder in this C path. Original portable SHA versus x86 SHA instructions are integrity implementations, not compression. Run both explicitly; verify crypto dispatch/selftest outside the timed loop. Record actual warmed-process /proc/PID/smaps plus pointer ranges, KernelPageSize, MMUPageSize and applicable huge-page counters. Report range coverage and unmeasured allocator/runtime overhead explicitly.

Verify native kernel, CPU data and executable ELF ISA, RAM/disk, CPU affinity, protected jobs and quiet-core samples. Only own benchmark children may be stopped. No spend, renewals, emulation, Spark interruption or Codex job is authorized. An absent Arm host is an incomplete two-host benchmark. Static x86 artifacts were built before execution with GCC 14.2.0; build compiler differs from runtime OS. Arm builds the same frozen source locally with recorded compiler/flags.

## Release boundary

Original C, Linux port, extracted search code, fixture compiler, geometry/snapshot artifacts and static binaries remain private until explicit redistribution/patent review clears them. Publish only new harness/analysis, public input download instructions/hashes, sanitized results and explanatory metadata. A safe partial public package must say it cannot run fresh engine searches without the withheld component. No private repository history, credentials, host access details, correspondence, partner data or weights may be exported.
