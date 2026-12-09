"""The test runner. A real Geoapify key in .env must never change a test result, so a run starts with none."""
from django.conf import settings
from django.test.runner import DiscoverRunner


class TestRunner(DiscoverRunner):
    """A test that needs a key says so with override_settings(GEOAPIFY_API_KEY=...) and a fake request."""

    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        settings.GEOAPIFY_API_KEY = ''
