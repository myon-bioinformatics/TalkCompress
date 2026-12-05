# 📜 じゅもんを測る（compare · grammar · experiment · session · snapshot）

公開入口 `talkcompress.py` の可逆変換・評価系5サブコマンド（`snapshot` は RulePeerCodec、他は `talklib/compare_spell_alphabets.py` へ委譲）。じゅもんは CCCC の `spell` / `unspell`、配列の詰め込みは SSIS の SQS1 を使い、どちらも**明示したチェックアウトのパス**から読む（clone・vendor・写し・ネットワークなし）。JSON語彙辞書は RulePeerCodec が担当する。

| | サブコマンド | 何をする |
| --- | --- | --- |
| 📏 | `compare` | 同じバイト列を base64url・DEFLATE・CCCC spell（＋ SSIS SQS1）で表し、文字数・UTF-8 バイト数・完全復元を比べる |
| 🧩 | `grammar` | 許可した可逆な手順（`deflate` · `ssis.pack` · `cccc.spell` · `text.map` · `json.lexicon`）を JSON 文法で組み、encode / decode |
| 🔁 | `session` | 異なる時点のスナップショットの差分と凍結辞書を比較 |
| 📦 | `snapshot` | 検証付きの全文・差分パケットを実際に保存・復元 |
| 🧪 | `experiment` | 文法を 1 回共有して本文を繰り返すときの、実トークン数・共有費用・元が取れる回数 |

**見える文字数が減ることは、バイト圧縮でもトークン削減でもない。**

## 📏 compare

```sh
python -S talkcompress.py compare --cccc-root ../CaChereCyCle --kinds 4096 \
  --ssis-root ../SciSeqInfSuites --output spell-comparison.json
```

- `--alphabet "あいうえおアイウエ"`: 相異なる文字を 2 の累乗個（`--kinds` は CCCC の 64 / 128 / 4096）。
- `--input path.bin`: 実際のバイト列。`--kind dna|rna|protein` と `--ssis-root` で `sqs1-base64url` · `sqs1-cccc-spell` も足す。
- 方式: `base64url` · `base64url-deflate` · `cccc-spell` · `cccc-spell-deflate`（DEFLATE は短くなるときだけ）。各方式を復元して原本とバイト一致したものだけ記録（`talkcompress-spell-comparison/1`: 元と符号化後のバイト数、コードポイント数、UTF-8 バイト数、SHA-256）。
- `--input` なしは合成の ACGT DNA・20 残基タンパク質・絵文字入り JSON・乱数バイト（実試料ではない）。`--tokenizer` を付けたときだけ実トークン数を入れ、推定はしない。

## 🧩 grammar

```json
{"version": 1, "verify": "roundtrip", "steps": [
  {"op": "ssis.pack", "kind": "dna"}, {"op": "deflate"}, {"op": "cccc.spell", "alphabet": 4096}]}
```

```sh
python -S talkcompress.py grammar --mode encode --grammar grammar.json \
  --input input.dna --output output.spell --cccc-root ../CaChereCyCle --ssis-root ../SciSeqInfSuites
python -S talkcompress.py grammar --mode decode --grammar grammar.json \
  --input output.spell --output restored.dna --cccc-root ../CaChereCyCle --ssis-root ../SciSeqInfSuites
```

- 復号は手順を逆順に。encode では原本、decode では入力したじゅもんと完全一致を確かめる。出力先が既にあれば書かない。
- `text.map`（例: `{"op": "text.map", "source": "ACGT", "target": "🍎🍊🍇🍓"}`）は同じ長さ・重複なし・NFC で変わらない・制御文字や結合文字なしの 1 対 1 置換。ほかの文字が来たら失敗。
- `cccc.spell` の `alphabet` は数値 64 / 128 / 4096 か、2 の累乗個の文字列（`"4096"` は 4 種類の数字）。検査は CCCC に任せる。

- JSON version=1、stepsは1〜8件。verifyはroundtripだけを許可します。
- 許可する操作は deflate、ssis.pack、cccc.spell、text.map、json.lexicon の5つ。
  最後は文字を生成する cccc.spell、text.map、json.lexicon に限定します。json.lexicon は単独ステップです。
- 原本最大8192バイト、中間データ最大65536（バイトまたはコードポイント）。
  DEFLATE 展開は上限付き。余計な末尾データ、未完のストリーム、巨大展開を拒否します。
- JSONは命令コードではありません。実行単位の引数で渡し、グローバル辞書・プロファイルを変更しません。
- 文字列には文法を内包しません。復元側も同じ文法JSONと互換な外部実装が必要です。
  文法のSHA256と原本SHA256は照合用の記録であり、署名や認証ではありません。
- 可視コードポイント、UTF-8バイト、実圧縮容量、tokenizer token数は異なる指標です。
  トークン数は実測しない限り保証しません。
- 従来の自然言語圧縮や意味保持 pipeline 全般が可逆になったわけではありません。
  この機能は許可されたバイト完全復元の操作に限定されます。

## 🧪 experiment

```sh
for tokenizer in o200k_base cl100k_base qwen3; do
  uv run --locked python talkcompress.py experiment \
    --cccc-root ../CaChereCyCle --ssis-root ../SciSeqInfSuites \
    --tokenizer "$tokenizer" --repeats 64 --output "report-$tokenizer.json"
done
TALKCOMPRESS_CCCC_ROOT=../CaChereCyCle TALKCOMPRESS_SSIS_ROOT=../SciSeqInfSuites \
  uv run --locked pytest -q tests/test_spell_alphabet_comparison.py -k measured_matrix
python talkcompress.py experiment --cccc-root ../CaChereCyCle --input-json '{"score":42}' \
  --grammar-json '{"version":1,"steps":[{"op":"deflate"},{"op":"cccc.spell","alphabet":64}]}' --tokenizer o200k_base
```

- 辞書の初回取得はネットワークを使う。読めない tokenizer は名前と理由を記録し、トークン欄は null（文字数・バイト数・復元は測る）。標準ライブラリだけなら `python -S` と `--tokenizer none`。
- `--input-json` / `--grammar-json` は空白も含めて渡された UTF-8 を数える。`--grammar-json` を省くと 5 文字集合で比べ、両方省くと固定サンプル。本文は 8192 バイトまで。

### 候補選択・連結状態の評価

```sh
uv run --locked python talkcompress.py experiment \
  --cccc-root ../CaChereCyCle --tokenizer o200k_base --repeats 8 --framed \
  --input-text 'こんにちは、東京。status=OK 🧬 café'
```

