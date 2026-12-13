# agent-governance

AI エージェントに開発を任せ、人はループの外から監督するための統治レイヤーです。
Claude Code のフックと CI で、「書かれているルール」を「効いているルール」にします。

> **English summary** — A small governance layer for projects where AI agents (Claude Code) write
> most of the code. Every rule must be paired with an executable check; each check must prove it
> both flags a violation and stays silent on clean code. Hooks stop the agent from finishing with
> new violations and from editing the rules themselves. Install with
> `pip install "git+https://github.com/Yuranosuke311/agent-governance@v0.2.0"`, then run
> `agov init`. Docs are in Japanese.

## 誰向けか・何が得られるか

Claude Code などの AI エージェントに、実装の大半を任せている開発者向けです。

- CLAUDE.md に書いたルールが守られず、同じ形の不具合が何度も戻ってくる
- AI が「完了しました」と言っても、本当に検査を通ったのか分からない
- AI がテストやルールを緩めて、帳尻を合わせてしまう

こうした問題を、プロンプトの工夫ではなく**機械の検証**で止めます。
導入すると、次の3つが手に入ります。

| 仕組み | 何をするか |
|--------|-----------|
| 立法（`governance/`） | ルールと検証を対にして登録する。検証の無いルールは登録できない |
| 司法（`agov run`・CI） | 検証を実行して合否を出す。実装した AI 自身には判定させない |
| フック（Claude Code） | 違反が残ったまま AI が作業を終えるのを止める。ルールのファイルを AI に編集させない |

## なぜ作るか

人が全部の判断点に立ち会うと続きません。放し飼いにすると、同じ形の不具合が戻ってきます。
必要なのは AI を信頼することではなく、**AI の出力を機械で検証できること**です。

前提は1つだけです。

> 書かれているルールと、効いているルールは別物である。

そのため、検証を持たないルールは登録できません。チェックが違反を本当に検出できるかも、
毎回確かめます。

## 5分で試す

