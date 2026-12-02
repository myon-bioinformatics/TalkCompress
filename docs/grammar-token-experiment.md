# 一時文法・復活の呪文の文字集合とセッション費用

対象: TalkCompress #239 / #240。新しいコーデックや依存を作らず、
既存の temporary_grammar.encode/decode、CCCC spell/unspell、
SSIS SQS1、tokenizer_compat._tik、RulePeerCodec.session_cost を再利用する。

## 再現

CCCC / SSIS を同階層に配置した場合:

~~~sh
python -S scripts/grammar_token_experiment.py \
  --cccc-root ../CaChereCyCle --ssis-root ../SciSeqInfSuites \
  --tokenizer o200k_base --repeats 64 \
  --output grammar-token-report.json
pytest -q tests/test_grammar_token_experiment.py tests/test_spell_alphabet_comparison.py
~~~

cl100k_base でも比較可能。実際の tiktoken が利用できない場合は
tokenizer_tokens を **null** とし、UTF-8 容量の比較だけを残す。
tiktoken を必須ランタイム依存にはしない。既存の
compare_spell_alphabets.py も --tokenizer o200k_base 指定時のみ
行ごとの実測値を追加する。未指定や利用不能時は null。

## 比較条件

- データ: #239 の決定的な合成DNA（ACGT）、タンパク質（20残基）、
  JSON（日本語・絵文字を含む）を再利用し、RNA（ACGU）を追加。
  #239の既存Base64url/DEFLATE比較を同じ入力の対照群として出力。
  実生物試料ではない。
- 文字集合: ひらがな・カタカナ・漢字・単一コードポイント絵文字、
  4種を16文字ずつ混合。いずれも64文字、重複なし、NFC安定。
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
  差額が0以下なら null。初期費用と同額になる時点は
  **損益分岐点ではなく、厳密に得をし始める次のターン**を示す。

## 注意事項

文字数が小さくてもUTF-8やトークン費用の削減は保証されない。
文字置換もCCCC spellもそれ自体は圧縮アルゴリズムではない。
文法JSONの共有だけを集計し、事前配布済みのCCCC・SSISコード、
トランスポート、チャットテンプレート、生成品質は費用に含まない。
再送を行う場合は明示した full_resend の費用だけを加算する。
トークンの区切りは既存 _tik の先頭スペース付き方式に固定する。
他のモデルへ結果を一般化しない。
