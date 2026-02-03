# pmark Agent 助手技术方案 (Java 版)

**作者：** Manus AI
**日期：** 2025年12月15日

---

## 1. 概述

本方案基于之前设计的[系统架构](./pmark_agent_architecture.md)，提供一个使用 Java 技术栈实现的 pmark Agent 助手落地技术方案。我们将采用 Spring Boot 作为核心框架，利用其强大的生态系统快速构建稳定、可扩展的微服务。

## 2. 技术栈选型

| 分类 | 技术 | 说明 |
| :--- | :--- | :--- |
| **核心框架** | Spring Boot 3.x | 业界主流，生态完善，便于快速开发和集成。 |
| **API 网关** | Spring Cloud Gateway | Spring 官方网关，与 Spring 生态无缝集成，性能优异。 |
| **服务间通信** | Spring Cloud OpenFeign | 声明式的 REST 客户端，简化服务间调用。 |
| **数据库** | PostgreSQL | 功能强大的开源关系型数据库。 |
| **ORM 框架** | Spring Data JPA / MyBatis | 简化数据库操作，JPA 适用于快速开发，MyBatis 提供更灵活的 SQL 控制。 |
| **向量数据库** | Milvus | 开源的向量数据库，提供 Java SDK，社区活跃。 |
| **消息队列** | RabbitMQ | 成熟可靠的消息中间件，Spring AMQP 提供了良好的支持。 |
| **认证授权** | Spring Security + JWT | 标准的安全解决方案，实现无状态认证。 |
| **构建工具** | Maven / Gradle | 主流的 Java 项目构建和依赖管理工具。 |
| **容器化** | Docker | 用于打包和部署应用。 |

## 3. 项目结构 (Monorepo)

建议采用 Monorepo 的方式管理所有微服务，便于统一管理依赖和构建流程。

```
pmark-agent/
├── pom.xml                 # 父项目 POM 文件
├── api-gateway/            # API 网关服务
│   └── src/
├── agent-core-service/     # Agent 核心服务
│   └── src/
├── llm-service/            # LLM 服务
│   └── src/
├── tool-service/           # 工具服务
│   └── src/
├── common/                 # 公共模块 (DTOs, Enums, Utils)
│   └── src/
└── docker-compose.yml      # 本地开发环境编排
```

## 4. 核心服务实现

### 4.1. API Gateway (Spring Cloud Gateway)

**主要依赖**：`spring-cloud-starter-gateway`, `spring-cloud-starter-netflix-eureka-client` (或 Consul/Nacos 用于服务发现)

**配置示例** (`application.yml`)：

```yaml
spring:
  application:
    name: api-gateway
  cloud:
    gateway:
      routes:
        - id: agent-core-route
          uri: lb://agent-core-service  # lb 表示从服务发现中负载均衡
          predicates:
            - Path=/api/agent/**
        - id: user-service-route
          uri: lb://user-service
          predicates:
            - Path=/api/users/**
      globalcors:
        cors-configurations:
          '[/**]':
            allowedOrigins: "*"
            allowedMethods: "*"
            allowedHeaders: "*"

# 服务发现配置 (以 Eureka 为例)
eureka:
  client:
    serviceUrl:
      defaultZone: http://localhost:8761/eureka/
```

**安全过滤**：可以自定义一个 `GlobalFilter` 来实现 JWT 的验证和解析。

### 4.2. Agent Core Service

**主要依赖**：`spring-boot-starter-web`, `spring-boot-starter-data-jpa`, `spring-boot-starter-amqp`, `feign-core`, `milvus-sdk-java`

**核心逻辑实现** (`AgentTaskService.java`)：

```java
@Service
public class AgentTaskService {

    @Autowired
    private LLMServiceClient llmServiceClient;

    @Autowired
    private ToolServiceClient toolServiceClient;

    @Autowired
    private MilvusClient milvusClient;

    @Autowired
    private RabbitTemplate rabbitTemplate;

    @Autowired
    private TaskRepository taskRepository; // Spring Data JPA Repository

    public String processSyncTask(String userInput) {
        // 1. 任务规划
        Plan plan = llmServiceClient.createPlan(userInput);

        // 2. 上下文检索 (伪代码)
        List<String> context = retrieveContextFromMilvus(userInput);

        // 3. 工具执行
        ToolResult toolResult = toolServiceClient.executeTool(plan.getToolName(), plan.getToolParams());

        // 4. 结果生成
        String finalAnswer = llmServiceClient.generateAnswer(plan, context, toolResult);

        return finalAnswer;
    }

    public UUID processAsyncTask(String userInput) {
        // 创建任务并保存到数据库，状态为 PENDING
        AgentTask task = new AgentTask(userInput);
        taskRepository.save(task);

        // 发送消息到队列，触发异步处理
        rabbitTemplate.convertAndSend("agent.task.queue", task.getId());

        return task.getId();
    }

    @RabbitListener(queues = "agent.task.queue")
    public void handleAsyncTask(UUID taskId) {
        // 从数据库获取任务
        AgentTask task = taskRepository.findById(taskId).orElseThrow();
        
        // ... 执行与同步任务类似的核心逻辑 ...
        String result = processSyncTask(task.getUserInput());

        // 更新任务状态和结果
        task.setStatus(TaskStatus.COMPLETED);
        task.setResult(result);
        taskRepository.save(task);
        
        // (可选) 通过 WebSocket 或其他方式通知用户
    }
}
```

