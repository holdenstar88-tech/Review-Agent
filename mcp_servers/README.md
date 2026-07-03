# MCP Servers

These optional MCP services let Review Agent call external tools during Chat
ReAct and Plan-Execute-RePlan workflows.

## Servers

- CLS logs: `python mcp_servers/cls_server.py` at `http://localhost:8003/mcp`
- Monitor metrics: `python mcp_servers/monitor_server.py` at `http://localhost:8004/mcp`
- MySQL read-only queries: `python mcp_servers/mysql_server.py` at `http://localhost:8005/mcp`
- Web search and URL fetch: `python mcp_servers/web_search_server.py` at `http://localhost:8006/mcp`

Set `ENABLE_MCP=true` in `.env` after starting the servers you want to expose.

## MySQL Tools

- `mysql_health_check`
- `list_mysql_tables`
- `describe_mysql_table`
- `query_mysql`

The MySQL server rejects mutating SQL and only allows one read-only statement per
tool call. Configure it with `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`,
`MYSQL_PASSWORD`, and `MYSQL_DATABASE`.

## Web Search Tools

- `web_search`
- `fetch_url_text`

The search server uses DuckDuckGo instant answers by default. Results can be
sparse for niche queries, so the Agent should state when external evidence is
insufficient.