必要なもの: Python 3.11 以上、Git。フックを使うには [Claude Code](https://docs.claude.com/en/docs/claude-code) も要ります。

### 1. インストールする

目的: `agov` コマンドと、フックが呼ぶ `python -m agent_governance` を使えるようにします。

```bash
pip install "git+https://github.com/Yuranosuke311/agent-governance@v0.2.0"
```

ここでつまずきやすい: フックは、Claude Code を起動したシェルの `python` で実行されます。
仮想環境に入れた場合は、その仮想環境を有効にしてから Claude Code を起動してください。
`python` が無く `python3` だけの環境では、`.claude/settings.json` のコマンドを `python3` に直します。

### 2. 雛形を置く

目的: 自分のプロジェクトに、統治の設定とフックを置きます。プロジェクトの根で実行します。

```bash
cd your-project
agov init --tier 1
```

次のファイルができます。既にあるファイルは上書きしません。

```
governance/
├── governance.yaml   ← 段階と設定
├── authority.yaml    ← ルールと検証の対応（最初の1件が入っている）
├── checks.py         ← PJ 固有のチェック
├── selftest.yaml     ← チェックの検出力の証明
├── constitution.md   ← 最上位の規範（人に留保する事項など）
└── baseline.json     ← 既知違反の台帳
.claude/settings.json ← フック（無いときだけ作る）
.github/workflows/governance.yml
.github/pull_request_template.md
```

`.claude/settings.json` が既にある場合は書き換えません。足すべき `hooks` が表示されるので、
**人が**手で足してください。フックは AI を縛る仕組みなので、AI 自身には書かせません。

### 3. 確かめる

目的: 置いた直後の状態で、3つの検査がすべて通ることを確認します。

```bash
agov verify     # ルールに実行できる検証が紐づいているか
agov selftest   # チェックが違反を検出し、守っている断片では沈黙するか
agov run        # 司法審査（プロジェクト全体）
```

3つとも ✅ になれば導入は完了です。

### 4. 違反を入れてみる

目的: 検証が本当に効いていることを、自分の目で確かめます。

```bash
echo 'API_KEY = "a8f3k2m9q7w1z5x0"' > leak.py
agov run        # ❌ 新規違反 1 件（RULE-SEC-001）
rm leak.py
```

Claude Code の中で同じことをすると、Stop フックが作業の完了を止め、違反を直すよう AI に返します。

## 自分のルールを足す

完成形は [`examples/minimal/`](examples/minimal/) にあります。print の禁止を PJ 固有のチェックとして足した例です。

### 1. チェックを書く

目的: ルールを機械で判定できる形にします。`governance/checks.py` に関数を足し、`CHECKS` に登録します。

```python
from agent_governance import CheckContext, Finding


def no_print(ctx: CheckContext) -> list[Finding]:
    findings = []
    for rel, text in ctx.texts():  # ctx.trees() なら Python の AST が取れる
        for lineno, line in enumerate(text.splitlines(), start=1):
            if line.strip().startswith("print("):
                findings.append(Finding("no_print", rel, lineno, "logging を使う", "print", rel))
    return findings


CHECKS = {"no_print": no_print}
```

### 2. 検出力を証明する

目的: チェックが「違反で発火し、正しいコードでは黙る」ことを示します。`governance/selftest.yaml` に両方のケースを書きます。

```yaml
cases:
  - check: no_print
    label: print を検出する
    filename: src/fixture.py
    should_flag: true
    source: |
      print("debug")
  - check: no_print
    label: logging は検出しない
    filename: src/fixture.py
    should_flag: false
    source: |
      import logging
      logging.getLogger(__name__).info("ok")
```

### 3. ルールとして登録する

目的: チェックをルールに紐づけ、どこに効くかを宣言します。`governance/authority.yaml` に足します。

```yaml
  - id: RULE-LOG-001
    title: print でログを出さない
    authority: governance/constitution.md#第2条   # ルールの根拠（ファイル#見出し）
    rationale: |
      print はログレベルも出力先も制御できない。
    scope: ["src/**/*.py"]
    enforced_by:
      - kind: deterministic
        check: no_print
```

ここでつまずきやすい: `scope` に一致するファイルが1つも無いと、`verify` が失敗します。
「どこにも効かないルール」を登録させないためです。

### 4. もう一度確かめる

```bash
agov verify && agov selftest && agov run
```

## 段階

PJ の重さに合わせて選びます。上の段階は下の段階の要件をすべて含みます。
`agov tiers` で全文を表示できます。段階は `governance/governance.yaml` の `tier` で変えます。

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

組み込みのチェックは `no_hardcoded_secrets`（API キー・トークン・秘密鍵の直書き）です。

## フックの動き

| フック | タイミング | 動き |
|--------|-----------|------|
| `hook protect` | PreToolUse | `governance/` の立法ファイルを AI が編集しようとしたら拒否する。チェックの実装や `.claude/settings.json` の編集は人に確認する |
| `hook gate` | Stop | 変更したファイルを司法審査にかけ、新規違反があれば作業の完了を止めて AI に返す |

人が自分で立法ファイルを直すときは、Claude Code を使わずに編集します。
Claude Code 経由で直す必要がある場合は、環境変数 `GOVERNANCE_HUMAN=1` を付けて起動すると `protect` の拒否が外れます。

## CI

`agov init` が置く `.github/workflows/governance.yml` が、PR と main への push で
`verify`・`selftest`・`run` を実行します。ローカルのフックは外せますが、CI は外せません。
`package-lock.json` がある PJ では、ESLint を使えるように Node も入れます。

## コマンド一覧

`agov <コマンド>` と `python -m agent_governance <コマンド>` は同じです。

| コマンド | 役割 |
|---------|------|
| `init --tier N` | 雛形を置く |
| `verify` | ルールと検証の対応・段階の要件・仕様の証明率を検査する |
| `selftest` | チェックの検出力を確かめる |
| `run [--changed ファイル...]` | 司法審査（`--format json`・`--no-write` あり） |
| `hook protect` / `hook gate` | Claude Code のフック |
| `metrics --since --until` | 成果仮説の指標を集計する |
| `tiers` | 段階の定義を表示する |

どのコマンドも、カレントから親へ `governance/governance.yaml` を探して PJ の根を決めます。
`--root パス` で直接指定もできます。

## 既存の統治を持つ PJ

既存の実装はそのまま使えます。`governance/governance.yaml` で、既存のチェックとケースを指します。

```yaml
checks:
  - tools.governance.registry:CHECKS
selftest_cases:
  - tools.governance.selftest:CASES
```

既知の違反をすぐには直せない場合は、`governance/baseline.json` に issue 番号つきで載せます。
載せた違反は審査を落としませんが、直ったのに台帳に残っていると `run` が失敗します。

## 効果を測る

AI に任せた結果が良くなっているかを、PR の数字で確かめます。
人が手でコードを直した PR には、人が `human-edited` ラベルを付けます。
月ごとに次を実行すると、`governance/reports/` に結果が残ります（[GitHub CLI](https://cli.github.com/) が必要です）。

```bash
agov metrics --since 2027-01-01 --until 2027-01-31
```

判断の基準は `governance.yaml` の `hypothesis` で変えられます。既定値は仮置きです。

| 結果 | 判断 |
|------|------|
| 手で直した割合 20% 以下、かつ revert 率 2% 以下 | 継続 |
| 手で直した割合が 50% を超える | ルール化の対象を見直す |
| それ以外 | 様子見 |
| マージされた PR が 10 件未満 | 判断保留 |

## 既知の制約

- TypeScript のチェックは正規表現で読む範囲に限ります。誤検知が増えたら ESLint のカスタムルールへ移してください
- `command` は空白で区切って実行します。引用符を含むコマンドは、スクリプトにまとめてください
- フックは Claude Code 向けです。ほかのエージェントでは、CI の審査だけが効きます
- このリポジトリを Private にフォークして使う場合、CI の雛形の `pip install` が認証で失敗します。
  読み取り専用のトークンを Secrets に登録し、取得元の URL に付けてください

## 開発に参加する

Issue・PR を歓迎します。

```bash
git clone https://github.com/Yuranosuke311/agent-governance.git
cd agent-governance
pip install -e ".[dev]"
pytest -q
ruff check . && ruff format --check .
```

変更履歴は [CHANGELOG.md](CHANGELOG.md) にあります。

## ライセンス

[MIT](LICENSE)

連絡先: [X](https://x.com/DyIaBlZHsZYhvjE)・または GitHub の Issue

最終更新: 2026-12-14
