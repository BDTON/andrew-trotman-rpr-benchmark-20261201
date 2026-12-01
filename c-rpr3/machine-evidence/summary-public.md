# Independent audit of the native RPR3 C run

The saved x86 results pass the execution and reproducibility audit. Both C configurations completed a full 100-query warm-up followed by five measured passes, giving 500 measured attempts each. No execution failures or result mismatches were found. All 75 original saved files are unchanged.

## Measured times

All figures below are **microseconds per query**, recomputed from every raw measured attempt.

| Boundary | Native SHA median | Native SHA p95 | Portable crypto median | Portable crypto p95 |
|---|---:|---:|---:|---:|
| Prepared structured search | 0.610 | 1.219 | 0.620 | 1.230 |
| Evidence admission and integrity | 1.300 | 3.640 | 4.131 | 12.110 |
| Search through complete admission decision | 1.895 | 4.859 | 4.739 | 13.291 |
| Resident passage copying | 0.060 | 0.169 | 0.060 | 0.169 |

**The search p95 is unstable across passes.** Native SHA pass p95 values are 1.391, 1.250, 1.200, 1.210 and 1.171 microseconds, an 18.787% spread. Portable crypto values are 1.360, 1.211, 1.200, 1.200 and 1.160 microseconds, a 17.241% spread. Both fail the declared 10% stability rule. Every slow attempt remains in the results.

The exact compiled executables contain `CLOCK_MONOTONIC_RAW` calls immediately around the prepared search function. Parsing, authentication/replay, admission, passage copying, packet formatting and output are outside the search interval. Completion is search plus the original admission decision; it is not a second independent stage to add to search and admission. Component medians need not add to the median completion time.

Clock and function-dispatch overhead were not calibrated or subtracted. Their contribution is unquantified and matters when interpreting intervals this short, particularly the 60-nanosecond median copying measurement. Fetch here is actual warm resident-memory copying, not disk or network passage retrieval. Each query copies between 418 and 2,934 bytes; the median is 898.5 bytes.

## What search actually did

The frozen index has 8,645 public EIA passage records, 14,073 nested groups and 22,945 geometry points. The 100 executable questions supply exact structured fields to the established RPR3 parser. Nested lookup selects one candidate for 30 questions, two for 58, and six for 12. Each configuration therefore processes 1,090 selected candidates and returns 1,040 raw passages across its 500 measured attempts. It does not scan all 8,645 records for each question.

The original optimized C path calculates logical outward/return distances and prunes groups. It orders raw matches by integer arrival tick, with slot number resolving ties, then applies the original integrity, registry, duplicate and claim/citation rules. It adds no general text relevance score or IR top-k rule. The original events-mode proof finishes with zero pending returns and logical scout coverage of 22,945 points. That logical coverage is distinct from the actual candidate visit count. No wall-clock first-answer latency is claimed from logical arrival ticks.

The normal recovered `rpr3_request` route, with compiled answers disabled for search measurement, produced exactly the same complete evidence and signed-packet streams as the prepared adapter for all 100 executable questions. All warm-up and measured outputs match those references, and both crypto configurations agree. Independent checks also verified every returned source reference, integer geometry tick and copied passage hash. There are 15 additional original pre-search clarification cases, recorded separately without search timings.

Agreement does not imply correctness: the public case oracle still identifies **one wrong citation among the 100 executable cases**, `h051-two-edition-unchanged`. It recurs in all five measured passes in both configurations and remains a quality failure.

## Native execution, decoding and pages

Both exact x86-64 ELF hashes match the frozen binaries and build receipt. The C source was compiled with GCC 14.2.0 and static linkage on the recorded build machine; execution occurred on Ubuntu 24.04.3, kernel 6.8.0-71, in a KVM guest exposing an AMD EPYC 7763 and eight virtual CPUs. The actual warmed engine had one thread pinned to CPU 2. Selected-CPU steal ticks increased by zero during each C configuration. Physical-core exclusivity, frequency and governor were not established, so timings remain exploratory.

The index is authenticated uncompressed text with integer slot lists. There is no compressed index decoder. Native SHA extensions and portable SHA are integrity/authentication implementations; they are not different index decompression paths. Crypto self-tests passed, compiled-answer hits remained zero, and hash caching was off. The portable-crypto label does not claim that libc or the whole executable is scalar.

For each configuration, the saved warmed `smaps` covers all **17,169 recorded live index ranges in five mappings**, with zero uncovered ranges. Every covering mapping reports **4 kB kernel and MMU pages**; recorded anonymous, file/shmem PMD and hugetlb counters are zero. These are actual live allocation mappings. The inventory excludes allocator metadata, libc storage, query scratch and unused registry capacity, so it is not a complete process allocation inventory.

No Arm run has been completed. Cross-architecture agreement and a two-host speed comparison remain incomplete. The C and earlier Python results use different workloads and substantially different execution paths; their timings do not establish a language-only speed ratio.
