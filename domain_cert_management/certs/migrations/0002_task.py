"""初始化 django-celery-beat 的周期任务。

调度规则存在数据库里（DatabaseScheduler），首次迁移即写入三条默认策略：
- 每 8 小时扫描 30 天内即将过期的证书
- 每日 00:00 汇总证书分档统计
- 每日 03:00 清理过期的请求耗时明细
后续可在 Admin 里直接改阈值/频率，无需改代码重启 Beat。
"""
from django.db import migrations

TASKS = [
    {
        "name": "scan_expiring_certificates_every_8_hours",
        "task": "certs.tasks.scan_expiring_certificates",
        "interval": {"every": 8, "period": "hours"},
    },
    {
        "name": "daily_certificate_stats_at_midnight",
        "task": "certs.tasks.daily_certificate_stats",
        "crontab": {"minute": "0", "hour": "0"},
    },
    {
        "name": "cleanup_request_metrics_daily",
        "task": "certs.tasks.cleanup_request_metrics",
        "crontab": {"minute": "0", "hour": "3"},
    },
]


def create_periodic_tasks(apps, schema_editor):
    IntervalSchedule = apps.get_model("django_celery_beat", "IntervalSchedule")
    CrontabSchedule = apps.get_model("django_celery_beat", "CrontabSchedule")
    PeriodicTask = apps.get_model("django_celery_beat", "PeriodicTask")

    for spec in TASKS:
        defaults = {"task": spec["task"], "enabled": True}
        if "interval" in spec:
            schedule, _ = IntervalSchedule.objects.get_or_create(**spec["interval"])
            defaults["interval"] = schedule
        else:
            schedule, _ = CrontabSchedule.objects.get_or_create(
                timezone="Asia/Shanghai", **spec["crontab"]
            )
            defaults["crontab"] = schedule
        PeriodicTask.objects.update_or_create(name=spec["name"], defaults=defaults)


def delete_periodic_tasks(apps, schema_editor):
    PeriodicTask = apps.get_model("django_celery_beat", "PeriodicTask")
    PeriodicTask.objects.filter(name__in=[spec["name"] for spec in TASKS]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("certs", "0001_initial"),
        ("django_celery_beat", "0019_alter_periodictasks_options"),
    ]

    operations = [
        migrations.RunPython(create_periodic_tasks, delete_periodic_tasks),
    ]
