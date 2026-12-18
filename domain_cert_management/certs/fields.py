"""字段级加密：写入自动加密、读取自动解密。

- 加解密在 ORM 层（``get_prep_value`` / ``from_db_value``），
  业务代码、管理后台、Celery 任务都不需要感知密文。
"""
from cryptography.fernet import Fernet, MultiFernet
from django.conf import settings
from django.db import models

# Fernet token 的固定前缀，用于识别“已经是密文”的值，避免重复加密
_TOKEN_PREFIX = "gAAAAA"

_cipher: MultiFernet | None = None
_cipher_keys: tuple[str, ...] | None = None


def get_cipher() -> MultiFernet:
    """按需构建 MultiFernet，密钥列表变化时自动重建"""
    global _cipher, _cipher_keys
    keys = tuple(getattr(settings, "FERNET_KEYS", None) or ())
    if not keys:
        raise RuntimeError("FERNET_KEYS 未配置，无法加解密证书私钥")
    if _cipher is None or _cipher_keys != keys:
        _cipher = MultiFernet(
            [Fernet(key.encode() if isinstance(key, str) else key) for key in keys]
        )
        _cipher_keys = keys
    return _cipher


def encrypt_value(value: str) -> str:
    return get_cipher().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_value(value: str) -> str:
    return get_cipher().decrypt(value.encode("ascii")).decode("utf-8")


class EncryptedTextField(models.TextField):
    """加密存储的文本字段，数据库里是 Fernet 密文，模型属性上是明文。"""

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        if not value:
            return value
        if isinstance(value, str) and value.startswith(_TOKEN_PREFIX):
            # 已经是密文，跳过重复加密
            return value
        return encrypt_value(value)

    def from_db_value(self, value, expression, connection):
        if not value:
            return value
        return decrypt_value(value)
