from django.test import TestCase, override_settings


class HealthCheckTests(TestCase):
    @override_settings(REDIS_URL="")
    def test_health_check_allows_local_mode_without_redis(self):
        response = self.client.get("/api/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")
        self.assertEqual(response.json()["checks"]["redis"], "not_configured")
