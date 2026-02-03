# pmark Agent SaaS 实现代码示例 (Python 版)

## 1. 用户与租户服务

### 数据模型

```python
from sqlalchemy import Column, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime
import uuid

class User(Base):
    __tablename__ = "users"
    
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    
    tenants = relationship("Tenant", back_populates="owner")

class Tenant(Base):
    __tablename__ = "tenants"
    
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    
    owner = relationship("User", back_populates="tenants")
    subscriptions = relationship("Subscription", back_populates="tenant")
```

### 用户服务

```python
from fastapi import HTTPException
from passlib.context import CryptContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

class UserService:
    @staticmethod
    async def register_user(session: AsyncSession, email: str, password: str) -> User:
        # 检查邮箱是否已注册
        result = await session.execute(select(User).where(User.email == email))
        if result.scalar_one_or_none():
            raise HTTPException(status_code=400, detail="Email already registered")
        
        user = User(
            email=email,
            hashed_password=pwd_context.hash(password)
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user
    
    @staticmethod
    async def authenticate_user(session: AsyncSession, email: str, password: str) -> User:
        result = await session.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()
        
        if not user or not pwd_context.verify(password, user.hashed_password):
            raise HTTPException(status_code=401, detail="Invalid credentials")
        
        return user

class TenantService:
    @staticmethod
    async def create_tenant(session: AsyncSession, name: str, owner: User) -> Tenant:
        tenant = Tenant(name=name, owner_id=owner.id)
        session.add(tenant)
        await session.commit()
        await session.refresh(tenant)
        return tenant
    
    @staticmethod
    async def get_user_tenants(session: AsyncSession, user: User) -> list[Tenant]:
        result = await session.execute(
            select(Tenant).where(Tenant.owner_id == user.id)
        )
        return result.scalars().all()
```

### 用户认证 API

```python
from fastapi import APIRouter, Depends
from datetime import timedelta
from jose import JWTError, jwt

router = APIRouter(prefix="/api/users", tags=["users"])

@router.post("/register")
async def register(email: str, password: str, session: AsyncSession = Depends(get_session)):
    user = await UserService.register_user(session, email, password)
    return {"id": user.id, "email": user.email}

@router.post("/login")
async def login(email: str, password: str, session: AsyncSession = Depends(get_session)):
    user = await UserService.authenticate_user(session, email, password)
    
    # 生成 JWT token
    access_token = create_access_token(data={"sub": str(user.id)})
    return {"access_token": access_token, "token_type": "bearer"}

def create_access_token(data: dict, expires_delta: timedelta = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(hours=24)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, "SECRET_KEY", algorithm="HS256")
    return encoded_jwt
```

## 2. 定价与订阅服务

### 定价方案模型

```python
from enum import Enum
from typing import Optional

class Plan(Base):
    __tablename__ = "plans"
    
    id: Mapped[str] = mapped_column(String(50), primary_key=True)  # 'free', 'pro', 'enterprise'
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    price_monthly: Mapped[int] = mapped_column(nullable=False)  # in cents
    price_yearly: Mapped[int] = mapped_column(nullable=False)  # in cents
    entitlements: Mapped[dict] = mapped_column(JSON)  # {"api_calls": 1000, "tools": ["web_search"]}

class SubscriptionStatus(str, Enum):
    ACTIVE = "active"
    CANCELED = "canceled"
    PAST_DUE = "past_due"

class Subscription(Base):
    __tablename__ = "subscriptions"
    
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    plan_id: Mapped[str] = mapped_column(ForeignKey("plans.id"), nullable=False)
    status: Mapped[SubscriptionStatus] = mapped_column(default=SubscriptionStatus.ACTIVE)
    current_period_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    current_period_end: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    stripe_subscription_id: Mapped[Optional[str]] = mapped_column(String(255), unique=True)
    
    tenant = relationship("Tenant", back_populates="subscriptions")
    plan = relationship("Plan")
```

### 订阅服务

```python
import stripe
from datetime import datetime, timedelta

stripe.api_key = "sk_test_..."  # 从配置中读取

class SubscriptionService:
    @staticmethod
    async def create_subscription(
        session: AsyncSession,
        tenant: Tenant,
        plan_id: str,
        billing_interval: str = "month"
    ) -> Subscription:
        # 验证 plan 存在
        plan = await session.get(Plan, plan_id)
        if not plan:
            raise ValueError("Plan not found")
        
        # 调用 Stripe API 创建订阅
        stripe_subscription = stripe.Subscription.create(
            customer=str(tenant.id),
            items=[{"price": plan_id}],
            billing_cycle_anchor=int(datetime.utcnow().timestamp())
        )
        
        # 在本地数据库中创建订阅记录
        subscription = Subscription(
            tenant_id=tenant.id,
            plan_id=plan_id,
            status=SubscriptionStatus.ACTIVE,
            current_period_start=datetime.utcnow(),
            current_period_end=datetime.utcnow() + timedelta(days=30),
            stripe_subscription_id=stripe_subscription.id
        )
        session.add(subscription)
        await session.commit()
        await session.refresh(subscription)
        return subscription
    
    @staticmethod
    async def handle_stripe_webhook(
        session: AsyncSession,
        event_type: str,
        event_data: dict
    ):
        if event_type == "customer.subscription.updated":
            stripe_sub_id = event_data.get("id")
            stripe_status = event_data.get("status")
            
            # 在数据库中查找对应的订阅
            result = await session.execute(
                select(Subscription).where(
                    Subscription.stripe_subscription_id == stripe_sub_id
                )
            )
            subscription = result.scalar_one_or_none()
            
            if subscription:
                # 更新订阅状态
                subscription.status = map_stripe_status_to_local(stripe_status)
                await session.commit()

def map_stripe_status_to_local(stripe_status: str) -> SubscriptionStatus:
    mapping = {
        "active": SubscriptionStatus.ACTIVE,
        "past_due": SubscriptionStatus.PAST_DUE,
        "canceled": SubscriptionStatus.CANCELED
    }
    return mapping.get(stripe_status, SubscriptionStatus.ACTIVE)
```

