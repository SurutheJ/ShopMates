"""The credit Geoapify asks for, next to the OpenStreetMap credit, shown only when its key is set."""
from django.conf import settings
from django.test import SimpleTestCase, TestCase, override_settings

from deals.tests.helpers import make_shop, make_user

LINK = 'https://www.geoapify.com/'


class CreditTests(TestCase):
    @override_settings(GEOAPIFY_API_KEY='test-key')
    def test_with_a_key_every_page_says_so_in_one_attribute_the_scripts_read(self):
        self.assertIn('<body data-geoapify>', self.client.get('/').content.decode())

    def test_without_a_key_nothing_mentions_geoapify(self):
        html = self.client.get('/').content.decode()
        self.assertIn('<body>', html)
        self.assertNotIn('geoapify', html.lower())

    @override_settings(GEOAPIFY_API_KEY='test-key')
    def test_the_key_itself_is_never_in_a_page(self):
        owner = make_user('owner')
        make_shop('Cafe', owner)
        self.client.force_login(owner)
        for url in ('/', '/radar/', '/shop/edit/', '/terms/'):
            self.assertNotIn('test-key', self.client.get(url).content.decode(), url)


class ScriptTests(SimpleTestCase):
    def test_both_maps_and_the_address_hint_add_the_credit_beside_the_openstreetmap_one(self):
        for name in ('radar_map.js', 'pin_map.js', 'app.js'):
            script = (settings.BASE_DIR / 'static/js' / name).read_text()
            self.assertIn("document.body.hasAttribute('data-geoapify')", script, name)
            self.assertIn(LINK, script, name)
            self.assertIn('Powered by', script, name)
            self.assertIn('OpenStreetMap contributors', script, name)