- `selections` は入力ごと・単位ごとに、共有文法込みの合計が原文を**厳密に**下回り完全復元された一時文法を選ぶ。同額・全候補悪化・未計測は raw（未計測の数値は null）。同率の圧縮候補は method, charset の順で決定する。従来の Base64 対照群は事前共有条件が異なるため選択外。
- `--framed` は原文を `{"messages":[...]}`、変換後を `{"grammar":"<共有JSON>","messages":[...]}` として、JSON エスケープ・区切り・キーを含む実際の文字列を各1回トークナイズする。先頭スペースやチャットテンプレートは加えない。フレームを読み直し全本文の復元を検証する。各フレーム最大8 MiB、超過時は明示的に失敗。独立ターン計測とは別条件。
- `compact_json_baselines` は標準ライブラリによる minify の対照。JSON値の一致と元UTF-8バイト列の一致は別欄。重複キー・NaN等の曖昧/非標準入力は対象外。数値丸めは Decimal で照合する。原文の空白・エスケープを再生する逆変換ではないため候補選択には含めない。
- `--input-text` で任意の日本語・混合文字列を計測可能。固定の270行と独立計測方針は変更しない。
- 選択は評価レポート上の判断で、既存送受信ランタイムは変更しない。LLM理解は `llm_readability: not_measured` とし、既存 [QA fidelity](../shared/qa_fidelity.py) による別実験が必要。

### JSON語彙辞書（ONTO・証跡・ログの反復キー/IRI）

`--structured` は JSON の文字列リテラルを、引用符・エスケープごと共有辞書に登録する候補を追加する。
反復するキーと全文字列からそれぞれ UTF-8 の粗い削減余地順に最大8/32/128件を候補化し、
実トークン・文法共有込みの採否は既存 `selections` に任せる。候補の順位自体はトークン実測ではない。
`~0;` 等は辞書の参照、元のチルダは `~~` とする。形式はJSONではない。
元の空白・改行・数値表記・重複キー・Unicodeエスケープを一切正規化せず、元UTF-8バイトを完全復元する。
辞書自体の転送費用も既存の文法費用・フレーム計測に含める。不正参照・非標準JSON・復元上限超過は拒否する。
ハッシュ照合は既存レポートを使い、符号化を認証とはみなさない。
LLMがこの参照形式を直接理解できるとは主張しない。

```sh
uv run --locked python talkcompress.py experiment \
  --cccc-root ../CaChereCyCle --input-json-file ../OnTautoLogy/examples/kg-p01.json \
  --structured --framed --tokenizer o200k_base --repeats 8 --output onto-o200k.json
```

