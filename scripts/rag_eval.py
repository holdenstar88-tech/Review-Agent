"""Evaluate Review Agent RAG retrieval quality.

The script measures source hit rate and expected-term coverage for a JSONL
dataset. It is intentionally lightweight so it can run against local Milvus
after indexing the sample docs.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List

from app.config import config
from app.services.vector_store_manager import vector_store_manager


@dataclass
class EvalCase:
    case_id: str
    query: str
    expected_sources: List[str]
    expected_terms: List[str]


def load_cases(path: Path) -> List[EvalCase]:
    cases: List[EvalCase] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        payload = json.loads(line)
        cases.append(
            EvalCase(
                case_id=payload["id"],
                query=payload["query"],
                expected_sources=list(payload.get("expected_sources", [])),
                expected_terms=list(payload.get("expected_terms", [])),
            )
        )
    return cases


def _metadata_source(doc: Any) -> str:
    metadata = getattr(doc, "metadata", {}) or {}
    return str(metadata.get("_file_name") or metadata.get("source") or metadata.get("_source") or "")


def _score_case(case: EvalCase, docs: Iterable[Any]) -> Dict[str, Any]:
    docs_list = list(docs)
    sources = [_metadata_source(doc) for doc in docs_list]
    contents = "\n".join(str(getattr(doc, "page_content", "")) for doc in docs_list)

    source_hit = any(expected in source for expected in case.expected_sources for source in sources)
    matched_terms = [term for term in case.expected_terms if term.lower() in contents.lower()]
    term_coverage = len(matched_terms) / len(case.expected_terms) if case.expected_terms else 1.0
    passed = source_hit and term_coverage >= 0.5

    return {
        "id": case.case_id,
        "query": case.query,
        "sources": sources,
        "expected_sources": case.expected_sources,
        "source_hit": source_hit,
        "matched_terms": matched_terms,
        "term_coverage": round(term_coverage, 4),
        "passed": passed,
    }


def run_eval(cases: List[EvalCase], top_k: int) -> Dict[str, Any]:
    vector_store = vector_store_manager.get_vector_store()
    results: List[Dict[str, Any]] = []
    for case in cases:
        docs = vector_store.similarity_search(case.query, k=top_k)
        results.append(_score_case(case, docs))

    passed_count = sum(1 for result in results if result["passed"])
    accuracy = passed_count / len(results) if results else 0.0
    return {
        "top_k": top_k,
        "chunk_max_size": config.chunk_max_size,
        "chunk_overlap": config.chunk_overlap,
        "case_count": len(results),
        "passed_count": passed_count,
        "accuracy": round(accuracy, 4),
        "results": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run RAG retrieval evaluation.")
    parser.add_argument("--dataset", default="data/rag_eval_queries.jsonl")
    parser.add_argument("--top-k", type=int, default=config.rag_top_k)
    parser.add_argument("--output", default="")
    args = parser.parse_args()

    report = run_eval(load_cases(Path(args.dataset)), top_k=args.top_k)
    report_json = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).write_text(report_json + "\n", encoding="utf-8")
    print(report_json)


if __name__ == "__main__":
    main()
