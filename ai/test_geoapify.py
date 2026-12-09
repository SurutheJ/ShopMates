"""
Nearby places from Geoapify, asked by the server when GEOAPIFY_API_KEY is set (the browser's Overpass search is
the fallback). No test here uses the network: `ai.geoapify.requests.get` is always replaced by a fake, and the
test runner starts every run with no key, so a real key in .env changes nothing.
"""
import re
import zlib
from datetime import timedelta
from unittest import mock

import requests
from django.conf import settings
from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import AIRequestLog, OsmQueryCache
from ai import geoapify
from deals.tests.helpers import DealTestCase

GET = 'ai.geoapify.requests.get'
KEY = 'test-key-4f9d1c'
LAT, LON = 40.1100, -88.2300


def place(name='Corner Books', categories=('commercial', 'commercial.books'), lat=40.1120, lon=-88.2300,
          place_id='abc', raw=None, **extra):
    properties = {'name': name, 'lat': lat, 'lon': lon, 'categories': list(categories), 'place_id': place_id,
                  'distance': 12, **extra}
    if raw is not None:
        properties['datasource'] = {'sourcename': 'openstreetmap', 'raw': raw}
    return {'type': 'Feature', 'properties': properties, 'geometry': {'type': 'Point', 'coordinates': [lon, lat]}}


BOOKS = place(raw={'osm_id': 11, 'osm_type': 'n'})
SLICE = place('Slice House', ('catering', 'catering.fast_food'), 40.1110, -88.2300, 'def', raw={'osm_id': 22, 'osm_type': 'w'})
PLACES = [
    {'name': 'Corner Books', 'lat': 40.112, 'lon': -88.23, 'category': 'bookstore', 'osm_type': 'node', 'osm_id': 11},
    {'name': 'Slice House', 'lat': 40.111, 'lon': -88.23, 'category': 'restaurant', 'osm_type': 'way', 'osm_id': 22},
]


def reply(*features):
    response = mock.Mock()
    response.json.return_value = {'type': 'FeatureCollection', 'features': list(features)}
    return response


class CategoryTests(SimpleTestCase):
    def test_geoapify_categories_map_to_ours(self):
        cases = [
            (('catering', 'catering.cafe', 'catering.cafe.coffee_shop'), 'cafe'),
            (('catering', 'catering.restaurant'), 'restaurant'), (('catering', 'catering.fast_food'), 'restaurant'),
            (('catering', 'catering.bar'), 'restaurant'), (('catering', 'catering.pub'), 'restaurant'),
            (('catering', 'catering.ice_cream'), 'restaurant'),
            (('commercial', 'commercial.food_and_drink', 'commercial.food_and_drink.bakery'), 'bakery'),
            (('commercial', 'commercial.books'), 'bookstore'), (('commercial', 'commercial.florist'), 'flowers'),
            (('service', 'service.beauty', 'service.beauty.hairdresser'), 'salon'),
            (('sport', 'sport.fitness', 'sport.fitness.fitness_centre'), 'fitness'),
            (('sport', 'sport.sports_centre'), 'fitness'),
            (('commercial', 'commercial.clothing'), 'retail'), (('commercial',), 'retail'),
            (('education.school',), 'other'), ((), 'other'), (None, 'other'), ('commercial.books', 'other'),
        ]
        for categories, expected in cases:
            self.assertEqual(geoapify.category_for(categories), expected, categories)


