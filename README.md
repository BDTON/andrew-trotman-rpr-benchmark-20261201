# Andrew Trotman RPR benchmark — native C RPR3

**RPR3 is C. The current C run completed on native Linux x86_64 only. Arm did not run because the existing authorized endpoint was unreachable. This is not a two-host result.**

This new standalone repository contains the public harness, input download recipes and hashes, sanitized measurement evidence, source-linked result comparisons and saved-result analysis. **It cannot run fresh RPR3 searches by itself:** the original engine, its Linux port and prepared engine fixture are withheld pending their specific redistribution/public-disclosure clearance. No replacement engine is supplied. The exact withheld file hashes and the private execution command are documented below. No private repository history is included. Public CI is not configured.

## What actually ran

The newest recovered working **RPR3 C** source was selected by content hash `c27151137d74b763869a6c867b6478814facc199f52d6486d3a1dd371610e5cf`. A minimal Linux port preserved the retrieval/admission/cache logic and passed all 190 original synthetic reference queries before the public run. The production application and website were not changed. Saved packets retain the original legacy `arm: "rpr2"` label. The pinned source and ELF/runtime identity establish that this run used C RPR3; the packet label was preserved for byte-for-byte equivalence.

The public workload is the existing structured EIA electricity-report task: **8,645 extracted row records**, 5,561 logical keys and 4,242,640 passage UTF-8 bytes from four official PDFs. It preserves the 115 historical cases: **100 compile to engine requests; 15 require clarification before search**. The 15 cases are reported separately and have no invented search timing. The row collection includes 73 Table Index-page distractor records, absent from all oracle pairs. No full FiQA run or generic text relevance claim is made for this C engine.

The normal RPR3 request entry point returns real source-linked radial evidence. Its existing nested index selects only **1, 2 or 6 candidate records per query**; it computes the radial outward/return ordering analytically. The 22,945 logical geometry points are not 22,945 measured candidate visits. There is no added IR scorer or arbitrary top-k rule: original exact integer arrival ticks and slot ties are preserved, followed by the original evidence admission and claim/citation contract (capacity 64). All selected candidates reach the complete decision, even when earlier evidence exists. Logical completion ticks are not wall-clock first-answer measurements.

## C numbers — all five measured passes retained

Each configuration has one 100-query warm-up and five measured passes, **500 measured attempts**, on one pinned native x86 thread. Times below are **microseconds** (1 microsecond = 0.001 millisecond).

| Measurement | x86 native crypto median / p95 / p99 | x86 portable crypto median / p95 / p99 | Native Arm |
|---|---:|---:|---|
| Search only | 0.610 / 1.219 / 1.400 | 0.620 / 1.230 / 1.480 | Not run |
| Evidence admission and integrity | 1.300 / 3.640 / 3.829 | 4.131 / 12.110 / 12.240 | Not run |
| Search through complete evidence decision | 1.895 / 4.859 / 5.080 | 4.739 / 13.291 / 13.640 | Not run |
| Separate resident passage copy | 0.060 / 0.169 / 0.179 | 0.060 / 0.169 / 0.181 | Not run |
| Execution failures | 0 / 500 | 0 / 500 | Unknown |
| Result mismatches against original and across repeats | 0 | 0 | Unknown |

**Search p95 was not stable by the predeclared 10% rule.** Native-crypto pass p95 values were 1.391, 1.250, 1.200, 1.210 and 1.171 microseconds (18.79% spread). Portable-crypto values were 1.360, 1.211, 1.200, 1.200 and 1.160 microseconds (17.24%). The pooled p95 includes every observation; no best pass or outlier deletion was used. All timing clocks include their measurement overhead, which was not independently calibrated or subtracted. The very short resident-memory copies are close to timer overhead.

The machine was an AMD EPYC 7763 KVM guest with eight vCPUs, about 125.8 GiB RAM, Ubuntu 24.04.3 and kernel 6.8.0-71. C artifacts were built with GCC 14.2.0 using `-O2 -std=gnu11 -fno-fast-math -ffp-contract=off -static`, with a second build forcing portable SHA. Runtime CPU 2 was quiet at the preflight checks. Physical exclusivity was not established: **speed figures are exploratory**, and there is no Arm/x86 speed claim.

## Agreement and answer quality are separate

All 100 original normal-API results matched the prepared C adapter, including complete ordered evidence and signed packet bytes. All five measured passes matched those results, and all **500 corresponding native/portable configuration results matched**. These comparisons are on the same x86 host; they do not prove cross-architecture agreement.

