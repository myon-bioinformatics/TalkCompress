# 一時文法・復活の呪文の文字集合とセッション費用

対象: TalkCompress #239 / #240。新しいコーデックや依存を作らず、
既存の temporary_grammar.encode/decode、CCCC spell/unspell、
SSIS SQS1、tokenizer_compat の _tik / _hf、RulePeerCodec.session_cost を再利用する。

## 再現

既存の開発用依存を使い、CCCC と SSIS のチェックアウトを隣に置いて実行する。
実行結果の JSON には、原文と変換結果の指標、文法の SHA-256、64回分の合計、
全回で原文を再送した場合の合計、Base64url 対照群が入る。

~~~sh
for tokenizer in o200k_base cl100k_base qwen3; do
  uv run --locked python scripts/grammar_token_experiment.py \
    --cccc-root ../CaChereCyCle --ssis-root ../SciSeqInfSuites \
    --tokenizer "$tokenizer" --repeats 64 --output "report-$tokenizer.json"
done

TALKCOMPRESS_CCCC_ROOT=../CaChereCyCle TALKCOMPRESS_SSIS_ROOT=../SciSeqInfSuites \
  uv run --locked pytest -q tests/test_grammar_token_experiment.py
~~~

辞書の初回取得にはネットワークを使う。選択した tokenizer を読み込めない場合、
JSON にその名前と理由を記録し、本文・文法・回収回数のトークン欄を null とする。
文字数・バイト数・復元は引き続き測定できる。標準ライブラリだけで実行する場合は
`python -S` と `--tokenizer none` を組み合わせる。

## 実測結果

[全270行の比較表](grammar-token-measurements.csv) は、4入力 × 5文字集合について、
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

## 比較条件

- データ: #239 の決定的な合成DNA（ACGT）、タンパク質（20残基）、
  JSON（日本語・絵文字を含む）を再利用し、RNA（ACGU）を追加。
  #239の既存Base64url/DEFLATE比較を同じ入力の対照群として出力。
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

## 注意事項

文字数が小さくてもUTF-8やトークン費用の削減は保証されない。
文字置換もCCCC spellもそれ自体は圧縮アルゴリズムではない。
文法JSONの共有だけを集計し、事前配布済みのCCCC・SSISコード、
トランスポート、チャットテンプレート、生成品質は費用に含まない。
再送を行う場合は明示した full_resend の費用だけを加算する。
トークンの区切りは既存 tokenizer_compat の先頭スペース付き方式に固定する。
他のモデルへ結果を一般化しない。

## 引数からJSONを測定する

Bash / zsh では次の1行で、入力・文法・結果のファイルを用意せずに計測できる。

~~~sh
python scripts/grammar_token_experiment.py --cccc-root ../CaChereCyCle --input-json '{"score":42}' --grammar-json '{"version":1,"steps":[{"op":"deflate"},{"op":"cccc.spell","alphabet":64}]}' --tokenizer o200k_base
~~~

結果は標準出力に出る。本文も文法も、シェルが渡した空白を含む UTF-8 を計上する。
`--grammar-json` を省くと同じ本文で5文字集合を比較する。両方を省くと固定サンプルを測定する。
本文の上限は既存実装の8192バイト。染色体規模の圧縮率や復元性能は未計測である。