@override_settings(GEOAPIFY_API_KEY=KEY)
class NearbyTests(SimpleTestCase):
    def test_the_request_has_a_rounded_position_a_wider_radius_and_a_short_timeout(self):
        with mock.patch(GET, return_value=reply()) as get:
            geoapify.nearby(40.113432, -88.216597, 300)
        (url,), kwargs = get.call_args
        self.assertEqual(url, 'https://api.geoapify.com/v2/places')
        # 75 m is added to the distance, because the position sent is rounded, as in the Overpass query.
        self.assertEqual(kwargs['params'], {'categories': geoapify.CATEGORIES, 'filter': 'circle:-88.217,40.113,375',
                                            'limit': 60, 'lang': 'en', 'apiKey': KEY})
        self.assertEqual(kwargs['timeout'], 4)
        self.assertNotIn('40.113432', str(kwargs['params']))
        self.assertNotIn('88.216597', str(kwargs['params']))

    def test_it_asks_for_shops_food_places_beauty_and_gyms(self):
        for wanted in ('commercial', 'catering', 'service.beauty', 'sport.fitness'):
            self.assertIn(wanted, geoapify.CATEGORIES.split(','))

    def test_places_come_back_in_the_shape_osm_py_saves(self):
        with mock.patch(GET, return_value=reply(BOOKS, SLICE)):
            self.assertEqual(geoapify.nearby(LAT, LON, 600), PLACES)

    def test_a_place_without_an_osm_id_gets_a_steady_number_from_its_geoapify_id(self):
        with mock.patch(GET, return_value=reply(place('Corner Books', place_id='xyz'))):
            (found,) = geoapify.nearby(LAT, LON, 600)
        self.assertEqual((found['osm_type'], found['osm_id']), ('geoapify', zlib.crc32(b'xyz')))

    def test_the_position_falls_back_to_the_geometry(self):
        no_position = place('Corner Books', raw={'osm_id': 11, 'osm_type': 'n'})
        del no_position['properties']['lat'], no_position['properties']['lon']
        with mock.patch(GET, return_value=reply(no_position)):
            (found,) = geoapify.nearby(LAT, LON, 600)
        self.assertEqual((found['lat'], found['lon']), (40.112, -88.23))

    def test_entries_that_could_break_the_page_are_left_out(self):
        bad = [None, 'x', {'properties': None}, {'geometry': {}}, place(name=None), place(name='  '), place(name=7),
               place(lat='north'), place(lat=float('nan')), place(lat=200), place(lon=-500), place(lat=True)]
        with mock.patch(GET, return_value=reply(*bad, BOOKS)):
            names = [p['name'] for p in geoapify.nearby(LAT, LON, 600)]
        self.assertEqual(names, ['Corner Books'])

    def test_categories_that_are_not_text_are_ignored(self):
        with mock.patch(GET, return_value=reply(place(categories=['commercial.books', 7, None]))):
            (found,) = geoapify.nearby(LAT, LON, 600)
        self.assertEqual(found['category'], 'bookstore')
        for odd in ('commercial.books', 5, None):
            not_a_list = place()
            not_a_list['properties']['categories'] = odd
            with mock.patch(GET, return_value=reply(not_a_list)):
                self.assertEqual(geoapify.nearby(LAT, LON, 600)[0]['category'], 'other', odd)

    def test_long_names_are_cut_and_no_more_than_60_places_are_kept(self):
        many = [place('A' * 500, place_id=str(n)) for n in range(80)]
        with mock.patch(GET, return_value=reply(*many)):
            found = geoapify.nearby(LAT, LON, 600)
        self.assertEqual((len(found), len(found[0]['name'])), (60, 120))

    def test_no_answer_is_none_and_the_log_has_the_error_type_and_status_but_never_the_key(self):
        busy = mock.Mock()
        busy.raise_for_status.side_effect = requests.HTTPError(
            f'401 Client Error for url: https://api.geoapify.com/v2/places?apiKey={KEY}', response=mock.Mock(status_code=401))
        broken = reply()
        broken.json.side_effect = ValueError('not json')
        failures = [{'side_effect': requests.Timeout(f'timed out: apiKey={KEY}')}, {'return_value': busy},
                    {'return_value': broken}]
        for data in ({}, {'features': 'x'}, {'features': None}, [], 'x'):
            odd = reply()
            odd.json.return_value = data
            failures.append({'return_value': odd})
        for failure in failures:
            with mock.patch(GET, **failure), self.assertLogs('ai', 'WARNING') as logs:
                self.assertIsNone(geoapify.nearby(LAT, LON, 600), failure)
            self.assertNotIn(KEY, '\n'.join(logs.output))
        with mock.patch(GET, return_value=busy), self.assertLogs('ai', 'WARNING') as logs:
            geoapify.nearby(LAT, LON, 600)
        self.assertIn('HTTPError', logs.output[0])
        self.assertIn('401', logs.output[0])

    @override_settings(GEOAPIFY_API_KEY='')
    def test_without_a_key_nothing_is_asked(self):
        with mock.patch(GET) as get:
            self.assertIsNone(geoapify.nearby(LAT, LON, 600))
        get.assert_not_called()


