# pmark Agent 助手 SaaS 商业化落地方案

**作者：** Manus AI
**日期：** 2025年12月15日

---

## 1. 概述

此前的技术方案侧重于 pmark Agent 的核心功能实现，本方案则专注于将其包装成一个可运营、可盈利的 SaaS 产品的商业化落地细节。我们将扩展现有的微服务架构，引入支持多租户、订阅、计费和支付的关键商业化模块。

本方案旨在提供一个**自研为主、第三方服务为辅**的混合模式，以在初期控制成本和复杂度的同时，保证未来对核心商业逻辑的掌控力。

## 2. SaaS 商业化整体架构

在原有的技术架构基础上，我们新增 **SaaS Management Services**（SaaS 管理服务集群），用于处理所有与商业化相关的逻辑。

```mermaid
graph TD
    subgraph User Interface
        Web_UI[Web UI / 用户门户]
    end

    subgraph Core Services
        API_Gateway[API Gateway]
        Agent_Core_Service[Agent Core Service]
        LLM_Service[LLM Service]
        Tool_Service[Tool Service]
    end

    subgraph SaaS Management Services
        User_Service[用户与租户服务]
        Subscription_Service[订阅与计费服务]
        Payment_Service[支付服务]
    end

    subgraph Data Stores
        Vector_DB[(Vector Database)]
        Relational_DB[(Relational Database)]
    end

    subgraph Third-Party Services
        Stripe[Stripe / 支付宝 / 微信支付]
        Auth0[Auth0 / 自研认证]
    end

    Web_UI --> API_Gateway
    API_Gateway --> Agent_Core_Service
    API_Gateway --> User_Service
    API_Gateway --> Subscription_Service
    API_Gateway --> Payment_Service

    Agent_Core_Service --> LLM_Service
    Agent_Core_Service --> Tool_Service
    Agent_Core_Service --> Subscription_Service # [计费] 调用计费服务进行计量

    User_Service --> Relational_DB
    User_Service --> Auth0

    Subscription_Service --> Relational_DB
    Subscription_Service --> Payment_Service

    Payment_Service --> Stripe
```

## 3. 核心商业模块详解

### 3.1. 用户与租户管理 (User & Tenant Service)

- **职责**：管理用户、组织（租户）以及它们之间的关系。
- **功能**：
    - **用户注册与登录**：处理用户账户的创建和验证。
    - **租户管理**：支持用户创建或加入组织（租户）。一个用户可以属于多个租户，但在特定时间内只有一个活跃租户。
    - **角色与权限 (RBAC)**：定义租户内的角色（如 Admin, Member），并管理不同角色对 Agent 功能的访问权限。
    - **个人信息管理**：允许用户管理自己的 profile。
- **技术实现**：
    - **自研**：在关系型数据库中创建 `users`, `tenants`, `tenant_members`, `roles` 等表。
    - **第三方**：可以集成 **Auth0** 或类似的身份即服务 (IDaaS) 提供商来处理复杂的用户管理和认证逻辑。

### 3.2. 定价与订阅管理 (Subscription Service)

- **职责**：管理产品的定价方案、用户的订阅生命周期以及计费逻辑。
- **功能**：
    - **定价方案管理 (Plan Management)**：在数据库中定义不同的定价方案（如免费版、专业版、企业版），包括价格、周期（月/年）、以及各方案包含的**权益 (Entitlements)**，如 API 调用次数、可用工具集、Agent 数量等。
    - **订阅生命周期**：处理用户的订阅（`subscribe`）、升级（`upgrade`）、降级（`downgrade`）、取消（`cancel`）等操作。
    - **计量 (Metering)**：提供 API 供核心服务（如 Agent Core Service）上报使用量。例如，每次调用 LLM 或执行工具时，都调用此服务的计量接口。
    - **计费引擎 (Billing Engine)**：在每个计费周期结束时（例如每月1号），根据用户的订阅方案和上报的使用量，计算出本期账单。
- **技术实现**：
    - 这是 SaaS 系统的核心，建议**自研**以保证灵活性。
    - **计量**：可以使用消息队列（如 RabbitMQ）异步接收使用量上报，避免阻塞核心业务流程。将计量数据聚合存储在 Redis 或关系型数据库中。
    - **计费**：使用定时任务（如 `Spring @Scheduled` 或 `Celery Beat`）在固定时间触发计费流程。

### 3.3. 支付集成 (Payment Service)

- **职责**：作为与第三方支付网关交互的统一接口。
- **功能**：
    - **支付网关抽象**：封装 Stripe, 支付宝, 微信支付等不同支付渠道的 API 差异。
    - **创建支付意图**：当用户需要支付账单时，调用此服务生成支付链接或二维码。
    - **处理支付回调 (Webhooks)**：接收来自支付网关的异步通知（如支付成功、失败），并更新订阅和账单状态。
- **技术实现**：
    - **强烈建议集成第三方服务**，如 **Stripe**。Stripe 提供了非常成熟的订阅管理和计费 API (Stripe Billing)，可以极大简化开发。自研支付处理逻辑复杂且涉及合规风险。
    - 如果选择集成 Stripe，`Subscription Service` 的部分功能（如计费引擎、订阅生命周期管理）可以直接委托给 Stripe 完成。

## 4. 数据模型设计 (以 PostgreSQL 为例)

