"""序列化器"""
from django.utils import timezone
from rest_framework import serializers

from .models import BusinessLine, Certificate, CertificateDailyStat, Domain


class BusinessLineSerializer(serializers.ModelSerializer):
    class Meta:
        model = BusinessLine
        fields = ["id", "name", "code", "owner", "created_at", "updated_at"]
        read_only_fields = ["created_at", "updated_at"]


class DomainSerializer(serializers.ModelSerializer):
    business_line_name = serializers.CharField(source="business_line.name", read_only=True)

    class Meta:
        model = Domain
        fields = [
            "id",
            "hostname",
            "business_line",
            "business_line_name",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]


class CertificateSerializer(serializers.ModelSerializer):
    private_key = serializers.CharField(
        write_only=True, required=False, allow_blank=True, style={"input_type": "password"}
    )
    has_private_key = serializers.SerializerMethodField()
    domain_hostname = serializers.CharField(source="domain.hostname", read_only=True)
    remaining_days = serializers.SerializerMethodField()

    class Meta:
        model = Certificate
        fields = [
            "id",
            "domain",
            "domain_hostname",
            "serial_number",
            "issuer",
            "not_before",
            "not_after",
            "remaining_days",
            "certificate_pem",
            "private_key",
            "has_private_key",
            "is_active",
            "last_checked_at",
            "check_status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "serial_number",
            "issuer",
            "not_before",
            "not_after",
            "last_checked_at",
            "check_status",
            "created_at",
            "updated_at",
        ]

    def get_has_private_key(self, obj) -> bool:
        return bool(obj.private_key)

    def get_remaining_days(self, obj) -> float | None:
        if obj.not_after is None:
            return None
        return round((obj.not_after - timezone.now()).total_seconds() / 86400, 2)


class CertificateDailyStatSerializer(serializers.ModelSerializer):
    class Meta:
        model = CertificateDailyStat
        fields = ["id", "stat_date", "business_line", "bucket", "count"]
