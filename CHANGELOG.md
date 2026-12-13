# 変更履歴

## 0.2.0（未リリース）

公開に向けて、他の開発者が README だけで導入できるようにした。

- `agov init` が、組み込みの秘密情報チェックを使うルールを1件置くようにした。
  置いた直後に `verify`・`selftest`・`run` が通る
- `agov init` が、`.claude/settings.json` が無いときはフックを書くようにした。
  既にあるときは書き換えず、足す内容を表示する
- CI の雛形から、Private リポジトリ用のトークンの手順を外した
- 使用例 `examples/minimal/`・LICENSE（MIT）・英語の概要を足した

## 0.1.0

- 最初の版。段階1〜3・4種類の検証・Claude Code のフック・成果仮説の計測