**服务间调用** (`LLMServiceClient.java`):

```java
@FeignClient(name = "llm-service")
public interface LLMServiceClient {

    @PostMapping("/api/llm/plan")
    Plan createPlan(@RequestBody String userInput);

    @PostMapping("/api/llm/generate")
    String generateAnswer(@RequestBody GenerationRequest request);
}
```

### 4.3. LLM Service

**职责**：封装对不同 LLM API 的调用。

**实现思路**：
- 定义一个统一的 `LLMProvider` 接口，包含 `generate`, `createEmbedding` 等方法。
- 为每个 LLM（如 `OpenAIProvider`, `ClaudeProvider`）创建具体的实现类。
- 使用**策略模式 (Strategy Pattern)** 或简单的工厂模式，根据配置或请求参数动态选择使用哪个 Provider。

**代码示例** (`LLMController.java`)：

```java
@RestController
@RequestMapping("/api/llm")
public class LLMController {

    @Autowired
    private LLMStrategyFactory llmStrategyFactory;

    @PostMapping("/generate")
    public String generate(@RequestBody GenerationRequest request) {
        // 根据 request 中的模型偏好选择策略
        LLMProvider provider = llmStrategyFactory.getProvider(request.getProviderType());
        return provider.generate(request.getPrompt());
    }
}
```

### 4.4. Tool Service

**职责**：安全地执行各种工具。

**实现思路**：
- 定义一个 `Tool` 接口，包含 `getName()`, `getDescription()`, `execute(Map<String, Object> params)` 方法。
- 每个工具（如 `WebSearchTool`, `DatabaseQueryTool`）都是该接口的一个实现类，并注册为 Spring Bean。
- Tool Service 维护一个从工具名称到 `Tool` Bean 的映射，方便动态调用。

**代码示例** (`ToolExecutorService.java`)：

```java
@Service
public class ToolExecutorService {

    @Autowired
    private ApplicationContext applicationContext;

    private Map<String, Tool> toolMap;

    @PostConstruct
    public void init() {
        // 在服务启动时，收集所有 Tool 类型的 Bean
        toolMap = applicationContext.getBeansOfType(Tool.class);
    }

    public ToolResult executeTool(String toolName, Map<String, Object> params) {
        Tool tool = toolMap.get(toolName);
        if (tool == null) {
            throw new IllegalArgumentException("Tool not found: " + toolName);
        }
        // 可在此处添加安全沙箱逻辑
        try {
            Object result = tool.execute(params);
            return new ToolResult(true, result);
        } catch (Exception e) {
            return new ToolResult(false, e.getMessage());
        }
    }
}
```

## 5. 数据库集成

### 5.1. 关系型数据库 (PostgreSQL + Spring Data JPA)

**实体类** (`AgentTask.java`):

```java
@Entity
@Table(name = "agent_tasks")
public class AgentTask {
    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    private UUID id;

    private String userInput;

    @Enumerated(EnumType.STRING)
    private TaskStatus status;

    @Column(columnDefinition = "TEXT")
    private String result;

    // Getters and Setters
}
```

**Repository 接口** (`TaskRepository.java`):

```java
public interface TaskRepository extends JpaRepository<AgentTask, UUID> {
}
```

### 5.2. 向量数据库 (Milvus)

**配置** (`MilvusConfig.java`):

```java
@Configuration
public class MilvusConfig {

    @Bean
    public MilvusClient milvusClient() {
        return new MilvusServiceClient(
            ConnectParam.newBuilder()
                .withHost("localhost")
                .withPort(19530)
                .build()
        );
    }
}
```

**使用示例** (`KnowledgeService.java`):

```java
@Service
public class KnowledgeService {

    @Autowired
    private MilvusClient milvusClient;
    
    @Autowired
    private LLMServiceClient llmServiceClient; // 用于生成 embedding

    public void addDocument(String text) {
        // 1. 调用 LLM Service 生成文本的 embedding
        List<Float> embedding = llmServiceClient.createEmbedding(text);

        // 2. 将 embedding 和原始文本 ID 存入 Milvus
        List<InsertParam.Field> fields = new ArrayList<>();
        fields.add(new InsertParam.Field("text_embedding", embedding));
        // ... 其他字段

        InsertParam insertParam = InsertParam.newBuilder()
            .withCollectionName("knowledge_base")
            .withFields(fields)
            .build();
        milvusClient.insert(insertParam);
    }

    public List<String> searchSimilarDocuments(String query) {
        // ... 类似地，先生成 query 的 embedding，然后调用 milvusClient.search() ...
        return results;
    }
}
```

## 6. 总结

本方案提供了一个基于 Spring Boot 生态的完整、可落地的 pmark Agent 助手技术实现路径。通过采用微服务架构、事件驱动和成熟的开源组件，该方案能够确保系统的高性能、高可用性和未来的可扩展性。开发者可以基于此方案，快速启动项目并逐步迭代完善各个模块的功能。
