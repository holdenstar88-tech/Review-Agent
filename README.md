# Review Agent

Review Agent 是一个个人学习与问题解决型 AI Agent 项目，基于 FastAPI、LangChain、LangGraph、RAG、Plan-Execute-RePlan 和可选 MCP 工具接入实现。项目面向技术学习、报错排查、资料问答和问题复盘场景，支持流式对话、知识库检索、长期偏好记忆和历史会话管理。

## 今日更新重点

- 新增亮色/暗色主题切换，前端会通过 `localStorage.review_agent_theme` 记住用户选择。
- 修复 Review 执行计划展示中 `1. 1.`、`2. 2.` 这类重复序号问题。
- 新增 Markdown 实体记忆，默认保存到 `data/entity_memory/user_profile.md`，用于记录用户语言偏好、技术栈偏好、开发风格、使用习惯和明确不喜欢的内容。
- 新增 MySQL 会话历史存储，支持新建对话后保留历史会话，并在前端展示会话列表。
- 新增对话主题自动命名，模型会根据每轮对话总结主题，作为历史会话标题展示。
- 新增历史会话搜索，当前按会话标题检索。
- 完善外部知识库接口，支持上传、批量索引和手动检索 Milvus 中的 FAQ、论文、技术文档等确定性资料。
- 新增 MySQL MCP Server 和 Web Search MCP Server，Agent 可按需调用只读 SQL 查询和联网搜索工具。
- 新增 RAG 评测脚本与样例数据，用于评估 TopK 检索效果。

## 功能概览

- **RAG 知识库**：支持上传 `.txt` / `.md` 文档，自动切分、向量化并写入 Milvus collection `biz`。
- **对话 Agent**：基于 ReAct 思路，模型可按需调用 `retrieve_knowledge` 检索外部知识，支持普通回答和 SSE 流式回答。
- **Review Agent**：基于 Plan-Execute-RePlan 工作流，执行“问题理解 -> 计划生成 -> 工具调用 -> 结果分析 -> 重规划/总结”的问题解决流程。
- **实体记忆**：使用 Markdown 文件保存长期用户偏好，每次对话前主动读取并注入模型上下文；该记忆不进入 Milvus，避免和外部知识混用。
- **历史会话**：使用 MySQL 持久化会话、消息和会话标题，支持前端恢复与按标题搜索。
- **MCP 工具扩展**：可选接入日志、监控、MySQL 只读查询、Web Search/URL 抓取等外部工具。
- **前端体验**：静态前端 + SSE，支持主题切换、流式输出、Review 计划展示、历史会话列表和搜索。

## 技术栈

- FastAPI / Uvicorn
- LangChain / LangGraph
- DashScope Qwen / DeepSeek 兼容 OpenAI API
- Milvus / PyMilvus
- MySQL / PyMySQL
- MCP / langchain-mcp-adapters
- 原生 HTML / CSS / JavaScript / SSE

## 快速启动

### 1. 安装依赖

```powershell
uv venv
.venv\Scripts\activate
uv pip install -e .
```

### 2. 配置环境变量

复制 `.env.example` 为 `.env`，至少配置模型 Key：

```powershell
Copy-Item .env.example .env
```

核心配置示例：

```bash
DASHSCOPE_API_KEY=your-api-key
DASHSCOPE_API_BASE=https://dashscope.aliyuncs.com/compatible-mode/v1
DASHSCOPE_MODEL=qwen-max

DASHSCOPE_EMBEDDING_API_KEY=your-api-key
DASHSCOPE_EMBEDDING_MODEL=text-embedding-v4

MILVUS_HOST=localhost
MILVUS_PORT=19530

MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=
MYSQL_DATABASE=review_agent

ENABLE_MCP=false
```

`.env` 中可能包含 API Key、数据库密码等敏感信息，不要提交到 GitHub。

### 3. 启动 Milvus

```powershell
docker compose -f vector-database.yml up -d
```

如遇到 Docker 提示容器名冲突，说明本机已有同名 Milvus 容器在运行或残留，需要先确认旧容器用途，再决定复用、停止或删除。

### 4. 准备 MySQL 历史会话库

项目启动时会尝试连接 MySQL 并自动初始化会话历史表。如果 MySQL 不可用，系统仍可运行，但前端会提示历史会话暂不可用。

建议创建数据库：

```sql
CREATE DATABASE review_agent
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_unicode_ci;
```

Windows 下如果遇到 `latin-1 codec can't encode characters`，通常是 MySQL 连接字符集或数据库默认字符集不正确，请确认 `.env` 中 `MYSQL_CHARSET=utf8mb4`，并使用 `utf8mb4` 创建数据库。

### 5. 启动后端

```powershell
uv run python -m uvicorn app.main:app --host 0.0.0.0 --port 9900
```

访问：

- Web UI: <http://localhost:9900>
- API Docs: <http://localhost:9900/docs>

如果端口 `9900` 被占用，可以换端口启动：

```powershell
uv run python -m uvicorn app.main:app --host 0.0.0.0 --port 9901
```

## 可选：启动 MCP 工具

MCP 默认关闭。需要使用外部工具时，先启动对应 MCP Server，再设置 `ENABLE_MCP=true`。

```powershell
uv run python mcp_servers/cls_server.py
uv run python mcp_servers/monitor_server.py
uv run python mcp_servers/mysql_server.py
uv run python mcp_servers/web_search_server.py
```

默认地址：

- CLS logs: `http://localhost:8003/mcp`
- Monitor metrics: `http://localhost:8004/mcp`
- MySQL read-only queries: `http://localhost:8005/mcp`
- Web search and URL fetch: `http://localhost:8006/mcp`

