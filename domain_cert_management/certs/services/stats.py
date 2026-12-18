"""每日统计：按业务线 × 剩余有效期分档聚合，写入统计表。"""
import logging
from collections import defaultdict
from datetime import date

from django.db import transaction
from django.utils import timezone

from certs.models import Certificate, CertificateDailyStat

logger = logging.getLogger(__name__)

BUCKETS = (
    CertificateDailyStat.BUCKET_EXPIRED,
    CertificateDailyStat.BUCKET_LT_7,
    CertificateDailyStat.BUCKET_LT_30,
    CertificateDailyStat.BUCKET_LT_90,
    CertificateDailyStat.BUCKET_OTHER,
)


def bucket_for(not_after, now=None) -> str:
    """把剩余有效期映射到档位。
    """
    if not_after is None:
        return CertificateDailyStat.BUCKET_OTHER
    now = now or timezone.now()
    remaining_days = (not_after - now).total_seconds() / 86400
    if remaining_days < 0:
        return CertificateDailyStat.BUCKET_EXPIRED
    if remaining_days < 7:
        return CertificateDailyStat.BUCKET_LT_7
    if remaining_days < 30:
        return CertificateDailyStat.BUCKET_LT_30
    if remaining_days < 90:
        return CertificateDailyStat.BUCKET_LT_90
    return CertificateDailyStat.BUCKET_OTHER


class CertStatsService:
    """统计服务"""

    def collect(self, now=None) -> dict[tuple[int, str], int]:
        """按 (业务线, 档位) 计数，select_related 避免 N+1。"""
        now = now or timezone.now()
        counters: dict[tuple[int, str], int] = defaultdict(int)
        certificates = (
            Certificate.objects.filter(is_active=True)
            .select_related("domain__business_line")
            .only("id", "not_after", "domain__business_line_id")
        )
        for certificate in certificates:
            key = (certificate.domain.business_line_id, bucket_for(certificate.not_after, now))
            counters[key] += 1
        return dict(counters)

    def persist(self, counters: dict[tuple[int, str], int], stat_date: date) -> dict:
        """在单个事务里 upsert，并清理当天已不存在的残留档位行。"""
        with transaction.atomic():
            for (business_line_id, bucket), count in counters.items():
                CertificateDailyStat.objects.update_or_create(
                    stat_date=stat_date,
                    business_line_id=business_line_id,
                    bucket=bucket,
                    defaults={"count": count},
                )
            stale_ids = [
                row.id
                for row in CertificateDailyStat.objects.filter(stat_date=stat_date).only(
                    "id", "business_line_id", "bucket"
                )
                if (row.business_line_id, row.bucket) not in counters
            ]
            if stale_ids:
                CertificateDailyStat.objects.filter(id__in=stale_ids).delete()
        return {
            "stat_date": stat_date.isoformat(),
            "rows": len(counters),
            "total": sum(counters.values()),
        }

    def run(self, stat_date: date | None = None, now=None) -> dict:
        now = now or timezone.now()
        stat_date = stat_date or timezone.localdate(now)
        counters = self.collect(now=now)
        summary = self.persist(counters, stat_date)
        logger.info("每日统计完成 %s", summary)
        return summary
