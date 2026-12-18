"""Celery 应用与定时调度配置。

调度规则不写死在 beat_schedule 里，而是由 django-celery-beat 的
DatabaseScheduler 持久化到数据库。
"""
import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "dsite.settings")

app = Celery("domain_ssl_management")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
