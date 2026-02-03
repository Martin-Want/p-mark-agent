# pmark Agent SaaS 实现代码示例 (Java 版)

## 1. 用户与租户服务

### 用户实体与 Repository

```java
@Entity
@Table(name = "users")
public class User {
    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    private UUID id;

    @Column(unique = true, nullable = false)
    private String email;

    @Column(nullable = false)
    private String hashedPassword;

    @CreationTimestamp
    private LocalDateTime createdAt;

    // Getters and Setters
}

public interface UserRepository extends JpaRepository<User, UUID> {
    Optional<User> findByEmail(String email);
}

@Entity
@Table(name = "tenants")
public class Tenant {
    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    private UUID id;

    @Column(nullable = false)
    private String name;

    @ManyToOne
    @JoinColumn(name = "owner_id", nullable = false)
    private User owner;

    @CreationTimestamp
    private LocalDateTime createdAt;

    // Getters and Setters
}

public interface TenantRepository extends JpaRepository<Tenant, UUID> {
    List<Tenant> findByOwner(User owner);
}
```

### 用户服务

```java
@Service
public class UserService {

    @Autowired
    private UserRepository userRepository;

    @Autowired
    private PasswordEncoder passwordEncoder;

    public User registerUser(String email, String password) {
        if (userRepository.findByEmail(email).isPresent()) {
            throw new IllegalArgumentException("Email already registered");
        }

        User user = new User();
        user.setEmail(email);
        user.setHashedPassword(passwordEncoder.encode(password));
        return userRepository.save(user);
    }

    public Optional<User> authenticateUser(String email, String password) {
        return userRepository.findByEmail(email)
            .filter(user -> passwordEncoder.matches(password, user.getHashedPassword()));
    }
}

@Service
public class TenantService {

    @Autowired
    private TenantRepository tenantRepository;

    public Tenant createTenant(String name, User owner) {
        Tenant tenant = new Tenant();
        tenant.setName(name);
        tenant.setOwner(owner);
        return tenantRepository.save(tenant);
    }

    public List<Tenant> getUserTenants(User user) {
        return tenantRepository.findByOwner(user);
    }
}
```

## 2. 定价与订阅服务

### 定价方案实体

```java
@Entity
@Table(name = "plans")
public class Plan {
    @Id
    private String id; // e.g., 'free', 'pro', 'enterprise'

    @Column(nullable = false)
    private String name;

    @Column(nullable = false)
    private Integer priceMonthly; // in cents

    @Column(nullable = false)
    private Integer priceYearly; // in cents

    @Column(columnDefinition = "jsonb")
    private String entitlements; // JSON: {"api_calls": 1000, "tools": ["web_search"]}

    // Getters and Setters
}

public interface PlanRepository extends JpaRepository<Plan, String> {
}
```

### 订阅实体与 Repository

```java
@Entity
@Table(name = "subscriptions")
public class Subscription {
    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    private UUID id;

    @ManyToOne
    @JoinColumn(name = "tenant_id", nullable = false)
    private Tenant tenant;

    @ManyToOne
    @JoinColumn(name = "plan_id", nullable = false)
    private Plan plan;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false)
    private SubscriptionStatus status; // ACTIVE, CANCELED, PAST_DUE

    @Column(nullable = false)
    private LocalDateTime currentPeriodStart;

    @Column(nullable = false)
    private LocalDateTime currentPeriodEnd;

    private String stripeSubscriptionId; // 关联到 Stripe 的订阅 ID

    // Getters and Setters
}

public enum SubscriptionStatus {
    ACTIVE, CANCELED, PAST_DUE
}

public interface SubscriptionRepository extends JpaRepository<Subscription, UUID> {
    Optional<Subscription> findByTenant(Tenant tenant);
    List<Subscription> findByStatus(SubscriptionStatus status);
}
```

### 订阅服务

