# Which search implementation this benchmark tests

This benchmark selects the recovered **geometric radial RPR reference** for its public-text experiment. It preserves that implementation's search behavior and identifies the original source by the hashes below. The newly written benchmark harness prepares inputs, controls native execution and checks saved evidence; it does not supply a substitute search engine.

## Why this reference was selected

The selected reference represents complete source records in a geometric field. It processes an outward query wave, matching records and returning evidence, then produces ranked results tied to source identities. Its geometry and event times are a software model. Logical propagation time is distinct from elapsed search time measured on a CPU. The benchmark records actual monotonic elapsed time separately.

The newer **structured RPR3** candidate was also inspected. It implements radial ordering for a structured record/query interface, but its recovered interface does not turn arbitrary public text questions into relevance-ranked documents. Repeated requests can also use a compiled-answer cache. Using that interface for this FiQA experiment would require new query/scoring rules, or would measure cached-answer delivery. Neither would establish the behavior of the selected public-text reference. This is a source-fit decision, not a claim that the newer implementation is incorrect or slower.

The selected reference is a correctness-oriented implementation whose work grows with both the field size and the number of matches. The declared public workload is therefore the **FiQA-24/512 validation cohort**: 24 deterministically selected questions, 512 complete documents and top-k 10. It includes all 53 positive judgments for those questions plus deterministic distractors. Relevance labels are used to construct and evaluate the cohort; the engine receives document IDs and text only. Quality scores from this bounded cohort must not be compared with standard full-corpus FiQA scores, and it does not establish full-corpus scaling.

## Original module identity

These are SHA-256 hashes of the unchanged original modules needed by the selected reference. Filenames identify the minimum dependency set; the source itself is absent from the public package.

| Module | SHA-256 |
|---|---|
| `wavefront_rpr.py` | `3f3e4654c694579d4348cec68508f44f0d9f92c2a845c3f0460f9ad7c655f01d` |
| `adaptive_mitre.py` | `78d7f95efbf65c38d84dcee7b12ed78b3821f6add81145ce4a5f722df1413361` |
| `global_scout.py` | `fbf20be94dca2b3a86e69fcb0a2cab49d357a9d25039c03dfc0e943ca9e4a7b5` |
| `compact_scout.py` | `c9fb22082f8765458c4db3ac99175dfbf1fb6c7de38b8412a6252be3839a94ad` |
| `candidate_session.py` | `c51f9fe0c8c166eb73e9f433fc8f4f4307d605713bf366f51c19d944f0d3359d` |

A separately supplied engine package also contains the matching benchmark instrumentation and driver. Those files are required for the declared timing boundaries and equivalence checks. Supplying similarly named modules or a different engine does not reproduce this experiment.

## Earlier text timing is a separate result

The earlier native x86 search p95 of **0.736 ms** belongs to a different supplemental text retrieval path, measured over 57,638 FiQA document IDs with 648 queries and five passes. Its declared 4,096-byte projection shortened 416 documents, including 24 judged-relevant documents. It is **not a radial RPR timing**, does not qualify this geometric reference and is not the x86 half of an Arm/RPR comparison. Keep it separately labeled wherever retained.

## What the public package can reproduce

The new harness, public-data download recipe, hashes, synthetic evaluator tests and sanitized saved results can be inspected and checked without the original core. The synthetic test timings are invented test values and are never benchmark results.

**The public package alone cannot rerun geometric search.** Redistribution rights and the required patent/public-disclosure authorization for the original core and its instrumented derivatives have not been verified. They are excluded from this release. Their hashes establish identity; they grant no license. Full execution requires an authorized, separately supplied engine package matching the recorded freeze. The public harness must stop when that package is missing and must not silently substitute an engine.

The native x86/Arm comparison remains incomplete until both native Linux hosts run the same frozen workload and their ranked IDs, source references, scores, clocks, decoder paths and actual index-page evidence are checked. A one-host result, two matching saved files or a synthetic test does not meet that finish line.
