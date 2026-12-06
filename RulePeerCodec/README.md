# RulePeerCodec（A）

旧名 Zipilogue。改名に合わせて封筒形式を破壊的に変更した（マジック `RPC1`、KDF ソルト `TalkCompress/RulePeerCodec/v1`）。読み書きは RPC1 のみ。廃止した ZIP1 は `bad magic` で拒否する。旧暗号文を必要とする場合は、旧コミットを明示的に利用する必要がある。鍵・正規化モードの自動再試行や暗号文の自動移行は行わない。鍵の入力は `--key` / `--key-file` のみで、環境変数からは読まない。

**層1 — 機械同士。** 送受信が**共有ルール台帳（RuleBook）**を積み上げて短くするチャネル。鍵付き MAC 封筒は任意の輸送層。

## ねらい（オーナー意図）

- 送信者と受信者が同じルール／アサーションを認識できていればよい。
- 使う文字・規則性・長さは自由（人間可読である必要はない）。
- 最初の数十〜数百往復は「このときはこう書く」と長く、頻出パターンがスラングのように短いトークン（`r1`, `r2`, …）へ育つ。
- 「鍵があれば任意の不透明 blob」ではない。中核は**両者がロードする共有台帳**。

## RuleBook（共有ルール台帳）

JSON 状態例:

```json
{
  "version": 1,
  "turn": 12,
  "threshold": 3,
  "rules": [{"id": "r1", "long": "ready and waiting", "short": "r1", "count": 5, "created_turn": 3}],
  "counts": {"ready and waiting": 5},
  "proposals": [],
  "next_id": 2
}
```

- **宣言**: `rule: long => short` または `:: long = short`（CLI `--long` / `--short` でも可）
- **観察**: 反復フレーズ（≥2 語 or 長いトークン）を数え、既定 **3 回**で自動採用（`--threshold` / `--no-auto-adopt`）
- **符号化**: 最長一致で long→short。復号は short→long
- **鍵あり**: rule 符号化のあと既存 RulePeerCodec 封筒でラップ可能

### CLI

```bash
# 宣言
uv run python RulePeerCodec/rule_peer_codec.py rule-declare --state book.json \
  --long 'ready and waiting' --short r1

# 観察（回数を増やし、閾値で自動採用。変換後テキスト + stderr JSON）
uv run python RulePeerCodec/rule_peer_codec.py rule-observe --state book.json \
  --text 'please stay ready and waiting now'

# 符号化 / 復号（--key があれば封筒も）
uv run python RulePeerCodec/rule_peer_codec.py rule-encode --state book.json --text '...'
uv run python RulePeerCodec/rule_peer_codec.py rule-decode --state book.json --text '...'

# コーパス行ごとに observe+encode（短縮の育ちをデモ）
uv run python RulePeerCodec/rule_peer_codec.py rule-sim --state book.json --corpus turns.txt
```

DensityFacadeRoute からは `--layer A --rule-state book.json`（鍵は任意）。

## 任意: MAC 封筒（stdlib のみ）

- KDF: `hashlib.scrypt` → 32-byte key
- ストリーム: HMAC-SHA256 カウンタ鍵ストリーム XOR
- MAC: HMAC-SHA256（改ざん検知）
- 封筒: `RPC1` + ver + nonce(16) + ciphertext + mac → **base64url（パディングなし）**
- **AAD（任意）**: `--aad` / チャネルラベルを MAC 入力に折り込む

```bash
uv run python RulePeerCodec/rule_peer_codec.py encode --key 'shared-secret' --text 'hello'
uv run python RulePeerCodec/rule_peer_codec.py decode --key-file ./key.txt --aad 'chat-room' --file env.txt
uv run python RulePeerCodec/rule_peer_codec.py fingerprint --key 'shared'
```

秘密鍵をリポジトリに置かないこと。

### パスフレーズの明示的な正規化

既定の `key_normalization="none"` は、文字列をそのまま UTF-8 にし、
bytes はそのまま使います。見た目が同じでも NFC と NFD の文字列は
異なる鍵になります。既存実データの互換性維持は要件ではなく、
正規化するかを呼出側が明示的に選ぶ方針です。

