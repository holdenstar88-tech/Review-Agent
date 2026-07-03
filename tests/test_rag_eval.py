from langchain_core.documents import Document

from scripts.rag_eval import EvalCase, _score_case


def test_score_case_passes_when_source_and_terms_match():
    case = EvalCase(
        case_id="case-1",
        query="memory high",
        expected_sources=["memory_high_usage.md"],
        expected_terms=["memory", "85%"],
    )
    docs = [
        Document(
            page_content="Memory usage above 85% requires cache and process analysis.",
            metadata={"_file_name": "memory_high_usage.md"},
        )
    ]

    result = _score_case(case, docs)

    assert result["source_hit"] is True
    assert result["term_coverage"] == 1.0
    assert result["passed"] is True


def test_score_case_fails_without_expected_source():
    case = EvalCase(
        case_id="case-2",
        query="cpu high",
        expected_sources=["cpu_high_usage.md"],
        expected_terms=["cpu"],
    )
    docs = [Document(page_content="CPU is high.", metadata={"_file_name": "memory_high_usage.md"})]

    result = _score_case(case, docs)

    assert result["source_hit"] is False
    assert result["passed"] is False
