"""
Nearby places from OpenStreetMap. The owner's browser asks the Overpass service (so a slow reply never
ties up the web server) and posts the answer back to be checked, scored and saved. No test here uses
the network.
"""
import json
import re
from datetime import timedelta

from django.conf import settings
from django.templatetags.static import static
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import AIRequestLog, OsmQueryCache, Shop
from ai import osm
from ai.radar import radar
from deals.tests.helpers import DealTestCase, make_user

LAT, LON = 40.1100, -88.2300

# A cut-down Overpass reply: a node, a way (its position is under "center"), and two entries to skip.
REPLY = {'elements': [
    {'type': 'node', 'id': 11, 'lat': 40.1120, 'lon': -88.2300, 'tags': {'name': 'Corner Books', 'shop': 'books'}},
    {'type': 'way', 'id': 22, 'center': {'lat': 40.1110, 'lon': -88.2300},
     'tags': {'name': 'Slice House', 'amenity': 'fast_food'}},
    {'type': 'node', 'id': 33, 'lat': 40.1105, 'lon': -88.2300, 'tags': {'shop': 'bakery'}},       # no name
    {'type': 'way', 'id': 44, 'tags': {'name': 'No Position', 'shop': 'florist'}},                 # no coordinates
]}
PLACES = [
    {'name': 'Corner Books', 'lat': 40.1120, 'lon': -88.2300, 'category': 'bookstore', 'osm_type': 'node', 'osm_id': 11},
    {'name': 'Slice House', 'lat': 40.1110, 'lon': -88.2300, 'category': 'restaurant', 'osm_type': 'way', 'osm_id': 22},
]


def element(**changes):
    return {**REPLY['elements'][0], **changes}


class QueryTests(SimpleTestCase):
    def test_asks_for_shops_food_places_and_gyms_as_points_and_buildings(self):
        query = osm.query(LAT, LON, 600)
        # 75 m is added to the distance, because the position sent is rounded.
        for kind in ('node', 'way'):
            for what in ('["shop"]', '["amenity"~"^(cafe|restaurant|fast_food|bar|ice_cream)$"]',
                         '["leisure"~"^(fitness_centre|sports_centre)$"]'):
                self.assertIn(f'{kind}(around:675,40.110,-88.230){what}["name"];', query)
        self.assertTrue(query.startswith('[out:json][timeout:25];'))
        self.assertTrue(query.endswith('out center tags 60;'))

    def test_only_a_rounded_position_is_in_the_query(self):
        query = osm.query(40.113432, -88.216597, 300)
        self.assertIn('(around:375,40.113,-88.217)', query)
        self.assertNotIn('40.113432', query)
        self.assertNotIn('88.216597', query)


class SavedPlacesTests(TestCase):
    def setUp(self):
        self.user = make_user('mapper')

    def age(self, days):
        OsmQueryCache.objects.update(fetched_at=timezone.now() - timedelta(days=days))

    def test_nothing_saved_yet(self):
        self.assertEqual(osm.saved(self.user, LAT, LON, 600), ([], False))

    def test_a_reply_is_checked_saved_and_given_back_for_7_days(self):
        self.assertEqual(osm.save(self.user, LAT, LON, 600, REPLY), PLACES)
        self.assertEqual(osm.saved(self.user, LAT, LON, 600), (PLACES, True))
        self.assertEqual(osm.saved(self.user, 40.1102, -88.2298, 600), (PLACES, True))     # same rounded spot
        self.assertEqual(osm.saved(self.user, LAT, LON, 300), ([], False))
        self.age(days=8)
        self.assertEqual(osm.saved(self.user, LAT, LON, 600), (PLACES, False))             # old: still shown, asked again

    def test_saving_again_replaces_the_old_answer(self):
        osm.save(self.user, LAT, LON, 600, REPLY)
        osm.save(self.user, LAT, LON, 600, {'elements': []})
        self.assertEqual(osm.saved(self.user, LAT, LON, 600), ([], True))
        self.assertEqual(OsmQueryCache.objects.count(), 1)

    def test_what_one_user_sends_is_never_shown_to_another(self):
        osm.save(self.user, LAT, LON, 600, REPLY)
        self.assertEqual(osm.saved(make_user('other_mapper'), LAT, LON, 600), ([], False))

    def test_a_reply_that_is_not_a_result_is_refused(self):
        for reply in (None, 'text', [], {}, {'elements': 'x'}, {'elements': [], 'remark': 'runtime error'}):
            with self.assertRaises(ValueError, msg=repr(reply)):
                osm.save(self.user, LAT, LON, 600, reply)
        self.assertFalse(OsmQueryCache.objects.exists())

    def test_entries_that_could_break_the_page_are_left_out(self):
        bad = [None, 'x', element(tags=None), element(tags={'name': 7, 'shop': 'books'}), element(lat='north'),
               element(lat=None), element(lat=float('nan')), element(lat=200), element(lon=-500),
               element(id='11'), element(type='<script>'), element(tags={'name': 'x', 'shop': ['a']})]
        places = osm.save(self.user, LAT, LON, 600, {'elements': bad + [REPLY['elements'][0]]})
        self.assertEqual([p['name'] for p in places], ['x', 'Corner Books'])
        self.assertEqual(places[0]['category'], 'other')      # a tag that is not text is ignored

    def test_long_names_are_cut_and_no_more_than_60_places_are_kept(self):
        many = [element(id=n, tags={'name': 'A' * 500, 'shop': 'books'}) for n in range(80)]
        places = osm.save(self.user, LAT, LON, 600, {'elements': many})
        self.assertEqual((len(places), len(places[0]['name'])), (60, 120))


