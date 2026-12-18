"""项目包入口。

PyMySQL 在这里替换 MySQLdb，Celery 应用在 Django 启动时同步加载，
保证 @shared_task 能绑定到同一个 app 实例。
"""
import pymysql

from .celery import app as celery_app

pymysql.install_as_MySQLdb()

__all__ = ("celery_app",)