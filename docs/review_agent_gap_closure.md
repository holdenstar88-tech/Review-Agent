# Review Agent Gap Closure

This document records the implementation work that closes the resume gap review.

## MCP Tools

Review Agent now has four MCP server configurations:

- CLS logs: `python mcp_servers/cls_server.py` on port `8003`
- Monitor metrics: `python mcp_servers/monitor_server.py` on port `8004`
- MySQL read-only query tools: `python mcp_servers/mysql_server.py` on port `8005`
- Web search and URL text fetch tools: `python mcp_servers/web_search_server.py` on port `8006`

Set `ENABLE_MCP=true` in `.env` after starting the MCP servers.

The MySQL server only allows `SELECT`, `SHOW`, `DESCRIBE`, and `EXPLAIN` statements. Mutating SQL is rejected before execution.

## RAG Evaluation

The minimal retrieval evaluation dataset is in `data/rag_eval_queries.jsonl`.

Run it after Milvus is running and documents have been indexed:

```powershell
python scripts/rag_eval.py --top-k 3 --output logs/rag_eval_report.json
```

The report includes source hit rate, expected-term coverage, and overall accuracy. Use this report as the evidence source for claims such as "retrieval accuracy reached 85%+".

## Agent Evidence

Each Plan-Execute-RePlan execution step now appends a `Tool Evidence` section. Final answers can distinguish verified tool results from reasoning-only conclusions.
