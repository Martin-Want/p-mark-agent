# pmark Agent 助手技术方案 (Python 版)

**作者：** Manus AI
**日期：** 2025年12月15日

---

## 1. 概述

本方案基于之前设计的[系统架构](./pmark_agent_architecture.md)，提供一个使用 Python 技术栈实现的 pmark Agent 助手落地技术方案。我们将采用 FastAPI 作为核心框架，充分利用其异步特性和高性能，构建一个现代化的、响应迅速的微服务系统。Python 在 AI 和数据科学生态中的绝对优势，使其成为开发 Agent 类产品的首选语言。

## 2. 技术栈选型

| 分类 | 技术 | 说明 |
| :--- | :--- | :--- |
| **核心框架** | FastAPI | 高性能的现代 Python Web 框架，原生支持异步，非常适合 I/O 密集型应用。 |
| **服务间通信** | HTTPX | 功能强大的异步 HTTP 客户端，用于服务间的 RESTful API 调用。 |
| **数据库** | PostgreSQL | 功能强大的开源关系型数据库。 |
| **ORM 框架** | SQLAlchemy 2.0 (with AsyncIO) | 提供了强大的异步 ORM 能力，与 FastAPI 完美结合。 |
| **向量数据库** | Milvus | 开源的向量数据库，提供成熟的 Python SDK (`pymilvus`)。 |
| **消息队列** | RabbitMQ | 成熟可靠的消息中间件，使用 `aio-pika` 库进行异步交互。 |
| **认证授权** | `python-jose` + FastAPI `Depends` | 用于 JWT 的生成、解析和依赖注入式的权限验证。 |
| **依赖管理** | Poetry / Pip + requirements.txt | Poetry 提供更强大的依赖管理和虚拟环境控制。 |
| **容器化** | Docker | 用于打包和部署应用。 |
| **LLM 框架** | LangChain / LlamaIndex | (可选) 可用于快速集成 LLM、上下文管理和工具调用，简化开发。 |

## 3. 项目结构 (Monorepo)

```
pmark-agent-py/
├── pyproject.toml          # Poetry 依赖管理文件
├── agent_core_service/
│   ├── app/
│   │   ├── main.py         # FastAPI 应用入口
│   │   ├── api/            # API 路由
│   │   ├── services/       # 业务逻辑
│   │   └── models/         # 数据模型
├── llm_service/
│   └── ...
├── tool_service/
│   └── ...
├── common/
│   └── ...                 # 共享的 Pydantic 模型等
└── docker-compose.yml      # 本地开发环境编排
```

## 4. 核心服务实现

### 4.1. Agent Core Service (FastAPI)

**主要依赖**：`fastapi`, `uvicorn`, `httpx`, `sqlalchemy[asyncpg]`, `aio-pika`, `pymilvus`

**核心逻辑实现** (`main.py` 和 `services/task_service.py`)：

`main.py`:
```python
from fastapi import FastAPI, BackgroundTasks
from uuid import UUID
from .services.task_service import AgentTaskService

app = FastAPI()

@app.post("/api/agent/tasks/sync")
async def process_sync_task(user_input: str):
    service = AgentTaskService()
    return await service.process_sync_task(user_input)

@app.post("/api/agent/tasks/async")
async def process_async_task(user_input: str, background_tasks: BackgroundTasks):
    service = AgentTaskService()
    task_id = await service.create_async_task(user_input)
    # 使用 FastAPI 的后台任务处理，更简单的场景
    # 对于需要持久化和重试的复杂任务，建议使用消息队列
    background_tasks.add_task(service.handle_async_task, task_id)
    return {"task_id": task_id}
```

`services/task_service.py`:
```python
import httpx
from uuid import UUID
from ..db import get_session
from ..models import AgentTask

class AgentTaskService:
    LLM_SERVICE_URL = "http://llm-service/api/llm"
    TOOL_SERVICE_URL = "http://tool-service/api/tools"

    async def process_sync_task(self, user_input: str):
        async with httpx.AsyncClient() as client:
            # 1. 任务规划
            plan_response = await client.post(f"{self.LLM_SERVICE_URL}/plan", json={"input": user_input})
            plan = plan_response.json()

            # 2. 工具执行
            tool_response = await client.post(f"{self.TOOL_SERVICE_URL}/execute", json={
                "tool_name": plan["tool_name"],
                "params": plan["tool_params"]
            })
            tool_result = tool_response.json()

            # 3. 结果生成
            answer_response = await client.post(f"{self.LLM_SERVICE_URL}/generate", json={
                "plan": plan,
                "tool_result": tool_result
            })
            return answer_response.json()

    async def create_async_task(self, user_input: str) -> UUID:
        async with get_session() as session:
            task = AgentTask(user_input=user_input, status="PENDING")
            session.add(task)
            await session.commit()
            await session.refresh(task)
            # 此处可以改为发送消息到 RabbitMQ
            return task.id

    async def handle_async_task(self, task_id: UUID):
        # ... 执行核心逻辑 ...
        result = await self.process_sync_task("some_input_from_db")
        # ... 更新数据库 ...
```

