# Custom SPA1 alphabet efficiency comparison

**Measuring representation is not measuring compression.** The same
original bytes can be represented with Base64url (ASCII), SPA1 (arbitrary
Unicode symbols), or first passed through DEFLATE and then encoded.
Compare each text in *Unicode codepoints* and *actual UTF-8 bytes*,
not just its visual length. No estimated LLM tokenizer counts are passed
off as measurements.

The benchmark intentionally **loads the actual PSWB codec** from a
caller-specified source checkout. It does not copy PSWB algorithms or
import CCCC's large central store; it reads a candidate profile JSON
file that is explicitly provided.

## Run locally

Place the three repos as sibling checkouts with the open feature
branches, then from TalkCompress root:

~~~sh
python -S scripts/compare_spell_alphabets.py \
  --pswb-root ../PySaiyanWeBoo \
  --profile ../CaChereCyCle/profiles/spell-mixed-v1.json \
  --output spell-alphabet-comparison.json
~~~

Omit `--output` to print the result instead. Pass
`--input your-file.bin` to test **the actual original bytes** instead
of the four deterministic synthetic examples. No HTTP fetch or
installation is performed.

The benchmark checks that **every candidate recovers exactly the input
bytes** before including it. It produces
`talkcompress-spell-comparison/1` with source SHA256, profile SHA256,
original-byte count and four methods:
`base64url`, `base64url-deflate`, `spa1`, `spa1-deflate`.
DEFLATE only applies when its output is smaller than the source.
The SPA1 codec by itself does not compress the original bytes; it adds
a 20-byte framing envelope. It is limited to 8192 input bytes.
The custom alphabet example contains 90 symbols. Its result is **not
representative of a full 4096-kanji profile**.

Input categories are labelled synthetic (DNA ACGT, 20-letter protein,
JSON including 🍠, and seeded high-entropy bytes). This is a text
representation comparison, **not** a benchmark of SSIS-specific 2-bit
DNA or 5-bit protein encoding, biological datasets or actual tokenizer
tokens. Those are separate domain-specific or target-tokenizer inputs.
No clock/timing assertion is made and no new runtime dependency exists.

`python -S -m pytest -q tests/test_spell_alphabet_comparison.py`
(or `pytest` from TalkCompress's usual environment) checks metric
units, round-trip rejection, deterministic cases, profile validation
and fail-closed missing checkouts.
