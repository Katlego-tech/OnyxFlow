"""Environment-driven settings (T015/T016).

Part A runs the real ``backend.settings`` module in a subprocess so each case
sees exactly the environment it sets. Every DJANGO_* variable is passed
explicitly: an empty value means "unset" and also stops python-dotenv from
filling it from a developer's backend/.env.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APITestCase

BACKEND_DIR = Path(__file__).resolve().parent.parent

CODE = (
    'import json, django\n'
    'from django.conf import settings\n'
    'print(json.dumps({"SECRET_KEY": settings.SECRET_KEY, "DEBUG": settings.DEBUG,'
    ' "ALLOWED_HOSTS": settings.ALLOWED_HOSTS,'
    ' "CORS_ALLOWED_ORIGINS": getattr(settings, "CORS_ALLOWED_ORIGINS", None),'
    ' "CORS_ALLOW_ALL_ORIGINS": getattr(settings, "CORS_ALLOW_ALL_ORIGINS", False)}))\n'
)


def run_settings(debug='', key='', hosts='', cors=''):
    env = {k: v for k, v in os.environ.items() if not k.startswith('DJANGO_')}
    env.update({
        'DJANGO_SETTINGS_MODULE': 'backend.settings',
        'DJANGO_DEBUG': debug,
        'DJANGO_SECRET_KEY': key,
        'DJANGO_ALLOWED_HOSTS': hosts,
        'DJANGO_CORS_ALLOWED_ORIGINS': cors,
    })
    proc = subprocess.run([sys.executable, '-c', CODE], cwd=BACKEND_DIR, env=env,
                          capture_output=True, text=True)
    data = json.loads(proc.stdout) if proc.returncode == 0 else None
    return proc, data


class RealSettingsTests(SimpleTestCase):
    def test_debug_off_without_key_fails(self):
        proc, _ = run_settings(key='', hosts='example.com')
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('ImproperlyConfigured', proc.stderr)
        self.assertIn('DJANGO_SECRET_KEY', proc.stderr)

    def test_debug_defaults_to_off(self):
        proc, data = run_settings(debug='', key='k' * 50, hosts='example.com')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIs(data['DEBUG'], False)

    def test_falsy_debug_values_keep_debug_off(self):
        for flag in ('false', '0', 'no', 'off', 'False'):
            with self.subTest(flag=flag):
                proc, data = run_settings(debug=flag, key='k' * 50, hosts='example.com')
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIs(data['DEBUG'], False)
                proc, _ = run_settings(debug=flag, key='', hosts='example.com')
                self.assertIn('DJANGO_SECRET_KEY', proc.stderr)

    def test_debug_off_without_hosts_fails(self):
        proc, _ = run_settings(key='k' * 50, hosts='')
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('DJANGO_ALLOWED_HOSTS', proc.stderr)

    def test_debug_off_reads_key_and_hosts_from_env(self):
        key = 'k' * 50
        proc, data = run_settings(key=key, hosts='api.example.com, www.example.com')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(data['SECRET_KEY'], key)
        self.assertEqual(data['ALLOWED_HOSTS'], ['api.example.com', 'www.example.com'])

    def test_debug_on_without_key_uses_dev_key_and_local_hosts(self):
        for flag in ('true', '1'):
            with self.subTest(flag=flag):
                proc, data = run_settings(debug=flag)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertTrue(data['DEBUG'])
                self.assertTrue(data['SECRET_KEY'].startswith('django-insecure-dev-only-'))
                self.assertFalse(data['SECRET_KEY'].startswith('django-insecure-sz&'))
                self.assertEqual(data['ALLOWED_HOSTS'], ['localhost', '127.0.0.1', '[::1]'])

    def test_cors_defaults_to_vite_dev_origins(self):
        proc, data = run_settings(key='k' * 50, hosts='example.com')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(data['CORS_ALLOWED_ORIGINS'],
                         ['http://localhost:5173', 'http://127.0.0.1:5173'])
        self.assertIs(data['CORS_ALLOW_ALL_ORIGINS'], False)

    def test_cors_reads_env_list(self):
        proc, data = run_settings(key='k' * 50, hosts='example.com',
                                  cors='https://app.example.com, https://admin.example.com')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(data['CORS_ALLOWED_ORIGINS'],
                         ['https://app.example.com', 'https://admin.example.com'])


class CorsBehaviourTests(APITestCase):
    def test_allowed_origin_is_echoed(self):
        origin = 'http://localhost:5173'
        response = self.client.get('/api/me/', HTTP_ORIGIN=origin)
        self.assertEqual(response.headers.get('Access-Control-Allow-Origin'), origin)

    def test_unknown_origin_gets_no_cors_header(self):
        response = self.client.get('/api/me/', HTTP_ORIGIN='https://evil.example')
        self.assertNotIn('Access-Control-Allow-Origin', response.headers)


class SeedDemoGuardTests(TestCase):
    @override_settings(DEBUG=False)
    def test_seed_demo_refuses_with_debug_off(self):
        with self.assertRaises(CommandError):
            call_command('seed_demo')
