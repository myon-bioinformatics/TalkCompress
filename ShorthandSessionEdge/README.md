# ShorthandSessionEdge（C）

語源: *shorthand*（速記・略語）+ *edge*（人間側の縁・境界）。層3の「人間ギリギリ」のエッジ。

**層3 — 人間同士のギリギリ。** スラング・略語・絵文字・「以降こう書く」規約。加えて **FILLER 除去**・**UNIQUE_COMPACT**（ascertain→`ascrt`）・**同一言語の省略**（`I will`→`I'll`）・**スペル数字→桁**（`three`→`3`）・**合意台帳 lex**（under→`下`、凹凸 など）を担当。

## 合意台帳（ledger）

lex の **`breakdown`（内訳）**: 短形1つ — 品詞 `代`/`示`/`助`/`前`/…、否则 `連`/`熟`/`俗`/`頭`/`略`/`↓T`（長いENは共有短形へ；列を増やし過ぎない）。

ソース・オブ・トゥルースは [`ledger/conventions.toon`](ledger/conventions.toon)（📜 TOON 原本）。読込は `shared/ledger.py`。C が compress 時に適用（`--no-ledger` でオフ）。
同じ台帳が知識グラフにもなる。どの列が何かは `graph:` に1回だけ書いてあり、ONTO の `python onto.py build conventions.toon --format turtle` で「どの言い回しがどの短形になるか」をたどれる。
`default_map.toon` は OnTautoLogy の概念コーパスなので、そちらの `concept_edges` でグラフになる（ここには書き足さない）。

| kind | 役割 |
| --- | --- |
| `lex` | 置換（`from`→`to`）。`apply_layer=C`。**`metrics.token` + `metrics.bit` 必須**（TokenCostHeuristic `estimate_tokens` / E `utf8_bits` or inventory） |
| `policy` | 方針メモ（EN+ZH+JA は開始セット；天井ではない）。`metrics` 省略可 |

登録時はトークン観点とビット観点の両方を台帳に入れる。両方足すと短形候補が絞れる。C が B/E ヘルパーを呼ぶ（所有は移さない）。

```bash
uv run python -m shared.ledger --validate-metrics
uv run python -m shared.ledger --backfill-metrics   # lex に dual metrics を再計算して書く
```

```bash
uv run python -m shared.ledger --list
uv run python -m shared.ledger --apply 'under the table'
uv run python ShorthandSessionEdge/shorthand_session_edge.py compress --text 'below average and デコボコ'
```

## できること

- EN 略語 + JA 略語 + 絵文字マップ（最長一致）。チャット / MCP 向けを拡充
- フィラー除去（um / えーと / I mean …）— E ではなくここが既定の担当。単語間投詞 oh / ah / well は**節頭＋読点の位置でのみ**読点ごと削除（`Well, if…` → `If…`）；`I feel well` / `as well` / `Oh no!` は保持
- UNIQUE_READINGS + UNIQUE_COMPACT（find out → ascertain → `ascrt`）
- 同一言語の短縮: `I will`→`I'll`（`私は will` も先に `I` 化）、`three`→`3` など
- 合意台帳 lex: `under`/`below`→`下`、家具 `table`→`机`（同等に `桌`/`桌子` や mesa/Tisch/tavolo/tafel/τραπέζι 可・SQL/tech は残す）、`デコボコ`/`bumpy`→`凹凸` など
- 曖昧さゲート: `moreover`→`also` 等は衝突時または `--prefer-precision` で原文維持（C 所有）
- `hereafter X=Y` / `∴ X=Y` / `以降 X=Y` をセッション規約として取り込み（パイプラインでも有効）
- `--lexicon PATH` で追加語彙 📜 TOON（`long: short` の行、または `map:` の下に並べる。`--export-lexicon` の出力をそのまま読める）をマージ
- 任意で `--state` 📜 TOON（`conventions:` の下に `"pull request": PR`）に規約を永続化
- `compress` / `expand` 双方向

