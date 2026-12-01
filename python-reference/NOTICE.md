# Scope of the public license

The license covers the newly authored public benchmark harness, verification scripts, documentation and newly authored synthetic fixtures in this repository. It does not cover the absent original radial engine, copied or derived private instrumentation, externally downloaded datasets, Python or system libraries. It does not assert ownership of those materials or establish patent or public-disclosure clearance for them.

The public dataset is obtained directly from its upstream distributor and verified against the frozen digest. No corpus passages, query text or relevance-judgment files are redistributed here. Consult the upstream dataset's applicable terms and attribution before using it:

- BEIR FiQA dataset information: https://huggingface.co/datasets/BeIR/fiqa
- BEIR dataset catalogue and attribution: https://github.com/beir-cellar/beir
- Frozen archive: https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/fiqa.zip

Python is required but not bundled. The harness uses its standard library and requires no model, model weights, paid API, third-party runtime package or network connection during search. Python/SQLite/zlib versions actually used are recorded with the sanitized machine evidence. Public CI is not configured.
