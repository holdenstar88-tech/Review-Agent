from app.services.entity_memory_service import EntityMemoryService


def test_entity_memory_records_stable_preferences(tmp_path):
    memory_path = tmp_path / "user_profile.md"
    service = EntityMemoryService(str(memory_path))

    added = service.update_from_conversation(
        "以后都用中文回答，我主要用 FastAPI 和 LangGraph，开发时喜欢结论先行。",
        "好的。",
    )

    content = memory_path.read_text(encoding="utf-8")

    assert added
    assert "默认使用中文回答" in content
    assert "FastAPI" in content
    assert "LangGraph" in content
    assert "结论先行" in content


def test_entity_memory_deduplicates_items(tmp_path):
    memory_path = tmp_path / "user_profile.md"
    service = EntityMemoryService(str(memory_path))

    service.update_from_conversation("以后都用中文回答，我主要用 FastAPI。", "")
    service.update_from_conversation("以后都用中文回答，我主要用 FastAPI。", "")

    content = memory_path.read_text(encoding="utf-8")

    assert content.count("默认使用中文回答") == 1
    assert content.count("FastAPI") == 1