```sql
-- 用户与租户
CREATE TABLE "users" (
  "id" uuid PRIMARY KEY,
  "email" varchar UNIQUE NOT NULL,
  "hashed_password" varchar NOT NULL,
  "created_at" timestamptz NOT NULL DEFAULT (now())
);

CREATE TABLE "tenants" (
  "id" uuid PRIMARY KEY,
  "name" varchar NOT NULL,
  "owner_id" uuid NOT NULL REFERENCES "users" ("id"),
  "created_at" timestamptz NOT NULL DEFAULT (now())
);

CREATE TABLE "tenant_members" (
  "tenant_id" uuid NOT NULL REFERENCES "tenants" ("id"),
  "user_id" uuid NOT NULL REFERENCES "users" ("id"),
  "role" varchar NOT NULL DEFAULT 'member', -- e.g., 'admin', 'member'
  PRIMARY KEY ("tenant_id", "user_id")
);

-- 定价与订阅
CREATE TABLE "plans" (
  "id" varchar PRIMARY KEY, -- e.g., 'free', 'pro', 'enterprise'
  "name" varchar NOT NULL,
  "price_monthly" int NOT NULL, -- in cents
  "price_yearly" int NOT NULL, -- in cents
  "entitlements" jsonb -- {"api_calls": 1000, "tools": ["web_search"]} 
);

CREATE TABLE "subscriptions" (
  "id" uuid PRIMARY KEY,
  "tenant_id" uuid NOT NULL REFERENCES "tenants" ("id"),
  "plan_id" varchar NOT NULL REFERENCES "plans" ("id"),
  "status" varchar NOT NULL, -- e.g., 'active', 'canceled', 'past_due'
  "current_period_start" timestamptz NOT NULL,
  "current_period_end" timestamptz NOT NULL,
  "stripe_subscription_id" varchar UNIQUE -- 关联到 Stripe 的订阅 ID
);

-- 计量与计费
CREATE TABLE "usage_records" (
  "id" bigserial PRIMARY KEY,
  "tenant_id" uuid NOT NULL,
  "metric" varchar NOT NULL, -- e.g., 'api_calls', 'tool_executions'
  "quantity" int NOT NULL,
  "timestamp" timestamptz NOT NULL DEFAULT (now())
);

CREATE TABLE "invoices" (
  "id" uuid PRIMARY KEY,
  "subscription_id" uuid NOT NULL REFERENCES "subscriptions" ("id"),
  "amount" int NOT NULL, -- in cents
  "status" varchar NOT NULL, -- e.g., 'draft', 'open', 'paid', 'void'
  "due_date" timestamptz,
  "stripe_invoice_id" varchar UNIQUE
);
```

## 5. 核心工作流程示例

### 5.1. 用户订阅流程

1.  **选择方案**：用户在 Web UI 的定价页面选择一个付费方案（如“专业版”）。
2.  **创建订阅**：前端调用 `Subscription Service` 的 `POST /api/subscriptions` 接口。
3.  **与支付网关交互**：
    - `Subscription Service` 调用 `Payment Service`。
    - `Payment Service` 调用 Stripe API 创建一个 `Subscription` 和一个 `Checkout Session`。
    - Stripe 返回一个支付页面 URL。
4.  **用户支付**：`Subscription Service` 将 URL 返回给前端，前端重定向到该 URL，用户在此页面完成支付。
5.  **处理回调**：支付成功后，Stripe 会向 `Payment Service` 预设的 Webhook 地址发送一个事件（如 `checkout.session.completed`）。
6.  **激活订阅**：`Payment Service` 验证 Webhook 事件的合法性，然后调用 `Subscription Service`，将数据库中对应的订阅状态更新为 `active`。

### 5.2. 按量计费流程

1.  **上报用量**：`Agent Core Service` 在每次执行完一个消耗资源的操作后，异步地向 `Subscription Service` 的 `/api/metering/record` 接口发送一条使用记录（或通过消息队列发送）。
    ```json
    {
      "tenant_id": "...",
      "metric": "api_calls",
      "quantity": 1
    }
    ```
2.  **记录用量**：`Subscription Service` 将这条记录存入 `usage_records` 表。
3.  **周期性计费**：
    - 每月1号，一个定时任务启动。
    - 任务遍历所有 `active` 的订阅。
    - 对于每个订阅，它从 `usage_records` 表中汇总该租户在本计费周期的总用量。
    - 如果用量超过了方案的免费额度，计费引擎会计算超额部分的费用。
    - `Subscription Service` 调用 Stripe API，为该订阅创建一个 `Invoice Item` 来记录超额费用。
4.  **自动扣款**：Stripe 会在下个账单周期自动将基础订阅费和超额费用合并，并向用户绑定的支付方式发起扣款。

## 6. 总结与建议

构建一个完整的 SaaS 商业化系统是复杂的，但通过合理的架构设计和技术选型可以有效管理这种复杂性。

- **初期 (MVP)**：
    - **核心**：优先实现**用户管理**和**订阅管理**。
    - **支付**：直接集成 **Stripe Checkout** 和 **Stripe Billing**，将订阅生命周期和计费逻辑完全外包给 Stripe，极大降低初期开发成本。
    - **计量**：可以先做简单的计量，例如只限制核心 API 的调用总次数，并在关系型数据库中直接计数。
- **发展期**：
    - **自研计费引擎**：当业务模式变得复杂（例如需要支持多种混合定价模型），可以考虑自研 `Subscription Service` 中的计费引擎，以获得更大的灵活性。
    - **多支付渠道**：在 Stripe 之外，集成支付宝、微信支付等本土化支付渠道。
    - **精细化权限**：实现更复杂的 RBAC 或 ABAC（基于属性的访问控制）。

通过这种演进式的路径，pmark 可以在不同阶段平衡开发成本和业务需求，稳健地构建起一个强大的 SaaS 商业化平台。
