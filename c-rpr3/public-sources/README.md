# Public EIA input sources

This source kit downloads and verifies four official Electric Power Monthly PDFs used by an existing structured EIA benchmark. It includes source URLs, exact byte lengths, SHA-256 hashes, publication dates and source provenance.

```sh
python3 -I -S download_public_sources.py source-pdfs --receipt source-receipt.json
```

Python's standard library is sufficient. The downloader verifies existing files, downloads missing files directly from `www.eia.gov`, checks every byte length and hash, and stops on a mismatch. It needs no account, API key, model service or installed package.

The source manifest pins 15,538,407 PDF bytes in four files. Fresh official downloads on December 1, 2026 matched all four pinned hashes. `SHA256SUMS.sources.txt` also permits verification using `sha256sum -c` from the directory containing the downloaded PDFs.

## Attribution

Source: U.S. Energy Information Administration, *Electric Power Monthly*, December 2012, January 2013, and the two January 2012 archive files with data through October and November 2011. Exact source links, dates and hashes appear in `official-input-manifest.json`.

The benchmark's extraction, selection, transformations and analysis are project work, separate from EIA's publications. This package does not imply EIA endorsement.

## Scope

The package contains the download utility, source metadata and provenance. PDFs are downloaded from their official publisher. It includes no passages, query text, complete oracle, prepared request files, original compiler, search implementation, geometry, snapshot, registry, signatures, keys or host records.

Reproducing the benchmark also requires the withheld prepared fixture, oracle, compiler and engine. This kit independently reproduces and verifies only the public source downloads. Saved result analysis can be published separately with that limitation stated.

See `SOURCE_REUSE.md` for the source-policy boundary. The original extraction includes 73 records from three Table Index pages; the provenance file identifies those pages. They remain unchanged public-source distractors and are absent from the oracle pairs.