MySQL MCP 只允许只读 SQL，并拒绝更新、删除、插入、建表等变更操作。Web Search MCP 默认使用 DuckDuckGo instant answers，适合作为轻量联网检索补充。

## API 说明

| 功能 | 方法 | 路径 | 说明 |
| --- | --- | --- | --- |
| 普通对话 | POST | `/api/chat` | 一次性返回对话结果 |
| 流式对话 | POST | `/api/chat_stream` | SSE 流式返回内容、工具调用和最终答案 |
| Review 分析 | POST | `/api/review` | Plan-Execute-RePlan 问题解决流程 |
| 兼容入口 | POST | `/api/aiops` | 映射到 Review 分析流程 |
| 清空会话 | POST | `/api/chat/clear` | 清空指定会话的内存上下文 |
| 历史会话列表 | GET | `/api/chat/sessions` | 返回 MySQL 中的会话标题，可用 `q` 按标题搜索 |
| 会话详情 | GET | `/api/chat/session/{session_id}` | 查询指定会话历史 |
| 上传资料 | POST | `/api/upload` | 上传 `.txt` / `.md` 并写入 Milvus |
| 批量索引 | POST | `/api/index_directory` | 索引目录中的外部知识文档 |
| 知识检索 | POST | `/api/search` | 手动查询 Milvus TopK 结果 |
| 健康检查 | GET | `/api/health` | 查看服务状态 |

### Review 调用示例

```bash
curl -X POST "http://localhost:9900/api/review" \
  -H "Content-Type: application/json" \
  -d '{"session_id":"session-123","question":"LangGraph 中工具调用结果为什么没有进入最终回答？"}' \
  --no-buffer
```

SSE 事件包括：

- `status`：当前执行阶段
- `plan`：解决步骤计划
- `step_complete`：单步执行完成
- `report`：最终解决报告
- `complete`：流程完成
- `error`：异常信息

### 知识库检索示例

```bash
curl -X POST "http://localhost:9900/api/search" \
  -H "Content-Type: application/json" \
  -d '{"query":"Review Agent 如何索引文档？","top_k":3}'
```

## 记忆系统设计

项目将“用户偏好记忆”和“外部知识”分开存储：

- **实体记忆**：保存到 `data/entity_memory/user_profile.md`，记录长期稳定偏好，例如常用语言、技术栈、开发风格、回答习惯等。每次 `/chat`、`/chat_stream`、`/review` 请求前读取并注入上下文。
- **历史会话**：保存到 MySQL，用于恢复过往对话、展示主题标题、搜索历史会话。
- **外部知识**：保存到 Milvus，用于 FAQ、论文、技术文档、上传资料等确定性资料，由 `retrieve_knowledge` 工具按需检索。

这样可以避免把个人偏好和业务知识混在同一个向量库中，也方便分别调试和清理。

## RAG 评测

项目提供基础评测数据和脚本：

- 数据集：`data/rag_eval_queries.jsonl`
- 脚本：`scripts/rag_eval.py`

运行示例：

```powershell
uv run python scripts/rag_eval.py
```

评测脚本用于记录 Query、TopK 检索结果、命中情况和检索参数，方便对比 chunk size、overlap、TopK 等配置对召回效果的影响。

## 项目结构

```text
app/
  api/
    aiops.py                         # Review / aiops SSE 接口
    chat.py                          # 普通对话、流式对话、历史会话接口
    file.py                          # 上传、索引、知识库检索接口
    health.py                        # 健康检查
  agent/
    aiops/                           # Plan-Execute-RePlan 节点
    mcp_client.py                    # MCP 客户端
  services/
    aiops_service.py                 # Review Agent 工作流服务
    conversation_history_service.py  # MySQL 历史会话服务
    entity_memory_service.py         # Markdown 实体记忆服务
    rag_agent_service.py             # RAG 对话 Agent
    vector_*                         # 向量化、索引、检索、Milvus 管理
  tools/
    knowledge_tool.py                # retrieve_knowledge 工具
static/
  index.html                         # 前端页面
  app.js                             # 前端交互、SSE、历史会话、主题切换
  styles.css                         # 亮色/暗色主题样式
mcp_servers/
  cls_server.py                      # 日志查询 MCP
  monitor_server.py                  # 监控数据 MCP
  mysql_server.py                    # MySQL 只读查询 MCP
  web_search_server.py               # Web Search MCP
scripts/
  rag_eval.py                        # RAG 评测脚本
docs/
  review_agent_gap_closure.md        # 简历差距闭环说明
```

## 测试

常用检查：

```powershell
uv run python -m compileall -q app mcp_servers
uv run pytest
```

针对今天新增内容，可重点验证：

- 切换亮色/暗色模式后刷新页面，主题仍保持。
- Review 输出计划不再出现重复编号。
- 输入“以后都用中文回答，我主要用 FastAPI 和 LangGraph”，确认实体记忆 Markdown 被更新。
- 新建对话后历史会话仍存在，且可以按标题搜索。
- 上传 `.md` / `.txt` 文件后调用 `/api/search` 能返回相关 chunk。
- 开启 MCP 后，Agent 能按需调用 MySQL 只读查询或 Web Search 工具。

## GitHub 提交注意事项

不要提交以下内容：

- `.env`
- API Key、数据库密码、Token
- `data/entity_memory/user_profile.md`
- 本地上传的私有资料
- `__pycache__/`、日志、运行时缓存

项目已通过 `.gitignore` 忽略实体记忆目录，避免把个人偏好文件误传到 GitHub。
