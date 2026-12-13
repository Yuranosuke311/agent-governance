"""GitHub リポジトリの利用状況を CSV に貯める。

GitHub のトラフィック（訪問者・クローン）は直近14日分しか残らない。
週1回このスクリプトを実行し、日ごとの値と、その時点の Star などを追記しておく。

使い方:
    python scripts/traffic_snapshot.py Yuranosuke311/agent-governance
    python scripts/traffic_snapshot.py OWNER/REPO --out D:/metrics

出力（既定は ~/.agov-metrics/OWNER_REPO/）:
    traffic.csv  日ごとの views・unique_views・clones・unique_clones（同じ日付は上書き）
    summary.csv  実行日ごとの stars・forks・watchers・外部からの issue / PR の数

前提: GitHub CLI（gh）でログイン済みで、対象リポジトリへの push 権限があること。
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import subprocess
from pathlib import Path

TRAFFIC_FIELDS = ["date", "views", "unique_views", "clones", "unique_clones"]
SUMMARY_FIELDS = ["date", "stars", "forks", "watchers", "external_issues", "external_prs"]


def gh_json(*args: str) -> object:
    """gh を実行し、JSON の出力を返す。

    Raises:
        subprocess.CalledProcessError: gh が失敗した場合
    """
    result = subprocess.run(
        ["gh", *args], capture_output=True, text=True, encoding="utf-8", check=True, timeout=60
    )
    return json.loads(result.stdout)


def daily_traffic(repo: str) -> dict[str, dict[str, int]]:
    """直近14日の日ごとの訪問者・クローン数（キーは YYYY-MM-DD）。"""
    rows: dict[str, dict[str, int]] = {}
    for kind, total, unique in (("views", "views", "unique_views"), ("clones", "clones", "unique_clones")):
        data = gh_json("api", f"repos/{repo}/traffic/{kind}")
        for day in data.get(kind, []):  # type: ignore[union-attr]
            row = rows.setdefault(day["timestamp"][:10], {})
            row[total] = day["count"]
            row[unique] = day["uniques"]
    return rows


def summary(repo: str) -> dict[str, int]:
    """その時点の Star・Fork・Watcher と、オーナー以外が作った issue / PR の数。"""
    info = gh_json("api", f"repos/{repo}")
    owner = repo.split("/", 1)[0].lower()

    def external(kind: str) -> int:
        items = gh_json(kind, "list", "--repo", repo, "--state", "all", "--limit", "1000", "--json", "author")
        return sum(1 for i in items if (i.get("author") or {}).get("login", "").lower() != owner)  # type: ignore[union-attr]

    return {
        "stars": info["stargazers_count"],  # type: ignore[index]
        "forks": info["forks_count"],  # type: ignore[index]
        "watchers": info["subscribers_count"],  # type: ignore[index]
        "external_issues": external("issue"),
        "external_prs": external("pr"),
    }


def merge_traffic(path: Path, fresh: dict[str, dict[str, int]]) -> int:
    """traffic.csv に日ごとの値を合わせる。同じ日付は新しい値で上書きする。追加・更新した日数を返す。"""
    rows: dict[str, dict[str, str]] = {}
    if path.is_file():
        with path.open(encoding="utf-8", newline="") as f:
            rows = {r["date"]: r for r in csv.DictReader(f)}
    for date, values in fresh.items():
        rows[date] = {"date": date, **{k: str(values.get(k, 0)) for k in TRAFFIC_FIELDS[1:]}}
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=TRAFFIC_FIELDS)
        writer.writeheader()
        writer.writerows(rows[d] for d in sorted(rows))
    return len(fresh)


def append_summary(path: Path, values: dict[str, int], today: str) -> None:
    """summary.csv に今日の行を足す。同じ日に2回実行したら、その日の行を置き換える。"""
    rows: list[dict[str, str]] = []
    if path.is_file():
        with path.open(encoding="utf-8", newline="") as f:
            rows = [r for r in csv.DictReader(f) if r["date"] != today]
    rows.append({"date": today, **{k: str(v) for k, v in values.items()}})
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=SUMMARY_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="GitHub の利用状況を CSV に貯める")
    parser.add_argument("repo", help="OWNER/REPO")
    parser.add_argument("--out", help="出力先（既定: ~/.agov-metrics/OWNER_REPO）")
    args = parser.parse_args()

    out = Path(args.out) if args.out else Path.home() / ".agov-metrics" / args.repo.replace("/", "_")
    out.mkdir(parents=True, exist_ok=True)
    today = dt.date.today().isoformat()

    days = merge_traffic(out / "traffic.csv", daily_traffic(args.repo))
    values = summary(args.repo)
    append_summary(out / "summary.csv", values, today)
    print(f"保存: {out}（トラフィック {days} 日分）")
    print(", ".join(f"{k}={v}" for k, v in values.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
