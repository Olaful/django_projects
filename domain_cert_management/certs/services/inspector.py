"""证书主动检测：TLS 握手拿证书，再判断有效期与可达性。"""
import logging
import socket
import ssl
from datetime import datetime, timezone

from cryptography import x509
from django.conf import settings
from django.utils import timezone as dj_timezone

logger = logging.getLogger(__name__)


def inspect_certificate(hostname: str, port: int = 443, timeout: float = 5.0) -> dict:
    """对域名发起一次 TLS 握手并解析对端证书。

    verify_mode设为 CERT_NONE：证书过期时默认的 CERT_REQUIRED
    会直接中断握手，就拿不到证书内容，也就无法知道“已经过期了、过期时间是
    什么时候”。
    """
    result = {
        "hostname": hostname,
        "port": port,
        "reachable": False,
        "expired": None,
        "not_before": None,
        "not_after": None,
        "serial_number": "",
        "issuer": "",
        "error": None,
    }

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE

    try:
        with socket.create_connection((hostname, port), timeout=timeout) as sock:
            with context.wrap_socket(sock, server_hostname=hostname) as tls_sock:
                der = tls_sock.getpeercert(binary_form=True)
    except (socket.timeout, ConnectionError, OSError) as exc:
        result["error"] = f"network: {exc}"
        return result
    except Exception as exc:  # 各类 ssl.SSLError
        result["error"] = f"tls: {exc}"
        return result

    result["reachable"] = True
    try:
        cert = x509.load_der_x509_certificate(der)
    except Exception as exc:
        result["error"] = f"parse: {exc}"
        return result

    not_after = cert.not_valid_after_utc
    result["not_after"] = not_after.isoformat()
    result["not_before"] = cert.not_valid_before_utc.isoformat()
    result["expired"] = not_after <= datetime.now(timezone.utc)
    result["serial_number"] = format(cert.serial_number, "x")
    result["issuer"] = cert.issuer.rfc4514_string()
    return result


class CertInspector:
    """领域服务：检测一张证书并把结论回写到模型上。"""

    def __init__(self, port: int | None = None, timeout: float | None = None):
        self.port = port or settings.CERT_CHECK_PORT
        self.timeout = timeout or settings.CERT_CHECK_TIMEOUT

    def inspect(self, certificate) -> dict:
        hostname = certificate.domain.hostname
        result = inspect_certificate(hostname, port=self.port, timeout=self.timeout)

        certificate.last_checked_at = dj_timezone.now()
        update_fields = ["last_checked_at", "check_status", "updated_at"]

        if result["reachable"] and result["not_after"]:
            certificate.check_status = (
                certificate.STATUS_EXPIRED if result["expired"] else certificate.STATUS_VALID
            )
            certificate.not_after = datetime.fromisoformat(result["not_after"])
            update_fields.append("not_after")
            if result["not_before"]:
                certificate.not_before = datetime.fromisoformat(result["not_before"])
                update_fields.append("not_before")
            if result["serial_number"]:
                certificate.serial_number = result["serial_number"]
                update_fields.append("serial_number")
            if result["issuer"]:
                certificate.issuer = result["issuer"]
                update_fields.append("issuer")
        else:
            certificate.check_status = certificate.STATUS_UNREACHABLE

        certificate.save(update_fields=update_fields)
        logger.info(
            "证书检测完成 certificate_id=%s hostname=%s status=%s",
            certificate.pk,
            hostname,
            certificate.check_status,
        )
        result["certificate_id"] = certificate.pk
        result["check_status"] = certificate.check_status
        result["last_checked_at"] = certificate.last_checked_at.isoformat()
        return result
