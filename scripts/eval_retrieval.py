#!/usr/bin/env python3
"""Eval-харнесс retrieval (R-2/R-8).

Пример:
  python scripts/eval_retrieval.py --index artifacts/index \
      --queries data/eval/retrieval_queries.json --mode hybrid \
      --json-out reports/retrieval_eval_hybrid.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gym_ai.retrieval import metrics
from gym_ai.retrieval.config import RetrievalConfig
from gym_ai.retrieval.query_understanding import normalize
from gym_ai.retrieval.retrieval_service import RetrievalService


def _load_queries(path: str) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, list):
        return {"version": "1.0", "queries": data}
    return data


def _format_float(value: float) -> str:
    return f"{value:.3f}"


def _avg(rows: list[dict[str, float]], keys: list[str]) -> dict[str, float]:
    if not rows:
        return {k: 0.0 for k in keys}
    return {k: sum(r[k] for r in rows) / len(rows) for k in keys}


def _metrics_for(retrieved: list[dict[str, str]], relevant: list[dict[str, Any]]) -> dict[str, float]:
    return {
        "recall@5": metrics.recall_at_k(retrieved, relevant, 5),
        "recall@10": metrics.recall_at_k(retrieved, relevant, 10),
        "mrr@10": metrics.reciprocal_rank_at_k(retrieved, relevant, 10),
        "ndcg@10": metrics.ndcg_at_k(retrieved, relevant, 10),
    }


def evaluate(
    queries_data: dict[str, Any],
    service: RetrievalService,
    k: int = 10,
    use_query_understanding: bool = True,
) -> dict[str, Any]:
    per_query: list[dict[str, Any]] = []
    latencies: list[float] = []

    for item in queries_data["queries"]:
        query_text = item["query"]
        relevant = item["relevant"]
        detected_filters: dict[str, Any] = {}
        expansions: list[str] = []
        kind_used = "all"
        if use_query_understanding:
            clean, filters, meta = normalize(query_text)
            detected_filters = filters.model_dump()
            expansions = meta.get("expansions", [])
            started = time.perf_counter()
            docs = service.retriever.search_with_fallback(
                clean, k=k, filters=filters, kind=meta.get("kind", "all")
            )
            latency_ms = (time.perf_counter() - started) * 1000
        else:
            started = time.perf_counter()
            docs = service.retriever.search(query_text, k=k, kind="all")
            latency_ms = (time.perf_counter() - started) * 1000
        latencies.append(latency_ms)

        retrieved = [{"kind": d.kind, "id": d.id, "score": round(d.score, 5)} for d in docs]
        q_metrics = _metrics_for(retrieved, relevant)
        kind_used = meta.get("kind", "all") if use_query_understanding else "all"

        # Срезы по kind: фильтруем и разметку, и выдачу по kind.
        kind_metrics: dict[str, dict[str, float]] = {}
        for kind in ("exercise", "knowledge"):
            rel_k = [r for r in relevant if r.get("kind") == kind]
            if not rel_k:
                continue
            ret_k = [r for r in retrieved if r["kind"] == kind]
            kind_metrics[kind] = _metrics_for(ret_k, rel_k)

        per_query.append(
            {
                "id": item.get("id"),
                "query": query_text,
                "category": item.get("category"),
                "metrics": q_metrics,
                "latency_ms": round(latency_ms, 2),
                "retrieved": retrieved,
                "relevant": relevant,
                "detected_filters": detected_filters,
                "expansions": expansions,
                "kind": kind_used,
                "kind_metrics": kind_metrics,
            }
        )

    keys = ["recall@5", "recall@10", "mrr@10", "ndcg@10"]
    overall = _avg([q["metrics"] for q in per_query], keys)
    overall.update(metrics.latency_stats(latencies))

    by_category: dict[str, dict[str, float]] = {}
    by_category_rows: dict[str, list[dict[str, float]]] = defaultdict(list)
    for q in per_query:
        by_category_rows[str(q["category"])].append(q["metrics"])
    for cat, rows in sorted(by_category_rows.items()):
        by_category[cat] = _avg(rows, keys)

    by_kind: dict[str, dict[str, float]] = {}
    for kind in ("exercise", "knowledge"):
        rows = [q["kind_metrics"][kind] for q in per_query if kind in q["kind_metrics"]]
        if rows:
            entry = _avg(rows, keys)
            entry["n_queries"] = len(rows)
            by_kind[kind] = entry

    # Ошибки для error analysis R-8: recall@5 < 1
    failures = [
        {
            "id": q["id"],
            "query": q["query"],
            "category": q["category"],
            "recall@5": q["metrics"]["recall@5"],
            "mrr@10": q["metrics"]["mrr@10"],
            "ndcg@10": q["metrics"]["ndcg@10"],
            "retrieved": [f"{r['kind']}:{r['id']}" for r in q["retrieved"]],
            "relevant": [f"{r['kind']}:{r['id']}" for r in q["relevant"]],
            "detected_filters": q["detected_filters"],
        }
        for q in per_query
        if q["metrics"]["recall@5"] < 1.0
    ]

    return {
        "version": queries_data.get("version", "1.0"),
        "n_queries": len(per_query),
        "config": {
            "mode": service.retriever.config.mode,
            "embedding_model": service.retriever.embedder.model_name,
            "k": k,
            "use_query_understanding": use_query_understanding,
            "min_score": service.retriever.config.min_score,
        },
        "overall": overall,
        "by_category": by_category,
        "by_kind": by_kind,
        "failures": failures,
        "queries": per_query,
    }


def render_markdown(result: dict[str, Any], title: str = "Retrieval evaluation") -> str:
    o = result["overall"]
    cfg = result["config"]
    lines = [
        f"# {title}",
        "",
        f"- Конфиг: mode={cfg['mode']}, embedding={cfg['embedding_model']}, "
        f"QU={cfg['use_query_understanding']}, запросов={result['n_queries']}",
        "",
        "## Overall",
        "",
        "| Recall@5 | Recall@10 | MRR@10 | nDCG@10 | p50, ms | p95, ms |",
        "|---|---|---|---|---|---|",
        f"| {_format_float(o['recall@5'])} | {_format_float(o['recall@10'])} | "
        f"{_format_float(o['mrr@10'])} | {_format_float(o['ndcg@10'])} | "
        f"{o.get('p50_ms', 0):.1f} | {o.get('p95_ms', 0):.1f} |",
        "",
        "## По категориям",
        "",
        "| Категория | Recall@5 | MRR@10 | nDCG@10 |",
        "|---|---|---|---|",
    ]
    for cat, m in result["by_category"].items():
        lines.append(
            f"| {cat} | {_format_float(m['recall@5'])} | {_format_float(m['mrr@10'])} | "
            f"{_format_float(m['ndcg@10'])} |"
        )
    lines += [
        "",
        "## По kind",
        "",
        "| Kind | Запросов | Recall@5 | MRR@10 | nDCG@10 |",
        "|---|---|---|---|---|",
    ]
    for kind, m in result["by_kind"].items():
        lines.append(
            f"| {kind} | {int(m.get('n_queries', 0))} | {_format_float(m['recall@5'])} | "
            f"{_format_float(m['mrr@10'])} | {_format_float(m['ndcg@10'])} |"
        )
    lines += ["", f"## Ошибки (Recall@5 < 1): {len(result['failures'])}", ""]
    for f in result["failures"]:
        lines.append(
            f"- **{f['id']}** ({f['category']}) {f['query']} — R@5={f['recall@5']:.2f}, "
            f"MRR={f['mrr@10']:.2f}; top: {', '.join(f['retrieved'][:5])}"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate retrieval on golden set")
    parser.add_argument("--index", default="artifacts/index")
    parser.add_argument("--queries", default="data/eval/retrieval_queries.json")
    parser.add_argument("--mode", default=None, choices=["dense", "hybrid", "hybrid_rerank"])
    parser.add_argument("--k", type=int, default=10)
    parser.add_argument("--no-qu", action="store_true", help="Отключить query understanding")
    parser.add_argument("--json-out", default=None)
    parser.add_argument("--md-out", default=None)
    parser.add_argument("--title", default="Retrieval evaluation")
    args = parser.parse_args()

    config = RetrievalConfig.from_env()
    if args.mode:
        config.mode = args.mode
    service = RetrievalService(index_dir=args.index, config=config)
    queries = _load_queries(args.queries)
    result = evaluate(queries, service, k=args.k, use_query_understanding=not args.no_qu)
    md = render_markdown(result, title=args.title)
    print(md)
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"[eval] JSON saved: {out}")
    if args.md_out:
        out = Path(args.md_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md + "\n", encoding="utf-8")
        print(f"[eval] MD saved: {out}")
    o = result["overall"]
    passed = o["recall@5"] >= 0.80 and o["mrr@10"] >= 0.65 and o["ndcg@10"] >= 0.65
    print(f"[eval] thresholds: {'PASS' if passed else 'FAIL'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