```bash
uv run python ShorthandSessionEdge/shorthand_session_edge.py compress --text 'as soon as possible'
uv run python ShorthandSessionEdge/shorthand_session_edge.py compress --text 'um please find out the answer'
# → pls ascrt the answer
uv run python ShorthandSessionEdge/shorthand_session_edge.py compress --text 'um 私は will find out about three animals'
# → I'll ascrt about 3 animals
uv run python ShorthandSessionEdge/shorthand_session_edge.py compress --lexicon extra.toon --text 'special phrase here'
uv run python ShorthandSessionEdge/shorthand_session_edge.py compress --state /tmp/sh.toon --text $'hereafter pull request=PR\nopen a pull request'
```


## Abbrev family（C 一層）

略・縮約・頭字語は **C の `family=abbrev`** にまとめる（E は I'll 族を確立しない）。

| abbrev_kind | 例 | 書換 |
| --- | --- | --- |
| `contraction` | `c-ill` I will→I'll、`c-dont` do not→don't | `apply_en_contractions`（台帳は登録のみ / `ledger_apply=false`） |
| `acronym` | `c-asap` / `c-brb` / `c-tldr` … | 台帳 lex + packs |
| `acronym` (eng/dev) | `c-qed`/`c-lgtm`/`c-dry`/`c-pr`/`c-eof`… | 台帳 + DEFAULT_MAP + `packs/dev` |
| `latin` | `conj-for-example`→e.g.、`conj-etc`、`conj-vs`、`conj-that-is`→i.e. | 台帳 lex |

`EN_CONTRACTION_SPEC`（`shared/lex_policy.py`）が縮約の単一ソース。台帳へは:

```bash
uv run python -m shared.ledger --sync-contractions
```

極性メモ: C が `do not`→`don't` / `cannot`→`can't` したあと、E は `don't`→`!` / `can't`→`!can` に畳み得る（パイプライン `C,E`）。

**eng/dev + QED-style tranche:** 確立済みエンジニア／プログラマ略（`looks good to me`→`LGTM`、`proof of concept`→`PoC`、`pull request`→`PR`、`end of file`→`EOF`、`quod erat demonstrandum`→`QED` 等）。 `if and only if` / `iff` は既に `symbol-iff`→`⇔`（数学優先；iff 単体も ⇔ に畳む）。 `per our conversation` は `perconvo`（旧 POC は PoC と衝突のため退避）。




## Ever family（C・5W1H 譲歩）

`no matter how/what/…` や `regardless of how/…` など **複数語の譲歩句**を `-ever` に畳む（`family=ever`）。

| wh | 例 from | to |
| --- | --- | --- |
| how | no matter how / regardless of how | however |
| what | no matter what | whatever |
| which | no matter which | whichever |
| where | no matter where | wherever |
| when | no matter when | whenever |
| who | no matter who | whoever |

- **however ゲート**: 逆接の however（しかし）は対象外。台帳の multiword `from[]` だけ置換。`ambiguity_sensitive`（衝突 / `--prefer-precision` で原文維持）。
- **whyever** は不自然なので見送り。
- ML cognate（`egal wie` / `no importa cómo` / `n'importe comment` 等）は `select_cheapest_form` が `-ever` を選び utf8 も縮むときだけ `from` 別名。
- dual metrics 必須；utf8 必須縮小。`c-asap`（ASAP）は `尽快` より短いので C では ASAP 優先のまま。

## Emoji family（C 一層）

語→絵文字の短縮は **C の `family=emoji`**（`family=abbrev` の隣）。台帳は **適用する**（`ledger_apply=true`）。

**多言語 pivot ルール（policy-emoji-pivot）:** ML 別名 → **pivot**（既定 EN；EN が不自然なら JA）→ 絵文字。emoji id ごとに pivot を1つ。台帳行の `pivot` / `pivot_lang` を見れば判断できる。適用は二段（alias→pivot、pivot→emoji）。

**短形優先（policy-short-form-priority）:** (1) 意味がはっきり載るなら **数学/記号優先**（≥≤、←→、∴∵、&、✓、★、≠、∞ 等の E/C 在庫）。(2) 噛み合わないときだけ絵文字。両方効くなら既存記号を選び絵文字ピアを増やさない（check→✓ not ✅；star→★ not ⭐；cross→✕ not ❌）。

