# pmark Agent 助手部署与运维指南

**作者：** Manus AI
**日期：** 2025年12月15日

---

## 1. 概述

本指南旨在为 pmark Agent 助手（无论是 Java 版还是 Python 版）提供一套标准的部署、监控和运维流程。遵循本指南将有助于确保系统在不同环境（开发、测试、生产）中的一致性、可靠性和可扩展性。

我们将采用云原生技术栈，以 **Docker** 进行容器化，以 **Kubernetes (K8s)** 进行容器编排，并通过 **CI/CD** 流水线实现自动化部署。

## 2. 环境准备

在开始部署之前，请确保以下工具已安装并配置好：

- **Docker**: 用于构建和运行容器镜像。
- **kubectl**: Kubernetes 命令行工具，用于与 K8s 集群交互。
- **Helm**: Kubernetes 的包管理器，用于简化复杂应用的部署和管理。
- **Git**: 版本控制系统。
- **云平台账号 (可选)**: 如 AWS, Google Cloud, Azure，用于托管 K8s 集群和数据库等服务。

## 3. 配置管理

为了在不同环境中管理配置（如数据库连接、API 密钥等），强烈建议将配置与代码分离。

### 3.1. 方案：Kubernetes ConfigMaps 和 Secrets

- **ConfigMaps**: 用于存储非敏感的配置数据，如服务地址、日志级别等。可以作为环境变量或文件挂载到 Pod 中。
- **Secrets**: 用于存储敏感数据，如数据库密码、API 密钥、JWT 密钥等。数据以 Base64 编码存储，并可以通过 RBAC 策略进行访问控制。

**示例 Helm Chart 结构**:

```
helm-charts/
└── pmark-agent/
    ├── Chart.yaml
    ├── values.yaml             # 默认配置
    ├── values.staging.yaml     # Staging 环境配置
    ├── values.production.yaml  # Production 环境配置
    └── templates/
        ├── deployment.yaml
        ├── service.yaml
        ├── configmap.yaml
        └── secret.yaml
```

在 `deployment.yaml` 中引用 ConfigMap 和 Secret：

```yaml
# templates/deployment.yaml
apiVersion: apps/v1
kind: Deployment
# ...
spec:
  template:
    spec:
      containers:
        - name: {{ .Chart.Name }}
          image: "{{ .Values.image.repository }}:{{ .Values.image.tag }}"
          envFrom:
            - configMapRef:
                name: {{ .Release.Name }}-configmap
            - secretRef:
                name: {{ .Release.Name }}-secret
```

部署时，根据不同环境选择对应的 `values` 文件：
`helm install pmark-release ./pmark-agent -f values.production.yaml`

## 4. 部署策略

### 4.1. 容器化 (Docker)

为每个微服务（无论是 Java 还是 Python）创建一个 `Dockerfile`。

**Java Dockerfile 示例 (使用多阶段构建)**:

```dockerfile
# --- Build Stage ---
FROM maven:3.8-openjdk-17 AS build
WORKDIR /app
COPY pom.xml .
COPY src ./src
RUN mvn clean package -DskipTests

# --- Run Stage ---
FROM openjdk:17-slim
WORKDIR /app
COPY --from=build /app/target/*.jar app.jar
ENTRYPOINT ["java", "-jar", "app.jar"]
```

**Python Dockerfile 示例**:

```dockerfile
FROM python:3.11-slim

WORKDIR /app

# 使用 Poetry
COPY poetry.lock pyproject.toml ./
RUN pip install poetry && poetry config virtualenvs.create false && poetry install --no-dev

# 或者使用 pip
# COPY requirements.txt .
# RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "80"]
```

### 4.2. 容器编排 (Kubernetes)

使用 Helm 来管理 K8s 资源。为每个微服务创建一个 `Deployment` 和一个 `Service`。

**示例 `deployment.yaml` (Helm 模板)**:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: {{ .Release.Name }}-{{ .Chart.Name }}
  labels:
    app: {{ .Chart.Name }}
spec:
  replicas: {{ .Values.replicaCount }}
  selector:
    matchLabels:
      app: {{ .Chart.Name }}
  template:
    metadata:
      labels:
        app: {{ .Chart.Name }}
    spec:
      containers:
        - name: {{ .Chart.Name }}
          image: "{{ .Values.image.repository }}:{{ .Values.image.tag }}"
          ports:
            - containerPort: {{ .Values.service.port }}
          resources:
            requests:
              cpu: {{ .Values.resources.requests.cpu }}
              memory: {{ .Values.resources.requests.memory }}
            limits:
              cpu: {{ .Values.resources.limits.cpu }}
              memory: {{ .Values.resources.limits.memory }}
