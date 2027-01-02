# TalkCompress

🌐 [GitHub Pages](https://myon-bioinformatics.github.io/TalkCompress/) · 🏠 [Portfolio](https://myon-bioinformatics.github.io/)

TalkCompress は、**誰が、どの共有知識・規則を持てば理解できるかを条件に、意味を保てる短い表現を探す**実験リポジトリです。文字数・通信バイト数・LLM のトークン数を測り、人と機械が扱える表現の幅を広げます。

出発点は、機械同士で対話し、独自の略語や共有言語を作る試みです。そこから、人間にも規則があれば読める表現、日常的な省略やスラングまで、理解に必要な条件の異なる複数の層を研究しています。独自表現が生まれることに加え、別の入力・実行・受信者でも意味を復元できる再現性を重視します。

自然言語の縮約・活用・助数詞・複合語・文法上の省略、数式やプログラミング言語の簡潔な表記などを候補源とします。各言語の工夫を借り、実際に短くなるか、曖昧さや情報損失が増えないかを確かめます。全言語・全構文を扱う実装があるわけではありません。

## 🖼️ 公式アイコン

公式デザインは案A（吹き出しプレス）です。myon の指定（2026-11-13）による確定で、暫定ではありません。

<p align="center">
  <img src="https://myon-bioinformatics.github.io/TalkCompress/icon.png" width="160" height="160" alt="TalkCompress の公式アイコン（案A：吹き出しプレス）">
</p>

アイコンと favicon は `assets/brand/talkcompress-designs.jpg` の案Aパネルから切り出しています。overview 上部の3つ吹き出しは案Aと別デザインのため使っていません。原本の PNG / SVG はなく、JPEG からの切り出しです。詳細は次の出典・切り出し情報を参照してください。

<details>
<summary>Brand assets（出典・切り出し）</summary>

原本の PNG / SVG はなく、提供 JPEG から切り出しています。JPEG 由来のため、拡大するとブロックノイズが出ます。512px 級のアバターには向きません。再色・マスク・透明化はしていません。角の余りは、切り出し元のカード背景色 (RGB 246, 247, 252) で正方形に揃えています。

公式デザインは案A（吹き出しプレス）です。myon の指定（2026-11-13）による確定で、暫定ではありません。overview 上部の3つ吹き出しは案Aと別デザインのため、公式アイコンには使っていません。

- [公式アイコン](https://myon-bioinformatics.github.io/TalkCompress/icon.png): `talkcompress-designs.jpg` の案Aパネル。切り出し箱 `(29, 185, 309, 461)`（右・下は含まない、280×276 px）。背景で 280×280 px にパディング。
- [favicon PNG](https://myon-bioinformatics.github.io/TalkCompress/favicon.png): 同パネルの favicon。切り出し箱 `(358, 333, 469, 437)`（111×104 px）。背景で 111×111 px にパディング。
- [favicon ICO](assets/brand/favicon.ico): 上記 PNG を LANCZOS で 16×16 / 32×32 / 48×48 px に縮小した 32-bit フレーム。
- [概念図](assets/brand/repository-concept.jpg): `repository-overview.jpg` の4層セクション。切り出し箱 `(0, 408, 1536, 1024)`（px）。非公式アイコンとそのキャプション行より下。JPEG quality=95, subsampling=0 で再保存（ソースも JPEG）。
- [全体ボード](assets/brand/repository-overview.jpg): 上部に非公式の3つ吹き出しアイコンを含む見本。概念図の切り出し元。
- [デザイン比較](assets/brand/talkcompress-designs.jpg): 案A / B / C の比較資料。案Aが公式。アイコンと favicon の切り出し元。

♻️ 公式アイコンと favicon PNG の本体は [CaChereCyCle](https://github.com/myon-bioinformatics/CaChereCyCle) の `TalkCompress.icon` / `TalkCompress.favicon`（同じバイト）。Pages が `icon.png` / `favicon.png` として公開します。

</details>

## 🖼️ 概念図

[![TalkCompress の概念図：入力・圧縮の4層・共通CLI・出力](assets/brand/repository-concept.jpg)](assets/brand/repository-concept.jpg)

概念図は `repository-overview.jpg` の4層セクションです。図は旧名称を含むコンセプト資料です。現在の名称・実装範囲は以下の本文と[層の設計](docs/layers.md)を参照してください。画像をクリックすると拡大できます。

## 🖼️ デザイン比較

[![TalkCompress のデザイン案：吹き出しプレス・4層グラデーション・言語モザイク。案Aが公式](assets/brand/talkcompress-designs.jpg)](assets/brand/talkcompress-designs.jpg)

案A / B / C の比較資料です。公式は案Aです。

## 📜 じゅもんを測る（実験）

`talklib/compare_spell_alphabets.py` が、CCCC の `spell` / `unspell`（ふっかつのじゅもん）と SSIS の SQS1 をそのまま呼んで測る。符号化は複製しない。

| | サブコマンド | 何をする |
| --- | --- | --- |
| 📏 | `compare` | 同じバイト列を base64url・DEFLATE・じゅもんで比べる（文字数・UTF-8・完全復元） |
| 🧩 | `grammar` | 可逆な手順（DEFLATE・SQS1・じゅもん・1 対 1 置換）を JSON 文法で組んで encode / decode |
| 🧪 | `experiment` | 文法を 1 回共有したときの実トークン数と、元が取れる回数 |

文字数が減っても、UTF-8 のバイト数やトークン数が減るとは限らない。[使い方・実測・制約](docs/spell-alphabet-comparison.md)。

## 圧縮・可逆変換の使い分け

どのリポジトリが何を受け持つかは [QueRyu の一覧](https://github.com/myon-bioinformatics/QueRyu#圧縮可逆変換の使い分け) にあります。

- talklib/compare_spell_alphabets.py は compare（方式比較）・grammar（実行単位の可逆JSON文法）・experiment（文法共有費用と実トークン比較）に集約済み。CCCCとSSISは明示したチェックアウトから読み、コピーや新しいランタイム依存は増やさない。
- grammar は deflate / ssis.pack / cccc.spell / text.map の1〜8手順、原本最大8192バイト、中間最大65536（バイトまたはコードポイント）。文法は自動同梱されず受信側にも同じJSONと互換な実装が必要。大容量tarや染色体の一時保管はCaChereCyCle（CCCC）を使う。この実験APIの上限は維持する。
- 固定270行の測定（4入力×5文字集合×方式、3 tokenizer）あり。64回利用で共有費用込みの削減条件は UTF-8 35/90、o200k_base 40/90、cl100k_base 35/90、Qwen3 42/90。合成試料であり実ゲノムへの一般化はしない。利用できない tokenizer の結果は null（推定値に置き換えない）。
- 自然言語の意味保持・略語化と、バイト単位の完全復元を保証する可逆文法は別の機能。文字数・UTF-8容量・トークン数は別々に計測する。

```sh
python -S talkcompress.py compare --cccc-root ../CaChereCyCle --kinds 4096 --ssis-root ../SciSeqInfSuites
python -S talkcompress.py experiment --cccc-root ../CaChereCyCle --input-json '{"score":42}' --grammar-json '{"version":1,"steps":[{"op":"deflate"},{"op":"cccc.spell","alphabet":64}]}' --tokenizer none
```

文法の例・encode/decode・固定実測表は [spell-alphabet-comparison.md](docs/spell-alphabet-comparison.md)。

## 研究の見取り図と現在地

層は「常にこの順で短くなる」「番号が大きいほど優れる」という順位ではありません。共有台帳の有無、言語知識、許容する省略に応じて使い分けます。目標は層を行き来できることですが、現状の pipeline は変換の順次適用であり、任意の変換を元に戻せる仕組みではありません。

| 取り組み | main にある仕組み | 確認すべき条件・限界 |
| --- | --- | --- |
| 機械同士の共有表現 | RulePeerCodec の RuleBook、LLM 間の規則提案・全 peer 合意・未見入力の受信評価 | 台帳の共有が必要。交渉費用を含めて評価する。保存済み実測には不合意・出力未完了があり、独自言語の有効性が確立したとはいえない |
| 人と機械が読める省略 | SentenceCalibratedMosaic の文単位多言語化、ShorthandSessionEdge の略語・合意台帳、MorphoGrammarMinimal の文内多言語・文法最小化 | 読み手の知識や文脈に依存する。語彙置換や省略のテスト成功だけでは、人間・LLM の理解を保証しない |
| 条件に応じた選択 | DensityFacadeRoute の pipeline / auto / budget / profile / compare | 各方式を組み合わせる入口。予算達成と意味保持は別に確認する |
| 意味の保持と往復 | keep-check、QA fidelity、語形・文型の往復実験 | 識別子・数値などの保持、質問への回答、原文復元は異なる評価。どれか一つの成功を全般的な理解の証明にしない |
| 図を表現するテキスト | SVG DSL の描画、説明→SVG→質問回答の L3 検証（🏷 DSL の構造・正規化・検証は Ironmate の `ironlib/svg_dsl.py` を固定SHAで `shared/svg_dsl.py` に受け取る） | 制限された SVG 部分集合。汎用画像の符号化ではなく、L3 の未完了結果も品質成功に数えない |

### 「短さ」と「戻せる」の測り方

- **短さ**：文字数、UTF-8 バイト数、対象 tokenizer の実トークン数を分けて記録します。短い単語や一文字の記号でもトークンが減るとは限りません。在庫の種類数から求める理論ビット数も、実際の通信量とは区別します。
- **全体の費用**：圧縮本文に加え、受信者へ渡す辞書・規則・宣言、交渉や復元の費用を含めます。台帳を再利用できる通信と、毎回プロンプトへ入れるモデル呼び出しは別条件です。
- **往復の種類**：元のバイト列を完全復元できること、共有台帳の長形へ展開できること、意味を保って言い換えられることを分けます。冠詞・フィラーの削除などは原文の完全復元を保証しません。暗号封筒の復号成功も、内側の省略表現の意味保持を保証しません。
- **再現性**：モデル・量子化・tokenizer・規則台帳・入力・生成設定・評価手順を記録し、未見入力と対照条件で比較します。人間が読めるという主張には、その読み手と共有する規則を明示した別の検証が必要です。

### 一行での複合データ伝送：今後の方向

指示文・本文・画像などを、添付ファイルなしの一行のデータとしてまとめ、HTTP やソケットなどの運搬方法に依存せず往復できる形も目指します。受信側が「ここは指示」「ここは画像」と判別するため、種類・長さ・境界・エスケープ・版・必要な共有規則を定義し、途中受信や複数メッセージの連結でも区切れる設計が必要です。

現状の JSONL 会話処理、RulePeerCodec の封筒・複数フレーム、SVG DSL は関連する部品ですが、この汎用複合形式は未実装です。ソケットの一回の送信と一回の受信が一対一になるとは仮定しません。画像バイト列を Base64 などで一行化するだけでは、バイト削減や LLM の画像理解は成立しないため、伝送表現とモデルへの入力方法も分けて検証します。

### 圧縮候補 G1〜G14 の現在地

Issue #40 はクローズ済みです。候補は番号だけでなく、何を問うかの識別子で呼びます。2026-11-22 時点の main に基づく一覧で、「実装あり」は意味保持の証明ではありません。

| 候補 | 何を問うか | 現在地 |
| --- | --- | --- |
| G1 `struct-bullet` | 文章を1事実1行にすると、短くなり要素も残るか | 変換と検査は [struct_bullet.py](shared/struct_bullet.py)。文章版との比較による既定化の判断は未実施 |
| G2 `hist-state` | 古い履歴を「決定・未決・識別子・次の一手」の固定スロットへ要約できるか | 規則ベースで実装あり（[hist_state.py](shared/hist_state.py)） |
| G3 `keep-check` | 圧縮後に URL・SHA・数値・否定・条件が残り、秘密情報が残らないか | 実装あり（[keep_check.py](shared/keep_check.py)） |
| G4 `qa-fidelity` | 圧縮後の文だけで原文への質問に答えられるか | 採用18形を実測。正答率0.9に達した形は0/18（[測定記録](docs/measurements/g4-live.md)）。品質gate（0.9）を有効にするかは検討中 |
| G5 `struct-data` | JSON・API 結果・CI ログを、不要キーを捨てた1行レコードにできるか | 専用の実装なし |
| G6 `tokenizer-check` | トークン数を、モデルごとの確定値と共通の目安に分けて測れるか | 一部あり。推定は [TokenCostHeuristic](TokenCostHeuristic/token_cost_heuristic.py)、実トークナイザ比較は [tokenizer_compat.py](scripts/tokenizer_compat.py) と [互換レポート（TOON）](docs/tokenizer-compat.toon)。Claude API による実測は未接続（推定倍率から Claude の実トークン数を断定しない） |
| G7 `cache-stable` | 要約を末尾へ追加して prefix を保つ方式は、書き換え方式より安いか | 専用の実装なし |
| G8 `reader-fit` | 受け手（モデル・人間）ごとに読める形式を決められるか | 一部あり。モデルが読めるかの確認は [ai_readability.py](talklib/ai_readability.py)。人間向けの確認は未実施 |

G1・G5〜G8 の残りは、同じ入力で G3 と G4 を通して比べるのが次の一手です。着手するときはこの表の行を更新します。

次の6件は実装対象から外しました。外部 API や Claude Code の実際の挙動を測る必要があり、ローカル・キーなしで動かす方針と合わないためです。比較の参考として問いだけ残します。

| 候補 | 何を問うか |
| --- | --- |
| G9 `ctx-clear` | 古いツール結果から消す方式は、消す量がキャッシュ書き換えの費用に見合うか |
| G10 `ctx-compact-server` | API のサーバー側要約は、G2 の規則ベース要約より品質・トークン数で勝るか |
| G11 `focus-compact` | 焦点を指示した要約は、固定スロットの要約とどう違うか |
| G12 `reinject-set` | 要約に入れず常に残す台帳を、要約と分けて管理できるか |
| G13 `measure-usage` | 推定したトークン数は、API 応答の実測値とどれだけずれるか |
| G14 `cache-cost` | キャッシュの書き込み・読み出しを含めた費用はいくらか |

### 詳細と実測への入口

下記の2つの計測レポートは TOON を正規の記録とし、Markdown は既存の生成器から測り直さずに出力できます。旧 Markdown と JSON の原本も [互換レポート](https://github.com/myon-bioinformatics/TalkCompress/blob/cb9e6e41c0b2e69c146c5d4dd46f2a6b952cf16f/docs/tokenizer-compat.md) / [時制行列](https://github.com/myon-bioinformatics/TalkCompress/blob/cb9e6e41c0b2e69c146c5d4dd46f2a6b952cf16f/docs/tense-matrix.md)、[互換 JSON](https://github.com/myon-bioinformatics/TalkCompress/blob/cb9e6e41c0b2e69c146c5d4dd46f2a6b952cf16f/docs/tokenizer-compat.json) / [時制 JSON](https://github.com/myon-bioinformatics/TalkCompress/blob/cb9e6e41c0b2e69c146c5d4dd46f2a6b952cf16f/docs/tense_matrix_report.json) に固定保存されています。

```sh
python -S scripts/tokenizer_compat.py --render-report > /tmp/tokenizer-compat.md
python -S scripts/tense_matrix.py --render-report > /tmp/tense-matrix.md
```

| 知りたいこと | 読む場所 |
| --- | --- |
| 各層の担当・語彙ポリシー | [層の設計](docs/layers.md) |
| 共有台帳と LLM 同士の交渉 | [RulePeerCodec](RulePeerCodec/README.md)、[交渉の診断と実測](docs/rule-peer-codec-negotiation-feedback.md) |
| トークン・多言語短形の比較 | [tokenizer 間の互換レポート](docs/tokenizer-compat.toon)、[人称・時制行列](docs/tense_matrix_report.toon) |
| トークン数推定（`estimate_tokens`）の較正と限界 | [Unicode 推定器のレビュー](docs/unicode-estimate-review-20261104.md)（自然文向けの目安で、安全な上限ではない）、[不可視制御文字の扱い](docs/invisible-controls-comparison.md) |
| 保持項目と QA 評価の範囲 | [keep-check](shared/keep_check.py)、[QA fidelity](shared/qa_fidelity.py)、[採点の検証記録](#qa-fidelity-scoring-correction) |
| 文法・文型による省略と復元 | [文型表記の実験記録](docs/syntax-pattern-encoding.md)、[往復チェックの生成器](scripts/roundtrip.py)（`uv run python scripts/roundtrip.py --render-report`、[固定時点の記録](https://github.com/myon-bioinformatics/TalkCompress/blob/4ff60a9c0b67bacb47c9f571129bc41629698acf/docs/roundtrip-impact.md)） |
| 図の意味をテキストで往復する実験 | [SVG L3 の手順・実測・限界](docs/l3-run.md) |

Python 中心で、基本ランタイムの必須依存は現在ありません。テスト・実トークン計測・ライブ翻訳・描画・LLM 実測では用途別の追加ツールを使います。旧 NFD 文字列鍵の互換性維持・回復機能の拡充は、今後の研究要件に含めません。

### QA fidelity scoring correction

Historical validation dated 2026-10-30.

#### Historical measurements

[Original validation](https://github.com/myon-bioinformatics/TalkCompress/pull/43#issuecomment-6514000115)
used head `db035aa04fa0d2e7b47ab18878e44347fcfd735f`.
The unmodified scorer accepted substring matches, reasoning text and truncated
HTTP output. Its scores must not be interpreted as completed-answer fidelity.
The previously returned local correction ran 1646 tests successfully (1 xfailed),
and Qwen2.5 1.5B completed 29/29 requests with `finish_reason=stop`.
That correction reported 6/7 for each of prose, bullets and newline-only text.
Those are historical local-patch measurements, not fresh inference on this commit.

#### Incorporated correction

The original four-file patch was reused. Questions enumerate values by kind
without embedding expected identifiers. Calendar dates accept validated ISO,
slash-separated, Japanese and English full-month forms. Exact values use
boundaries; paths, URLs and supplied identifiers retain case sensitivity.
Reasoning blocks are excluded. Empty or reasoning-only answers raise errors.
The HTTP wrapper requires `finish_reason=stop`; length, null and other reasons
are errors, not incorrect answers. Arbitrary commands must themselves reject
incomplete generation: stdout alone cannot convey a model's finish reason.

Language labels such as `ES/DE/FR` no longer create path probes. This is a
limited explicit language-code heuristic (ES, DE, FR, EN, JA, PT, IT, ZH, KO).
Use an explicit `./` prefix for a real path consisting only of these codes.
Zero probes produce `status=not_applicable`, `score=null`, `total=0`, with no
model call. A scored zero remains `status=scored`, `score=0.0`.

#### Offline replay after correction

The [historical replay receipt](#qa-fidelity-replay-receipt) records offline rescoring of existing Qwen2.5 answers,
including the source answer-log SHA-256. No model was rerun. All surviving
questions are identical to the previous local-patch questions.

| Form | Previous local-patch score | Current offline replay |
| --- | --- | --- |
| Prose | 6/7 | 6/6 |
| Bullets | 6/7 | 6/6 |
| Newlines only | 6/7 | 6/6 |

The denominator changed because the spurious language-label path was removed;
this is not evidence of improved model capability. Samples s2, s3 and s4 now
have zero probes and are not applicable. Existing s1 results stay 4/4 in each
form. Historical empty-context and value-removal controls remain historical
0/4 results; no new inference is claimed here. This metric tests retrieval of
protected values, not general meaning, negation, conditions or answer precision.

#### Review and verification

Regression tests cover longer identifiers, numeric boundaries, case-sensitive
paths/URLs, equivalent and invalid dates, think blocks, incomplete HTTP responses,
answer leakage through questions, language labels and zero-probe behavior.
Independent review found additional numeric/case/URL boundary issues, which were
fixed; re-review ran 28 relevant tests successfully and found no blocking issue.
Full pytest and GitHub Actions results are recorded on the PR for the final head.

The original six fixed G1 inputs are retained byte-for-byte under
[`tests/fixtures/g1_bullets/`](tests/fixtures/g1_bullets/); the historical
replay and its provenance are unchanged.

#### QA fidelity replay receipt

Original [validation prose](https://github.com/myon-bioinformatics/TalkCompress/blob/ab2447f3f9469b6dd1c099715cd968f9e1faf2eb/docs/qa-fidelity-validation.md) and [JSON replay](https://github.com/myon-bioinformatics/TalkCompress/blob/ab2447f3f9469b6dd1c099715cd968f9e1faf2eb/docs/qa-fidelity-replay.json), frozen by SHA-256 in the existing fleet test.

~~~toon
method: Offline rescoring of previously recorded Qwen2.5 answers; no new inference
original_head: db035aa04fa0d2e7b47ab18878e44347fcfd735f
answer_log_sha256: ffb611209ab283993bdedcb4dc93dceb13b5142100767cde6c686e14a5517ed0
results[18]{sample,form,hits,total,status}:
  s1_en_notes,prose,4,4,scored
  s2_readme_intro,prose,0,0,not_applicable
  s3_layer_e_principle,prose,0,0,not_applicable
  s4_issue40_ja_goal,prose,0,0,not_applicable
  s5_todo_rule_peer_codec,prose,1,1,scored
  s6_en_chat,prose,1,1,scored
  s1_en_notes,bullet,4,4,scored
  s2_readme_intro,bullet,0,0,not_applicable
  s3_layer_e_principle,bullet,0,0,not_applicable
  s4_issue40_ja_goal,bullet,0,0,not_applicable
  s5_todo_rule_peer_codec,bullet,1,1,scored
  s6_en_chat,bullet,1,1,scored
  s1_en_notes,no_dash,4,4,scored
  s2_readme_intro,no_dash,0,0,not_applicable
  s3_layer_e_principle,no_dash,0,0,not_applicable
  s4_issue40_ja_goal,no_dash,0,0,not_applicable
  s5_todo_rule_peer_codec,no_dash,1,1,scored
  s6_en_chat,no_dash,1,1,scored
~~~

## 圧縮の4層

| 層 | 読める相手 | ねらい |
| --- | --- | --- |
| 1 | 機械同士 | 共有ルール台帳でスラング的に短縮（鍵付き封筒は任意）。人間非可読でよい |
| 2 | 機械 + 高度な人間 | 文単位で言語が切り替わる多言語（LTR優先） |
| 3 | 人間同士のギリギリ | スラング・略語・絵文字・「以降こう書く」型の規約 |
| 4 | 文内多言語・文法最小 | 1語/1字の高密度、接続詞的つなぎ、予測候補が少ない表現 |

層4の方針メモ:

- 中国語偏重は避ける。最短・予測負担が軽い表現を優先
- 日本語の短い表現や助数詞（匹・個など）は有用なら採用
- whatever / hereafter 系の「ほぼ1語」化も積極採用
- 性別名詞の重い体系は避け、中性寄りでコストを下げる
- 数字は `0-9`、必要なら `0-F`（16進、`--hex-nums`）。数学記法も可
- 層3（C）が FILLER 除去・UNIQUE_COMPACT・I'll・スペル数字・合意台帳 lex。層4（E）は一意読み（長い形）・語源寄せ（comm/cfg/doc 等；ℹ️ は C emoji）・文法最小（`shared/lex_policy.py`）。D は **DensityFacadeRoute**（横断オーケストレーション + density 指標ファサード）。 A RulePeerCodec / D DensityFacadeRoute / E MorphoGrammarMinimal は別物（単独「Zip」は使わない）。F は当面なし

## サブプロジェクト（A–E）

| ID | 名前 | 主な担当 |
| --- | --- | --- |
| A | [RulePeerCodec](RulePeerCodec/) | 層1 — 共有ルール台帳＋任意の鍵付き封筒 |
| B | [SentenceCalibratedMosaic](SentenceCalibratedMosaic/) | 層2 — 文単位モザイク + 翻訳トークン最短（Romance/Germanic/Greek + JA/ZH）+ 最終トークン削減（複合形/ZH・ES/FR 時制・zh\|de） |
| C | [ShorthandSessionEdge](ShorthandSessionEdge/) | 層3 — スラング・略語・絵文字・規約・FILLER・UNIQUE_COMPACT・I'll・スペル数字・**合意台帳** |
| D | [DensityFacadeRoute](DensityFacadeRoute/) | 横断 — 入出力・層切替・共通CLI + **density** 指標ファサード（台帳は持たない; RulePeerCodec/MorphoGrammarMinimal とは別） |
| E | [MorphoGrammarMinimal](MorphoGrammarMinimal/) | 層4 — 文内多言語・文法最小・語源寄せ・冠詞・助数詞（ℹ️ は C；フィラー除去は既定オフ） |
| — | [TokenCostHeuristic](TokenCostHeuristic/)（新設） | 共有トークン推定器 `estimate_tokens`（o200k 校正表 `fixtures/o200k_calib.json`）。全ユニットがここから import |

## 🎞️ ブラウザ証跡

![利用ガイドの ▶️ 実行 — 📊 層ごとの縮み（C 0.46・C→E 0.44）と 🎯 予算 40 文字で 100→44 文字・21→13 トークン（PC 1280×800 px・スマホ 392×848 px）](docs/evidence/browser.gif)

🗓️ 2026-12-01 · 🧭 Chromium 157 · 🐧 Linux · 受領 [`docs/evidence/browser.json`](docs/evidence/browser.json)

| 🧪 テスト | ✅ | ⛔ | 📝 |
| --- | ---: | ---: | --- |
| `tests/test_svg_render.py` · `test_svg_figure.py` · `test_asr_normalize.py` | 91 | 1 | ⛔ は tiktoken の語彙取得（ネットワーク）で、ブラウザとは無関係 |
| 🎞️ 証跡 GIF | 2 | 0 | 📘 CI と同じに組んだ利用ガイド |

🧭 CI の `browser` ジョブ（Python 3.15・Chromium・Noto CJK）がこの 2 ファイルを実行します。`TALKCOMPRESS_REQUIRE_BROWSER=1` なのでブラウザが無ければ skip ではなく失敗になります。手元は `uv sync --locked --only-group browser --python 3.15` → `python -m playwright install --only-shell chromium`。

🔁 撮り直し:

```sh
uvx --from git+https://github.com/myon-bioinformatics/BrowserTestKit evidence-gif docs/evidence/browser.gif --guide --max-bytes 640K --force   # 🧾 plan: browser.json
```

## 開発・CI

- Python は `uv` 管理（`uv.lock` をコミット）。`uv sync` のあと `uv run pytest`。
- 🐍 Python 3.12 以降。CI の pytest は Python 3.15 で実行し、Python 3.12 は代表的な圧縮 CLI の出力を同じコミットの 3.15 の結果と SHA-256 で比較します。
- 変更パスを確認できる PR では、CI 設定の検証テストや SVG テストを対象に絞ります。main への push、未登録のパス、差分を確認できなかった場合は全体を実行します。
- CI は Aoi 寄り: `setup-uv`（Python もここで用意。`actions/setup-python` は使わない）、pytest の JUnit を `build/test-results/`、親リポの reusable junit-identity。
- A–E の親は本リポ。真親 myon-bioinformatics への child 登録はしない。[docs/subprojects.md](docs/subprojects.md)

## 使い方

### 共有元がないJSONの自己完結パケット

```sh
python -S talkcompress.py pack-json --mode encode --input evidence.json --output evidence.packet.json --require-zlib-saving
python -S talkcompress.py pack-json --mode decode --input evidence.packet.json --output restored.json
```

`pack-json` は既存JSON語彙辞書を文書単位で共有し、辞書・ヘッダー・SHA-256・エスケープを
すべて含む自己完結パケットを比較する。元UTF-8より厳密に小さい場合だけファイルを作る。
`--require-zlib-saving` は標準zlib比較でも厳密に小さくなることを追加条件とする。
結果はJSONの標準出力（`verified_packet` / `no_saving` / `over_limit`）。上限256 KiB。
原文の空白・改行・重複キー・Unicodeエスケープは保持。復元側はパケット単独でSHA-256と容量を検証する。
既存のsnapshotやgrammarとは別の自己完結形式であり、LLM理解・実トークン・GitHub ZIP容量の削減を保証しない。
このモードは同じ固定SHAの `talkcompress.py`、`RulePeerCodec/snapshot_delta.py`、
`RulePeerCodec/json_lexicon.py`、`RulePeerCodec/json_packet.py` の4ファイルのみで動作する。
原文が小さい/既に圧縮しやすい場合は無理に圧縮しない。


横断利用の公開入口はルートの `talkcompress.py`。自然言語の処理は `text`、
バイト完全復元の処理は `snapshot` / `grammar`、評価は `session` / `experiment` / `compare` に分ける。
内部実装は各層と既存実験モジュールの責務のまま。

```sh
python -S talkcompress.py --help
python -S talkcompress.py snapshot --mode encode --base before.json --input after.json --output packet.json
python -S talkcompress.py snapshot --mode decode --base before.json --input packet.json --output restored.json
python -S talkcompress.py text --layer C --text "as soon as possible"
uv run --locked python talkcompress.py session --input before.json --input after.json --tokenizer all
```

Pythonからは `import talkcompress` で、`make_update` / `apply_update`、
`encode_grammar` / `decode_grammar`、`json_dictionary_candidates`、
`measure_snapshot_session` / `measure_snapshot_matrix`、
`estimate_tokens` / `load_counter` を明示的に呼べる。
`estimate_tokens` は推定専用であり実測に置き換えない。

複数世代の正確な復元は同じ snapshot 実装の `replay_updates(packets, expected_sha256, base=None)` を使う。
呼出側が独立に信頼できる順序付き SHA-256 一覧を渡す（最大128件、各原文256 KiB）。
全パケットを既存 `apply_update` で検証し、欠落・余剰・異なる内容・誤った基準を拒否して最終状態だけ返す。
途中に完全版があっても先行パケットを黙って飛ばさない。基準・チェックポイントの選択、実行ID・来歴・保存は呼出側の責務。
同一内容の履歴の並び替えや真正性は SHA 一覧だけでは判定できない。
新しい履歴専用コーデックや台帳は設けない。
`snapshot` の既定UTF-8モードのみ、同じ固定SHAの `talkcompress.py` と
`RulePeerCodec/snapshot_delta.py` の2ファイルで実行可能。
他の機能は担当モジュール・辞書・任意の実tokenizer等も必要。
横断のCLI呼び出しは固定SHAのチェックアウトを使用し、
ルートファイル単体をコピーして全機能が動くとはみなさない。


自然言語層の内部ファサードは `DensityFacadeRoute`（公開CLIの `text` が委譲する）。 Zip 系は **RulePeerCodec (A)** / **DensityFacadeRoute (D)** / **MorphoGrammarMinimal (E)** をフルネームで区別。 各層の詳細はサブディレクトリの README を参照。固定入力は [tests/fixtures/](tests/fixtures/) に集約し、検証は既存 CI で実行する。

```bash
uv sync
uv run python talkcompress.py text --layer C --text "as soon as possible"
uv run python talkcompress.py text --layer A --key 'shared' --text "hello bots"
# A 共有ルール台帳（鍵なしでも可。頻出フレーズが r1… に育つ）
uv run python RulePeerCodec/rule_peer_codec.py rule-sim --state /tmp/book.toon --threshold 3 --text $'ready and waiting\nready and waiting\nready and waiting\nready and waiting'
uv run python talkcompress.py text --layer A --rule-state /tmp/book.toon --text "ready and waiting"
uv run python talkcompress.py text --layer E --stats --text "私は ready and waiting"

# パイプライン（層を順に適用）
uv run python talkcompress.py text --pipeline C,E --text "um thank you for your information"

# 予算: 既定 C,E を繰り返し、len<=N 文字か縮小停止まで。最短結果を返す
uv run python talkcompress.py text --budget 40 --stats --text "um thank you for your information please"

# ヒューリスティック自動選択（B/C/E。鍵付きで --auto-machine なら末尾に A）
uv run python talkcompress.py text --auto --text "Hello. こんにちは。Thanks for your information."

# 役割別層（JSONL）。identity/skip は無変更。マルチ段は user=C+E
uv run python talkcompress.py text --jsonl --role-layers 'user=C,assistant=E,system=identity' \
  --file tests/fixtures/sample_chat.jsonl

# 変換トレース（stderr JSON）
uv run python talkcompress.py text --pipeline C,E --trace --text "um thank you"

# 層の密度比較（JSON Lines）
uv run python talkcompress.py text --compare --text "I have 3 animals and 2 people"

# ファイル入出力 / RulePeerCodec AAD・鍵ファイル
uv run python talkcompress.py text --layer C --file in.txt --out out.txt
uv run python talkcompress.py text --layer A --key-file ./key.txt --aad chat --file plain.txt --out env.txt

# 語彙ポリシー上書き（プロセス内） / MorphoGrammarMinimal 16進・expand
uv run python talkcompress.py text --layer E --lex-policy policy.toon --text "..."
uv run python MorphoGrammarMinimal/morpho_grammar_minimal.py --mode expand --text "3匹"
uv run python MorphoGrammarMinimal/morpho_grammar_minimal.py --hex-nums --text "retry 255 times"

# ShorthandSessionEdge 語彙エクスポート / hereafter 提案
uv run python ShorthandSessionEdge/shorthand_session_edge.py compress --text "..." --export-lexicon out.toon
uv run python ShorthandSessionEdge/shorthand_session_edge.py suggest --text "continuous integration ... continuous integration"

# SentenceCalibratedMosaic 段落保持 / RulePeerCodec 複数フレーム
uv run python SentenceCalibratedMosaic/sentence_calibrated_mosaic.py compress --preserve-newlines --text $'Hello.\n\nこんにちは。'
uv run python RulePeerCodec/rule_peer_codec.py encode --key k --frames --text $'line1\nline2'

uv run pytest -q
```

### `--auto` の目安

| 入力の傾向 | 選ばれやすい層 |
| --- | --- |
| ASCII スラング・略語寄り | `C` → 必要なら `E` |
| 複数スクリプト / 多文の混在 | `B` → 必要なら `E` |
| 短い / CJK 密度高め | `E` |
| `--auto-machine` + 鍵あり | 末尾に `A`（暗号化は明示時のみ） |


### Round-3 追加

```bash
# スライディング窓（JSONL）: 圧縮後に末尾 N 件。--keep-system で system は落とさない
# --window と --budget 併用時: 先に行ごと圧縮 → window → さらに古い行から budget（合計文字数）まで削除
uv run python talkcompress.py text --pipeline C,E --jsonl --window 3 --keep-system \
  --file tests/fixtures/window_chat.jsonl

# 名前付きプロファイル（CLI が上書き）。profiles/mcp-short.toon など
uv run python talkcompress.py text --profile mcp-short --text "um thank you for your information"
uv run python talkcompress.py text --profile chat-mosaic --text "Hello. こんにちは。"

# 品質ゲート（既定は非厳格）。shrink 不足で終了コード 1。--allow-weak で警告のみ
uv run python talkcompress.py text --layer C --min-ratio 0.5 --text "xyzzy" || true

# ドメインパック / 保護スパン（[[keep:...]] はラッパ除去・中身そのまま）
uv run python talkcompress.py text --layer C --pack mcp --pack dev --text "model context protocol"
uv run python talkcompress.py text --layer E --text '[[keep:thank you for your information]] please'

# RulePeerCodec 鍵指紋（鍵自体は出さない） / encode dry-run
uv run python talkcompress.py text --fingerprint-key --key 'shared'
uv run python RulePeerCodec/rule_peer_codec.py fingerprint --key 'shared'
uv run python RulePeerCodec/rule_peer_codec.py encode --key k --dry-run --stats --text hello

# 語彙ポリシー差分
uv run python shared/lex_policy.py --diff other_policy.toon
```

### Round-4 追加

```bash
# A: RuleBook の export / import / threshold / 複数ピア交渉マージ
uv run python RulePeerCodec/rule_peer_codec.py rule-export --state book.toon --export /tmp/rules.toon
uv run python RulePeerCodec/rule_peer_codec.py rule-import --state book.toon --import /tmp/peer.toon
uv run python RulePeerCodec/rule_peer_codec.py rule-threshold --state book.toon --threshold 2
uv run python RulePeerCodec/rule_peer_codec.py rule-negotiate --state book.toon --import /tmp/p1.toon --peer /tmp/p2.toon

# B: 翻訳トークン最短をハブ経由（D は配線のみ）
uv run python talkcompress.py text --layer B --translate-min --text "Good morning. See you later."

# 最終トークン削減（複合形/ZH densifier・ES/FR 短時制・zh|de；--auto でも末尾に付く）
uv run python talkcompress.py text --pipeline C,E --final-token \
  --text "I will go to the train station as soon as possible."

# C: 台帳（左右・前後・接続詞英語短形）/ chat パック
uv run python ShorthandSessionEdge/shorthand_session_edge.py compress --text "check left and right" --pack chat

# E: 助数詞（台・棟・杯…）・e.g./i.e.・スマート引用符の冠詞保持
uv run python MorphoGrammarMinimal/morpho_grammar_minimal.py --text "I have 3 cars for example"
```

### RulePeerCodec RuleBook（A）

送受信が同じ JSON 台帳をロードし、宣言（`rule: long => short`）や反復観察で短いトークンを育てます。暗号封筒は `--key` があるときだけ巻きます。詳細は [RulePeerCodec/README.md](RulePeerCodec/README.md)。

```bash
uv run python RulePeerCodec/rule_peer_codec.py rule-declare --state book.toon --long 'status update complete' --short r1
uv run python RulePeerCodec/rule_peer_codec.py rule-observe --state book.toon --text 'status update complete please'
uv run python RulePeerCodec/rule_peer_codec.py rule-encode --state book.toon --text 'status update complete'
```

## Focused test discovery

See [standard-library discovery commands](docs/unittest-discovery.md) for
validated `python -S -m unittest discover` recipes, filename/name filtering,
and the boundary with the full pytest suite.

[Formal verification](docs/formal-verification.md) covers the character-budget
controller's iteration bound and shortest observed result, with Lean proofs and
tests of the actual Python controller. Semantic fidelity is evaluated separately.

## ライセンス

MIT

### Exact numeric rows (coordinates, arrays, measurements)

`pack_numeric_rows(rows, columns=3)` / `unpack_numeric_rows(packet)`
encode bounded finite IEEE-754 binary64 rows (TNR1, big endian, explicit
row and column counts). The 12-byte header is followed by eight bytes per
value. Signed zero and exact floating-point bits are preserved; nonfinite
values and integers that would be rounded are rejected. The caller owns
row IDs, axis order, units, missingness and source identity. For persistence
use CCCC's verified binary cache/deflate rather than a second compressor.
TNR1 alone is not an integrity/authentication envelope. Measure actual
size against source text and compressed source text before claiming savings.

```python
from talkcompress import pack_numeric_rows, unpack_numeric_rows
packet = pack_numeric_rows([[1., 2., 3.], [-0., 5., 6.]], columns=3)
assert unpack_numeric_rows(packet) == (3, [[1., 2., 3.], [-0., 5., 6.]])
```

For explicitly quantized grid indices, `pack_integer_rows` /
`unpack_integer_rows` preserve signed integer values exactly in TNI1.
A 13-byte header stores dimensions and the smallest common signed width
(1/2/4/8 bytes per value). The numerical owner (PythDRagoras) chooses
the origin, basis, resolution and error tolerance; TalkCompress neither
quantizes nor silently drops original binary64 coordinates. CCCC verifies
and compresses the resulting bytes. No claim about post-DEFLATE savings.

Explicit bit-packed integers use the same API: `pack_integer_rows(rows, columns=..., bits=6, signed=False)` stores values 0..63 in TNB1. Widths of 1..64 bits are supported, including 3/4/5/6/7/12 bits, with signed two's-complement or unsigned values. Row shape, width, signedness and zero terminal padding are validated; no floats are quantized, no bit width is guessed when `bits` is explicit, and the default TNI1 byte-aligned path remains unchanged. The 14-byte header is included in any size comparison; actual compressed/UTF-8/token size is not guaranteed smaller. CCCC stores or spells these bytes unchanged; SSIS keeps SQS1 for sequence semantics.


### Exact finite modular-power coefficient candidates

`pack_modular_power_rows(rows, columns=..., exponent_first=11, exponent_count=10)`
recognizes only rectangular signed-int64 matrices whose every column is
`b**e mod 2**64` (signed two's-complement), for byte b in 0..255 and the
explicit consecutive exponents e in 1..64. The existing one-row unsigned 8-bit
TNB1 packet stores the recognized seeds; `unpack_modular_power_rows(packet,
exponent_first=..., exponent_count=...)` reconstructs the exact matrix.
A valid matrix outside the family returns None; invalid inputs raise
ValueError. Equivalent columns select the lowest seed, so the matrix is
lossless, not necessarily the seed text.

The caller binds the exponent metadata, expanded shape, byte order and
independent matrix digest and compares complete measured storage against
identity TNI1/TNB1 with CCCC. The 14-byte TNB1 header, receipt and storage
overhead count. No generic compression ratio, training, guessed coefficients,
or source recovery is claimed. This separate exact candidate does not alter
the same-count contract of `select_integer_transform`. No new wire format.

### Exact cyclic rotation / phase-row regeneration

`pack_rotation_rows(rows, columns=..., permutation=..., modulus=None,
phases=None, measure=None)` selects an ordinary signed TNI1/TNB1 row packet
or an exact first-row seed of the same existing format. In row `t+1`, source
column `j` moves to destination `permutation[j]`. With an explicit modulus
`m` and phase list, all values are exact integer phase **indices** in
`0..m-1`, and destination `i` receives the permuted index plus `phases[i]`
modulo `m`. That is Aoi's monomial generator orientation; TalkCompress
consumes a declared generator, not a second group composition algorithm.
Real or complex floating projections are not accepted or quantized.

The selected pair is `packet` and canonical JSON `receipt` (separate, no new
binary wire format). The receipt binds original canonical signed TNI1 SHA-256,
expanded row/column count, exact generator and packet SHA-256. Decode uses
`unpack_rotation_rows(packet, receipt)` to return the original canonical
TNI1 bytes. Shape, packet/receipt bounds, generator domain and both digests
are checked before accepting the result. The receipt's authenticity must be
supplied by the caller. Existing integer packet readers remain unchanged.

```python
from talkcompress import pack_integer_rows, pack_rotation_rows, unpack_rotation_rows
rows = [[1, 2, 3], [3, 1, 2], [2, 3, 1]] * 1000
result = pack_rotation_rows(rows, columns=3, permutation=[1, 2, 0])
selected = result['selected']
assert unpack_rotation_rows(selected['packet'], selected['receipt']) == pack_integer_rows(rows, columns=3)
```

Cost is complete packet plus receipt bytes by default, or the existing CCCC
`measure_binary_cache` callback with its verified storage costs. The ordinary
identity representations are always measured. An unsupported generator
family and equal or worse complete cost retain identity; malformed input fails.
`identity_total_bytes`, `saving_vs_identity`, `raw_complete_smaller_than_source`
and individual candidate costs separate this comparison from unframed raw
bytes. A reversible permutation is not itself a compressor, and the envelope
can make a small matrix larger even when the rotation candidate beats the
complete identity representation. No guarantee for arbitrary sequences.

Synthetic actual integration (Aoi `6240610bf3739fd72a686dae52117217c0fb0ebf`
[`complex_monomial_compose`](https://github.com/myon-bioinformatics/Aoi/blob/6240610bf3739fd72a686dae52117217c0fb0ebf/grouplib/cyclotomic.py),
CCCC `eafdd03fe5e9f2a21ccbacd4c9e4d39fcef34072`
[`measure_binary_cache`](https://github.com/myon-bioinformatics/CaChereCyCle/blob/eafdd03fe5e9f2a21ccbacd4c9e4d39fcef34072/cccc.py),
verified locked source SHA-256 `39180474b70981cbe960c972029a3914711ced78a77a35501861717ebdfcc3f5`):

| rows × columns / m | canonical raw B | selected raw pair B | complete CCCC identity B | selected complete CCCC B | local CCCC selection s |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3 × 3 / 7 | 22 | 333 | 414 | 414 (identity) | 0.0019 |
| 100 × 3 / 7 | 313 | 335 | 456 | 417 (rotation) | 0.0025 |
| 10,000 × 3 / 7 | 30,013 | 337 | 533 | 419 (rotation) | 0.0931 |
| 10,000 × 16 / 11 | 160,013 | 407 | 2,144 | 489 (rotation) | 0.4016 |
| random 10,000 × 16 | 640,013 | — | 640,614 | 640,614 (identity) | — |

All complete CCCC candidates include the receipt and verification, and every
selected pair reproduced the original TNI1 byte-for-byte. These are one local
measurement, not a general speedup or a token count. The following reproduces
the finite-family cases using the two existing providers in explicit local
checkouts (no runtime dependency added to TalkCompress):

```python
from grouplib.cyclotomic import complex_monomial_compose
from cacherecycle import measure_binary_cache
from talkcompress import pack_integer_rows, pack_rotation_rows, unpack_rotation_rows
from hashlib import sha256
for n, c, m in ((3, 3, 7), (100, 3, 7), (10000, 3, 7), (10000, 16, 11)):
    p = tuple(range(1, c)) + (0,)
    h = tuple((3*i+1) % m for i in range(c))
    generator = {'perm': p, 'phases': h}
    state = {'perm': tuple(range(c)), 'phases': tuple(i % m for i in range(c))}
    rows = []
    for _ in range(n):
        rows.append(list(state['phases']))
        state = complex_monomial_compose(m, generator, state)
    result = pack_rotation_rows(rows, columns=c, permutation=p, modulus=m, phases=h,
                                measure=measure_binary_cache)
    selected = result['selected']
    original = pack_integer_rows(rows, columns=c)
    assert unpack_rotation_rows(selected['packet'], selected['receipt']) == original
    print(n, c, len(original), result['identity_total_bytes'], selected['total_bytes'], sha256(original).hexdigest())
```

Canonical source SHA-256, in table order (random seeded Python `random.Random(231231)`,
independent `randrange(-(1<<31), 1<<31)` for each cell):

```text
5993581af5d2f29ad572869b83fc6d593c57f6637639afab6abd0972843155f7
05bd5f6582680d9bbb801d9e4f19eeb55a50c3f4bd8db56d4f8318af6a9e4568
9bde8f1413f23671c3d0940af04b8625940ca065e3a127b7710cff8b18b41d43
5c78dd8a823ea83121f2e8064528a86e53e56a3c5c1be59fba3e8dbf18f2a4d2
baaf1439b9f11d815658048b816a67ced7b2731b4b5eb85c868652e863f898d3
```

### Exact residuals for near-rotation predictors

`pack_predictive_rows(source, predictor=..., permutation=..., measure=...)`
selects the existing exact rotation/identity representation or an explicit
predictor with dense or sparse signed integer differences. `source` is a
canonical signed TNI1 packet; `predictor` is an existing one-row integer
packet. The same declared source→destination permutation and optional
modulus/destination phase indices are consumed. Signed overflow makes the
residual candidate unavailable rather than truncating the difference.

For finite TNR1 binary64 values, `pack_predictive_rows(source, predictor=table,
phase_stride=k, measure=...)` takes a stored TNR1 phase table (at most 4096
scalar values). Row `t` uses table row `(k*t) % period`; `k=0` is the identity
phase, including a period-one table. The codec stores bitwise XOR residuals
in existing unsigned TNB1, including signed zero and one-ULP differences.
The decoder **does not** call sin, cos, infer a matrix or round a float. The
serialized predictor is charged as storage; nonfinite source/predictor or
restored values are rejected by the original finite TNR1 contract.

Both modes compare dense and strictly sorted sparse residual TNB1 plus
predictor and canonical digest-bound receipt against the complete ordinary
baseline. The exact integer rotation code remains an independent candidate.
No new binary packet format, compressor, group operation or dependency is
introduced. Identity/existing baseline wins ties and random/no-saving cases.
`unpack_predictive_rows(selected['parts'], selected['receipt'])` restores
exact source packet bytes (not merely approximately equal coordinates).

```python
from talkcompress import pack_integer_rows, pack_predictive_rows, unpack_predictive_rows
rows = [[1, 2, 3], [3, 1, 2], [2, 3, 1]] * 1000
rows = [row.copy() for row in rows]
rows[100][1] += 1
source = pack_integer_rows(rows, columns=3)
seed = pack_integer_rows([[1, 2, 3]], columns=3)
result = pack_predictive_rows(source, predictor=seed, permutation=[1, 2, 0])
selected = result['selected']
assert unpack_predictive_rows(selected['parts'], selected['receipt']) == source
```

Actual CCCC complete-storage measurements, same verified `measure_binary_cache`
provider and synthetic-only inputs as above. Integer seed entries were sampled
with `random.Random(231231)` in `[-32768,32767]`, rotated one position per
row, and a declared proportion of noninitial cells changed by ±1 or ±2.
Float tables are exact finite `(cos θ, -sin θ, sin θ, cos θ)` binary64 rows,
serialized once, with θ = `math.tau * k / period`; selected cells use
`math.nextafter(value, ±math.inf)`. Random controls replace cells completely.
All source bytes including signed zero and SHA-256 were checked after restore.
No assumption of cross-platform equality of the originally generated trig
values: the exact table is transmitted, not recomputed on restore.

| Synthetic case | raw source B | complete CCCC baseline B | complete selected B | local selection s |
| --- | ---: | ---: | ---: | ---: |
| 100 × 8 integer, 9 corrections | 1,613 | 502 | 502 (identity) | 0.0111 |
| 10,000 × 16 integer, 126 corrections | 320,013 | 2,478 | 1,237 (sparse) | 0.7940 |
| 10,000 × 16 integer, 8,064 corrections | 320,013 | 27,633 | 13,590 (dense) | 0.7517 |
| 10,000 × 16 random integer | 320,013 | 320,514 | 320,514 (identity) | 1.2461 |
| 100 × 4 float, 1 correction | 3,212 | 657 | 657 (identity) | 0.0050 |
| 10,000 × 4 float, 43 corrections | 320,012 | 3,106 | 1,516 (sparse) | 0.1847 |
| 10,000 × 4 float, 1,979 corrections | 320,012 | 9,951 | 6,438 (dense) | 0.1906 |
| 10,000 × 4 float, all 40,000 one-ULP corrections | 320,012 | 26,446 | 20,717 (dense) | 0.4338 |
| 10,000 × 4 random float | 320,012 | 305,586 | 305,586 (identity) | 0.4462 |

For reproduction, use the same explicit CCCC checkout above, seed one RNG
as `random.Random(231231)` and retain its state across table rows in order.
Integer case correction probabilities are `.01`, `.001`, `.05`, then the
random control; rotate seed values one column right per row, leave first row
unchanged, perturb in row-major order with `rng.choice([-2,-1,1,2])`.
For the random control use `rng.randrange(-32768,32768)` on each noninitial
cell. Float periods are 16, 64, 64, 64, 64; probabilities `.01`, `.001`,
`.05`, all cells, then random `rng.uniform(-1,1)`. For each corrected float
choose `math.inf if rng.randrange(2) else -math.inf` as `nextafter` target.
Feed canonical packets to `pack_predictive_rows` with `measure=measure_binary_cache`,
explicit integer right permutation or `phase_stride=1`. The measured source
SHA-256 values in table order were:

```text
d1479acd2ec511d4e75b078cef3d166ade91286e0744b46b86bed184d9b60a2b
881c866c064caccd5f9529e81e1f11d083e0bf94a23ee666ba8bb6379a2d892b
4d51674fbaad91cf872d7269b7e28319697206668c3a1c0763338a35c0b34a5d
381be597c0ffa6dfe505355a8c4c9c27f8a7adf183b9369060175be9cdfd4f5e
fd7278fdee10e4b81b36843ad8632546ca5f1844b9683a15f2e8c8502d646cc3
0a80a9e23997abb30859e7cd714a463d3585fd5fb79a1d4cec65fe736f03e7d1
204321cf2f2aee8d8c99415472c57f5b11730784fbcc3eebaf47a28ec482c46e
06baa07f4b1f9edfbc36c486379da0ad6eacd392ba23d5078db1387272f54dbe
1d8de807222b889e54a967700e7b7d0914c6704739468730baee5ad0992e9fe7
```

These are measured complete CCCC sizes, not raw packet savings or general
speedup guarantees. Regression tests cover every `n=1..16` and `k=0..n−1`
(136 cases each for integer residues and binary64 predictors), malformed
residual shape/sparse indices/digests and checked overflow. The local benchmark
uses the exact stored table to restore bitwise, while the regression can
regenerate synthetic tables independently on each supported Python platform.

### Direct interval restoration from the same numerical packets

`unpack_rotation_rows_range(packet, receipt, start=..., stop=...)` and
`unpack_predictive_rows_range(parts, receipt, start=..., stop=...)` are
additional restore exits over the **same** existing packets/receipts. They
return a canonical TNI1/TNR1 packet for the original row interval
`[start, stop)` (zero-based, no implicit wrapping or orientation change).
Omitted `stop` means the declared source end; empty intervals are valid.
The result includes `start`, `stop`, `source_rows`, `columns`,
`slice_sha256`, `source_sha256`, `encoded_sha256_verified`, and
`source_sha256_verified`. No new stored format or per-range duplicate is
required.

```python
from talkcompress import pack_rotation_rows, unpack_rotation_rows_range, pack_integer_rows
rows = [[1, 2, 3], [3, 1, 2], [2, 3, 1]] * 1000
chosen = pack_rotation_rows(rows, columns=3, permutation=[1, 2, 0])['selected']
result = unpack_rotation_rows_range(chosen['packet'], chosen['receipt'], start=2997)
assert result['packet'] == pack_integer_rows(rows[2997:], columns=3)
assert result['encoded_sha256_verified'] and not result['source_sha256_verified']
```

The whole encoded packet/part SHA-256 and bounded receipt/encoded shape are
checked. The receipt must be independently trusted: a digest supplied by an
untrusted caller is not authentication. Partial access validates selected
source values, not unselected expanded values or the declared whole-source
hash. Use `verify_source=True` to explicitly restore and verify the entire
source first, then select its interval; a request for the complete range
always verifies the source hash regardless of this option. In canonical
TNI1 a subset may use a smaller signed width; its SHA is for the canonical
subset packet, not a claim about the SHA of a raw substring of the full
packet. TNR1 preserves finite IEEE bits including signed zero.

TNI1/TNR1 use fixed-width offsets; TNB1 seeks its first selected bit.
For a declared rotation, the preceding column cycle and whole-cycle phase
sum jump directly to the requested first row, then generate only the selected
interval. Serialized binary64 predictors index the exact table by stride;
dense residuals seek directly, sparse residuals stream all encoded pairs to
check canonical indices/domain but don't expand the whole timeline. No group
composition engine, inverse orientation guess, float recomputation or second
parser is introduced. The existing full APIs use the same validation.

Synthetic local measurement: 100,000 rows × 4, select the final 8 rows. Direct
range source SHA is unverified (encoded SHA and subset SHA are checked); full
and `verify_source=True` both verify the source SHA. `time.perf_counter` best
of 3, Python `tracemalloc` peak added allocations measured separately, input
packets already in memory. Values are not whole-process RAM or general speed
claims.

| representation | source bytes | full restore s / peak B | 8-row direct s / peak B | 8-row with full verify s / peak B |
| --- | ---: | ---: | ---: | ---: |
| exact integer rotation | 1,600,013 | .13535 / 6,499,066 | .000062 / 4,114 | .12683 / 6,500,612 |
| binary64 dense residual | 3,200,012 | .42844 / 6,599,633 | .00203 / 24,613 | .48707 / 6,601,494 |
| binary64 sparse residual | 3,200,012 | .25447 / 6,600,046 | .000238 / 24,666 | .25816 / 6,601,908 |

The integer source starts `[7,-9,23,65535]` and moves right by one column.
The float source uses a serialized 64-phase `(cos θ,-sin θ,sin θ,cos θ)`
TNR1 table with stride 1; every 997th row changes column `t % 4` by
`nextafter(x, +∞)`. Densely stored and sparse XOR corrections use identical
source bytes. Exact source SHA-256:

```text
5c1064359a15a5afd7df2e13405fdd59b3c15e54d90d02d1f2e450882ac600aa
6a5e957bccaf484b4782fc362fe7a4a806e082310d618461130bc6d44e4934d9
```

Actual CCCC `BinaryCache.restore_verified` (`09ef2d6359ee1f3f3c7cfd4f2278d36450624d45`)
reads and inflates **whole encoded parts** first; CCZ+range measurements
include that work and stored/decoded digest verification. They are not
random byte access inside CCZ/TAR. No TAR access performance is claimed.

| representation | CCZ bytes (whole parts) | decoded part bytes | CCZ read s | CCZ + direct range s / peak B |
| --- | ---: | ---: | ---: | ---: |
| exact seed | 109 | 29 | .000047 | .000166 / 1,054,918 |
| dense residual | 3,794 | 2,652,074 | .00872 | .01019 / 3,124,144 |
| sparse residual | 1,362 | 3,413 | .000063 | .000560 / 1,058,125 |

### Measured selection of reversible integer transforms

`select_integer_transform(values, transforms=..., measure=..., receipt_for=...)`
compares identity and up to eight caller-supplied (forward, inverse) pairs
on one-dimensional signed-64-bit integer sequences. Both existing TNI1 and
minimum signed-width TNB1 packets are considered. Every encoded packet is
decoded and inverse-transformed before measurement. A mathematically
reversible transform whose coefficients exceed signed 64-bit storage is
reported unavailable; a broken inverse raises. No loss of information.
The caller supplies e.g. CaChereCyCle's `measure_binary_cache` as measure
and `receipt_for(method, encoding, original, packet)` to bind method,
version, source and packet identities and any additional decoding metadata.
Selection minimizes complete measured storage bytes including the receipt,
with deterministic identity-first ties. It returns the selected packet and
receipt plus all candidate measurements; not a new packet or persistence
format. SSIS owns wavelet transforms, and no float quantization is performed.
The measurement provider is responsible for verified storage and the caller
for provenance/receipt authenticity. A synthetic cost test is not an
actual compressed size measurement.

### Relocation regression (xprobe / cli_args)

The existing two-file snapshot and four-file JSON packet regression tests
exercise the real CLI twice using xprobe's `relocation_probe` and the locked
`cli_args` command runner. Only their declared sources are staged; the
second layout uses a Unicode/space-containing directory, a separate cwd,
no inherited Python search path and a fresh cache location. The receipt
compares packet and restored output bytes and records hashes in existing
pytest/JUnit evidence. A deliberate move of the required snapshot module
to an incompatible path must fail, rather than be masked by a legacy alias.
The manifest is test-specific; this does not certify all research scripts,
data or production vendor layouts, and does not rename any source file in the CLI packet tests.

The bracket provider/consumer regression additionally stages the actual
Python modules and one existing corpus document. It covers all 15 nonempty
combinations of package, module, coordinated function name and corpus-directory
relocation (seed 42), plus root-only and scoped local rename trials. The corpus
basename is preserved as its declared document identity. An intentionally stale
`chunks` reference must produce the exact internal AttributeError receipt, not
merely a nonzero exit or an unrelated runner failure. This negative control is
separate from the relocation tolerance cases.


### 同一取引内の回転系列バンクと既存CCCCキャッシュ

`pack_rotation_bank(roles, cycle=..., columns=..., permutation=..., modulus=..., phases=..., measure=...)`
と `unpack_rotation_bank(parts, receipt)` は、**一つの呼出側取引**で宣言された
1〜16 個の論理role（名前 → (位相指数, canonical TNI1 bytes)）を扱う。
位相指数は 0〜n−1（0 は宣言した元の向き）。閉じた周期表（1〜16行、閉路の重複末尾なし）と
既存回転生成元を明示し、すべてのroleの全行を検証する。最小辞書順の代表行に周期表を置き換え、
元の位相・代表の開始位置・各roleの順序・元の長さ・全行数・SHA-256を既存の正規JSON receiptに保持する。
代表は既存 `pack_rotation_rows` のTNI1/TNB1とreceiptで記録し、復元時も同じAPIを使う。
閉路自体が不正なら拒否し、正規のTNI1だが宣言した回転系列に一致しないroleが1つでもあればidentityのみ。
合計100万整数値を上限とし、identityは同費用で優先する。非整数や任意バイト列から位相を推測しない。

`measure=CCCC.measure_binary_cache` の選択は、既存の複数CCZファイル＋receiptの完全保存費用で比較する。
候補の `parts` と `receipt` はそのまま返る（自動永続化しない）。
別の保存配置を採用する呼出側は、その配置で**両候補**を測って選ぶ。
例えば同一の呼出側SHAキー1件に入れるときは、既存CCCC `archive_write` の標準TAR
（`parts/<role>.bin` と `receipt.json`）を `BinaryCache` に保存し、
`restore_verified` で独立したTARの長さ・SHAを照合してから `archive_read_many` と
`unpack_rotation_bank` へ渡す。新しい汎用バイナリ形式やキャッシュキーを作らない。
別取引・別キーの同じ回転系列は決してalias化しない。TTL・認可・削除・保存範囲は呼出側の従来契約のまま。
元データのSHAは整合性検査であり、receiptの真正性そのものではない。

検証例（合成周期、実CCCC `cccc.py` blob `b51f71630b195efa58d300a6e0650c7c4150d277`、
SHA-256 `39180474b70981cbe960c972029a3914711ced78a77a35501861717ebdfcc3f5`、
Role順・位相・全TNI1 byte/SHA一致。TAR後の単一CCZサイズは複数CCZの比較と別）:

| n / 行×列 | 元TNI1合計 B | 複数CCZ＋receipt（identity→回転） B | 単一TAR-CCZ（identity→回転） B |
| --- | ---: | ---: | ---: |
| 1 / 512×32 | 32781 | 722→895 | 701→705 |
| 2 / 16×8 | 538 | 736→902 | 574→682 |
| 2 / 512×32 | 65562 | 1411→1175 | 1054→843 |
| 4 / 512×32 | 131124 | 3057→1553 | 1801→1086 |
| 8 / 512×32 | 262248 | 7953→2151 | 3320→1038 |
| 16 / 512×32 | 524496 | 23959→3213 | 6429→1426 |

n=1・小さなn=2はidentityを選ぶ。n=16の同一取引で単一CCZが約78%減ったが、
候補検証・選択の局所CPU中央値は約276 ms（3回）、読込＋全role復元検査は約90→79 ms（各1回）。
ファイルサイズと計算費用のトレードオフで、一般的なキャッシュヒットの高速化を意味しない。
検査は合成データと私有一時ディレクトリのみ（`tests/test_rotation_bank.py`）。

復元は `unpack_rotation_bank(parts, receipt, roles="phase-0")`（名前1つまたは複数）、
または `phase=0`（その位相の全role）を指定できる。元のrole順を守り、知らない名前・位相、
重複指定・範囲外は拒む。既存TNI1の構造検査を共用し、全物理partとreceipt境界を確かめるが、
回転表から数値の再生を行うのは選択roleだけ。選択したroleの元の全SHAを確認してから
`row_range=(start, stop)`（0始まり、末端を含まない）のcanonical TNI1を返せる。
切り出した部分は元全体とは別のSHAとなる。未選択roleの展開SHAまでは検証しないので、
呼出側が完全receiptを信頼済みの独立記録に結び付けることは必須。
これはTARの部分読込や全体SHAを検証しない直接シークではない。

同じn=16の実測（Python局所5回中央値、allocation peakは別tracemalloc実行、RSSではない）:

| 復元対象 | 出力 TNI1 B | 回転bank復元中央値 ms | Python割当ピーク B |
| --- | ---: | ---: | ---: |
| 全16role | 524496 | 80.06 | 746223 |
| phase 0のrole | 32781 | 5.51 | 252487 |
| phase 0のroleの100〜115行 | 1037 | 4.94 | 252579 |

単一TAR-CCZでは全TARの復元・SHA照合・全体走査（同局所0.39〜0.54ms）がいずれの指定にも必要。
数値再生部分のみ余計なroleを省略する。範囲指定でも選択role全体のSHA確認は省略しない。

### Exact TOON integer-rotation transport

`pack_toon_rotation(raw, path=['data','rows'], permutation=[1,0],
modulus=None, phases=None, measure=None)` accepts one UTF-8 TOON original and
an explicit path of object keys/list indices to the rotating rows. Ironmate's
pinned strict TOON parser/writer remains the only syntax owner. Uniform integer
lists or tables with identical ordered integer field names qualify; all other
valid forms (including noncanonical whitespace/number spelling and fractional
cells) retain the original bytes rather than normalizing. The proposed
representation consists of the canonical TOON skeleton with the rows removed,
existing TNI1/TNB1 row coefficients and existing rotation receipt. The outer
integrity receipt binds each part, path/field order, original UTF-8 byte count
and SHA-256. `unpack_toon_rotation(parts, receipt)` verifies every part, numeric
packet and complete restored source; this is corruption detection, not
authentication. Explicit phase residues are exact, no floating angle
regeneration is used. Selection compares complete stored bytes including both
receipt layers; identity wins ties. Pass the existing CCCC
`measure_binary_cache` for actual CCZ storage costs, not compressed size
estimates. It does not compress arbitrary TOON by pretending symmetry exists.

Synthetic signed-integer periodic rows, mixed Japanese metadata, 4096 rows,
measured using actual CCCC at 09ef2d6359ee1f3f3c7cfd4f2278d36450624d45:

| Columns | Original UTF-8 B | Ordinary CCZ + receipt B | Selected B |
|---:|---:|---:|---:|
| 1 | 81,980 | 622 | 622 (identity) |
| 2 | 131,132 | 825 | 825 (identity) |
| 4 | 217,148 | 1,320 | 932 |
| 8 | 401,468 | 2,486 | 957 |
| 16 | 749,628 | 5,930 | 1,013 |

All 16/256-row samples retained identity; one actual Aoi cyclotomic replay /2
TOON fence (24,349 B) was also measured and retained identity (4,682 B), using
its small integer coordinate list. No reduction is claimed for that document.
The explicit row-path adapter is for genuinely repeated large records, not an
automatic mathematical interpretation of every small TOON document.


### Lossless PCM / WAV waveform storage

`pack_waveform(raw, period_frames=..., measure=...)` recognizes PCM WAV
through the standard-library wave reader, preserving the exact header, pad
bytes and trailing chunks as well as the interleaved samples. For bare PCM,
pass `sample_width` (1..4 bytes), `channels`, optional `sample_rate` and
`signed` (default unsigned for width 1, signed otherwise). Bare PCM is
little-endian; explicit metadata belongs to the caller and is not proven
by its byte digest. Unknown/malformed/non-PCM input is an opaque, exact
identity with no advertised frame-range playback. Unsupported or unprofitable
prediction selects identity; use CCCC to store the raw part compressed.
No audio synthesis/resampling or inferred spatial wavelength is involved.
The optional declared frame period is the first period of the finite
sample sequence; no period inference or approximation is implied. Phase
table selection is bounded by 4,096 predictor values, 1,000,000 total
numerical values and the existing 64-column numerical limit. Complete
input is bounded to 16 MiB less the maximum receipt allowance.

The integer predictor uses the existing TNI1 phase table and signed
TNB1 residuals (dense/sparse), not a new waveform container. The canonical
receipt binds original size/SHA, all encoded parts, sample format/rate and
frame count. `unpack_waveform(parts, receipt)` restores exact original
bytes. `unpack_waveform_range(parts, receipt, start=0, stop=..., verify_source=False)`
returns raw interleaved little-endian PCM bytes in `pcm` and frame/sample
metadata, **not** a standalone WAV file. A player may prepare only a
bounded next frame window and discard it when consumed. Predicted partial
views verify encoded parts and slice SHA, but do not attest the full raw
source SHA unless explicitly requested; full restoration always does.
Identity starts with verified raw bytes and WAV seeks directly to the
selected frames; CCCC still needs to read/inflate a complete stored object
before this API. Receipts are integrity evidence, not authentication.

Synthetic non-musical waveform results measured with actual CCCC
09ef2d6359ee1f3f3c7cfd4f2278d36450624d45, PCM16 stereo 48 kHz,
100,000 frames (400,044-byte WAV), declared 257-frame period. Complete
CCZ + receipt, not just predictor payload:

| Signal | Ordinary B | Selected B | Selected inner method |
|---|---:|---:|---|
| repeated harmonic table | 3,806 | 2,468 | sparse residual |
| slowly drifting repeated table | 379,319 | 4,397 | dense residual |
| changing pitch/amplitude harmonic envelope | 357,180 | 347,696 | ordinary bitpacked identity |
| random noise | 400,623 | 400,623 | raw identity |

The harmonic-envelope row is not a claim of proven periodicity. Last
480 frames of the first row restore in 0.00105 s / 196,691 B traced
peak versus full source 0.272 s / 39.8 MB, excluding CCCC disk/inflate.
The drifting row was 0.00188 s versus 0.308 s. Whole original bytes and
selected frame bytes matched exactly. A separate common-voice-facade
non-speaking deterministic test fixture (24 kHz mono PCM16 16,800 frames,
33,644 B WAV, SHA256 f9618f72266896a45cf3785a6dc5ed50a81050a849b3b6cd4e7635d49fc9cdb7)
retained ordinary CCCC: complete 637 B without a declared period, 635 B
with period 16, and exact frames 2000..5000. This is a test tone, not
natural synthesized speech or measured quality. Playback/workshop
storage policy remains the existing provider/consumer responsibility.


### JSON-safe waveform transport for the existing Python room

`pack_waveform_json(raw_b64, options=None)` and
`restore_waveform_json(storage, options=None)` are the positional JSON
boundary for the existing MAKIMONO `invoke_json` room. The pack options are
the same declared waveform fields (no arbitrary callable); the restore
options accept `start`, `stop`, `verify_source`, and an independently held
`expected_source_sha256`. Omit both range keys for exact original
`raw_b64`; explicit range keys return little-endian `pcm_b64` plus frame
metadata and explicit whole-source/slice verification flags. Opaque
formats only support full restoration.

The browser keeps the returned `storage` opaque. It consists of a canonical
waveform receipt (base64), role→raw SHA map and content-addressed objects.
Each object stores bounded size and digest and canonical base64 of either
raw bytes or the existing CCCC verified zlib stream. CCCC's pinned
`DeflateWriter` and `inflate_verified` are reused, byte-for-byte the same
as the current canonical provider at 09ef2d6359ee1f3f3c7cfd4f2278d36450624d45.
The raw fallback is selected when a deflated JSON object is not smaller;
complete storage bytes include JSON syntax, base64 and all receipts.
Identical roles share one physical object. Corrupt compressed streams,
unexpected member roles, wrong independent source SHA and noncanonical
base64 are refused. This is a transport envelope, not a new binary codec
or audio player. CCCC whole-object inflation precedes frame selection;
existing voice consumers can use bounded phrase/segment assets rather than
keep an entire decoded long track resident.

Actual isolated Chromium 158 / existing PSWB async-task plus MAKI PythonRoom
/ pinned Pyodide 314.0.8 (Python 3.14.2) test, using exact minimal source
closure and same-file aliases for already delivered CCCC and cli_args:
synthetic PCM16 24kHz WAV 24,044 B, 12,000 frames, period 31 with drift,
complete ordinary JSON 3,552 B → selected 3,418 B; SHA256
599bdcba13cf113cf1a96f1fd236e32d61027818eabd9954215584758cae7464.
Whole restoration and final frames 11980..12000 exact; independent wrong
source SHA rejected, partial whole-source verification false. No external
requests or page errors. This proves the existing room/JSON interface,
not full Portfolio publication, natural speech quality or audible playback.