NFC を使いたい場合だけ、文字列 API の `key_normalization="NFC"` または
RulePeerCodec CLI の `--key-normalization NFC` を明示してください。指定は
`derive_key`、`key_fingerprint`、`encode` / `decode`、`encode_frames` /
`decode_frames` で共通です。CLI の `--key` も
同じ文字列変換を使い、rule-encode / rule-decode の封筒や dry-run の
fingerprint にも反映します。NFKC ではないので、`ﬁ` と `fi` は別の鍵です。

```python
# 公開用の架空の値。実際の秘密をコード・リポジトリに書かないこと。
from RulePeerCodec.rule_peer_codec import encode, decode
phrase = "SYNTHETIC cafe\u0301 fixture"
envelope = encode(b"public fixture", key=phrase, key_normalization="NFC")
assert decode(envelope, key=phrase, key_normalization="NFC") == b"public fixture"
```

raw bytes と `--key-file` は文字列と推測しません。これらに NFC を指定すると
明示的に拒否します。既定の key-file の末尾 CR/LF 除去は従来どおりです。

正規化の指定は封筒に保存されず、送受信側が別途一致させる必要があります。
封筒は `RPC1` / version 1、salt は `TalkCompress/RulePeerCodec/v1`。KDF と MAC の方式は従来と同じです。
復号失敗時に別の正規化で自動再試行することも、既存暗号文の移行・再暗号化も
しません。復号時も、作成時と同じ鍵・正規化モード・AAD を指定します。
過去の PR と測定・検証の履歴は保持しますが、追加の救済処理は設けません。

モードの違いは公開用の偽パスフレーズ・固定 nonce の version 1 封筒で検証します。
実際のユーザー鍵・暗号文にはアクセスせず、モデルや辞書取得もこのローカル検証では
行いません。リポジトリの通常 CI にある CPU tokenizer 検査は別の経路です。

## Round-4

`rule-export` / `rule-import` / `rule-threshold` / `rule-negotiate` — ルール共有・閾値調整・複数ピア合流。

## 実験方針（2026-10-27）

軽量ローカルモデル（**llama.cpp または同等の軽量 GGUF** スタック；同クラス。既定では重いフル精度サーバは使わない）で継続会話を回し、間隔をおいてエージェントが独自の共有表現・スラング（RuleBook 成長）を発明するかを観察する想定。二者だけの脆い構成より、**複数エージェントを並列のグループ**として回す方を優先。最小の制御実験ランナーは `dialogue_lab.py`（下記）。自由な言語創発を確認したものではありません。

**RulePeerCodec (A)** は **DensityFacadeRoute (D)** / **MorphoGrammarMinimal (E)** とは別サブプロジェクト（単独の「Zip」表記は使わない）。


## LLM 同士の共有表現の実験ランナー

`dialogue_lab.py` は上記の方針を最小の制御実験にしたものです。送信者が
学習用8メッセージから略号を提案し、独立した文脈の受信者peerが批評・承認します。
peer 0は否定・条件、peer 1は衝突・曖昧性を監査します。合意したRuleBookを凍結し、
学習時に見せていない20通りのタスクを新しい受信者呼び出しで評価します。

```bash
# llama-server は別途、同じ実行環境で起動する（外部推論APIは不要）。
python RulePeerCodec/dialogue_lab.py --base-url http://127.0.0.1:8080 \
  --groups 2 --peers 2 --rounds 2 --output /tmp/dialogue-report.json
```

- 既定は2群、各群は送信者1＋監査peer 2。CPU実行では逐次処理します。
  群名とpeerの観点は変えますが、同じ重み・温度0での複数群は統計的に独立な反復ではありません。
- 受信者は原文・正解・学習会話を見ません。`raw`（原文）、`shared`（圧縮＋辞書）、
  `unshared`（圧縮のみ）の3条件を比較します。正解は外側の採点器だけが持ちます。
- action/service/environment/condition/retries/keep_backup の全フィールド一致が成功条件。
  不正JSON・unknown・途中終了・数値とBooleanの取り違えは成功にしません。
- `/tokenize` の実トークンを使い、辞書を一度送る仮定のwire費用と交渉費用を計上します。
  実際のstatelessなモデル呼び出しでは毎回辞書を送るため、`prompt_content_tokens`も別に記録します。
  これはチャットテンプレートを除く本文の数で、APIの実`usage`は全呼び出しログに残します。
