from django.contrib import admin

# Register your models here.
from .models import BusinessLine, Certificate, CertificateDailyStat, Domain, RequestMetric


@admin.register(BusinessLine)
class BusinessLineAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "code", "owner", "updated_at")
    search_fields = ("name", "code", "owner")


@admin.register(Domain)
class DomainAdmin(admin.ModelAdmin):
    list_display = ("id", "hostname", "business_line", "is_active", "updated_at")
    list_filter = ("is_active", "business_line")
    search_fields = ("hostname",)


@admin.register(Certificate)
class CertificateAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "domain",
        "not_after",
        "check_status",
        "has_private_key",
        "is_active",
        "last_checked_at",
    )
    list_filter = ("is_active", "check_status", "domain__business_line")
    search_fields = ("domain__hostname", "serial_number", "issuer")
    exclude = ("private_key",)
    readonly_fields = ("last_checked_at", "check_status", "created_at", "updated_at")

    @admin.display(boolean=True, description="已配置私钥")
    def has_private_key(self, obj):
        return bool(obj.private_key)


@admin.register(CertificateDailyStat)
class CertificateDailyStatAdmin(admin.ModelAdmin):
    list_display = ("id", "stat_date", "business_line", "bucket", "count")
    list_filter = ("stat_date", "bucket", "business_line")
    date_hierarchy = "stat_date"


@admin.register(RequestMetric)
class RequestMetricAdmin(admin.ModelAdmin):
    list_display = ("id", "method", "path", "status_code", "duration_ms", "created_at")
    list_filter = ("method", "status_code")
    search_fields = ("path",)
    # date_hierarchy = "created_at"