@override_settings(RADAR_OSM_ENABLED=True, GEOAPIFY_API_KEY=KEY)
class RadarWithGeoapifyTests(DealTestCase):
    def setUp(self):
        super().setUp()
        self.cafe.latitude, self.cafe.longitude = LAT, LON
        self.cafe.save()
        self.books.latitude, self.books.longitude = 40.1120, LON
        self.books.save()
        self.client.force_login(self.cafe_owner)

    def page(self, **params):
        return self.client.get(reverse('accounts:radar'), params).content.decode()

    def search_tag(self, html):
        found = re.search(r'<p id="radar-search"[^>]*>', html)
        return found.group() if found else ''

    def test_the_server_asks_geoapify_once_and_the_page_has_the_places_at_once(self):
        with mock.patch(GET, return_value=reply(SLICE)) as get:
            html = self.page()
            again = self.page()
        self.assertIn('Slice House', html)
        self.assertIn('Slice House', again)
        get.assert_called_once()
        self.assertEqual(get.call_args.kwargs['params']['filter'], 'circle:-88.230,40.110,675')
        self.assertEqual(self.search_tag(html), '')          # nothing left for the browser to do
        self.assertNotIn('Looking for more shops on OpenStreetMap', html)
        self.assertEqual(OsmQueryCache.objects.get().payload, [PLACES[1]])

    def test_the_answer_is_logged_without_any_place_or_key(self):
        with mock.patch(GET, return_value=reply(SLICE)):
            self.page()
        row = AIRequestLog.objects.get()
        self.assertEqual((row.feature, row.source, row.status), ('radar', 'geoapify', 'ok'))

    def test_the_key_never_reaches_the_page(self):
        with mock.patch(GET, return_value=reply(SLICE)):
            html = self.page()
        self.assertNotIn(KEY, html)
        OsmQueryCache.objects.all().delete()
        with mock.patch(GET, side_effect=requests.Timeout(KEY)), self.assertLogs('ai', 'WARNING'):
            failed = self.page()
        for html in (html, failed):
            self.assertNotIn(KEY, html)
            self.assertNotIn('apiKey', html)

    def test_when_geoapify_fails_the_browser_search_takes_over(self):
        with mock.patch(GET, side_effect=requests.Timeout), self.assertLogs('ai', 'WARNING'):
            html = self.page()
        tag = self.search_tag(html)
        self.assertIn('data-url="https://overpass-api.de/api/interpreter"', tag)
        self.assertIn('Pageturner', html)
        self.assertFalse(OsmQueryCache.objects.exists())
        self.assertEqual(AIRequestLog.objects.get().source, 'shopmates')

    def test_places_saved_in_the_last_7_days_are_used_without_asking(self):
        with mock.patch(GET, return_value=reply(SLICE)):
            self.page()
        with mock.patch(GET) as get:
            self.assertIn('Slice House', self.page())
        get.assert_not_called()

    def test_older_places_are_asked_for_again(self):
        with mock.patch(GET, return_value=reply(SLICE)):
            self.page()
        OsmQueryCache.objects.update(fetched_at=timezone.now() - timedelta(days=8))
        with mock.patch(GET, return_value=reply(BOOKS)) as get:
            html = self.page()
        get.assert_called_once()
        self.assertEqual(self.search_tag(html), '')

    @override_settings(RADAR_PLACES_LIMIT_PER_HOUR=1)
    def test_a_user_can_make_only_so_many_outside_requests_an_hour(self):
        with mock.patch(GET, return_value=reply(SLICE)) as get:
            self.page(radius=300)
            html = self.page(radius=1000)
        get.assert_called_once()
        self.assertIn('data-url="https://overpass-api.de/api/interpreter"', self.search_tag(html))

    @override_settings(GEOAPIFY_API_KEY='')
    def test_without_a_key_the_browser_search_works_as_before(self):
        with mock.patch(GET) as get:
            html = self.page()
        get.assert_not_called()
        self.assertIn('data-url="https://overpass-api.de/api/interpreter"', self.search_tag(html))
        self.assertEqual(AIRequestLog.objects.get().source, 'shopmates')

    @override_settings(RADAR_OSM_ENABLED=False)
    def test_switched_off_means_no_outside_request_at_all(self):
        with mock.patch(GET) as get:
            self.page()
        get.assert_not_called()

    def test_a_shop_with_no_location_asks_for_nothing(self):
        self.cafe.latitude = self.cafe.longitude = None
        self.cafe.save()
        with mock.patch(GET) as get:
            self.page()
        get.assert_not_called()


class SettingTests(SimpleTestCase):
    def test_a_real_key_in_env_never_reaches_a_test(self):
        self.assertEqual(settings.GEOAPIFY_API_KEY, '')

    def test_the_services_addresses_are_settings(self):
        self.assertEqual(settings.GEOAPIFY_PLACES_URL, 'https://api.geoapify.com/v2/places')
        self.assertEqual(settings.GEOAPIFY_ADDRESS_URL, 'https://api.geoapify.com/v1/geocode/autocomplete')

    def test_the_key_is_listed_in_env_example_and_render_yaml_and_the_readme(self):
        self.assertIn('GEOAPIFY_API_KEY=\n', (settings.BASE_DIR / '.env.example').read_text())
        self.assertRegex((settings.BASE_DIR / 'render.yaml').read_text(), r'- key: GEOAPIFY_API_KEY\n\s+sync: false')
        self.assertIn('GEOAPIFY_API_KEY', (settings.BASE_DIR / 'README.md').read_text())
