"""Celery 任务：定时扫描续签、每日统计、请求耗时落库与清理。"""
import logging
from datetime import date, timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from certs.models import Certificate, RequestMetric
from certs.services.renewal import CertRenewalService
from certs.services.stats import CertStatsService

logger = logging.getLogger(__name__)


@shared_task
def scan_expiring_certificates(days_threshold: int | None = None) -> dict:
    """扫描即将过期的证书并逐个分发续签任务。

    只负责查询和分发，续签在独立任务里执行：一张证书失败不影响其他证书
    """
    threshold = settings.CERT_RENEWAL_THRESHOLD_DAYS if days_threshold is None else days_threshold
    now = timezone.now()
    cutoff = now + timedelta(days=threshold)
    cert_ids = list(
        Certificate.objects.filter(
            is_active=True,
            not_after__isnull=False,
            not_after__lte=cutoff,
            not_after__gt=now,
        )
        .select_related("domain__business_line")
        .values_list("id", flat=True)
    )
    for cert_id in cert_ids:
        trigger_renewal.delay(cert_id)
    logger.info("续签扫描完成 threshold=%s dispatched=%s", threshold, len(cert_ids))
    return {"threshold_days": threshold, "dispatched": len(cert_ids)}


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def trigger_renewal(self, cert_id: int) -> dict:
    """执行单张证书的续签"""
    try:
        return CertRenewalService().renew_if_needed(cert_id)
    except Exception as exc:
        logger.exception("续签任务失败 certificate_id=%s", cert_id)
        raise self.retry(exc=exc)


@shared_task
def daily_certificate_stats(stat_date: str | None = None) -> dict:
    """每日 00:00 汇总各业务线的证书剩余有效期分档。"""
    parsed_date = date.fromisoformat(stat_date) if stat_date else None
    return CertStatsService().run(stat_date=parsed_date)


@shared_task
def record_request_metric(method: str, path: str, status_code: int, duration_ms: float) -> int:
    """异步写入请求耗时明细，避免同步写放大请求延迟。"""
    metric = RequestMetric.objects.create(
        method=method,
        path=path,
        status_code=status_code,
        duration_ms=duration_ms,
    )
    return metric.pk


@shared_task
def cleanup_request_metrics(retention_days: int | None = None) -> dict:
    """按保留策略清理请求耗时明细"""
    days = settings.REQUEST_METRIC_RETENTION_DAYS if retention_days is None else retention_days
    cutoff = timezone.now() - timedelta(days=days)
    deleted, _ = RequestMetric.objects.filter(created_at__lt=cutoff).delete()
    logger.info("请求耗时明细清理完成 retention_days=%s deleted=%s", days, deleted)
    return {"retention_days": days, "deleted": deleted}