### 4.2. LLM Service (FastAPI)

**职责**：封装对不同 LLM API 的调用。

**实现思路**：使用策略模式，代码结构清晰。

`services/llm_provider.py`:
```python
from abc import ABC, abstractmethod

class LLMProvider(ABC):
    @abstractmethod
    async def generate(self, prompt: str) -> str:
        pass

class OpenAIProvider(LLMProvider):
    async def generate(self, prompt: str) -> str:
        # ... 调用 OpenAI API ...
        return "Response from OpenAI"

class ClaudeProvider(LLMProvider):
    async def generate(self, prompt: str) -> str:
        # ... 调用 Anthropic API ...
        return "Response from Claude"

PROVIDER_MAP = {
    "openai": OpenAIProvider(),
    "claude": ClaudeProvider()
}

def get_provider(provider_name: str) -> LLMProvider:
    return PROVIDER_MAP[provider_name]
```

`main.py`:
```python
from fastapi import FastAPI
from .services.llm_provider import get_provider

app = FastAPI()

@app.post("/api/llm/generate")
async def generate(provider_name: str, prompt: str):
    provider = get_provider(provider_name)
    return await provider.generate(prompt)
```

### 4.3. Tool Service (FastAPI)

**职责**：动态加载和执行工具。

**实现思路**：利用 Python 的动态特性，可以从特定目录动态导入工具模块。

`tools/base.py`:
```python
from abc import ABC, abstractmethod
from typing import Any, Dict

class BaseTool(ABC):
    name: str
    description: str

    @abstractmethod
    async def execute(self, params: Dict[str, Any]) -> Any:
        pass
```

`tools/web_search.py`:
```python
from .base import BaseTool

class WebSearchTool(BaseTool):
    name = "web_search"
    description = "Searches the web for a given query."

    async def execute(self, params: dict) -> str:
        query = params.get("query")
        # ... 执行搜索逻辑 ...
        return f"Search results for {query}"
```

`services/tool_executor.py`:
```python
import importlib
import pkgutil
from .. import tools # 导入 tools 包

class ToolExecutor:
    def __init__(self):
        self.tools = self._discover_tools()

    def _discover_tools(self):
        discovered_tools = {}
        for _, name, _ in pkgutil.iter_modules(tools.__path__, tools.__name__ + "."):
            module = importlib.import_module(name)
            for item_name in dir(module):
                item = getattr(module, item_name)
                if isinstance(item, type) and issubclass(item, tools.base.BaseTool) and item is not tools.base.BaseTool:
                    tool_instance = item()
                    discovered_tools[tool_instance.name] = tool_instance
        return discovered_tools

    async def execute(self, tool_name: str, params: dict):
        if tool_name not in self.tools:
            raise ValueError(f"Tool {tool_name} not found.")
        return await self.tools[tool_name].execute(params)
```

## 5. 数据库集成

### 5.1. 关系型数据库 (PostgreSQL + SQLAlchemy)

`models.py`:
```python
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import String, Text
from uuid import UUID, uuid4

class Base(DeclarativeBase):
    pass

class AgentTask(Base):
    __tablename__ = "agent_tasks"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_input: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(50))
    result: Mapped[str] = mapped_column(Text, nullable=True)
```

`database.py` (数据库会话管理):
```python
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

DATABASE_URL = "postgresql+asyncpg://user:password@host/db"

engine = create_async_engine(DATABASE_URL)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)

async def get_session():
    async with AsyncSessionLocal() as session:
        yield session
```

### 5.2. 向量数据库 (Milvus)

`services/knowledge_service.py`:
```python
from pymilvus import connections, Collection, utility

class KnowledgeService:
    def __init__(self):
        connections.connect(alias="default", host="localhost", port="19530")
        self.collection_name = "knowledge_base"
        if not utility.has_collection(self.collection_name):
            # ... 创建 collection 的逻辑 ...
            pass
        self.collection = Collection(self.collection_name)

    async def add_document(self, doc_id: int, embedding: list):
        data = [[doc_id], [embedding]]
        self.collection.insert(data)
        self.collection.load()

    async def search(self, query_embedding: list, top_k: int = 5):
        search_params = {"metric_type": "L2", "params": {"nprobe": 10}}
        results = self.collection.search(
            data=[query_embedding],
            anns_field="embedding",
            param=search_params,
            limit=top_k,
            expr=None,
            consistency_level="Strong"
        )
        return results
```

## 6. 总结

本方案展示了如何使用以 FastAPI 为核心的现代 Python 技术栈，构建一个功能完整、高性能的 pmark Agent 助手。Python 的异步生态和丰富的 AI/ML 库（如 `pymilvus`, `httpx`）使得开发 I/O 密集型和计算密集型混合的应用变得高效而直接。对于 Agent 这种需要大量网络调用（访问 LLM 和工具 API）的应用场景，Python 的异步模型能够带来显著的性能优势。
