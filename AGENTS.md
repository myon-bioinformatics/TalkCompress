# Agent instructions

## RFP: cross-repository capability reuse and handoff

Apply [Responsibility-First Placement (RFP)](https://github.com/myon-bioinformatics/myon-bioinformatics/blob/main/docs/small-runtime-principles.md#responsibility-first-module-placement-rfp) before implementing a feature or fulfilling a natural-language request.

1. Decompose the requested outcome into capabilities, inputs, outputs, constraints and acceptance checks.
2. Search relevant public, non-archived sibling repositories for *real* implemented APIs, source, tests and callers. Record their revisions; names, plans and unmerged PRs are not proof of availability.
3. Identify the canonical owner of each capability. Reuse or extend that API, keeping specialized adapters at their proper consumer boundary; do not recreate shared algorithms locally.
4. Where functionality overlaps, migrate verified consumers, imports, CLI and CI to the chosen owner and delete obsolete copies/aliases. Avoid compatibility shims and extra dependencies unless the task explicitly needs them.
5. Validate actual integration, negative inputs and provenance, respecting fixed SHA, subtree and evidence contracts.

For every feature PR, include a concise **RFP / responsibility placement** note: requested capability, canonical owners/API links and revisions, reused vs. missing work, duplicates retired, consumer/tests checked and unverified limitations. Leave enough detail for the next AI to continue without rediscovering or reimplementing the same function.


## RFP: reversible history and shared transport

The public cross-repository entry is `talkcompress.py`; it delegates, never
implements a second codec. Preserve the minimal pinned file set for each
capability, not a forced whole-checkout or unused vendor dependency.

- `RulePeerCodec/snapshot_delta.py`: exact UTF-8 full/delta encoding,
  verified replay of an explicitly ordered digest manifest, packet limits.
  No CI-specific vocabulary, graph semantics, storage, cache policy,
  network I/O, checkpoint scheduling or repository discovery.
- `RulePeerCodec/json_lexicon.py`: JSON lexical dictionary and reversible
  transforms; `json_packet.py` composes a self-contained envelope and chooses
  it only on measured saving. Do not add another dictionary or JSON codec.
- `RulePeerCodec/session_cost.py`: setup, framing, resend and message cost;
  `talklib/snapshot_session.py` evaluates snapshot sequences and delegates
  to existing codecs and accounting. `talklib/tokenizer.py` is the real
  tokenizer provider; estimates remain distinct in TokenCostHeuristic.
- `shared/hist_state.py` and `shared/keep_check.py` are natural-language
  summary/retention checks, not authoritative evidence or reversible history.
  They cannot certify original-byte recovery.
- ONTO owns graph structure and conformance; the parent owns fleet-specific
  history, identity and manifests; NagoyAction owns execution receipts;
  CaChereCyCle owns cache/storage policy; QueRyu owns retrieval; xprobe owns
  generic negative probes, and Err-o-RoadRunner owns failure diagnosis.
  Do not pull those responsibilities into a transport codec.

Before moving/renaming a source, inventory live imports, CLI, sparse vendor
file lists, locks, docs, tests and workflows. Update actual consumers to the
single canonical implementation with reviewed pins, then remove superseded
implementations, launchers, aliases and old contract tests; never delete
original research evidence merely because a path or format changed.
Re-use the existing xprobe relocation and fault-detection machinery in tests;
no new legacy wrapper or generic mutation engine. A verified historical
vendor pin is not itself an obsolete live implementation. Require isolated
imports, exact roundtrip, negative tests, and Python 3.12/3.15 parity before
rollout; no duplicated workflow or runtime dependency.