The separate public-source-derived exact row/claim/status oracle gave **99 correct cases out of 100 engine requests**, in every pass and configuration. Across all 115 original cases that is 99 correct outcomes, one wrong answer and 15 pre-search clarifications. The wrong case (`h051-two-edition-unchanged`) asks for a July row, but the unchanged caller compiler requests the Total row. The frozen benchmark preserves that failure. Identical answers therefore do not imply every answer is right. This is a structured evidence oracle, not FiQA nDCG or an independent standard IR judgment set.

The public saved-result verifier uses newly projected factual row constraints and does not rerun the withheld natural-language compiler or full private oracle. Its scope is stated in its own README.

## Timing, decoder and actual pages

`CLOCK_MONOTONIC_RAW` runs inside C around prepared candidate search and ordered IDs/ticks. Startup, loading, parsing, authentication, passage copying, formatting, logging, transport and model work are excluded. Original evidence admission is separate; completion covers search plus admission through the final decision. Passage fetch here means an actual copy from already resident document memory, not disk or network retrieval. Fetch hashing is outside that clock. Compiled answers and hash caches are disabled.

**No compressed index decoder is used.** The native/portable variants compare integrity SHA paths, not SIMD/scalar decompression. In each configuration, the saved post-warm-up smaps maps all **17,169 recorded index ranges** into five actual mappings. Every covering mapping reports **4 kB KernelPageSize and 4 kB MMUPageSize**, with all applicable huge-page counters zero. Allocator metadata, libc-owned storage, unused registry capacity and query scratch are outside this inventory. No page-size equality across hosts is claimed.

## Reproduce the public analysis

From a clean checkout, Python 3.10 or newer is sufficient for the public verification tools; they use only the standard library:

```sh
python3 -S scripts/verify_package.py --replay
```

That command verifies the explicit file/hash allowlist and recalculates the saved C measurements, agreement and factual answer checks. It does **not** execute RPR3. To fetch and verify the four official input PDFs:

```sh
python3 -I -S c-rpr3/public-sources/download_public_sources.py source-pdfs --receipt source-receipt.json
```

To check why a fresh engine run is unavailable publicly:

```sh
python3 -S scripts/check_engine.py
```

The expected outcome of that last command is `ENGINE_NOT_AVAILABLE`, exit 2. The exact source/build/input hashes are in `c-rpr3/inputs/execution-freeze.json`; source freeze commit is `231adc660369219d246151f3016906c7103a52ed` in the isolated private benchmark checkout. This commit is not private application history and is not a public source-release claim.

With the separately authorized complete private execution bundle, an already authorized native Arm Linux host, GCC/binutils/static libc development files and a quiet window, the one command is:

```sh
python3 -S harness/run_native_c.py --expect-arch aarch64 --cpu auto --out results/arm64-attempt-001 --compare-to results/x86-attempt-001
```

Run it from the private bundle's `c-rpr3` directory. It builds the same pinned C source locally, records machine and binary identity, executes both configurations, preserves all attempts and verifies the opposite-architecture pair. It never installs packages, rents a machine or interrupts existing work. Restored access to the previously approved Arm host is still required; no rental renewal or alternative machine has been assumed.

## Separate earlier diagnostics

`python-reference/` contains a genuine older geometric Python reference on the predeclared FiQA-24/512 validation cohort. Native x86 search median/p95/p99 were 917.766676 / 936.898470 / 940.964628 milliseconds, nDCG@10 0.554028 and mean Recall@10 0.616071. Its results are not C RPR3 timings. The subset includes all selected positive judgments, is easier than full FiQA and does not establish full-corpus quality/scaling. See its protocol, raw records and source selection.

The older **0.735929 ms p95** result was a conventional C text-search diagnostic on a different, truncated FiQA representation. It did not run RPR and is not used as the x86 half of this comparison. The initial 229-record timing was only a shakedown and included output work.

## Release and missing pieces

See `NOTICE.md`, `c-rpr3/public-sources/SOURCE_REUSE.md` and `c-rpr3/ENGINE_REQUIRED.json`. Original engine/derived integration/fixture release rights remain unconfirmed; the concrete exact-file review artifact is retained privately. Source-linked result analysis and public PDF downloads are reproducible here. **Fresh engine execution and the full two-host comparison remain incomplete publicly.**
