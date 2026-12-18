from django.db import models

# Create your models here.
from .fields import EncryptedTextField


class BusinessLine(models.Model):
    """业务线"""

    name = models.CharField(max_length=128, unique=True)
    code = models.CharField(max_length=64, unique=True)
    owner = models.CharField(max_length=128, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "业务线"
        verbose_name_plural = "业务线"
        ordering = ["id"]

    def __str__(self):
        return f"{self.name}({self.code})"


class Domain(models.Model):
    """域名：证书检测与续签的入口。"""

    hostname = models.CharField(max_length=255, unique=True, db_index=True)
    business_line = models.ForeignKey(
        BusinessLine, on_delete=models.PROTECT, related_name="domains"
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "域名"
        verbose_name_plural = "域名"
        ordering = ["id"]

    def __str__(self):
        return self.hostname


class Certificate(models.Model):
    """SSL 证书"""

    STATUS_VALID = "valid"
    STATUS_EXPIRED = "expired"
    STATUS_UNREACHABLE = "unreachable"
    STATUS_REACHABLE = "reachable"

    domain = models.ForeignKey(Domain, on_delete=models.CASCADE, related_name="certificates")
    serial_number = models.CharField(max_length=128, db_index=True, blank=True)
    issuer = models.CharField(max_length=512, blank=True)
    not_before = models.DateTimeField(null=True, blank=True)
    not_after = models.DateTimeField(null=True, blank=True, db_index=True)
    # 私钥是唯一敏感字段，落库即密文；证书 PEM 是公开信息，明文存储便于解析展示
    private_key = EncryptedTextField(blank=True)
    certificate_pem = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    last_checked_at = models.DateTimeField(null=True, blank=True)
    check_status = models.CharField(max_length=32, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "SSL 证书"
        verbose_name_plural = "SSL 证书"
        ordering = ["id"]
        indexes = [
            models.Index(fields=["not_after", "is_active"]),
            models.Index(fields=["domain", "is_active"]),
        ]

    def __str__(self):
        return f"{self.domain.hostname} #{self.pk}"


class CertificateDailyStat(models.Model):
    """按业务线 × 剩余有效期分档的每日快照。"""

    BUCKET_EXPIRED = "expired"
    BUCKET_LT_7 = "lt_7"
    BUCKET_LT_30 = "lt_30"
    BUCKET_LT_90 = "lt_90"
    BUCKET_OTHER = "other"

    stat_date = models.DateField()
    business_line = models.ForeignKey(BusinessLine, on_delete=models.PROTECT)
    bucket = models.CharField(max_length=16)
    count = models.PositiveIntegerField()

    class Meta:
        verbose_name = "证书每日统计"
        verbose_name_plural = "证书每日统计"
        ordering = ["-stat_date", "business_line_id", "bucket"]
        constraints = [
            models.UniqueConstraint(
                fields=["stat_date", "business_line", "bucket"],
                name="uniq_stat_date_business_bucket",
            )
        ]
        indexes = [models.Index(fields=["stat_date", "business_line"])]

    def __str__(self):
        return f"{self.stat_date} {self.business_line_id} {self.bucket}={self.count}"


class RequestMetric(models.Model):
    """请求耗时明细，由中间件异步写入"""

    method = models.CharField(max_length=8)
    path = models.CharField(max_length=512)
    status_code = models.PositiveSmallIntegerField()
    duration_ms = models.FloatField()
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "请求耗时明细"
        verbose_name_plural = "请求耗时明细"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["path", "created_at"])]

    def __str__(self):
        return f"{self.method} {self.path} {self.status_code} {self.duration_ms}ms"
