# 一時文法（Temporary Reversible Grammar）

TalkCompress が実行時に受け取る、保存不要の可逆な変換手順です。文法の新規ストアを作りません。
標準ライブラリだけを使い、既存の scripts/compare_spell_alphabets.py のローダーで
CCCC の spell/unspell と SSIS の pack_sequence/unpack_sequence を直接利用します。
未知の処理・Python コード・正規表現置換・情報を落とす操作は拒否します。

## 例：DNA → SQS1 → DEFLATE → 呪文

grammar.json:

~~~json
{
  "version": 1,
  "verify": "roundtrip",
  "steps": [
    {"op": "ssis.pack", "kind": "dna"},
    {"op": "deflate"},
    {"op": "cccc.spell", "alphabet": 4096}
  ]
}
~~~

input.dna は ACGT だけからなる ASCII バイト列とします。
曖昧な塩基、非標準残基は SSIS が明示的に拒否します。

~~~sh
python -S scripts/temporary_grammar.py --mode encode \
  --grammar grammar.json --input input.dna --output output.spell \
  --cccc-root ../CaChereCyCle --ssis-root ../SciSeqInfSuites

python -S scripts/temporary_grammar.py --mode decode \
  --grammar grammar.json --input output.spell --output restored.dna \
  --cccc-root ../CaChereCyCle --ssis-root ../SciSeqInfSuites
~~~

復号はステップを逆順に実行します。エンコード時には元のバイト列、
デコード時には入力した呪文を、それぞれ完全一致で検証します。

## 例：絵文字への厳格な 1 対 1 文字置換

mapping.json:

~~~json
{
  "version": 1,
  "steps": [
    {"op": "text.map", "source": "ACGT", "target": "🍎🍊🍇🍓"}
  ]
}
~~~

~~~sh
python -S scripts/temporary_grammar.py --mode encode \
  --grammar mapping.json --input input.dna --output output.txt
~~~

text.map は UTF-8 の指定文字だけを扱います。両方の文字列は
同じコードポイント数・重複なし・NFC 安定・制御文字や結合文字なしが必須です。
それ以外の文字が入力されたら失敗させます。一般のデータ圧縮ではありません。

## 既存 CCCC への委譲

cccc.spell の alphabet はプリセットの数値 64、128、4096、または
2 の累乗個の相異なる文字からなる文字列です。
例：{"op":"cccc.spell","alphabet":"ACGT"} は4種類の文字集合。
数値 4096 と文字列 "4096" は異なり、後者は4種類の数字を意味します。
既存の64/128/4096文字形式、符号化、検査はCCCCに任せます。

## 契約・限界

- JSON version=1、stepsは1〜8件。verifyはroundtripだけを許可します。
- 許可する操作は deflate、ssis.pack、cccc.spell、text.map の4つ。
  最後は文字を生成する cccc.spell か text.map に限定します。
- 原本最大8192バイト、中間データ最大65536（バイトまたはコードポイント）。
  DEFLATE 展開は上限付き。余計な末尾データ、未完のストリーム、巨大展開を拒否します。
- JSONは命令コードではありません。実行単位の引数で渡し、グローバル辞書・プロファイルを変更しません。
- 文字列には文法を内包しません。復元側も同じ文法JSONと互換な外部実装が必要です。
  文法のSHA256と原本SHA256は照合用の記録であり、署名や認証ではありません。
- 可視コードポイント、UTF-8バイト、実圧縮容量、tokenizer token数は異なる指標です。
  トークン数は実測しない限り保証しません。
- 従来の自然言語圧縮や意味保持 pipeline 全般が可逆になったわけではありません。
  この機能は許可されたバイト完全復元の操作に限定されます。

テスト:

~~~sh
python -m pytest -q tests/test_temporary_grammar.py tests/test_spell_alphabet_comparison.py
~~~

The output path must not already exist; the CLI does not overwrite inputs, grammar files, or previous results.
