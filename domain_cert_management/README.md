# 域名与 SSL 证书管理系统

基于 Django + DRF + Celery 的域名证书管理后端，覆盖域名/证书的录入维护、证书有效期主动检测、私钥加密存储、临期证书续签触发，以及按业务线维度的每日到期分档统计与请求耗时观测。

## 技术栈

- Python 3.12 / Django 5.1 / Django REST Framework
- MySQL 8（业务数据、加密私钥、统计与耗时明细）
- Redis（Celery Broker）+ django-celery-results（任务结果）
- Celery 5 + django-celery-beat（数据库调度器，调度规则可在 Admin 运行时修改）
- cryptography（Fernet / MultiFernet、X.509 解析）

## 目录结构

```
domain_ssl_management/
├── dsite/                      # 项目配置
│   ├── settings.py             # 全部配置，敏感项走环境变量
│   ├── celery.py               # Celery 应用
│   └── urls.py                 # 根路由（/admin/、/api/）
├── certs/                      # 业务应用
│   ├── models.py               # BusinessLine / Domain / Certificate / CertificateDailyStat / RequestMetric
│   ├── fields.py               # EncryptedTextField（Fernet + MultiFernet 密钥轮换）
│   ├── services/
│   │   ├── inspector.py        # CertInspector：TLS 握手检测并回写结论
│   │   ├── renewal.py          # RenewalBackend 续签
│   │   └── stats.py            # 分档聚合 upsert
│   ├── tasks.py                # 扫描/续签/每日统计/耗时落库/明细清理
│   ├── middleware.py           # RequestTimingMiddleware
│   ├── serializers.py          # 序列化
│   ├── views.py                # 三个 ModelViewSet + check + 分档统计
│   ├── admin.py                # 后台管理
├── .env.example                # 环境变量模板
├── requirements.txt
└── manage.py
```

## 环境要求

- Python 3.11+
- MySQL 8.0+
- Redis 5+

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置环境变量

```bash
cp .env.example .env
```

生成 Fernet 密钥（可生成多个用于轮换，第一个用于加密）：

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### 3. 建库并迁移

```bash
mysql -uroot -p -e "CREATE DATABASE domain_ssl_management CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
python manage.py migrate
```

迁移会同时写入 3 条周期任务到 `django_celery_beat` 表：每 8 小时扫描续签、每日 00:00 汇总统计、每日 03:00 清理耗时明细。后续可直接在 Admin 调整，无需改代码重启 Beat。

### 4. 创建后台账号

```bash
python manage.py createsuperuser
```

### 5. 启动服务

```bash
# Web
python manage.py runserver

# Worker（路由把任务分到 default/metrics/renewal 三个队列）
celery -A dsite worker -l info -Q default,metrics,renewal

# 定时调度（DatabaseScheduler 已在 settings 中配置）
celery -A dsite beat -l info
```

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET/POST | `/api/business-lines/` | 业务线列表 / 新建 |
| GET/PUT/PATCH/DELETE | `/api/business-lines/{id}/` | 业务线详情 |
| GET/POST | `/api/domains/` | 域名列表 / 新建，支持 `?business_line=&is_active=` |
| GET/PUT/PATCH/DELETE | `/api/domains/{id}/` | 域名详情 |
| GET/POST | `/api/certificates/` | 证书列表 / 新建，支持 `?domain=&business_line=&is_active=` |
| GET/PUT/PATCH/DELETE | `/api/certificates/{id}/` | 证书详情 |
| POST | `/api/certificates/{id}/check/` | 主动检测该证书关联域名的 TLS 证书 |
| GET | `/api/stats/` | 每日统计快照，支持 `?stat_date=&business_line=` |

检测示例：

```bash
curl -X POST http://127.0.0.1:8000/api/certificates/1/check/
```

```json
{
  "hostname": "www.example.com",
  "port": 443,
  "reachable": true,
  "expired": false,
  "not_before": "2026-07-09T02:32:55+00:00",
  "not_after": "2027-01-24T02:32:55+00:00",
  "serial_number": "15370b450f4dc7e3e5d14515",
  "issuer": "CN=GlobalSign RSA OV SSL CA 2018,O=GlobalSign nv-sa,C=BE",
  "error": null,
  "certificate_id": 1,
  "check_status": "valid",
  "last_checked_at": "2026-12-16T09:20:23.692339+00:00"
}
```

写入证书时私钥只写不可读：

```bash
curl -X POST http://127.0.0.1:8000/api/certificates/ \
  -H "Content-Type: application/json" \
  -d '{"domain": 1, "certificate_pem": "-----BEGIN CERTIFICATE-----...", "private_key": "-----BEGIN PRIVATE KEY-----..."}'
```

读取接口不会返回 `private_key`，只返回 `has_private_key` 布尔标记。

## 定时任务

| 任务 | 触发 | 行为 |
|---|---|---|
| `certs.tasks.scan_expiring_certificates` | 每 8 小时 | 查询 30 天内到期且启用的证书，逐张 `.delay()` 分发续签 |
| `certs.tasks.trigger_renewal` | 由扫描任务分发 | 入口检查是否仍在续签窗口，调用 `RenewalBackend`，失败按 `max_retries=3` 重试 |
| `certs.tasks.daily_certificate_stats` | 每日 00:00 | 按业务线 × 分档聚合，`update_or_create` 幂等写入并清理残留档位 |
| `certs.tasks.record_request_metric` | 每个请求 | 中间件异步写耗时明细，路由到 `metrics` 队列 |
| `certs.tasks.cleanup_request_metrics` | 每日 03:00 | 按保留天数清理耗时明细 |


## 私钥加密与密钥轮换

- 加密算法：Fernet（AES-128-CBC + HMAC-SHA256 认证加密），密文被篡改会在解密时抛 `InvalidToken`，不会静默返回错误明文。
- 加密边界在 ORM 层（`get_prep_value` / `from_db_value`），业务代码、Celery 任务、Admin 都感知不到密文。
- 轮换：把新密钥放到 `CERT_FERNET_KEYS` 首位，旧密钥保留在后，新数据用新密钥加密、旧数据仍可解密；后台逐步 re-encrypt 后即可移除旧密钥。
- 管理后台完全排除 `private_key` 字段，只展示「是否已配置私钥」，避免明文出现在页面上。