```java
@Service
public class SubscriptionService {

    @Autowired
    private SubscriptionRepository subscriptionRepository;

    @Autowired
    private PlanRepository planRepository;

    @Autowired
    private StripeClient stripeClient; // 自定义的 Stripe 客户端

    public Subscription createSubscription(Tenant tenant, String planId, String billingInterval) {
        Plan plan = planRepository.findById(planId)
            .orElseThrow(() -> new IllegalArgumentException("Plan not found"));

        // 调用 Stripe API 创建订阅
        String stripeSubscriptionId = stripeClient.createSubscription(
            tenant.getId().toString(),
            planId,
            billingInterval
        );

        Subscription subscription = new Subscription();
        subscription.setTenant(tenant);
        subscription.setPlan(plan);
        subscription.setStatus(SubscriptionStatus.ACTIVE);
        subscription.setCurrentPeriodStart(LocalDateTime.now());
        subscription.setCurrentPeriodEnd(LocalDateTime.now().plusMonths(1));
        subscription.setStripeSubscriptionId(stripeSubscriptionId);

        return subscriptionRepository.save(subscription);
    }

    public void handleStripeWebhook(String eventType, Map<String, Object> eventData) {
        if ("customer.subscription.updated".equals(eventType)) {
            String stripeSubscriptionId = (String) eventData.get("id");
            String status = (String) eventData.get("status");

            Subscription subscription = subscriptionRepository.findAll().stream()
                .filter(s -> s.getStripeSubscriptionId().equals(stripeSubscriptionId))
                .findFirst()
                .orElseThrow();

            // 更新订阅状态
            subscription.setStatus(mapStripeStatusToLocal(status));
            subscriptionRepository.save(subscription);
        }
    }

    private SubscriptionStatus mapStripeStatusToLocal(String stripeStatus) {
        return switch (stripeStatus) {
            case "active" -> SubscriptionStatus.ACTIVE;
            case "past_due" -> SubscriptionStatus.PAST_DUE;
            case "canceled" -> SubscriptionStatus.CANCELED;
            default -> SubscriptionStatus.ACTIVE;
        };
    }
}
```

## 3. 计量与计费

### 使用记录实体

```java
@Entity
@Table(name = "usage_records")
public class UsageRecord {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne
    @JoinColumn(name = "tenant_id", nullable = false)
    private Tenant tenant;

    @Column(nullable = false)
    private String metric; // e.g., 'api_calls', 'tool_executions'

    @Column(nullable = false)
    private Integer quantity;

    @CreationTimestamp
    private LocalDateTime timestamp;

    // Getters and Setters
}

public interface UsageRecordRepository extends JpaRepository<UsageRecord, Long> {
    List<UsageRecord> findByTenantAndMetricAndTimestampBetween(
        Tenant tenant, String metric, LocalDateTime start, LocalDateTime end
    );
}
```

### 计量服务

```java
@Service
public class MeteringService {

    @Autowired
    private UsageRecordRepository usageRecordRepository;

    @Autowired
    private RabbitTemplate rabbitTemplate;

    public void recordUsage(UUID tenantId, String metric, int quantity) {
        // 可以选择同步记录或异步通过消息队列记录
        // 这里演示同步方式
        UsageRecord record = new UsageRecord();
        record.setTenant(new Tenant()); // 实际应从数据库加载
        record.setMetric(metric);
        record.setQuantity(quantity);
        usageRecordRepository.save(record);
    }

    public int getTotalUsage(Tenant tenant, String metric, LocalDateTime start, LocalDateTime end) {
        return usageRecordRepository.findByTenantAndMetricAndTimestampBetween(tenant, metric, start, end)
            .stream()
            .mapToInt(UsageRecord::getQuantity)
            .sum();
    }
}
```

### 计费引擎

