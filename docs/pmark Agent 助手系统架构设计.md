# pmark Agent 助手系统架构设计

## 1. 概述

本文档旨在为 pmark Agent 助手提供一个高层次、语言无关的系统架构设计。该架构旨在实现高可用性、可扩展性和可维护性，支持未来功能的迭代和业务的增长。我们将采用微服务架构，将系统拆分为多个独立的、可独立部署的服务。

## 2. 架构图

```mermaid
graph TD
    subgraph User Interface
        Web_UI[Web UI]
    end

    subgraph Backend Services
        API_Gateway[API Gateway]
        Agent_Core_Service[Agent Core Service]
        LLM_Service[LLM Service]
        Tool_Service[Tool Service]
    end

    subgraph Data Stores
        Vector_DB[(Vector Database)]
        Relational_DB[(Relational Database)]
    end

    subgraph Infrastructure
        Message_Queue[(Message Queue)]
    end

    Web_UI --> API_Gateway
    API_Gateway --> Agent_Core_Service
    Agent_Core_Service --> LLM_Service
    Agent_Core_Service --> Tool_Service
    Agent_Core_Service --> Vector_DB
    Agent_Core_Service --> Relational_DB
    Agent_Core_Service --> Message_Queue

    Tool_Service --> Relational_DB
    Tool_Service --> Vector_DB

    Message_Queue --> Agent_Core_Service
```

## 3. 核心组件说明

### 3.1. API Gateway

- **职责**：作为系统的统一入口，处理所有客户端请求。
- **功能**：
    - **请求路由**：根据请求路径将流量转发到相应的后端服务。
    - **认证与授权**：验证用户身份和权限，例如使用 JWT (JSON Web Tokens)。
    - **速率限制**：防止恶意请求和系统过载。
    - **负载均衡**：将请求分发到多个服务实例。
    - **日志与监控**：记录所有请求和响应，用于审计和问题排查。

### 3.2. Agent Core Service (Agent 核心服务)

- **职责**：系统的“大脑”，负责处理核心的 Agent 逻辑。
- **功能**：
    - **任务规划 (Planning)**：解析用户意图，将复杂任务分解为一系列可执行的步骤。
    - **工具选择 (Tool Selection)**：根据任务步骤，从可用工具中选择最合适的工具。
    - **任务编排 (Orchestration)**：调用 LLM 服务进行推理，调用工具服务执行具体操作，并管理整个任务的执行流程。
    - **状态管理**：跟踪长时间运行任务的状态，并通过关系型数据库持久化。
    - **上下文管理**：从向量数据库中检索相关知识和历史对话，为 LLM 提供上下文。

### 3.3. LLM Service (大语言模型服务)

- **职责**：作为与第三方大语言模型（如 OpenAI GPT 系列、Anthropic Claude 系列）交互的统一接口。
- **功能**：
    - **API 抽象**：封装不同 LLM 提供商的 API 差异，为上层服务提供统一、简洁的调用接口。
    - **模型路由**：根据成本、性能和任务类型，动态选择最合适的 LLM 模型。
    - **提示词管理 (Prompt Management)**：集中管理和优化提示词模板。
    - **缓存**：对相同的请求结果进行缓存，降低 API 调用成本和延迟。

### 3.4. Tool Service (工具服务)

- **职责**：管理和执行 Agent 可用的各种工具。
- **功能**：
    - **工具注册与发现**：提供机制让新的工具可以被动态注册和发现。
    - **工具执行**：提供一个安全的环境（如沙箱）来执行工具代码，例如执行网络搜索、数据库查询、代码解释等。
    - **API 集成**：与外部服务的 API 进行集成，例如 Google Search API、天气 API 等。

### 3.5. 数据存储 (Data Stores)

- **Vector Database (向量数据库)**：
    - **用途**：存储文本、图片等非结构化数据的向量嵌入（Embeddings）。
    - **功能**：实现高效的语义相似度搜索，用于上下文检索、知识库问答等。
    - **技术选型**：Milvus, Pinecone, Weaviate 等。

- **Relational Database (关系型数据库)**：
    - **用途**：存储结构化数据。
    - **功能**：管理用户信息、Agent 配置、任务状态、账单信息等。
    - **技术选型**：PostgreSQL, MySQL, TiDB 等。

### 3.6. 基础设施 (Infrastructure)

- **Message Queue (消息队列)**：
    - **用途**：实现服务间的异步通信和解耦。
    - **功能**：用于处理耗时较长的 Agent 任务，避免同步阻塞，提高系统的响应能力和鲁棒性。
    - **技术选型**：RabbitMQ, Kafka, RocketMQ 等。

## 4. 核心工作流程示例：用户查询

1.  **请求入口**：用户通过 Web UI 发送一个查询请求（例如：“帮我查找最近关于 AI Agent 的新闻”）。
2.  **网关处理**：API Gateway 验证用户身份后，将请求路由到 Agent Core Service。
3.  **任务规划**：Agent Core Service 接收到请求，调用 LLM Service 进行意图识别和任务规划，分解为“执行网络搜索”这一步骤。
4.  **上下文检索**：Agent Core Service 从 Vector Database 中检索与“AI Agent 新闻”相关的上下文信息。
5.  **工具执行**：Agent Core Service 指示 Tool Service 使用“网络搜索”工具，并附上关键词“AI Agent news”。
6.  **获取结果**：Tool Service 执行搜索，并将结果返回给 Agent Core Service。
7.  **结果生成**：Agent Core Service 将搜索结果和检索到的上下文信息一起发送给 LLM Service，生成最终的自然语言回答。
8.  **异步通知**：对于耗时较长的任务，Agent Core Service 会先返回一个任务 ID，并通过 Message Queue 在任务完成后通知客户端。
9.  **返回响应**：Agent Core Service 将最终答案通过 API Gateway 返回给 Web UI，呈现给用户。

