# MCP Servers

这些 MCP 服务为 Review Agent 提供可选工具能力。当前实现仍以模拟数据为主，可用于学习问题分析、日志检索、技术排查和扩展工具调用演示。

## 服务列表

### CLS Server (`cls_server.py`)

日志查询服务，默认端口 `8003`。

主要工具：

- `get_current_timestamp`
- `get_topic_info_by_name`
- `search_log`
- `search_service_logs`
- `analyze_log_pattern`

### Monitor Server (`monitor_server.py`)

监控与历史信息服务，默认端口 `8004`。

主要工具：

- `query_cpu_metrics`
- `query_memory_metrics`
- `query_process_list`
- `search_historical_tickets`
- `get_service_info`
- `list_all_services`

## 启动

```powershell
python mcp_servers/cls_server.py
python mcp_servers/monitor_server.py
```

## Review Agent 使用场景

```text
用户: LangGraph 工具调用结果没有进入最终回答，应该怎么排查？

Agent 可执行:
1. retrieve_knowledge() 检索内部笔记和报错记录
2. search_log() 查询相关日志样例
3. search_historical_tickets() 查找历史问题记录
4. analyze_log_pattern() 分析错误模式
5. 结合检索结果生成问题分析、解决步骤和复习建议
```

## 说明

当前 MCP 服务返回模拟数据。生产环境需要替换为真实日志平台、数据库、搜索服务或学习资料系统的 API。
