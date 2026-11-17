---
name: issue-runner
description: ai-ready ラベルの issue を古い順に1件ずつ処理し、統治の審査を通した PR を作って止まる。「issue を処理して」「/issue-runner」で使う。
---

# issue-runner

人の介入点を「`ai-ready` を付ける」と「PR をマージする」の2つに絞るための手順。
毎回まっさらな文脈で起動するので、状態は issue のラベルで持つ。

## ラベルの状態

| ラベル | 意味 | 付ける主体 |
|--------|------|-----------|
| `ai-ready` | 着手してよい、の唯一の合図 | 人 |
| `ai-working` | 作業中。この状態の issue は絶対に拾わない | runner |
| `ai-review` | PR ができた。人のマージ判断待ち | runner |
| `ai-blocked` | 審査を通せなかった、または受け入れ条件を機械で確かめられない | runner |

## 手順

1. `gh issue list --label ai-ready --state open --json number,title,body,createdAt` を古い順に並べる
2. 先行する `ai-review` の PR と触るファイルが重なる issue は後回しにする（`ai-ready` のまま残す）
3. 1件選んだら、**実装より先に** `ai-ready` を外して `ai-working` を付ける（二重処理の防止）
4. issue の受け入れ条件を、機械で確かめられる形（テスト・チェック）に書き直す。
   書き直せない場合は着手せず、理由をコメントして `ai-blocked` にする
5. ブランチを切って実装する。完了の判定は自分ではしない
6. `python -m agent_governance verify`・`selftest`・`run` をすべて通す。
   通らなければ直す。直せなければ理由をコメントして `ai-blocked` にする（baseline に逃げない）
7. PR を作り、本文に影響するルール ID・要件 ID・検証の成果物（ログ・スクリーンショット）を書く
8. `ai-working` を外して `ai-review` を付ける。**マージはしない**

## 制約

- 1件ずつ直列に処理する（どの変更がどの issue のものか追えなくなるため）
- 1回の実行で最大5件。打ち切ったことは報告に書く
- `governance/` の立法ファイルは変えない。変えるべきなら `rule_change` の issue を立てる
