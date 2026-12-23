import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase

ROOT = Path(__file__).resolve().parent.parent

# Lancé dans un processus séparé : les réglages HTTPS se lisent au chargement de settings.
SCRIPT = r"""
import django, re
django.setup()
from django.conf import settings
from django.test import Client
from django.test.utils import setup_test_environment
setup_test_environment()
from django.test.utils import get_runner
runner = get_runner(settings)(verbosity=0)
old = runner.setup_databases()
try:
    assert settings.SESSION_COOKIE_SECURE and settings.CSRF_COOKIE_SECURE
    assert settings.SECURE_PROXY_SSL_HEADER == ("HTTP_X_FORWARDED_PROTO", "https")
    assert settings.CSRF_TRUSTED_ORIGINS == ["https://orya.example"]
    https = {"HTTP_X_FORWARDED_PROTO": "https", "HTTP_HOST": "orya.example"}
    client = Client(enforce_csrf_checks=True)
    page = client.get("/inscription", **https)
    assert page.status_code == 200, page.status_code
    assert page.cookies["csrftoken"]["secure"]
    assert "Strict-Transport-Security" in page.headers
    token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.content.decode()).group(1)
    form = {"csrfmiddlewaretoken": token, "username": "patient.https",
            "password1": "Fictif-2026-mdp!", "password2": "Fictif-2026-mdp!"}
    ok = client.post("/inscription", form, HTTP_ORIGIN="https://orya.example", **https)
    assert ok.status_code == 302, ok.status_code
    assert ok.cookies["sessionid"]["secure"]
    other = Client(enforce_csrf_checks=True)
    other.get("/inscription", **https)
    bad = other.post("/inscription", dict(form, username="autre.https",
                     csrfmiddlewaretoken=other.cookies["csrftoken"].value),
                     HTTP_ORIGIN="https://ailleurs.example", **https)
    assert bad.status_code == 403, bad.status_code
    print("HTTPS OK")
finally:
    runner.teardown_databases(old)
"""


class DeploiementHttpsTests(SimpleTestCase):
    def test_mode_https_securise_cookies_et_accepte_le_domaine_declare(self):
        env = dict(os.environ, DJANGO_SETTINGS_MODULE="config.settings", M3_HTTPS="1",
                   DJANGO_ALLOWED_HOSTS="orya.example",
                   CSRF_TRUSTED_ORIGINS="https://orya.example")
        env.setdefault("DJANGO_SECRET_KEY", "synthetic-ci-only")
        result = subprocess.run([sys.executable, "-c", SCRIPT], cwd=ROOT, env=env,
                                capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        self.assertIn("HTTPS OK", result.stdout)

    def test_par_defaut_les_cookies_restent_utilisables_en_http_local(self):
        from django.conf import settings
        self.assertFalse(settings.SESSION_COOKIE_SECURE)
        self.assertEqual(settings.CSRF_TRUSTED_ORIGINS, [])