## 3. 计量与计费

### 使用记录模型

```python
class UsageRecord(Base):
    __tablename__ = "usage_records"
    
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    metric: Mapped[str] = mapped_column(String(50), nullable=False)  # 'api_calls', 'tool_executions'
    quantity: Mapped[int] = mapped_column(nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    
    tenant = relationship("Tenant")
```

### 计量服务

```python
from sqlalchemy import and_

class MeteringService:
    @staticmethod
    async def record_usage(
        session: AsyncSession,
        tenant_id: UUID,
        metric: str,
        quantity: int
    ):
        record = UsageRecord(
            tenant_id=tenant_id,
            metric=metric,
            quantity=quantity
        )
        session.add(record)
        await session.commit()
    
    @staticmethod
    async def get_total_usage(
        session: AsyncSession,
        tenant_id: UUID,
        metric: str,
        start: datetime,
        end: datetime
    ) -> int:
        result = await session.execute(
            select(UsageRecord).where(
                and_(
                    UsageRecord.tenant_id == tenant_id,
                    UsageRecord.metric == metric,
                    UsageRecord.timestamp >= start,
                    UsageRecord.timestamp <= end
                )
            )
        )
        records = result.scalars().all()
        return sum(r.quantity for r in records)
```

### 计费引擎

```python
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

class BillingEngine:
    def __init__(self, session_factory):
        self.session_factory = session_factory
        self.scheduler = AsyncIOScheduler()
    
    def start(self):
        # 每月 1 号 0 点执行
        self.scheduler.add_job(
            self.process_billing,
            CronTrigger(day=1, hour=0, minute=0)
        )
        self.scheduler.start()
    
    async def process_billing(self):
        async with self.session_factory() as session:
            # 获取所有 ACTIVE 的订阅
            result = await session.execute(
                select(Subscription).where(
                    Subscription.status == SubscriptionStatus.ACTIVE
                )
            )
            subscriptions = result.scalars().all()
            
            for subscription in subscriptions:
                await self.process_billing_for_subscription(session, subscription)
    
    async def process_billing_for_subscription(
        self,
        session: AsyncSession,
        subscription: Subscription
    ):
        tenant = subscription.tenant
        plan = subscription.plan
        period_start = subscription.current_period_start
        period_end = subscription.current_period_end
        
        # 获取本期的使用量
        api_calls_used = await MeteringService.get_total_usage(
            session, tenant.id, "api_calls", period_start, period_end
        )
        
        # 计算超额费用
        included_calls = plan.entitlements.get("api_calls", 0)
        excess_calls = max(0, api_calls_used - included_calls)
        excess_charge = excess_calls * 1  # 1 cent per call
        
        if excess_charge > 0:
            # 调用 Stripe API 添加 Invoice Item
            stripe.InvoiceItem.create(
                customer=str(tenant.id),
                amount=excess_charge,
                currency="usd",
                description=f"Overage: {excess_calls} API calls"
            )
        
        # 更新计费周期
        subscription.current_period_start = period_end
        subscription.current_period_end = period_end + timedelta(days=30)
        await session.commit()
```

## 4. API 端点

### 订阅相关的 REST API

```python
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/api/subscriptions", tags=["subscriptions"])

class CreateSubscriptionRequest(BaseModel):
    plan_id: str
    billing_interval: str = "month"

class RecordUsageRequest(BaseModel):
    metric: str
    quantity: int

@router.post("")
async def create_subscription(
    request: CreateSubscriptionRequest,
    x_tenant_id: UUID = Header(...),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user)
):
    # 验证租户归属
    tenant = await session.get(Tenant, x_tenant_id)
    if not tenant or tenant.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Forbidden")
    
    subscription = await SubscriptionService.create_subscription(
        session, tenant, request.plan_id, request.billing_interval
    )
    return subscription

@router.get("")
async def get_subscription(
    x_tenant_id: UUID = Header(...),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user)
):
    tenant = await session.get(Tenant, x_tenant_id)
    if not tenant or tenant.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Forbidden")
    
    result = await session.execute(
        select(Subscription).where(Subscription.tenant_id == x_tenant_id)
    )
    subscription = result.scalar_one_or_none()
    return subscription or {"message": "No subscription found"}

@router.post("/metering/record")
async def record_usage(
    request: RecordUsageRequest,
    x_tenant_id: UUID = Header(...),
    session: AsyncSession = Depends(get_session)
):
    await MeteringService.record_usage(
        session, x_tenant_id, request.metric, request.quantity
    )
    return {"status": "recorded"}

@router.post("/webhook/stripe")
async def handle_stripe_webhook(
    request: dict,
    session: AsyncSession = Depends(get_session)
):
    # 验证 Stripe 签名
    # ... 验证逻辑 ...
    
    event_type = request.get("type")
    event_data = request.get("data", {})
    
    await SubscriptionService.handle_stripe_webhook(session, event_type, event_data)
    return {"status": "processed"}
```

这些代码示例展示了如何在 Python 中实现 SaaS 的核心商业化模块。异步设计使得系统能够高效处理大量并发请求。