```java
@Service
public class BillingEngine {

    @Autowired
    private SubscriptionRepository subscriptionRepository;

    @Autowired
    private MeteringService meteringService;

    @Autowired
    private StripeClient stripeClient;

    @Scheduled(cron = "0 0 1 * * ?") // 每月 1 号 0 点执行
    public void processBilling() {
        List<Subscription> activeSubscriptions = subscriptionRepository.findByStatus(SubscriptionStatus.ACTIVE);

        for (Subscription subscription : activeSubscriptions) {
            processBillingForSubscription(subscription);
        }
    }

    private void processBillingForSubscription(Subscription subscription) {
        Tenant tenant = subscription.getTenant();
        Plan plan = subscription.getPlan();
        LocalDateTime periodStart = subscription.getCurrentPeriodStart();
        LocalDateTime periodEnd = subscription.getCurrentPeriodEnd();

        // 获取本期的使用量
        int apiCallsUsed = meteringService.getTotalUsage(tenant, "api_calls", periodStart, periodEnd);

        // 假设 plan 的 entitlements 中定义了 "api_calls": 1000
        // 超出部分按 $0.01 per call 计费
        int includedCalls = 1000; // 从 plan.entitlements 解析
        int excessCalls = Math.max(0, apiCallsUsed - includedCalls);
        int excessCharge = excessCalls * 1; // 1 cent per call

        if (excessCharge > 0) {
            // 调用 Stripe API 为该订阅添加一个 Invoice Item
            stripeClient.addInvoiceItem(
                subscription.getStripeSubscriptionId(),
                excessCharge,
                "Overage: " + excessCalls + " API calls"
            );
        }

        // 更新订阅的计费周期
        subscription.setCurrentPeriodStart(periodEnd);
        subscription.setCurrentPeriodEnd(periodEnd.plusMonths(1));
        subscriptionRepository.save(subscription);
    }
}
```

## 4. API 端点

### 订阅相关的 REST API

```java
@RestController
@RequestMapping("/api/subscriptions")
public class SubscriptionController {

    @Autowired
    private SubscriptionService subscriptionService;

    @Autowired
    private MeteringService meteringService;

    @PostMapping
    public ResponseEntity<?> createSubscription(
        @RequestBody CreateSubscriptionRequest request,
        @RequestHeader("X-Tenant-Id") UUID tenantId
    ) {
        // ... 验证租户和用户 ...
        Subscription subscription = subscriptionService.createSubscription(
            new Tenant(), // 从 tenantId 加载
            request.getPlanId(),
            request.getBillingInterval()
        );
        return ResponseEntity.ok(subscription);
    }

    @GetMapping
    public ResponseEntity<?> getSubscription(@RequestHeader("X-Tenant-Id") UUID tenantId) {
        // ... 获取租户的当前订阅 ...
        return ResponseEntity.ok(subscription);
    }

    @PostMapping("/metering/record")
    public ResponseEntity<?> recordUsage(
        @RequestBody RecordUsageRequest request,
        @RequestHeader("X-Tenant-Id") UUID tenantId
    ) {
        meteringService.recordUsage(tenantId, request.getMetric(), request.getQuantity());
        return ResponseEntity.ok().build();
    }

    @PostMapping("/webhook/stripe")
    public ResponseEntity<?> handleStripeWebhook(@RequestBody String payload) {
        // ... 验证 Stripe 签名 ...
        Map<String, Object> event = parseWebhookPayload(payload);
        subscriptionService.handleStripeWebhook(
            (String) event.get("type"),
            (Map<String, Object>) event.get("data")
        );
        return ResponseEntity.ok().build();
    }
}
```

## 5. Stripe 客户端包装

```java
@Component
public class StripeClient {

    @Value("${stripe.api.key}")
    private String stripeApiKey;

    @PostConstruct
    public void init() {
        Stripe.apiKey = stripeApiKey;
    }

    public String createSubscription(String customerId, String priceId, String interval) {
        try {
            SubscriptionCreateParams params = SubscriptionCreateParams.builder()
                .setCustomer(customerId)
                .addItem(SubscriptionCreateParams.Item.builder()
                    .setPrice(priceId)
                    .build())
                .setBillingCycleAnchor(System.currentTimeMillis() / 1000)
                .build();

            Subscription subscription = Subscription.create(params);
            return subscription.getId();
        } catch (StripeException e) {
            throw new RuntimeException("Failed to create Stripe subscription", e);
        }
    }

    public void addInvoiceItem(String subscriptionId, int amount, String description) {
        try {
            Subscription subscription = Subscription.retrieve(subscriptionId);
            InvoiceItemCreateParams params = InvoiceItemCreateParams.builder()
                .setCustomer(subscription.getCustomer())
                .setAmount((long) amount)
                .setCurrency("usd")
                .setDescription(description)
                .build();

            InvoiceItem.create(params);
        } catch (StripeException e) {
            throw new RuntimeException("Failed to add invoice item", e);
        }
    }
}
```

这些代码示例展示了如何在 Java 中实现 SaaS 的核心商业化模块。在实际开发中，还需要添加更多的错误处理、日志、单元测试等。
