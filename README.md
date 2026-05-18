# Review Agent

个人学习问题解决系统，基于 LangChain、LangGraph、RAG、ReAct、Plan-Execute-Replan、Multi-Agent 和 MCP 实现。

## 功能概览

- **知识库模块**：支持上传 `.txt` / `.md` 学习资料，自动切分、向量化并写入 Milvus。
- **对话 Agent**：基于 ReAct 思路接入知识库检索工具，支持普通问答、技术概念解释、报错分析和 SSE 流式响应。
- **问题解决 Agent**：基于 Plan-Execute-Replan 工作流，执行“问题理解 -> 知识检索 -> 解决步骤规划 -> 工具调用 -> 结果分析 -> 总结输出”。
- **MCP 工具集成**：保留日志查询、监控数据和扩展工具接入能力，可用于学习资料检索、问题排查和外部信息查询。

## 技术栈

- FastAPI
- LangChain / LangGraph
- DashScope Qwen
- Milvus / langchain-milvus
- MCP / langchain-mcp-adapters
- 静态前端 + SSE

## 快速启动

```powershell
uv venv
.venv\Scripts\activate
uv pip install -e .
python -m uvicorn app.main:app --host 0.0.0.0 --port 9900
```

访问：

- Web UI: http://localhost:9900
- API Docs: http://localhost:9900/docs

## 配置

在 `.env` 中配置：

```bash
DASHSCOPE_API_KEY=your-api-key
DASHSCOPE_API_BASE=https://dashscope.aliyuncs.com/compatible-mode/v1
DASHSCOPE_MODEL=qwen-max

MILVUS_HOST=localhost
MILVUS_PORT=19530

RAG_TOP_K=3
CHUNK_MAX_SIZE=800
CHUNK_OVERLAP=100
```

Milvus 可通过模板自带的 Docker Compose 启动：

```powershell
docker compose -f vector-database.yml up -d
```

## API

| 功能 | 方法 | 路径 | 说明 |
| --- | --- | --- | --- |
| 普通对话 | POST | `/api/chat` | 知识库增强的一次性回答 |
| 流式对话 | POST | `/api/chat_stream` | SSE 流式回答 |
| 问题解决 | POST | `/api/review` | Plan-Execute-Replan 问题分析流程 |
| 兼容旧入口 | POST | `/api/aiops` | 映射到 `/api/review` |
| 上传资料 | POST | `/api/upload` | 上传并索引知识库文档 |
| 索引目录 | POST | `/api/index_directory` | 批量索引目录文档 |
| 健康检查 | GET | `/api/health` | 服务状态 |

### 问题解决接口示例

```bash
curl -X POST "http://localhost:9900/api/review" \
  -H "Content-Type: application/json" \
  -d '{"session_id":"session-123","question":"LangGraph 中工具调用结果为什么没有进入最终回答？"}' \
  --no-buffer
```

SSE 事件包括：

- `status`：当前阶段状态
- `plan`：解决步骤规划
- `step_complete`：单步执行完成
- `report`：最终解决报告
- `complete`：流程完成，包含 `analysis`、`solution_plan`、`summary`
- `error`：异常信息

## 项目结构

```text
app/
  api/
    chat.py              # 对话接口
    file.py              # 知识库上传和索引
    aiops.py             # review/aiops 兼容接口
  agent/
    aiops/               # Review Agent Plan-Execute-Replan 节点
    mcp_client.py        # MCP 客户端
  services/
    rag_agent_service.py # RAG 对话 Agent
    aiops_service.py     # Review Agent 工作流服务
    vector_*             # 知识库向量化、索引、检索
  tools/
    knowledge_tool.py    # 知识库检索工具
static/
  index.html
  app.js
  styles.css
mcp_servers/
  cls_server.py
  monitor_server.py
```

## 工作流

1. Planner 理解问题，并结合知识库资料制定解决步骤。
2. Executor 执行每个步骤，必要时调用知识库、时间工具和 MCP 工具。
3. Replanner 根据执行结果判断继续、重规划或输出最终回答。
4. 最终生成 Markdown 解决报告，包含问题分析、相关知识、解决步骤、结论与复习建议。
