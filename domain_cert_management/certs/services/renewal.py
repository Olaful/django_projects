"""证书续签：可选后端 + 重复检查。"""
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from django.utils.module_loading import import_string

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RenewalResult:
    status: str
    detail: str
    backend: str

    def as_dict(self) -> dict:
        return {"status": self.status, "detail": self.detail, "backend": self.backend}


class RenewalBackend(ABC):
    """续签后端接口：云厂商证书 API 或“仅告警”的占位实现都实现它。"""

    name = "base"

    @abstractmethod
    def renew(self, certificate) -> RenewalResult:
        raise NotImplementedError


class PendingManualRenewalBackend(RenewalBackend):
    """占位实现：只记录待人工续签的告警，不真正调用 CA。"""

    name = "pending_manual"

    def renew(self, certificate) -> RenewalResult:
        detail = (
            f"域名 {certificate.domain.hostname} 的证书需人工续签，"
            f"到期时间 {certificate.not_after:%Y-%m-%d %H:%M:%S %Z}"
        )
        logger.warning(detail)
        return RenewalResult(status="pending_manual", detail=detail, backend=self.name)


def load_renewal_backend() -> RenewalBackend:
    backend_path = settings.CERT_RENEWAL_BACKEND
    backend_class = import_string(backend_path)
    return backend_class()


class CertRenewalService:
    """续签编排：先做重复判断，再交给具体后端执行。"""

    def __init__(self, backend: RenewalBackend | None = None, threshold_days: int | None = None):
        self.backend = backend or load_renewal_backend()
        self.threshold_days = (
            settings.CERT_RENEWAL_THRESHOLD_DAYS if threshold_days is None else threshold_days
        )

    def should_renew(self, certificate, now=None) -> bool:
        """证书是否需要续签：未激活或无到期时间的不处理，已超出阈值的视为已完成。"""
        if not certificate.is_active or certificate.not_after is None:
            return False
        now = now or timezone.now()
        return certificate.not_after <= now + timedelta(days=self.threshold_days)

    def renew_if_needed(self, cert_id: int, now=None) -> dict:
        from certs.models import Certificate

        certificate = (
            Certificate.objects.select_related("domain__business_line")
            .filter(pk=cert_id)
            .first()
        )
        if certificate is None:
            return RenewalResult(
                status="not_found", detail=f"证书 {cert_id} 不存在", backend=self.backend.name
            ).as_dict()

        now = now or timezone.now()
        if not self.should_renew(certificate, now=now):
            # celery 重复触发或任务重试时，已续签完成的证书直接跳过
            return RenewalResult(
                status="skipped",
                detail=f"证书 {cert_id} 不在续签窗口内（到期时间 {certificate.not_after}）",
                backend=self.backend.name,
            ).as_dict()

        result = self.backend.renew(certificate)
        logger.info(
            "续签任务完成 certificate_id=%s backend=%s status=%s",
            cert_id,
            result.backend,
            result.status,
        )
        return result.as_dict()
