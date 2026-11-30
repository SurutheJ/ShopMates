"""Hosting on Render: settings come from the environment, with Postgres there and SQLite on a laptop."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

READ = '''import json
from django.conf import settings as s
print(json.dumps({'engine': s.DATABASES['default']['ENGINE'], 'name': str(s.DATABASES['default']['NAME']),
                  'hosts': s.ALLOWED_HOSTS, 'origins': s.CSRF_TRUSTED_ORIGINS, 'middleware': s.MIDDLEWARE}))'''


def load(module, **extra):
    """The settings a fresh process would see. A subprocess, because settings cannot be reloaded in this one."""
    env = {'PATH': os.environ['PATH'], 'SECRET_KEY': 'test-only-key', 'DJANGO_SETTINGS_MODULE': module, **extra}
    run = subprocess.run([sys.executable, '-c', READ], cwd=settings.BASE_DIR, env=env, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr[-800:]
    return json.loads(run.stdout)


class RenderSettingsTests(SimpleTestCase):
    def test_without_a_database_url_the_app_uses_the_sqlite_file(self):
        found = load('shopmates_project.settings.base', DATABASE_URL='')
        self.assertEqual(found['engine'], 'django.db.backends.sqlite3')
        self.assertTrue(found['name'].endswith('db.sqlite3'))

    def test_a_database_url_switches_to_postgres(self):
        found = load('shopmates_project.settings.base', DATABASE_URL='postgres://u:p@db.example:5432/shop')
        self.assertEqual(found['engine'], 'django.db.backends.postgresql')
        self.assertEqual(found['name'], 'shop')

    def test_production_accepts_the_host_name_render_gives_and_serves_static_files(self):
        found = load('shopmates_project.settings.prod', RENDER_EXTERNAL_HOSTNAME='shopmates.onrender.com')
        self.assertIn('shopmates.onrender.com', found['hosts'])
        self.assertIn('https://shopmates.onrender.com', found['origins'])
        security = found['middleware'].index('django.middleware.security.SecurityMiddleware')
        self.assertEqual(found['middleware'][security + 1], 'whitenoise.middleware.WhiteNoiseMiddleware')


class CollectStaticTests(SimpleTestCase):
    def test_production_static_files_can_be_collected(self):
        """The manifest storage stops on any file that points to another file that is not there."""
        with tempfile.TemporaryDirectory() as target:
            env = {'PATH': os.environ['PATH'], 'SECRET_KEY': 'test-only-key', 'ALLOWED_HOSTS': 'localhost',
                   'DJANGO_SETTINGS_MODULE': 'collect_settings', 'PYTHONPATH': f'{target}{os.pathsep}{settings.BASE_DIR}'}
            Path(target, 'collect_settings.py').write_text(
                f"from shopmates_project.settings.prod import *\nSTATIC_ROOT = {str(Path(target, 'static'))!r}\n")
            run = subprocess.run([sys.executable, 'manage.py', 'collectstatic', '--no-input'],
                                 cwd=settings.BASE_DIR, env=env, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr[-500:])
