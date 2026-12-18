"""API 路由"""
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from certs.views import (
    BusinessLineViewSet,
    CertificateDailyStatViewSet,
    CertificateViewSet,
    DomainViewSet,
)

router = DefaultRouter()
router.register("business-lines", BusinessLineViewSet, basename="business-line")
router.register("domains", DomainViewSet, basename="domain")
router.register("certificates", CertificateViewSet, basename="certificate")
router.register("stats", CertificateDailyStatViewSet, basename="certificate-stat")

urlpatterns = [
    path("", include(router.urls)),
]