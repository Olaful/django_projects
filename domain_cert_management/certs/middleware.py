"""请求耗时中间件"""
import logging
import time

from certs.tasks import record_request_metric

logger = logging.getLogger(__name__)


class RequestTimingMiddleware:
    """
    写入通过 Celery 异步完成：同步insert会给每个请求多加一次数据库写
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start = time.perf_counter()
        response = self.get_response(request)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)

        try:
            record_request_metric.delay(
                method=request.method,
                path=request.path,
                status_code=response.status_code,
                duration_ms=duration_ms,
            )
        except Exception:
            logger.warning("请求耗时入队失败，已跳过本次统计", exc_info=True)

        response["X-Response-Time-ms"] = str(duration_ms)
        return response
