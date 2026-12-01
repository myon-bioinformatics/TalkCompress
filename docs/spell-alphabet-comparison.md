# Canonical CCCC spell versus Base64 / DEFLATE

**Visible character reduction is not the same as byte compression.**

This benchmark loads the existing public-domain-independent, stdlib
`CaChereCyCle/cacherecycle.py` by an **explicit checkout path** and calls
`spell` / `unspell` directly. It does not clone, vendor, alter, or
reimplement the canonical spell algorithm.

## Reproduce

Place the repos as siblings, with CCCC PR #37 (or its merged main) and
SSIS PR #127 (only for sequence bitpacking):

~~~sh
python -S scripts/compare_spell_alphabets.py \
  --cccc-root ../CaChereCyCle --kinds 4096 \
  --ssis-root ../SciSeqInfSuites \
  --output spell-comparison.json
~~~

Or pass `--alphabet "あいうえおアイウエオ"` with a **power-of-two**
count of distinct, permissible symbols (use `--kinds` for canonical 64,
128 or 4096). Pass `--input path.bin` to measure specific real bytes,
and optionally `--kind dna` / `rna` / `protein` alongside
`--ssis-root` to invoke the SSIS `SQS1` packing and record two
additional methods: `sqs1-base64url` and `sqs1-cccc-spell`.

## Evidence

The output `talkcompress-spell-comparison/1` records for each method:
source byte count, actually encoded payload byte count, visible Unicode
codepoint count, **UTF-8 byte count**, DEFLATE flag and source/payload
SHA256. Each representation is decoded and compared byte-for-byte to
the original before a measurement is accepted; for `SQS1` the exact
nucleotide/amino-acid sequence is also restored and checked.

Methods: `base64url`, `base64url-deflate`,
`cccc-spell`, `cccc-spell-deflate`, and, if SSIS is supplied,
`sqs1-base64url` and `sqs1-cccc-spell`.
DEFLATE is applied only if it strictly shortens the bytes.

When no `--input` is supplied the suite contains *synthetic* ACGT DNA,
standard 20-residue protein, emoji JSON and seeded high-entropy bytes.
They are not actual biological reference datasets.
`tokenizer_tokens=null` because no concrete tokenizer is being run:
shorter human-visible text may use **more** tokens and UTF-8 bytes.
Neither CCCC's character encoding nor Base64 is itself compression.
The optional SSIS packing performs the actual 2/5-bit sequence compaction
and remains solely SSIS's responsibility.

No network access, downloaded corpora, new Python dependency, second
spell codec, CCCC profile sidecar, or new runner is introduced.
Run the test: `pytest -q tests/test_spell_alphabet_comparison.py`.
