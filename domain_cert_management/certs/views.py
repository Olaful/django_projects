# Create your views here.
"""DRF 接口：业务线/域名/证书CRUD，以及证书主动检测。"""
import logging

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from certs.models import BusinessLine, Certificate, CertificateDailyStat, Domain
from certs.serializers import (
    BusinessLineSerializer,
    CertificateDailyStatSerializer,
    CertificateSerializer,
    DomainSerializer,
)
from certs.services.inspector import CertInspector

logger = logging.getLogger(__name__)


def filter_queryset_by_query_params(queryset, request, allowed: dict[str, str]):
    """查询参数过滤"""
    for param, lookup in allowed.items():
        value = request.query_params.get(param)
        if value in (None, ""):
            continue
        if value.lower() in ("true", "false"):
            value = value.lower() == "true"
        queryset = queryset.filter(**{lookup: value})
    return queryset


class BusinessLineViewSet(viewsets.ModelViewSet):
    queryset = BusinessLine.objects.all()
    serializer_class = BusinessLineSerializer


class DomainViewSet(viewsets.ModelViewSet):
    queryset = Domain.objects.select_related("business_line").all()
    serializer_class = DomainSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        return filter_queryset_by_query_params(
            queryset, self.request, {"business_line": "business_line_id", "is_active": "is_active"}
        )


class CertificateViewSet(viewsets.ModelViewSet):
    queryset = Certificate.objects.select_related("domain__business_line").all()
    serializer_class = CertificateSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        return filter_queryset_by_query_params(
            queryset,
            self.request,
            {
                "domain": "domain_id",
                "business_line": "domain__business_line_id",
                "is_active": "is_active",
            },
        )

    @action(detail=True, methods=["post"], url_path="check")
    def check(self, request, pk=None):
        """对证书关联的域名做一次 TLS 握手检测。
        """
        certificate = self.get_object()
        try:
            result = CertInspector().inspect(certificate)
        except Exception as exc:
            logger.exception("证书检测异常 certificate_id=%s", certificate.pk)
            result = {
                "certificate_id": certificate.pk,
                "reachable": False,
                "expired": None,
                "not_after": None,
                "error": str(exc),
            }
        return Response(result, status=status.HTTP_200_OK)


class CertificateDailyStatViewSet(viewsets.ReadOnlyModelViewSet):
    """只读统计查询"""

    queryset = CertificateDailyStat.objects.select_related("business_line").all()
    serializer_class = CertificateDailyStatSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        queryset = filter_queryset_by_query_params(
            queryset, self.request, {"business_line": "business_line_id", "stat_date": "stat_date"}
        )
        return queryset