class CategoryTests(SimpleTestCase):
    def test_osm_tags_map_to_our_categories(self):
        cases = [
            ({'amenity': 'cafe'}, 'cafe'),
            ({'amenity': 'restaurant'}, 'restaurant'), ({'amenity': 'fast_food'}, 'restaurant'),
            ({'amenity': 'bar'}, 'restaurant'), ({'amenity': 'ice_cream'}, 'restaurant'),
            ({'shop': 'bakery'}, 'bakery'), ({'shop': 'books'}, 'bookstore'), ({'shop': 'florist'}, 'flowers'),
            ({'shop': 'hairdresser'}, 'salon'), ({'shop': 'beauty'}, 'salon'),
            ({'leisure': 'fitness_centre'}, 'fitness'), ({'leisure': 'sports_centre'}, 'fitness'),
            ({'shop': 'clothes'}, 'retail'), ({'shop': 'bicycle'}, 'retail'),
            ({'amenity': 'bank'}, 'other'), ({}, 'other'),
        ]
        for tags, expected in cases:
            self.assertEqual(osm.category_for(tags), expected, tags)


class DropRegisteredTests(SimpleTestCase):
    def test_same_name_within_50_m_is_dropped(self):
        registered = [Shop(name='Corner Books', latitude=40.1123, longitude=-88.2300)]     # 33 m from the OSM point
        self.assertEqual(osm.drop_registered(PLACES, registered), PLACES[1:])

    def test_name_match_ignores_case_spaces_and_punctuation(self):
        registered = [Shop(name="corner-books!", latitude=40.1120, longitude=-88.2300)]
        self.assertEqual(osm.drop_registered(PLACES, registered), PLACES[1:])

    def test_same_name_further_away_is_kept(self):
        registered = [Shop(name='Corner Books', latitude=40.1130, longitude=-88.2300)]     # 111 m
        self.assertEqual(osm.drop_registered(PLACES, registered), PLACES)

    def test_other_name_at_the_same_spot_is_kept(self):
        registered = [Shop(name='Corner Cafe', latitude=40.1120, longitude=-88.2300)]
        self.assertEqual(osm.drop_registered(PLACES, registered), PLACES)


class RadarWithPlacesTests(SimpleTestCase):
    def test_osm_place_is_scored_like_a_shop_with_no_description_or_hours(self):
        mine = Shop(name='Green Cafe', category='cafe', latitude=LAT, longitude=LON,
                    description='Students and study groups.', hours='Mon-Fri 7am-6pm')
        (r,) = radar(mine, [], 1000, places=PLACES[:1])
        # Same 222 m cafe + bookstore pair as the first pinned test in test_radar.py: 64.
        self.assertEqual(r['score'], 64)
        self.assertFalse(r['registered'])
        self.assertEqual(r['place'], PLACES[0])
        self.assertEqual(r['shop'].name, 'Corner Books')
        self.assertEqual(r['hours_note'], 'hours unknown')
        self.assertEqual(r['audience_note'], 'not enough info')

    def test_registered_shops_are_marked_registered(self):
        mine = Shop(name='Green Cafe', category='cafe', latitude=LAT, longitude=LON)
        other = Shop(name='Pageturner', category='bookstore', latitude=40.1120, longitude=LON)
        (r,) = radar(mine, [other], 1000)
        self.assertTrue(r['registered'])
        self.assertIsNone(r['place'])


