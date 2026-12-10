from django.contrib import admin
from django.core.cache import cache
from django.db import connections
from django.http import JsonResponse
from django.urls import include, path
from django.conf import settings
import uuid


def health(request):
    checks = {"database": "ok", "redis": "ok"}
    try:
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        checks["database"] = "error"
    if not settings.REDIS_URL:
        checks["redis"] = "not_configured"
    else:
        key = f"healthcheck:{uuid.uuid4().hex}"
        try:
            cache.set(key, "ok", timeout=10)
            if cache.get(key) != "ok":
                checks["redis"] = "error"
            cache.delete(key)
        except Exception:
            checks["redis"] = "error"
    healthy = checks["database"] == "ok" and checks["redis"] in {"ok", "not_configured"}
    return JsonResponse(
        {"status": "ok" if healthy else "error", "checks": checks},
        status=200 if healthy else 503,
    )


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health),
    path("api/v1/", include("appointments.urls")),
    path("api/v1/", include("billing.urls")),
]
