# PMark AI Agent

Docker 化的 Next.js + FastAPI + LangChain + PGVector + OpenAI RAG 样板，支持上传多格式文档并在聊天窗口进行检索问答。

## 快速开始
1. 复制环境变量：`cp .env.example .env`，填入 `OPENAI_API_KEY`（和可选的 `OPENAI_MODEL` 等）。
2. 启动：`docker compose up --build`.
   - 前端：<http://localhost:3300>
   - 后端：<http://localhost:8000/docs>
   - 数据库：PostgreSQL + pgvector (主机端口 55432，容器内 5432)

### 开发模式（热重载）
- 已提供 `docker-compose.dev.yml`，本地开发可自动重载。
- 启动命令：`docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build`.
  - 后端：`uvicorn --reload` + 挂载 `./knowledge-base-api/app`。
  - 前端：`npm run dev` + 挂载 `./knowledge-base-web`（保留容器内 `node_modules`）。

## 功能
- 多文件上传（pdf/docx/xls(x)/md/txt），自动切分并入 PGVector。
- RAG 聊天：从向量库召回、拼上下文，调用 OpenAI 模型回答并返回引用文件名。

## 目录结构
- `knowledge-base-api/`：FastAPI + LangChain，`/upload` 入库，`/chat` 问答。
  - `core/` 配置与向量库工厂；`services/` 文档加载、入库、对话；`api/routes.py` 路由聚合。
- `knowledge-base-web/`：Next.js ChatGPT 风格 UI，上传与聊天。
- `docker-compose.yml`：前端/后端/pgvector 三容器编排。

## 本地开发（可选）
- 后端：`uvicorn app.main:app --reload --host 0.0.0.0 --port 8000`（需安装 `knowledge-base-api/requirements.txt`）。
- 前端：在 `knowledge-base-web/` 里 `npm install && npm run dev`。
