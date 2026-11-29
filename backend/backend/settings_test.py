"""Settings used only by the test suite (selected by pytest.ini).

The real settings module never carries a fallback secret with DEBUG off; the
test-only values live here instead.
"""
import os

os.environ.setdefault('DJANGO_SECRET_KEY', 'insecure-test-suite-only-not-for-any-server')
os.environ.setdefault('DJANGO_ALLOWED_HOSTS', 'testserver')
# Empty, so a developer's backend/.env cannot change the origins the CORS tests expect.
os.environ.setdefault('DJANGO_CORS_ALLOWED_ORIGINS', '')

from .settings import *  # noqa: E402,F401,F403