- 反復上限内に承認されない場合は`no_agreement`、モデル呼び出し失敗は別状態として記録。
  生成された文章・コード・ツール呼び出しは一切実行しません。

短いコードを与える実験を人間側が設計しているので、これは**LLMが交渉した置換規則の実験**です。
手書き辞書やテスト用の応答を自律言語の創発と呼びません。`positive_evidence`は未見入力の全件成功・
対照との差・交渉と辞書を含めたwire純削減を要求する厳しい補助指標であり、
自然に言語が発生したことや、statelessモデルの総推論費用削減の証明ではありません。

学習と評価は架空のデプロイ指示のみです。

初回実測 `results/qwen25-1p5b-rounds2.json`（Qwen2.5-1.5B Q4_K_M、seed 42、
温度0、1群・2peer・2round）は4回のモデル呼び出しで `no_agreement` でした。
最初の全文章置換案は検証で拒否され、次の7規則案にはpeer 0が賛成、peer 1が
曖昧性を理由に反対しました。合意していないため未見20件の評価は実施せず、
成功率・削減率も算出していません。これは初回条件での失敗結果です。

追加の4round条件 `results/qwen25-1p5b-rounds4.json` も10呼び出しで不合意でした。
round 1〜3で提案コードを修正しましたが、peer 1の曖昧性指摘は解消しませんでした。
これは初回を見てから反復上限だけ増やした追加条件で、独立した成功再現実験ではありません。
未見入力の復号成功・対照との差・費用削減はどちらの実測でも未検証です。
対照と費用計測はランナーの実装とテストで確認した機能であり、実モデルで検証済みの成果とは区別します。

交渉の実費（llama-server `usage`、チャットテンプレート込み）は初回が入力1,438＋出力530＝1,968 tokens、
追加条件が入力3,738＋出力967＝4,705 tokensでした。呼び出し所要時間の合計はそれぞれ約41秒・76秒です。
未合意のため圧縮後ペイロードがなく、wireの損益分岐メッセージ数は未定義です。

MiniCPM5-2B Q4_K_Mの既定テンプレート＋thinking無効条件は、最初の呼び出しで
HTTP 400になりました。`json_object` のgrammar開始位置と空think prefillが食い違う
ランタイム互換性エラーであり、モデルの圧縮能力を測った失敗ではありません。
元のJSON・起動条件は `results/minicpm5-default-*` に保持しています（サーバーログはリポジトリから削除済みです）。

限定的な互換再試験では `shared/l3_templates/minicpm5_nonthinking.jinja` を明示指定し、
MiniCPMのbos/ChatML区切りを保ってthink prefillを省き、`--reasoning off` にしました。
JSON制約・実験ロジック・承認基準は変更していません。これは既定テンプレートの結果とは別条件です。
400は解消しましたが、4roundとも全文章の置換案を繰り返し、検証で拒否されました。
4呼び出し、入力1,301＋出力984＝2,285 tokens、約62秒で `no_agreement` です。
peer承認と未見20件の復号評価には到達していません。結果・起動条件は
`results/minicpm5-nonthinking-v1-*` に保持しています（サーバーログはリポジトリから削除済みです）。

この負の結果は現在のプロトコルでの限定的な結果です。sender promptは繰り返し句を
要求しますが、検証器の4..100文字上限は明示せず、長さ違反も学習内出現違反と同じ
エラー文で返します。このフィードバックの不十分さが提案修正を妨げた可能性があり、
モデルの一般的能力や、共有圧縮方式が不可能であることを示しません。
この所見を受けたv2では制約と拒否理由を正確に提示します。条件自体は緩めません。
v1のreceiptとsource hashは保持し、v2は別の測定として記録します。

再現時のMiniCPM追加サーバー引数（リポジトリルートから実行）。共有モデルカタログと同じテンプレートを使用し、過去の provenance に記録された `RulePeerCodec/templates/` 内のファイルと内容の SHA256 は一致します。過去の実行コマンド自体は改変しません。

```bash
--jinja --reasoning-format none --reasoning off \
  --chat-template-file shared/l3_templates/minicpm5_nonthinking.jinja
```

**現段階では共有表現は確立していません。** QwenとMiniCPMという別の重みを試しましたが、
各試行の送信者と監査peerは同じ重みを異なる文脈で呼び出しています。
交渉した不透明な略号の検証を目指す制御実験であり、自然発生した私的言語の証明ではありません。

