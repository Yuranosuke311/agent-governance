# 使用例: minimal

`agov init --tier 2` で置いた雛形に、PJ 固有のルールを1件足した完成形です。

| ファイル | 足したもの |
|---------|-----------|
| `governance/authority.yaml` | `RULE-LOG-001`（print でログを出さない） |
| `governance/checks.py` | チェック `no_print`（AST で print の呼び出しを探す） |
| `governance/selftest.yaml` | 検出するケース1件・沈黙するケース2件 |
| `src/app.py` | 審査される側のコード |

## 動かす

```bash
cd examples/minimal
agov verify
agov selftest
agov run --no-write
```

3つとも ✅ になります。`src/` に `print("x")` を書いたファイルを置くと、`run` が
`RULE-LOG-001` の違反として報告します。
