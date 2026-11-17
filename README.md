# agent-governance

AI エージェントに開発を任せ、人はループの外から監督するための統治レイヤーです。
どの PJ でも同じコードで動き、PJ ごとに違うのは設定と固有のチェックだけです。

## なぜ作るか

人が全部の判断点に立ち会うと続きません。放し飼いにすると、同じ形の不具合が戻ってきます。
必要なのは AI を信頼することではなく、**AI の出力を機械で検証できること**です。

前提は1つだけです。

> 書かれているルールと、効いているルールは別物である。

そのため、検証を持たないルールは登録できません。チェックが違反を本当に検出できるかも、
毎回確かめます。

## 段階

PJ の重さに合わせて選びます。上の段階は下の段階の要件をすべて含みます。
`python -m agent_governance tiers` で全文を表示できます。

| 段階 | 向いている PJ | 増える要件 |
|------|--------------|-----------|
| 1 軽量 | 個人の試作・学習用 | 検証つきのルール・Stop フック・CI |
| 2 標準 | 公開している・利用者のデータを持つ | 立法ファイルの保護・全チェックに検出と沈黙の両方のケース |
| 3 対外接触 | 実在の相手に連絡する・お金や法令が絡む | 人に留保する事項の節・仕様の証明率・issue-runner |

## 検証の種類

決定性で書けるものは、必ず決定性で書きます。

| kind | 中身 | 「効いている」ことの確かめ方 |
|------|------|---------------------------|
| `deterministic` | Python のチェック関数 | 実体が登録されている・selftest のケースがある |
| `lint` | ESLint のルール | 設定ファイルで有効になっている・selftest のケースがある |
| `command` | 終了コードで合否を返すコマンド | 実行して 0 で終わる |
| `semantic` | LLM の意味判定 | 判定基準とエージェント定義がある |

## 導入の手順

### 1. 核を入れる

```bash
pip install -e C:/Users/suzuk/dev/personal/agent-governance
```

### 2. 雛形を置く

```bash
python -m agent_governance init --tier 2
```

既にあるファイルは上書きしません。

### 3. ルールを書く

`governance/authority.yaml` に、ルールと検証を対にして書きます。
PJ 固有のチェックは `governance/checks.py`、そのケースは `governance/selftest.yaml` に置きます。

### 4. フックを登録する

`init` が表示する設定を、**人が** `.claude/settings.json` に足します。
フックは AI を縛る仕組みなので、AI 自身には書かせません。

### 5. 確かめる

```bash
python -m agent_governance verify
python -m agent_governance selftest
python -m agent_governance run
```

ここでつまずきやすい: Windows のコンソールでは、出力が文字化けすることがあります。
`PYTHONIOENCODING=utf-8` を設定してください。

## 既存の統治を持つ PJ

既存の実装はそのまま使えます。`governance/governance.yaml` で、既存のチェックとケースを指します。

```yaml
checks:
  - tools.governance.registry:CHECKS
selftest_cases:
  - tools.governance.selftest:CASES
```

## 成果仮説の計測

人が手でコードを直した PR には、人が `human-edited` ラベルを付けます。
月ごとに次を実行し、`governance/reports/` に結果を残します。

```bash
python -m agent_governance metrics --since 2026-12-01 --until 2026-12-31
```

判断の基準は `governance.yaml` の `hypothesis` で変えられます。既定値は仮置きです。

| 結果 | 判断 |
|------|------|
| 手で直した割合 20% 以下、かつ revert 率 2% 以下 | 継続 |
| 手で直した割合が 50% を超える | ルール化の対象を見直す |
| それ以外 | 様子見 |
| マージされた PR が 10 件未満 | 判断保留 |

## 既知の制約

- TypeScript のチェックは正規表現で読む範囲に限ります。誤検知が増えたら ESLint のカスタムルールへ移します
- `command` は空白で区切って実行します。引用符を含むコマンドは、スクリプトにまとめてください
- CI の雛形は、各 PJ の Secrets に `AGOV_TOKEN` を登録したあとで動きます（下の「CI から核を読む」）

## CI から核を読む

このリポジトリは Private です。各 PJ の CI は、読み取り専用のトークンで核を取ります。

1. GitHub の Settings → Developer settings → Fine-grained tokens で、トークンを作ります
   - Repository access: `agent-governance` だけ
   - Permissions: Contents の Read-only だけ
   - 期限: 1年以内
2. 使う PJ の Settings → Secrets and variables → Actions に、`AGOV_TOKEN` という名前で登録します

ここでつまずきやすい: 期限が切れると、全 PJ の CI がインストールの段階で一斉に落ちます。
期限の前に作り直してください。

最終更新: 2026-11-17