v2で上限の明示と長さ違反理由の分離を修正し、同じMiniCPM互換テンプレート・4roundで
1回再測定しました。4回とも長さ違反の全文章案で不合意となり、未見評価には未到達です。
入力1,438＋出力985＝2,423 tokens、約74秒でした（`results/minicpm5-nonthinking-v2-*`）。
v1 runner SHA256は `4ce0a0441c1426b61cecb4e00bcf707d727da8d75f32fdbfe09e0825ebacf05f`、
v2は `d8425e9e896ff8e093b15132e422b1b391479100ecb001f6b7833dc9df836950`。
条件上限を維持した修正であり、既存の負の結果は置き換えていません。

### 入力経路ごとの鍵処理

| 入力経路 | 既定 `none` | 明示 `NFC` |
| --- | --- | --- |
| Python API `str` | 元の UTF-8（NFC/NFD は異なる鍵） | NFC → UTF-8（NFC/NFD は同じ鍵） |
| CLI `--key` | 元の UTF-8 | `--key-normalization NFC` で NFC → UTF-8 |
| Python API `bytes` | そのまま | 拒否 |
| `--key-file` | 末尾の CR/LF を全除去、それ以外はそのまま | 拒否 |

`fingerprint`、フレーム処理、鍵付き rule モードにも同じ方針が適用されます。
詳細は上の「パスフレーズの明示的な正規化」を参照してください。

`tests/fixtures/rule_peer_codec_rpc1_keys.json` は ASCII/NFC/NFD の固定暗号文とフィンガープリントです（公開のテスト用鍵）。
もとは #107 直前の commit `84b28be729bf3d51d3e8a054cb0ab63edecb90a4` で生成したもので、`RPC1` 形式への変更に合わせて同じ鍵・nonce・平文で再生成しました。
この検証用の来歴は保持しますが、実データの互換性・回復・移行を保証するものではありません。


## 交渉・往復実測

モデルの構築・学習ではなく、既存GGUFを起動する推論実験です。緑表示（終了コード0）だけで意味保持・費用削減の成功とは判定せず、レポートの各 `status` と `positive_evidence` を確認してください。

起動済みの llama-server に対して次の入口を使います。

```bash
python -m RulePeerCodec.dialogue_lab --base-url http://127.0.0.1:8080 \
  --groups 1 --peers 2 --rounds 4 --timeout 600 --seed 42 \
  --model-label qwen-0.5b --output out/dialogue-report.json
```

`--model-label` は証跡用の名称であり、サーバーのモデルを変更しません。
実際のモデルは起動設定と重みのハッシュで確認します。


### Repeated binary64 values: optional dictionary candidate

`talkcompress.pack_numeric_dictionary_rows(rows, columns=...)` returns two
existing packets: a sorted unique one-column TNR1 dictionary (identity is the
binary64 bits, including signed zero) and an unsigned TNB1 index matrix at the
minimum positive bit width. `unpack_numeric_dictionary_rows(dictionary, indices)`
restores the original shape and exact bits. Both packets are bounded by the
existing numeric codec limits; malformed, noncanonical or unused symbols fail.
This is a composition API, not a new wire envelope. Callers bind both packets
and their order to trusted digests, measure complete persisted sizes including
receipts, and retain plain TNR1 if the dictionary does not save enough. A
different valid pair cannot be authenticated by shape alone. No automatic
selection or compression dependency is introduced.

The archived SSIS 3KMD manifest (run 47324484656, artifact 15834983015)
contains 7587 error values and 1706 unique binary64 bit strings. A local
research comparison restored the exact JSON bytes, with 13660 B TNR1
dictionary and 10447 B TNB1 indices (11-bit references). zlib output plus
existing CCZ framing for these two packets was 15066 B, versus 19830 B
for the plain error TNR1 CCZ. Including metadata, coordinate CCZ and
binding receipt, the candidate total was 73863 B versus 78520 B for
the prior split candidate. This comparison is a local CCZ size calculation
validated against existing CCZ files, not a new provider-written archive
or a browser/GPU result. Twenty local codec-only trials showed slower
dictionary encoding/decoding. Random unique values and ascending values
also expanded after compression, so do not force this representation.