@override_settings(RADAR_OSM_ENABLED=True, SITE_URL='https://shop.example.com')
class RadarScreenOsmTests(DealTestCase):
    def setUp(self):
        super().setUp()
        self.cafe.latitude, self.cafe.longitude = LAT, LON
        self.cafe.save()
        self.books.latitude, self.books.longitude = 40.1120, LON
        self.books.save()
        self.client.force_login(self.cafe_owner)

    def page(self, **params):
        return self.client.get(reverse('accounts:radar'), params).content.decode()

    def send(self, reply=REPLY, query='?radius=600&category=', client=None, ms=1500):
        return (client or self.client).post(reverse('accounts:radar_places') + query,
                                            json.dumps({'reply': reply, 'ms': ms}), content_type='application/json')

    def search_tag(self, html):
        found = re.search(r'<p id="radar-search"[^>]*>', html)
        return found.group() if found else ''

    def test_the_first_view_shows_shopmates_shops_and_leaves_the_map_search_to_the_browser(self):
        html = self.page()
        self.assertIn('Pageturner', html)
        self.assertNotIn('Slice House', html)
        tag = self.search_tag(html)
        self.assertIn('data-url="https://overpass-api.de/api/interpreter"', tag)
        self.assertIn('around:675,40.110,-88.230', tag)
        self.assertIn('data-save="/radar/places/?radius=600&amp;category="', tag)
        self.assertIn('data-failed="Showing ShopMates shops only"', tag)
        self.assertNotIn('data-have-saved', tag)
        self.assertIn('Looking for more shops on OpenStreetMap', html)
        self.assertIn('name="csrfmiddlewaretoken"', html)
        self.assertIn(static('js/radar_places.js'), html)

    def test_the_reply_comes_back_as_scored_cards(self):
        response = self.send({'elements': REPLY['elements'][1:2]})
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertNotIn('<html', html)
        self.assertIn('id="radar-cards-new"', html)
        self.assertIn('Pageturner', html)
        self.assertIn('data-copy="Hi Slice House, I run Green Cafe nearby. I would like to set up a '
                      'customer-sharing deal with you through ShopMates. Join here: https://shop.example.com/"', html)
        self.assertIn('data-copy-status="radar-copy-status"', html)
        self.assertEqual(html.count('>Invite</button>'), 1)
        self.assertEqual(html.count('Propose a deal</a>'), 1)      # only the registered Pageturner
        self.assertEqual(html.count('>View</a>'), 1)
        self.assertIn('Not on ShopMates yet', html)
        points = json.loads(re.search(r'<script id="radar-points" type="application/json">(.*?)</script>', html).group(1))
        # cafe + restaurant prior 0.35, 111 m away: 11.813 + 25.483 + 12.5 = 49.80 -> 50
        self.assertIn({'id': 'way/22', 'name': 'Slice House', 'lat': 40.111, 'lon': -88.23,
                       'score': 50, 'tier': 'Possible', 'registered': False}, points['shops'])

    def test_the_next_view_uses_the_saved_places_and_asks_for_nothing(self):
        self.send()
        html = self.page()
        self.assertIn('Slice House', html)
        self.assertEqual(self.search_tag(html), '')

    def test_old_places_are_shown_while_new_ones_are_asked_for(self):
        self.send()
        OsmQueryCache.objects.update(fetched_at=timezone.now() - timedelta(days=30))
        html = self.page()
        self.assertIn('Slice House', html)
        self.assertIn('data-have-saved', self.search_tag(html))

    def test_a_failed_search_is_logged_and_nothing_is_saved(self):
        for reply in (None, {'remark': 'too busy', 'elements': []}):
            self.assertEqual(self.send(reply, ms=60000).status_code, 422)
        self.assertEqual(self.client.post(reverse('accounts:radar_places'), 'not json',
                                          content_type='application/json').status_code, 422)
        self.assertFalse(OsmQueryCache.objects.exists())
        self.assertEqual(list(AIRequestLog.objects.values_list('feature', 'source', 'status').distinct()),
                         [('radar-map', 'openstreetmap', 'fallback')])

    def test_how_long_the_search_took_is_logged(self):
        self.send(ms=28000)
        row = AIRequestLog.objects.get()
        self.assertEqual((row.feature, row.status, row.latency_ms), ('radar-map', 'ok', 28000))
        for odd, kept in ((-5, 0), ('long', 0), (10 ** 12, 600000)):
            self.send(ms=odd)
            self.assertEqual(AIRequestLog.objects.order_by('pk').last().latency_ms, kept, odd)

    def test_osm_copy_of_a_registered_shop_is_not_shown_twice(self):
        twin = {'type': 'node', 'id': 55, 'lat': 40.1121, 'lon': LON, 'tags': {'name': 'Pageturner', 'shop': 'books'}}
        me = {'type': 'node', 'id': 66, 'lat': LAT, 'lon': LON, 'tags': {'name': 'Green Cafe', 'amenity': 'cafe'}}
        html = self.send({'elements': [twin, me]}).content.decode()
        self.assertEqual(html.count('<h3>Pageturner</h3>'), 1)
        self.assertNotIn('<h3>Green Cafe</h3>', html)
        self.assertNotIn('>Invite</button>', html)

    def test_category_filter_applies_to_osm_shops_too(self):
        html = self.send(query='?radius=600&category=restaurant').content.decode()
        self.assertIn('Slice House', html)
        self.assertNotIn('Corner Books', html)
        self.assertNotIn('Pageturner', html)
        self.assertNotIn('Corner Books', self.page(category='restaurant'))

    def test_a_name_from_the_map_cannot_add_markup(self):
        html = self.send({'elements': [element(tags={'name': '"><img src=x>', 'shop': 'books'})]}).content.decode()
        self.assertNotIn('<img src=x>', html)

    def test_only_a_signed_in_post_with_a_token_is_accepted(self):
        self.assertEqual(self.client.get(reverse('accounts:radar_places')).status_code, 405)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.cafe_owner)
        self.assertEqual(self.send(client=strict).status_code, 403)
        self.assertEqual(self.send(client=Client()).status_code, 302)
        self.assertFalse(OsmQueryCache.objects.exists())

    def test_an_oversized_reply_is_refused(self):
        huge = {'elements': [element(tags={'name': 'A' * 400000, 'shop': 'books'})]}
        self.assertEqual(self.send(huge).status_code, 413)
        self.assertFalse(OsmQueryCache.objects.exists())

    @override_settings(RADAR_PLACES_LIMIT_PER_HOUR=2)
    def test_replies_are_limited_per_user(self):
        self.assertEqual([self.send().status_code for _ in range(3)], [200, 200, 429])

    def test_no_location_means_no_search(self):
        self.cafe.latitude = self.cafe.longitude = None
        self.cafe.save()
        self.assertEqual(self.search_tag(self.page()), '')
        self.assertEqual(self.send().status_code, 404)

    @override_settings(RADAR_OSM_ENABLED=False)
    def test_switched_off_means_no_search_and_no_saved_places(self):
        osm.save(self.cafe_owner, LAT, LON, 600, REPLY)
        html = self.page()
        self.assertEqual(self.search_tag(html), '')
        self.assertNotIn('Slice House', html)
        self.assertNotIn('radar_places.js', html.split('<body')[1])
        self.assertEqual(self.send().status_code, 404)

    def test_the_security_policy_lets_the_browser_reach_only_that_service(self):
        policy = self.client.get(reverse('accounts:radar'))['Content-Security-Policy']
        self.assertIn("connect-src 'self' https://overpass-api.de", policy.split('; '))

    def test_the_browser_script_waits_a_minute_and_sends_the_site_name_as_referrer(self):
        script = (settings.BASE_DIR / 'static/js/radar_places.js').read_text()
        self.assertIn('60000', script)
        self.assertIn("referrerPolicy: 'origin'", script)
        self.assertIn('AbortController', script)


class SettingTests(SimpleTestCase):
    def test_setting_exists_and_is_listed_in_env_example(self):
        self.assertIsInstance(settings.RADAR_OSM_ENABLED, bool)
        with open(settings.BASE_DIR / '.env.example') as f:
            self.assertIn('RADAR_OSM_ENABLED=', f.read())