```

### 4.3. CI/CD 流水线

推荐使用 **GitHub Actions** 或 **GitLab CI** 来实现自动化构建、测试和部署。

**流水线关键步骤**:

1.  **On Push/Merge to `main` branch**:
    - **Lint & Test**: 运行静态代码分析和单元测试。
    - **Build Docker Image**: 构建 Docker 镜像并标记版本号（如 Git SHA）。
    - **Push to Registry**: 将镜像推送到容器镜像仓库（如 Docker Hub, AWS ECR, Google GCR）。
2.  **On Tag (Manual or Automatic)**:
    - **Deploy to Staging**: 使用 Helm 将新版本的镜像部署到 Staging 环境。
    - **Run Integration/E2E Tests**: 在 Staging 环境中运行端到端测试。
    - **Manual Approval for Production**: 需要人工确认才能继续部署到生产环境。
    - **Deploy to Production**: 使用 Helm 将新版本部署到 Production 环境（可采用蓝绿部署或金丝雀发布策略降低风险）。

## 5. 监控与日志

建立全面的监控和日志系统对于保障服务稳定性和快速排查问题至关重要。

### 5.1. 监控 (Prometheus + Grafana)

- **Prometheus**: 业界标准的开源监控和告警系统。通过在应用中暴露 `/metrics` 端点来收集指标。
    - **Java**: 使用 `micrometer-registry-prometheus` 库。
    - **Python**: 使用 `starlette-prometheus` 库。
- **Grafana**: 用于将 Prometheus 收集的数据进行可视化，创建丰富的监控仪表盘。
    - **关键监控指标**: CPU/内存使用率、请求延迟 (P95, P99)、错误率 (HTTP 5xx)、数据库连接数、消息队列积压等。

### 5.2. 日志 (ELK/EFK Stack)

- **ELK Stack**: Elasticsearch (存储和搜索), Logstash (收集和处理), Kibana (可视化)。
- **EFK Stack**: Elasticsearch, Fluentd (更轻量的日志收集器), Kibana。

**实施策略**:
1.  **结构化日志**: 应用应输出 JSON 格式的结构化日志，包含时间戳、日志级别、服务名、Trace ID 等关键信息。
2.  **日志收集**: 在每个 K8s 节点上部署一个日志收集代理（如 Fluentd 或 Filebeat）作为 `DaemonSet`。
3.  **日志聚合与查询**: 代理将日志发送到 Elasticsearch 进行索引。开发人员可以通过 Kibana UI 进行实时查询和分析。

### 5.3. 分布式追踪 (Jaeger / OpenTelemetry)

- **目的**: 在微服务架构中，追踪一个请求跨越多个服务的完整调用链。
- **方案**: 使用 **OpenTelemetry** 作为标准，它提供了统一的 API 和 SDK 来生成和传播追踪数据 (Traces)。
- **后端**: 可以选择 Jaeger, Zipkin 或云厂商提供的服务（如 AWS X-Ray）作为追踪数据的存储和可视化后端。

## 6. 伸缩性与高可用

### 6.1. 水平扩展

- **Kubernetes HPA (Horizontal Pod Autoscaler)**: 根据 CPU 或内存使用率自动增减 Pod 的副本数。

```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: agent-core-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: agent-core-service
  minReplicas: 2
  maxReplicas: 10
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 80
```

### 6.2. 数据库扩展

- **读写分离**: 对于读多写少的场景，可以设置一个主库和多个只读副本，将读请求分发到副本上。
- **分片 (Sharding)**: 当单表数据量过大时，可以考虑按某个键（如 `user_id`）进行水平分片。

### 6.3. 高可用

- **多副本部署**: 核心服务至少部署 2-3 个副本，分布在不同的 K8s 节点上。
- **跨可用区部署 (Multi-AZ)**: 在生产环境中，将 K8s 集群和数据库部署在云平台的多个可用区，以防止单点故障。
- **健康检查**: 为每个服务配置 K8s 的 `livenessProbe` 和 `readinessProbe`，确保流量不会被路由到无响应的 Pod。
