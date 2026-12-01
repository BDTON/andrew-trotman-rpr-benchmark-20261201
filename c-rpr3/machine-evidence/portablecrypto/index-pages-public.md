# C index pages after warm-up

Status: **MAPPED**. 17,169 of 17,169 recorded live index ranges are fully covered by 5 actual saved Linux mappings. There are 0 uncovered ranges and 0 invalid range records.

| Observed field | Mapping counts |
|---|---|
| KernelPageSize | 4 kB: 5 |
| MMUPageSize | 4 kB: 5 |

Huge-page values are totals for the complete covering mappings; those mappings can also contain unrelated allocations.

| Counter | Sum in covering mappings | Missing mappings |
|---|---:|---:|
| AnonHugePages | 0 kB | 0 |
| FilePmdMapped | 0 kB | 0 |
| ShmemPmdMapped | 0 kB | 0 |
| Private_Hugetlb | 0 kB | 0 |
| Shared_Hugetlb | 0 kB | 0 |

These are actual recorded allocation mappings, not the machine’s default page setting. This is not a complete allocator inventory and does not establish page-size equality across hosts.

- Page claims apply only to actual mappings overlapping recorded live index allocations.
- Recorded spans omit allocator metadata, libc-owned storage and query scratch; they are not a complete process allocation inventory.
- Registry spans cover active records and recorded lookup arrays; unused registry allocation capacity may be outside the recorded spans.
- Mapping-level huge-page counters describe the whole covering mapping, which can also contain unrelated allocations.
- This is one saved post-warm-up observation; it does not establish page sizes for another host or every later allocation.
