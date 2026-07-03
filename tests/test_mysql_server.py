import pytest

from mcp_servers.mysql_server import _validate_read_only


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM documents",
        "show tables",
        "DESCRIBE documents",
        "EXPLAIN SELECT * FROM documents",
    ],
)
def test_validate_read_only_accepts_safe_statements(sql):
    _validate_read_only(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM documents",
        "SELECT * FROM documents; DROP TABLE documents",
        "UPDATE documents SET title = 'x'",
        "CALL rebuild_index()",
    ],
)
def test_validate_read_only_rejects_mutating_statements(sql):
    with pytest.raises(ValueError):
        _validate_read_only(sql)
