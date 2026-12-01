# Default radial search: completed behavior checks

This is a synthetic correctness check of the normal document-search API. It is not a public-corpus performance result.

Calling `search(query, k=1)` with no RPR selection flag contacted **all seven field sources**, including the exact empty source, and completed **37 of 37 scheduled events with zero pending events**. Three matching sources delivered evidence before the final top-one limit was applied.

The first verified source to arrive was **west**. The last outward scout subsequently reached **far**, and the final return waves finished afterward. Both the actual monotonic observations and the software geometry confirm that strict order. The first logical arrival was at distance-time 4, the last outward scout at 20, and the last wave at approximately 22.10. Those logical values are software geometry, not nanoseconds or physical propagation measurements.

The completed ranked top-one answer was **east**, not the first arriving source. This directly demonstrates why first evidence cannot stand in for complete ranked availability.

Additional checks passed:

- Four actual duplicate return routes were suppressed while two distinct sources containing identical text both survived.
- Two contradictory source texts, “nile gate open” and “nile gate closed,” were retained separately with their verified source hashes. The retriever did not invent a resolution.
- Deleting a source removed it from subsequent retrieval while retaining another valid copy. An unknown-term query returned no evidence and still completed the full field.
- Source ID `54960` remained an exact empty string and a real field member; it was neither dropped nor replaced with artificial text.
- The saved driver process used CPython 3.12.14 with site loading disabled, hash seed zero, and only the explicit private engine directory plus standard-library paths. No third-party runtime modules were loaded.

The broader prerequisite results are 49 passing original wavefront/source-integrity tests and nine passing integration tests. A separate tiny CLI run preserved all 18 completed attempts, matched the unmodified reference exactly, and verified that all nine recorded top-level timing columns matched their raw JSON values. These fixtures do not substitute for either native public-workload run.