`cl100k_base`、`qwen3` でも同じ入力を再測定できる。ファイルは8192バイトまで、改行・BOM等を暗黙変換しない。
上の例は実際のONTO公開fixture（[固定SHA](https://github.com/myon-bioinformatics/OnTautoLogy/blob/2f1f888f3869aeb22fee9d684433b45229536fb8/examples/kg-p01.json)）を直接指定し、
データのコピーやRDF変換の再実装はしない。任意のJSONでも同じ処理を使う。
`TALKCOMPRESS_ONTO_ROOT` を設定すると実fixtureの完全復元を検査する追加テストが有効になる。
ONTOの [statements/graph_json](https://github.com/myon-bioinformatics/OnTautoLogy/blob/2f1f888f3869aeb22fee9d684433b45229536fb8/ontautology_shared/_onto/ontology.py) は
RDF語彙・型・言語タグ・関係の正本であり、QueRyuのDB転送契約も変更しない。

着想: [HDTの辞書構造](https://www.rdfhdt.org/hdt-internals/) と
[Lossless Prompt Compression via Dictionary-Encoding and In-Context Learning (2026)](https://arxiv.org/abs/2604.13066)。
HDT/Jellyとの形式互換や研究結果の再現を主張しない。
固定270行の実測はこのオプションを使用していない。

### 異なる時点のスナップショット（差分・共有辞書）

```sh
uv run --locked python talkcompress.py session \
  --input before.json --input after.json --input later.json \
  --json-lexicon --tokenizer o200k_base --output session.json
```

- 2〜16ファイルを時系列順に明示する。各ファイル最大256 KiB、UTF-8をバイト読込する。
- `snapshot.delta` は全文、1箇所の置換、行単位の差分を候補にする。Unicodeコードポイントの開始/終了位置と置換文字列を送信する。行差分は4096行・256編集以内。前版/復元後のSHA-256を照合し、前版欠落・破損・順序違いを拒否する。全文パケットは復旧に使用可能。ハッシュは認証ではない。
- 各更新はハッシュ/ヘッダーを含めた実際のパケットを数え、UTF-8または選択したtokenizerごとに最小を選ぶ。同額なら全文。セッション全体の共有宣言・初回全文・各パケットを含め、独立と連結の双方でrawと比較する。tokenizer未取得はnull。固定270行の先頭空白方式とは異なり、sessionは先頭空白を加えない。
- `--json-lexicon` は既存の語彙辞書を最初のスナップショットだけで学習し、後続の異なるJSONを同じ辞書で符号化する。`--training-json` で明示した別資料にも対応。後続データを暗黙に学習しない。学習資料と各入力のSHA-256を記録する。語彙辞書だけは従来8192バイト上限を維持し、超過時は不適用理由を記録する。
- 比較対象はUTF-8文字列の完全復元。RDFの論理差分、グラフ同型判定、DBへの書き込み、LLM理解は対象外。実際のONTOスナップショットはONTOの既存export等で生成する。フレームは既存8 MiB上限。

### 実際の更新パケットを送受信する

```sh
python -S talkcompress.py snapshot --mode encode \
  --base before.json --input after.json --output update.json
python -S talkcompress.py snapshot --mode decode \
  --base before.json --input update.json --output restored.json
```

`--base` なしで初回・復旧用の全文パケットを作れる。受信時は既存の `apply_update` で
前版・復元後のSHA-256を検証し、成功後にだけ出力する。既存ファイルの上書き・改行変換はしない。
送信側で実tokenizerを指定可能。未取得なら失敗し、黙ってUTF-8選択に変えない。受信側にtokenizerは不要。

### ONTOの実変更履歴を使う自動評価

通常の全体PR/push CIで、ONTOの `examples/detail-propositions.json` の
[初版 f597e0c](https://github.com/myon-bioinformatics/OnTautoLogy/blob/f597e0c41054b1e1c6bff0dd9d06e77651f30325/examples/detail-propositions.json)
と
[更新版 8748a49](https://github.com/myon-bioinformatics/OnTautoLogy/blob/8748a49329b3fdde0ca398fa439d911c046e8f5f/examples/detail-propositions.json)
だけを固定SHAのsparse checkoutで取得する。Git blob SHAも確認する。
学習は初版のみ。合成した変更ではなく、実際に増えた命題事例を比較する。
`session --tokenizer all` は同じ入力について o200k_base、cl100k_base、Qwen3 の結果をまとめる。
CIの `onto-snapshot-history` 成果物には入力のSHA-256、各tokenizerの実測/欠測理由、UTF-8、
フレーム・共有文法込みの費用、完全復元・選択結果を保存する。
`complete_tokenizer_measurement` が false なら3種類の測定が揃っていない。未取得は推定で埋めない。
狭い変更範囲のCIでは取得を省略する。新しいworkflowや手動実行は不要。
研究用の公開fixtureに対する転送評価であり、実運用DB、LLMの読解精度、推論性能の測定ではない。

### 実測

[全270行の比較表](#-固定した実測270-行) は、4入力 × 5文字集合について、
配列各5方式、JSONは3方式の計90条件を、3つの tokenizer で比較したもの。
各条件で受け手が共有用 JSON を読み直し、復元した UTF-8 バイト列が原本と一致した。
同じ入力を64回使ったとき、文法の共有を含めても原文より小さくなる条件数は、
UTF-8 で35/90、o200k_base で40/90、cl100k_base で35/90、Qwen3 で42/90だった。

以下は JSON を DEFLATE → CCCC spell に通した場合の値。
原文は402バイト、o200k_baseで168、cl100k_baseで219、Qwen3で119トークン。
どの文字集合も本文は99コードポイントとなる。回収回数は文法を1回共有した後の本文の使用回数で、初回を1とする。

| 文字集合 | 本文 / 文法（バイト） | 本文 / 文法（o200kトークン） | UTF-8回収 | o200k回収 | cl100k回収 | Qwen3回収 |
|---|---:|---:|---:|---:|---:|---:|
| ひらがな | 297 / 266 | 102 / 93 | 3 | 2 | 2 | 4 |
| カタカナ | 297 / 266 | 107 / 90 | 3 | 2 | 2 | 5 |
| 漢字 | 297 / 266 | 144 / 117 | 3 | 5 | 3 | 回収不能 |
| 絵文字 | 396 / 330 | 176 / 143 | 55 | 回収不能 | 8 | 5 |
| 混合 | 320 / 282 | 131 / 107 | 4 | 3 | 2 | 31 |

同じ JSON の DEFLATE → 既存Base64url は96文字・96バイト、
o200k_baseで62、cl100k_baseで66、Qwen3で67トークンだった。
この対照群は符号化方式を事前共有しており、一時文法の送信は発生しない。
配列とJSONはいずれも規則的な固定サンプルであり、回収回数はその本文を繰り返した場合の値である。

実測環境は Python 3.12.16、tiktoken 0.14.0、tokenizers 0.23.3。
CCCC `0419cb935504f2c1ee6d1f05a6f4bd8a05d33bde`、
SSIS `9e96c6d0bc931abd6512ad8f6c32422d8042d078`、
Qwen/Qwen3-0.6B の tokenizer は `c1899de289a04d12100db370d81485cdf75e47ca`。

### 比較条件

- データ: `compare` の決定的な合成DNA（ACGT）、タンパク質（20残基）、
  JSON（日本語・絵文字を含む）を再利用し、RNA（ACGU）を追加。
  `compare` の Base64url/DEFLATE 比較を同じ入力の対照群として出力。
  実生物試料ではない。
- 文字集合: ひらがな・カタカナ・漢字・単一コードポイント絵文字、
  4種を1文字ずつ交互に取り各16文字を混合。いずれも64文字、重複なし、NFC安定。
- 変換: 厳格な text.map、CCCC spell、DEFLATE→CCCC spell。
  SSIS が指定された配列では SQS1→CCCC spell、および
  SQS1→DEFLATE→CCCC spell も比較。SSIS未指定では後者を実行しない。
- 各出力を実際にデコードし、元のバイト列と完全一致したものだけ測定。
  制約により text.map が適用できない入力は not_applicable。
- 指標: 表示コードポイント数、UTF-8バイト数、本文の実トークン数、
  文法JSON共有コスト、元文の実トークン数、セッション合計、
  厳密に得になる最小再利用回数。完全復元の可否も記録。
- --repeats は同一入力を再送ではなく複数ターンで使う回数。
  文法JSONは1回だけ共有し、各本文は別々に数える。
  全ターンの原文を再送する負例も別々に測る。
  first_saving_turn は指定ターン数内、break_even_* は
  一定の1ターン当たり差額を仮定した理論最小回数。
  cost_recovered_* は同額を含む最小使用回数。原文1回分を O、変換後を E、
  文法を G とすると、n × (O − E) ≥ G を初めて満たす正整数 n を返す。
  break_even_* は従来の厳密な節約条件 n × (O − E) > G を使う。
  追加の再利用回数はそれぞれ n − 1。測定済みで条件を満たせないときは null
  （CSV の空欄）。未計測の場合は本文・文法のトークン数も null になる。

### 注意

文字数が小さくてもUTF-8やトークン費用の削減は保証されない。
文字置換もCCCC spellもそれ自体は圧縮アルゴリズムではない。
文法JSONの共有だけを集計し、事前配布済みのCCCC・SSISコード、
トランスポート、チャットテンプレート、生成品質は費用に含まない。
再送を行う場合は明示した full_resend の費用だけを加算する。
トークンの区切りは既存 tokenizer_compat の先頭スペース付き方式に固定する。
他のモデルへ結果を一般化しない。

## 📊 固定した実測（270 行）

`experiment` を実 CCCC・SSIS・tokenizer で回した値。`-k measured_matrix` のテストがこの表と一致することを確かめる（空欄は null）。

```csv
tokenizer,kind,charset,method,original_codepoints,display_codepoints,grammar_share_codepoints,original_utf8_bytes,utf8_bytes,grammar_share_utf8_bytes,original_tokenizer_tokens,tokenizer_tokens,grammar_share_tokens,cost_recovered_utf8,break_even_utf8,cost_recovered_tokens,break_even_tokens,exact_roundtrip
o200k_base,dna,hiragana,text.map,1024,1024,73,1024,3072,81,513,1281,27,,,,,True
o200k_base,dna,hiragana,cccc.spell,1024,1368,121,1024,4104,249,513,1454,88,,,,,True
o200k_base,dna,hiragana,deflate+cccc.spell,1024,30,138,1024,90,266,513,33,93,1,1,1,1,True
o200k_base,dna,hiragana,ssis.pack+cccc.spell,1024,362,153,1024,1086,281,513,362,97,,,1,1,True
o200k_base,dna,hiragana,ssis.pack+deflate+cccc.spell,1024,35,170,1024,105,298,513,36,102,1,1,1,1,True
o200k_base,dna,katakana,text.map,1024,1024,73,1024,3072,81,513,1025,26,,,,,True
o200k_base,dna,katakana,cccc.spell,1024,1368,121,1024,4104,249,513,1454,85,,,,,True
o200k_base,dna,katakana,deflate+cccc.spell,1024,30,138,1024,90,266,513,31,90,1,1,1,1,True
o200k_base,dna,katakana,ssis.pack+cccc.spell,1024,362,153,1024,1086,281,513,362,94,,,1,1,True
o200k_base,dna,katakana,ssis.pack+deflate+cccc.spell,1024,35,170,1024,105,298,513,36,99,1,1,1,1,True
o200k_base,dna,kanji,text.map,1024,1024,73,1024,3072,81,513,1280,27,,,,,True
o200k_base,dna,kanji,cccc.spell,1024,1368,121,1024,4104,249,513,2051,112,,,,,True
o200k_base,dna,kanji,deflate+cccc.spell,1024,30,138,1024,90,266,513,44,117,1,1,1,1,True
o200k_base,dna,kanji,ssis.pack+cccc.spell,1024,362,153,1024,1086,281,513,709,121,,,,,True
o200k_base,dna,kanji,ssis.pack+deflate+cccc.spell,1024,35,170,1024,105,298,513,52,126,1,1,1,1,True
o200k_base,dna,emoji,text.map,1024,1024,73,1024,4096,85,513,1280,27,,,,,True
o200k_base,dna,emoji,cccc.spell,1024,1368,121,1024,5472,313,513,2565,138,,,,,True
o200k_base,dna,emoji,deflate+cccc.spell,1024,30,138,1024,120,330,513,55,143,1,1,1,1,True
o200k_base,dna,emoji,ssis.pack+cccc.spell,1024,362,153,1024,1448,345,513,716,147,,,,,True
o200k_base,dna,emoji,ssis.pack+deflate+cccc.spell,1024,35,170,1024,140,362,513,64,152,1,1,1,1,True
o200k_base,dna,mixed,text.map,1024,1024,73,1024,3328,82,513,1025,26,,,,,True
o200k_base,dna,mixed,cccc.spell,1024,1368,121,1024,4275,265,513,1710,102,,,,,True
o200k_base,dna,mixed,deflate+cccc.spell,1024,30,138,1024,97,282,513,40,107,1,1,1,1,True
o200k_base,dna,mixed,ssis.pack+cccc.spell,1024,362,153,1024,1174,297,513,450,111,,,2,2,True
o200k_base,dna,mixed,ssis.pack+deflate+cccc.spell,1024,35,170,1024,111,314,513,39,116,1,1,1,1,True
o200k_base,rna,hiragana,text.map,1024,1024,73,1024,3072,81,513,1281,27,,,,,True
o200k_base,rna,hiragana,cccc.spell,1024,1368,121,1024,4104,249,513,1369,88,,,,,True
o200k_base,rna,hiragana,deflate+cccc.spell,1024,30,138,1024,90,266,513,32,93,1,1,1,1,True
o200k_base,rna,hiragana,ssis.pack+cccc.spell,1024,362,153,1024,1086,281,513,363,97,,,1,1,True
o200k_base,rna,hiragana,ssis.pack+deflate+cccc.spell,1024,35,170,1024,105,298,513,36,102,1,1,1,1,True
o200k_base,rna,katakana,text.map,1024,1024,73,1024,3072,81,513,1025,26,,,,,True
o200k_base,rna,katakana,cccc.spell,1024,1368,121,1024,4104,249,513,1368,85,,,,,True
o200k_base,rna,katakana,deflate+cccc.spell,1024,30,138,1024,90,266,513,31,90,1,1,1,1,True
o200k_base,rna,katakana,ssis.pack+cccc.spell,1024,362,153,1024,1086,281,513,361,94,,,1,1,True
o200k_base,rna,katakana,ssis.pack+deflate+cccc.spell,1024,35,170,1024,105,298,513,35,99,1,1,1,1,True
o200k_base,rna,kanji,text.map,1024,1024,73,1024,3072,81,513,1280,27,,,,,True
o200k_base,rna,kanji,cccc.spell,1024,1368,121,1024,4104,249,513,2053,112,,,,,True
o200k_base,rna,kanji,deflate+cccc.spell,1024,30,138,1024,90,266,513,41,117,1,1,1,1,True
o200k_base,rna,kanji,ssis.pack+cccc.spell,1024,362,153,1024,1086,281,513,712,121,,,,,True
o200k_base,rna,kanji,ssis.pack+deflate+cccc.spell,1024,35,170,1024,105,298,513,52,126,1,1,1,1,True
o200k_base,rna,emoji,text.map,1024,1024,73,1024,4096,85,513,1280,27,,,,,True
o200k_base,rna,emoji,cccc.spell,1024,1368,121,1024,5472,313,513,2565,138,,,,,True
o200k_base,rna,emoji,deflate+cccc.spell,1024,30,138,1024,120,330,513,54,143,1,1,1,1,True
o200k_base,rna,emoji,ssis.pack+cccc.spell,1024,362,153,1024,1448,345,513,716,147,,,,,True
o200k_base,rna,emoji,ssis.pack+deflate+cccc.spell,1024,35,170,1024,140,362,513,66,152,1,1,1,1,True
o200k_base,rna,mixed,text.map,1024,1024,73,1024,3328,82,513,1025,26,,,,,True
o200k_base,rna,mixed,cccc.spell,1024,1368,121,1024,4274,265,513,1624,102,,,,,True
o200k_base,rna,mixed,deflate+cccc.spell,1024,30,138,1024,94,282,513,37,107,1,1,1,1,True
o200k_base,rna,mixed,ssis.pack+cccc.spell,1024,362,153,1024,1174,297,513,452,111,,,2,2,True
o200k_base,rna,mixed,ssis.pack+deflate+cccc.spell,1024,35,170,1024,115,314,513,46,116,1,1,1,1,True
o200k_base,protein,hiragana,text.map,1000,1000,105,1000,3000,145,500,1151,53,,,,,True
o200k_base,protein,hiragana,cccc.spell,1000,1336,121,1000,4008,249,500,1419,88,,,,,True
o200k_base,protein,hiragana,deflate+cccc.spell,1000,52,138,1000,156,266,500,54,93,1,1,1,1,True
o200k_base,protein,hiragana,ssis.pack+cccc.spell,1000,854,157,1000,2562,285,500,988,97,,,,,True
o200k_base,protein,hiragana,ssis.pack+deflate+cccc.spell,1000,74,174,1000,222,302,500,82,102,1,1,1,1,True
o200k_base,protein,katakana,text.map,1000,1000,105,1000,3000,145,500,1001,50,,,,,True
o200k_base,protein,katakana,cccc.spell,1000,1336,121,1000,4008,249,500,1436,85,,,,,True
o200k_base,protein,katakana,deflate+cccc.spell,1000,52,138,1000,156,266,500,52,90,1,1,1,1,True
o200k_base,protein,katakana,ssis.pack+cccc.spell,1000,854,157,1000,2562,285,500,935,94,,,,,True
o200k_base,protein,katakana,ssis.pack+deflate+cccc.spell,1000,74,174,1000,222,302,500,81,99,1,1,1,1,True
o200k_base,protein,kanji,text.map,1000,1000,105,1000,3000,145,500,1400,58,,,,,True
o200k_base,protein,kanji,cccc.spell,1000,1336,121,1000,4008,249,500,1984,112,,,,,True
o200k_base,protein,kanji,deflate+cccc.spell,1000,52,138,1000,156,266,500,78,117,1,1,1,1,True
o200k_base,protein,kanji,ssis.pack+cccc.spell,1000,854,157,1000,2562,285,500,1267,121,,,,,True
o200k_base,protein,kanji,ssis.pack+deflate+cccc.spell,1000,74,174,1000,222,302,500,111,126,1,1,1,1,True
o200k_base,protein,emoji,text.map,1000,1000,105,1000,4000,165,500,1700,64,,,,,True
o200k_base,protein,emoji,cccc.spell,1000,1336,121,1000,5344,313,500,2535,138,,,,,True
o200k_base,protein,emoji,deflate+cccc.spell,1000,52,138,1000,208,330,500,96,143,1,1,1,1,True
o200k_base,protein,emoji,ssis.pack+cccc.spell,1000,854,157,1000,3416,349,500,1570,147,,,,,True
o200k_base,protein,emoji,ssis.pack+deflate+cccc.spell,1000,74,174,1000,296,366,500,138,152,1,1,1,1,True
o200k_base,protein,mixed,text.map,1000,1000,105,1000,3250,150,500,1351,57,,,,,True
o200k_base,protein,mixed,cccc.spell,1000,1336,121,1000,4142,265,500,1705,102,,,,,True
o200k_base,protein,mixed,deflate+cccc.spell,1000,52,138,1000,166,282,500,64,107,1,1,1,1,True
o200k_base,protein,mixed,ssis.pack+cccc.spell,1000,854,157,1000,2715,301,500,1092,111,,,,,True
o200k_base,protein,mixed,ssis.pack+deflate+cccc.spell,1000,74,174,1000,239,318,500,94,116,1,1,1,1,True
o200k_base,json,hiragana,text.map,248,248,120,402,744,181,168,254,67,,,,,True
o200k_base,json,hiragana,cccc.spell,248,539,121,402,1617,249,168,635,88,,,,,True
o200k_base,json,hiragana,deflate+cccc.spell,248,99,138,402,297,266,168,102,93,3,3,2,2,True
o200k_base,json,katakana,text.map,248,248,120,402,744,181,168,249,64,,,,,True
o200k_base,json,katakana,cccc.spell,248,539,121,402,1617,249,168,542,85,,,,,True
o200k_base,json,katakana,deflate+cccc.spell,248,99,138,402,297,266,168,107,90,3,3,2,2,True
o200k_base,json,kanji,text.map,248,248,120,402,744,181,168,265,75,,,,,True
o200k_base,json,kanji,cccc.spell,248,539,121,402,1617,249,168,782,112,,,,,True
o200k_base,json,kanji,deflate+cccc.spell,248,99,138,402,297,266,168,144,117,3,3,5,5,True
o200k_base,json,emoji,text.map,248,248,120,402,992,208,168,327,84,,,,,True
o200k_base,json,emoji,cccc.spell,248,539,121,402,2156,313,168,970,138,,,,,True
o200k_base,json,emoji,deflate+cccc.spell,248,99,138,402,396,330,168,176,143,55,56,,,True
o200k_base,json,mixed,text.map,248,248,120,402,751,187,168,310,74,,,,,True
o200k_base,json,mixed,cccc.spell,248,539,121,402,1729,265,168,712,102,,,,,True
o200k_base,json,mixed,deflate+cccc.spell,248,99,138,402,320,282,168,131,107,4,4,3,3,True
cl100k_base,dna,hiragana,text.map,1024,1024,73,1024,3072,81,513,1537,27,,,,,True
cl100k_base,dna,hiragana,cccc.spell,1024,1368,121,1024,4104,249,513,1969,109,,,,,True
cl100k_base,dna,hiragana,deflate+cccc.spell,1024,30,138,1024,90,266,513,45,114,1,1,1,1,True
cl100k_base,dna,hiragana,ssis.pack+cccc.spell,1024,362,153,1024,1086,281,513,711,119,,,,,True
cl100k_base,dna,hiragana,ssis.pack+deflate+cccc.spell,1024,35,170,1024,105,298,513,54,124,1,1,1,1,True
cl100k_base,dna,katakana,text.map,1024,1024,73,1024,3072,81,513,1280,26,,,,,True
cl100k_base,dna,katakana,cccc.spell,1024,1368,121,1024,4104,249,513,1966,106,,,,,True
cl100k_base,dna,katakana,deflate+cccc.spell,1024,30,138,1024,90,266,513,41,111,1,1,1,1,True
cl100k_base,dna,katakana,ssis.pack+cccc.spell,1024,362,153,1024,1086,281,513,628,116,,,,,True
cl100k_base,dna,katakana,ssis.pack+deflate+cccc.spell,1024,35,170,1024,105,298,513,49,121,1,1,1,1,True
cl100k_base,dna,kanji,text.map,1024,1024,73,1024,3072,81,513,1793,28,,,,,True
cl100k_base,dna,kanji,cccc.spell,1024,1368,121,1024,4104,249,513,2566,129,,,,,True
cl100k_base,dna,kanji,deflate+cccc.spell,1024,30,138,1024,90,266,513,55,134,1,1,1,1,True
cl100k_base,dna,kanji,ssis.pack+cccc.spell,1024,362,153,1024,1086,281,513,717,139,,,,,True
cl100k_base,dna,kanji,ssis.pack+deflate+cccc.spell,1024,35,170,1024,105,298,513,64,144,1,1,1,1,True
cl100k_base,dna,emoji,text.map,1024,1024,73,1024,4096,85,513,2047,29,,,,,True
cl100k_base,dna,emoji,cccc.spell,1024,1368,121,1024,5472,313,513,2736,145,,,,,True
cl100k_base,dna,emoji,deflate+cccc.spell,1024,30,138,1024,120,330,513,60,150,1,1,1,1,True
cl100k_base,dna,emoji,ssis.pack+cccc.spell,1024,362,153,1024,1448,345,513,724,155,,,,,True
cl100k_base,dna,emoji,ssis.pack+deflate+cccc.spell,1024,35,170,1024,140,362,513,70,160,1,1,1,1,True
cl100k_base,dna,mixed,text.map,1024,1024,73,1024,3328,82,513,1793,28,,,,,True
cl100k_base,dna,mixed,cccc.spell,1024,1368,121,1024,4275,265,513,2137,118,,,,,True
cl100k_base,dna,mixed,deflate+cccc.spell,1024,30,138,1024,97,282,513,47,123,1,1,1,1,True
cl100k_base,dna,mixed,ssis.pack+cccc.spell,1024,362,153,1024,1174,297,513,544,128,,,,,True
cl100k_base,dna,mixed,ssis.pack+deflate+cccc.spell,1024,35,170,1024,111,314,513,53,133,1,1,1,1,True
cl100k_base,rna,hiragana,text.map,1024,1024,73,1024,3072,81,513,1537,27,,,,,True
cl100k_base,rna,hiragana,cccc.spell,1024,1368,121,1024,4104,249,513,1798,109,,,,,True
cl100k_base,rna,hiragana,deflate+cccc.spell,1024,30,138,1024,90,266,513,44,114,1,1,1,1,True
cl100k_base,rna,hiragana,ssis.pack+cccc.spell,1024,362,153,1024,1086,281,513,714,119,,,,,True
cl100k_base,rna,hiragana,ssis.pack+deflate+cccc.spell,1024,35,170,1024,105,298,513,45,124,1,1,1,1,True
cl100k_base,rna,katakana,text.map,1024,1024,73,1024,3072,81,513,1280,26,,,,,True
cl100k_base,rna,katakana,cccc.spell,1024,1368,121,1024,4104,249,513,1967,106,,,,,True
cl100k_base,rna,katakana,deflate+cccc.spell,1024,30,138,1024,90,266,513,40,111,1,1,1,1,True
cl100k_base,rna,katakana,ssis.pack+cccc.spell,1024,362,153,1024,1086,281,513,625,116,,,,,True
cl100k_base,rna,katakana,ssis.pack+deflate+cccc.spell,1024,35,170,1024,105,298,513,42,121,1,1,1,1,True
cl100k_base,rna,kanji,text.map,1024,1024,73,1024,3072,81,513,1793,28,,,,,True
cl100k_base,rna,kanji,cccc.spell,1024,1368,121,1024,4104,249,513,2567,129,,,,,True
cl100k_base,rna,kanji,deflate+cccc.spell,1024,30,138,1024,90,266,513,52,134,1,1,1,1,True
cl100k_base,rna,kanji,ssis.pack+cccc.spell,1024,362,153,1024,1086,281,513,717,139,,,,,True
cl100k_base,rna,kanji,ssis.pack+deflate+cccc.spell,1024,35,170,1024,105,298,513,67,144,1,1,1,1,True
cl100k_base,rna,emoji,text.map,1024,1024,73,1024,4096,85,513,2047,29,,,,,True
cl100k_base,rna,emoji,cccc.spell,1024,1368,121,1024,5472,313,513,2736,145,,,,,True
cl100k_base,rna,emoji,deflate+cccc.spell,1024,30,138,1024,120,330,513,60,150,1,1,1,1,True
cl100k_base,rna,emoji,ssis.pack+cccc.spell,1024,362,153,1024,1448,345,513,724,155,,,,,True
cl100k_base,rna,emoji,ssis.pack+deflate+cccc.spell,1024,35,170,1024,140,362,513,70,160,1,1,1,1,True
cl100k_base,rna,mixed,text.map,1024,1024,73,1024,3328,82,513,1793,28,,,,,True
cl100k_base,rna,mixed,cccc.spell,1024,1368,121,1024,4274,265,513,2052,118,,,,,True
cl100k_base,rna,mixed,deflate+cccc.spell,1024,30,138,1024,94,282,513,49,123,1,1,1,1,True
cl100k_base,rna,mixed,ssis.pack+cccc.spell,1024,362,153,1024,1174,297,513,547,128,,,,,True
cl100k_base,rna,mixed,ssis.pack+deflate+cccc.spell,1024,35,170,1024,115,314,513,57,133,1,1,1,1,True
cl100k_base,protein,hiragana,text.map,1000,1000,105,1000,3000,145,550,1401,58,,,,,True
cl100k_base,protein,hiragana,cccc.spell,1000,1336,121,1000,4008,249,550,1838,109,,,,,True
cl100k_base,protein,hiragana,deflate+cccc.spell,1000,52,138,1000,156,266,550,77,114,1,1,1,1,True
cl100k_base,protein,hiragana,ssis.pack+cccc.spell,1000,854,157,1000,2562,285,550,1266,119,,,,,True
cl100k_base,protein,hiragana,ssis.pack+deflate+cccc.spell,1000,74,174,1000,222,302,550,111,124,1,1,1,1,True
cl100k_base,protein,katakana,text.map,1000,1000,105,1000,3000,145,550,1400,58,,,,,True
cl100k_base,protein,katakana,cccc.spell,1000,1336,121,1000,4008,249,550,1890,106,,,,,True
cl100k_base,protein,katakana,deflate+cccc.spell,1000,52,138,1000,156,266,550,73,111,1,1,1,1,True
cl100k_base,protein,katakana,ssis.pack+cccc.spell,1000,854,157,1000,2562,285,550,1264,116,,,,,True
cl100k_base,protein,katakana,ssis.pack+deflate+cccc.spell,1000,74,174,1000,222,302,550,107,121,1,1,1,1,True
cl100k_base,protein,kanji,text.map,1000,1000,105,1000,3000,145,550,1601,62,,,,,True
cl100k_base,protein,kanji,cccc.spell,1000,1336,121,1000,4008,249,550,2437,129,,,,,True
cl100k_base,protein,kanji,deflate+cccc.spell,1000,52,138,1000,156,266,550,98,134,1,1,1,1,True
cl100k_base,protein,kanji,ssis.pack+cccc.spell,1000,854,157,1000,2562,285,550,1522,139,,,,,True
cl100k_base,protein,kanji,ssis.pack+deflate+cccc.spell,1000,74,174,1000,222,302,550,128,144,1,1,1,1,True
cl100k_base,protein,emoji,text.map,1000,1000,105,1000,4000,165,550,1999,70,,,,,True
cl100k_base,protein,emoji,cccc.spell,1000,1336,121,1000,5344,313,550,2671,145,,,,,True
cl100k_base,protein,emoji,deflate+cccc.spell,1000,52,138,1000,208,330,550,104,150,1,1,1,1,True
cl100k_base,protein,emoji,ssis.pack+cccc.spell,1000,854,157,1000,3416,349,550,1708,155,,,,,True
cl100k_base,protein,emoji,ssis.pack+deflate+cccc.spell,1000,74,174,1000,296,366,550,148,160,1,1,1,1,True
cl100k_base,protein,mixed,text.map,1000,1000,105,1000,3250,150,550,1701,64,,,,,True
cl100k_base,protein,mixed,cccc.spell,1000,1336,121,1000,4142,265,550,1956,118,,,,,True
cl100k_base,protein,mixed,deflate+cccc.spell,1000,52,138,1000,166,282,550,81,123,1,1,1,1,True
cl100k_base,protein,mixed,ssis.pack+cccc.spell,1000,854,157,1000,2715,301,550,1316,128,,,,,True
cl100k_base,protein,mixed,ssis.pack+deflate+cccc.spell,1000,74,174,1000,239,318,550,114,133,1,1,1,1,True
cl100k_base,json,hiragana,text.map,248,248,120,402,744,181,219,371,73,,,,,True
cl100k_base,json,hiragana,cccc.spell,248,539,121,402,1617,249,219,807,109,,,,,True
cl100k_base,json,hiragana,deflate+cccc.spell,248,99,138,402,297,266,219,141,114,3,3,2,2,True
cl100k_base,json,katakana,text.map,248,248,120,402,744,181,219,374,73,,,,,True
cl100k_base,json,katakana,cccc.spell,248,539,121,402,1617,249,219,756,106,,,,,True
cl100k_base,json,katakana,deflate+cccc.spell,248,99,138,402,297,266,219,143,111,3,3,2,2,True
cl100k_base,json,kanji,text.map,248,248,120,402,744,181,219,326,82,,,,,True
cl100k_base,json,kanji,cccc.spell,248,539,121,402,1617,249,219,960,129,,,,,True
cl100k_base,json,kanji,deflate+cccc.spell,248,99,138,402,297,266,219,161,134,3,3,3,3,True
cl100k_base,json,emoji,text.map,248,248,120,402,992,208,219,496,91,,,,,True
cl100k_base,json,emoji,cccc.spell,248,539,121,402,2156,313,219,1078,145,,,,,True
cl100k_base,json,emoji,deflate+cccc.spell,248,99,138,402,396,330,219,198,150,55,56,8,8,True
cl100k_base,json,mixed,text.map,248,248,120,402,751,187,219,483,82,,,,,True
cl100k_base,json,mixed,cccc.spell,248,539,121,402,1729,265,219,861,118,,,,,True
cl100k_base,json,mixed,deflate+cccc.spell,248,99,138,402,320,282,219,157,123,4,4,2,2,True
qwen3,dna,hiragana,text.map,1024,1024,73,1024,3072,81,513,1025,25,,,,,True
qwen3,dna,hiragana,cccc.spell,1024,1368,121,1024,4104,249,513,1369,77,,,,,True
qwen3,dna,hiragana,deflate+cccc.spell,1024,30,138,1024,90,266,513,31,82,1,1,1,1,True
qwen3,dna,hiragana,ssis.pack+cccc.spell,1024,362,153,1024,1086,281,513,361,87,,,1,1,True
qwen3,dna,hiragana,ssis.pack+deflate+cccc.spell,1024,35,170,1024,105,298,513,34,92,1,1,1,1,True
qwen3,dna,katakana,text.map,1024,1024,73,1024,3072,81,513,1025,25,,,,,True
qwen3,dna,katakana,cccc.spell,1024,1368,121,1024,4104,249,513,1369,79,,,,,True
qwen3,dna,katakana,deflate+cccc.spell,1024,30,138,1024,90,266,513,31,84,1,1,1,1,True
qwen3,dna,katakana,ssis.pack+cccc.spell,1024,362,153,1024,1086,281,513,363,89,,,1,1,True
qwen3,dna,katakana,ssis.pack+deflate+cccc.spell,1024,35,170,1024,105,298,513,34,94,1,1,1,1,True
qwen3,dna,kanji,text.map,1024,1024,73,1024,3072,81,513,1281,26,,,,,True
qwen3,dna,kanji,cccc.spell,1024,1368,121,1024,4104,249,513,1624,100,,,,,True
qwen3,dna,kanji,deflate+cccc.spell,1024,30,138,1024,90,266,513,41,105,1,1,1,1,True
qwen3,dna,kanji,ssis.pack+cccc.spell,1024,362,153,1024,1086,281,513,621,110,,,,,True
qwen3,dna,kanji,ssis.pack+deflate+cccc.spell,1024,35,170,1024,105,298,513,48,115,1,1,1,1,True
qwen3,dna,emoji,text.map,1024,1024,73,1024,4096,85,513,1024,25,,,,,True
qwen3,dna,emoji,cccc.spell,1024,1368,121,1024,5472,313,513,1369,82,,,,,True
qwen3,dna,emoji,deflate+cccc.spell,1024,30,138,1024,120,330,513,31,87,1,1,1,1,True
qwen3,dna,emoji,ssis.pack+cccc.spell,1024,362,153,1024,1448,345,513,363,92,,,1,1,True
qwen3,dna,emoji,ssis.pack+deflate+cccc.spell,1024,35,170,1024,140,362,513,36,97,1,1,1,1,True
qwen3,dna,mixed,text.map,1024,1024,73,1024,3328,82,513,1025,25,,,,,True
qwen3,dna,mixed,cccc.spell,1024,1368,121,1024,4275,265,513,1369,86,,,,,True
qwen3,dna,mixed,deflate+cccc.spell,1024,30,138,1024,97,282,513,34,91,1,1,1,1,True
qwen3,dna,mixed,ssis.pack+cccc.spell,1024,362,153,1024,1174,297,513,363,96,,,1,1,True
qwen3,dna,mixed,ssis.pack+deflate+cccc.spell,1024,35,170,1024,111,314,513,35,101,1,1,1,1,True
qwen3,rna,hiragana,text.map,1024,1024,73,1024,3072,81,513,1025,25,,,,,True
qwen3,rna,hiragana,cccc.spell,1024,1368,121,1024,4104,249,513,1369,77,,,,,True
qwen3,rna,hiragana,deflate+cccc.spell,1024,30,138,1024,90,266,513,31,82,1,1,1,1,True
qwen3,rna,hiragana,ssis.pack+cccc.spell,1024,362,153,1024,1086,281,513,363,87,,,1,1,True
qwen3,rna,hiragana,ssis.pack+deflate+cccc.spell,1024,35,170,1024,105,298,513,34,92,1,1,1,1,True
qwen3,rna,katakana,text.map,1024,1024,73,1024,3072,81,513,1025,25,,,,,True
qwen3,rna,katakana,cccc.spell,1024,1368,121,1024,4104,249,513,1369,79,,,,,True
qwen3,rna,katakana,deflate+cccc.spell,1024,30,138,1024,90,266,513,31,84,1,1,1,1,True
qwen3,rna,katakana,ssis.pack+cccc.spell,1024,362,153,1024,1086,281,513,361,89,,,1,1,True
qwen3,rna,katakana,ssis.pack+deflate+cccc.spell,1024,35,170,1024,105,298,513,36,94,1,1,1,1,True
qwen3,rna,kanji,text.map,1024,1024,73,1024,3072,81,513,1281,26,,,,,True
qwen3,rna,kanji,cccc.spell,1024,1368,121,1024,4104,249,513,1542,100,,,,,True
qwen3,rna,kanji,deflate+cccc.spell,1024,30,138,1024,90,266,513,40,105,1,1,1,1,True
qwen3,rna,kanji,ssis.pack+cccc.spell,1024,362,153,1024,1086,281,513,625,110,,,,,True
qwen3,rna,kanji,ssis.pack+deflate+cccc.spell,1024,35,170,1024,105,298,513,48,115,1,1,1,1,True
qwen3,rna,emoji,text.map,1024,1024,73,1024,4096,85,513,1024,25,,,,,True
qwen3,rna,emoji,cccc.spell,1024,1368,121,1024,5472,313,513,1369,82,,,,,True
qwen3,rna,emoji,deflate+cccc.spell,1024,30,138,1024,120,330,513,31,87,1,1,1,1,True
qwen3,rna,emoji,ssis.pack+cccc.spell,1024,362,153,1024,1448,345,513,363,92,,,1,1,True
qwen3,rna,emoji,ssis.pack+deflate+cccc.spell,1024,35,170,1024,140,362,513,36,97,1,1,1,1,True
qwen3,rna,mixed,text.map,1024,1024,73,1024,3328,82,513,1025,25,,,,,True
qwen3,rna,mixed,cccc.spell,1024,1368,121,1024,4274,265,513,1368,86,,,,,True
qwen3,rna,mixed,deflate+cccc.spell,1024,30,138,1024,94,282,513,34,91,1,1,1,1,True
qwen3,rna,mixed,ssis.pack+cccc.spell,1024,362,153,1024,1174,297,513,364,96,,,1,1,True
qwen3,rna,mixed,ssis.pack+deflate+cccc.spell,1024,35,170,1024,115,314,513,36,101,1,1,1,1,True
qwen3,protein,hiragana,text.map,1000,1000,105,1000,3000,145,550,951,49,,,,,True
qwen3,protein,hiragana,cccc.spell,1000,1336,121,1000,4008,249,550,1269,77,,,,,True
qwen3,protein,hiragana,deflate+cccc.spell,1000,52,138,1000,156,266,550,51,82,1,1,1,1,True
qwen3,protein,hiragana,ssis.pack+cccc.spell,1000,854,157,1000,2562,285,550,838,87,,,,,True
qwen3,protein,hiragana,ssis.pack+deflate+cccc.spell,1000,74,174,1000,222,302,550,73,92,1,1,1,1,True
qwen3,protein,katakana,text.map,1000,1000,105,1000,3000,145,550,951,49,,,,,True
qwen3,protein,katakana,cccc.spell,1000,1336,121,1000,4008,249,550,1337,79,,,,,True
qwen3,protein,katakana,deflate+cccc.spell,1000,52,138,1000,156,266,550,53,84,1,1,1,1,True
qwen3,protein,katakana,ssis.pack+cccc.spell,1000,854,157,1000,2562,285,550,855,89,,,,,True
qwen3,protein,katakana,ssis.pack+deflate+cccc.spell,1000,74,174,1000,222,302,550,75,94,1,1,1,1,True
qwen3,protein,kanji,text.map,1000,1000,105,1000,3000,145,550,1251,55,,,,,True
qwen3,protein,kanji,cccc.spell,1000,1336,121,1000,4008,249,550,1684,100,,,,,True
qwen3,protein,kanji,deflate+cccc.spell,1000,52,138,1000,156,266,550,67,105,1,1,1,1,True
qwen3,protein,kanji,ssis.pack+cccc.spell,1000,854,157,1000,2562,285,550,1158,110,,,,,True
qwen3,protein,kanji,ssis.pack+deflate+cccc.spell,1000,74,174,1000,222,302,550,100,115,1,1,1,1,True
qwen3,protein,emoji,text.map,1000,1000,105,1000,4000,165,550,1000,50,,,,,True
qwen3,protein,emoji,cccc.spell,1000,1336,121,1000,5344,313,550,1336,82,,,,,True
qwen3,protein,emoji,deflate+cccc.spell,1000,52,138,1000,208,330,550,53,87,1,1,1,1,True
qwen3,protein,emoji,ssis.pack+cccc.spell,1000,854,157,1000,3416,349,550,872,92,,,,,True
qwen3,protein,emoji,ssis.pack+deflate+cccc.spell,1000,74,174,1000,296,366,550,75,97,1,1,1,1,True
qwen3,protein,mixed,text.map,1000,1000,105,1000,3250,150,550,1101,52,,,,,True
qwen3,protein,mixed,cccc.spell,1000,1336,121,1000,4142,265,550,1419,86,,,,,True
qwen3,protein,mixed,deflate+cccc.spell,1000,52,138,1000,166,282,550,54,91,1,1,1,1,True
qwen3,protein,mixed,ssis.pack+cccc.spell,1000,854,157,1000,2715,301,550,888,96,,,,,True
qwen3,protein,mixed,ssis.pack+deflate+cccc.spell,1000,74,174,1000,239,318,550,77,101,1,1,1,1,True
qwen3,json,hiragana,text.map,248,248,120,402,744,181,119,249,61,,,,,True
qwen3,json,hiragana,cccc.spell,248,539,121,402,1617,249,119,503,77,,,,,True
qwen3,json,hiragana,deflate+cccc.spell,248,99,138,402,297,266,119,96,82,3,3,4,4,True
qwen3,json,katakana,text.map,248,248,120,402,744,181,119,248,61,,,,,True
qwen3,json,katakana,cccc.spell,248,539,121,402,1617,249,119,540,79,,,,,True
qwen3,json,katakana,deflate+cccc.spell,248,99,138,402,297,266,119,99,84,3,3,5,5,True
qwen3,json,kanji,text.map,248,248,120,402,744,181,119,258,68,,,,,True
qwen3,json,kanji,cccc.spell,248,539,121,402,1617,249,119,709,100,,,,,True
qwen3,json,kanji,deflate+cccc.spell,248,99,138,402,297,266,119,129,105,3,3,,,True
qwen3,json,emoji,text.map,248,248,120,402,992,208,119,249,62,,,,,True
qwen3,json,emoji,cccc.spell,248,539,121,402,2156,313,119,557,82,,,,,True
qwen3,json,emoji,deflate+cccc.spell,248,99,138,402,396,330,119,101,87,55,56,5,5,True
qwen3,json,mixed,text.map,248,248,120,402,751,187,119,302,66,,,,,True
qwen3,json,mixed,cccc.spell,248,539,121,402,1729,265,119,562,86,,,,,True
qwen3,json,mixed,deflate+cccc.spell,248,99,138,402,320,282,119,116,91,4,4,31,31,True
```

## 共有文法の粒度・再利用回数（追加評価）

Tersetの必要な規則だけを送る設計を参考に、既存の `json.lexicon` を利用する。
外部形式の実装追加ではない。固定された既存の測定表は再生成しない。
`--structured --reuse-curve` は反復するキー・文字列から
1, 2, 4, 8, 16, 32, 64, 128項目の候補を生成する（同一辞書は除外）。
候補順位はUTF-8の粗い節約見込みであり、最終採用は実測で決める。
グローバルな最小辞書の保証はなく、入力自身から学ぶオフラインの評価である。

```sh
for tokenizer in o200k_base cl100k_base qwen3; do
  uv run python talkcompress.py experiment --cccc-root ../CaChereCyCle \
    --input-json '[{"長い識別子":"東京🙂/A"},{"長い識別子":"東京🙂/A"}]' \
    --structured --reuse-curve --repeats 1 --tokenizer "$tokenizer"
done
```

`--reuse-curve` は `--framed` も有効にし、同じ原文を1・2・4・8・16・32・64回
送った場合の `reuse_curve` を各候補に、各回数・単位の最良選択を
トップレベル `reuse_curve.selections` に出力する。
`separate_tokens` は文法と各本文を個別に、`framed_tokens` は実際のJSONフレームを
一括でトークン化する。どちらも先頭空白の追加なしで実測し、
トークナイザが利用できない場合はnull（推定しない）。
UTF-8の値も同じ形式・回数で独立計測する。文法の転送、JSONエスケープ、
フレームの境界を含め、原文と完全一致しなければ採用しない。
同額・増加はrawに戻る。実際のLLM理解率やチャットテンプレート費用は未計測。
既定のパケット圧縮探索は変更しない。

参照: https://terset.dev/benchmark

### 既存の共通CI証跡への適用

`talkcompress.py pack-json --mode encode --fine-grained --require-zlib-saving`
は、同じ候補生成器の細粒度探索を既存の自己完結型JSONパケットにも適用する。
従来の候補を含む最大16種類（重複除外）の辞書を比較し、辞書・エスケープ・
SHA-256・封筒を含むUTF-8とzlibの実測を使う。選択条件と復元形式は変えない。
既存の4ファイルの疎なcheckoutで実行でき、トークナイザもCCCCも追加取得しない。
通常の `pack-json` は従来の探索範囲を維持し、共通CI側で試験的に選択できる。
トークン費用の実測は別途 `experiment --reuse-curve` で実施する。
実測の候補サイズ比較はログに出すが、入力本文は出力しない。

The grammar/session library modules live in `talklib/`; invoke the sole public CLI `python -S talkcompress.py`. The previous experiment scripts and the duplicate snapshot subcommand in the grammar dispatcher have been removed. Snapshot packet CLI remains in RulePeerCodec. Fixed historical evidence is not rewritten.