**言語横断 cheapest（policy-cross-lang-cheapest）:** 意味が通る候補から TokenCostHeuristic `estimate_tokens` → E `utf8_bits` が最も楽な表層を選ぶ（`shared.ledger.select_cheapest_form`）。登録時 dual metrics；utf8 不変は落とす。

**`family=symbol`:** E 閉じた品詞以外の開いた数学記号（≠ ∞ ± % ° ⇒ ⇔ ∝ √ × ÷）。絵文字より記号が載るならこちら。E の ~/≒/= /≥/≤/∴/cuz/∀ は増やさない。

| 例 | pivot | 短形 | 備考 |
| --- | --- | --- | --- |
| on fire | on fire (en) | 🔥 | 単独の fire は保持 |
| red heart | red heart (en) | ♡ | 単独の heart は保持 |
| thumbs up / いいね | thumbs up (en) | 👍 | 日本語の別名も同じ経路で処理 |
| check mark / check | check (en) | ✓ | 記号優先 |
| cross mark | cross mark (en) | ✕ | 乗算記号 × との混同を避ける |
| star | star (en) | ★ | 記号優先 |

`shared/lex_policy.py` の `EMOJI_SPEC` から台帳を同期する。
既定のセッションでは、`--no-ledger` を指定すると `thumbs up` も `いいね` も原文のまま残る。
`information` などの不採用語は[計測メモ](../docs/emoji-symbols-notes.md)を参照。

```bash
uv run python -m shared.ledger --sync-emoji
uv run python -m shared.ledger --sync-symbol
uv run python -m shared.ledger --apply 'いいね / on fire'
```

## Domain packs

📜 `default_map.toon` is one OnTautoLogy concept corpus (`ontautology-concepts/1`): each row of `concepts` is a concept `{id, section, note}` (the id is the ledger's, e.g. `c-asap`, where the ledger has one), and `names` hangs its forms off that id — `英名` / `和名` = a phrase, `略語` = the short form it becomes. Rows with a section make `DEFAULT_MAP`, in file order.

```toon
schema: ontautology-concepts/1
concepts[1]{id,section,note}:
  c-aka,EN common,""
names:
  "c-aka"[3]: "英名:also known as","英名:a.k.a.","略語:aka"
```

Built-in packs under `packs/` (`chat`, `dev`, `mcp`) list `phrases` by name; each phrase shortens to its concept's `略語`, so a short form lives in one place. `--pack NAME` (repeatable) merges into the session map. To add a shorthand: a concept row + its `names` line, then its phrase in a pack (or a section on the row for `DEFAULT_MAP`).

Shorthand is not lossless: `got it` and `good game` both shorten to `gg`; expansion chooses a conventional long form, not the exact original phrase.

## Round-4

台帳に左右・前後・内外・大小・接続詞英語短形・家具 table→机/桌ほか多言語の机相当（SQL スキップ）・曖昧さゲート。`packs/chat.toon`。


## Ambiguity gate / furniture table

Owned entirely by C (`shared/ledger.py` + `ledger/conventions.toon`).

| Rule | Behavior |
| --- | --- |
| Furniture `table`/`tables` | → canonical **机** (allowed: 机 / 桌 / 桌子 / mesa / Tisch / tavolo / tafel / τραπέζι). Not 机-only dogma — short desk equivalents across JA/ZH and Romance/Germanic/Greek. |
| SQL/tech context | Keep English `table` when cues like `SQL`, `SELECT`, `CREATE TABLE`, `JOIN`, `schema`, `db`, `database` appear. |
| `ambiguity_sensitive` conj | e.g. moreover→also, therefore→so, nevertheless→but. Clear additive context still shortens. |
| Collision | If the short form already appears in the text, keep the longer original. |
| `--prefer-precision` | Skip all ambiguity-sensitive shortenings. |

```bash
uv run python -m shared.ledger --apply 'put it on the table'
# → put it on 机
uv run python -m shared.ledger --apply 'CREATE TABLE users'
# → CREATE TABLE users
uv run python -m shared.ledger --apply 'moreover we also need time'
# → moreover we also need time  (collision)
uv run python -m shared.ledger --prefer-precision --apply 'moreover we continue'
# → moreover we continue
```
