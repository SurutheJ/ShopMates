"""Address search for the shop form. No test here uses the network: `accounts.geocode.requests.get` is always replaced by a fake."""
import re
from unittest import mock

import requests
from django.conf import settings
from django.core.cache import cache
from django.templatetags.static import static
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts import geocode
from accounts.models import Shop
from deals.tests.helpers import DealTestCase, make_user

GET = 'accounts.geocode.requests.get'


def feature(lon=-88.2295, lat=40.1103, **properties):
    return {'type': 'Feature', 'properties': properties, 'geometry': {'type': 'Point', 'coordinates': [lon, lat]}}


HOUSE = feature(type='house', housenumber='104', street='East Mulberry Street', city='Chatham',
                state='Illinois', postcode='62629', name='The Tap Room')
STREET = feature(type='street', name='East Green Street', city='Champaign', state='Illinois', postcode='61820')
CITY = feature(type='city', name='Champaign', state='Illinois')


def reply(*features):
    response = mock.Mock()
    response.json.return_value = {'features': list(features)}
    return response


class SearchTests(TestCase):
    def test_a_house_gives_its_address_city_and_position(self):
        with mock.patch(GET, return_value=reply(HOUSE)):
            (place,) = geocode.search('104 mulberry')
        self.assertEqual(place, {
            'label': '104 East Mulberry Street, Chatham, Illinois 62629 (The Tap Room)',
            'address': '104 East Mulberry Street', 'city': 'Chatham', 'state': 'Illinois',
            'lat': 40.1103, 'lon': -88.2295, 'approximate': False, 'category': ''})

    def test_a_street_match_keeps_the_typed_number_and_says_it_is_approximate(self):
        with mock.patch(GET, return_value=reply(STREET)):
            (place,) = geocode.search('610 east green street')
        self.assertEqual(place['address'], '610 East Green Street')
        self.assertTrue(place['approximate'])

    def test_a_business_brings_its_category(self):
        cases = [('amenity', 'cafe', 'cafe'), ('amenity', 'bar', 'restaurant'), ('shop', 'books', 'bookstore'),
                 ('shop', 'bakery', 'bakery'), ('leisure', 'fitness_centre', 'fitness'), ('shop', 'clothes', 'retail'),
                 # nothing is guessed for places that are not a business we know
                 ('amenity', 'bank', ''), ('leisure', 'park', ''), ('building', 'yes', ''), ('shop', 'vacant', '')]
        for number, (key, value, category) in enumerate(cases):
            business = feature(type='house', housenumber='1', street='Oak Street', city='Champaign',
                               osm_key=key, osm_value=value)
            with mock.patch(GET, return_value=reply(business)):
                (place,) = geocode.search(f'{number} oak street')
            self.assertEqual(place['category'], category, (key, value))

    def test_cities_and_repeats_are_left_out_and_at_most_five_are_returned(self):
        houses = [feature(type='house', housenumber=str(n), street='Oak Street', city='Champaign') for n in range(8)]
        with mock.patch(GET, return_value=reply(CITY, houses[0], *houses)):
            places = geocode.search('oak street')
        self.assertEqual([p['address'] for p in places], [f'{n} Oak Street' for n in range(5)])

    def test_the_request_sends_only_the_typed_text_and_the_area_to_favour(self):
        with mock.patch(GET, return_value=reply()) as get:
            geocode.search('  610   East Green  ')
        (url,), kwargs = get.call_args
        self.assertEqual(url, 'https://photon.komoot.io/api/')
        self.assertEqual(kwargs['params'], {'q': '610 East Green', 'limit': 10, 'lang': 'en',
                                            'lat': 40.1106, 'lon': -88.2284})
        self.assertEqual(kwargs['timeout'], 5)
        self.assertIn('User-Agent', kwargs['headers'])

    def test_short_text_makes_no_request(self):
        with mock.patch(GET) as get:
            self.assertEqual(geocode.search(' 61 '), [])
        get.assert_not_called()

    def test_an_answer_is_saved_so_the_same_text_is_asked_once(self):
        with mock.patch(GET, return_value=reply(HOUSE)) as get:
            first = geocode.search('104 Mulberry')
            self.assertEqual(geocode.search('104 mulberry'), first)
        get.assert_called_once()

    def test_a_failed_request_gives_none_and_is_not_saved(self):
        broken = reply()
        broken.json.return_value = {'message': 'no features here'}
        for failure in ({'side_effect': requests.Timeout}, {'return_value': broken}):
            with mock.patch(GET, **failure):
                self.assertIsNone(geocode.search('104 mulberry'), failure)
        with mock.patch(GET, return_value=reply(HOUSE)):
            self.assertEqual(len(geocode.search('104 mulberry')), 1)


def found(house_number='610', city='Champaign', lat='40.1103753', lon='-88.2301111', city_key='city'):
    return {'lat': lat, 'lon': lon, 'address': {'house_number': house_number, city_key: city}}


def exact_reply(*matches, **one):
    response = mock.Mock()
    response.json.return_value = list(matches) or [found(**one)]
    return response


class FailureLogTests(TestCase):
    def test_a_refused_search_logs_the_status_and_not_the_typed_text(self):
        refused = requests.HTTPError(response=mock.Mock(status_code=403))
        with mock.patch(GET, side_effect=refused), self.assertLogs('accounts', 'WARNING') as logs:
            self.assertIsNone(geocode.search('12 secret street'))
        self.assertIn('HTTPError, HTTP status 403', logs.output[0])
        self.assertNotIn('secret', logs.output[0])


class ExactPositionTests(TestCase):
    """One Nominatim lookup for the suggestion an owner picked, when the typing search knew the street only."""

    def exact(self, address='610 East Green Street', city='Champaign'):
        return geocode.exact(address, city, 'Illinois')

    def next_second(self):
        cache.delete(geocode.BUSY_KEY)

    def test_asks_nominatim_for_that_one_house(self):
        with mock.patch(GET, return_value=exact_reply()) as get:
            self.assertEqual(self.exact(), {'lat': 40.110375, 'lon': -88.230111})
        (url,), kwargs = get.call_args
        self.assertEqual(url, 'https://nominatim.openstreetmap.org/search')
        self.assertEqual(kwargs['params'], {
            'street': '610 East Green Street', 'city': 'Champaign', 'state': 'Illinois',
            'countrycodes': 'us', 'format': 'jsonv2', 'addressdetails': 1, 'limit': 10})
        self.assertEqual(kwargs['timeout'], 5)
        self.assertIn('User-Agent', kwargs['headers'])

    def test_another_house_number_or_no_result_is_not_accepted_and_is_saved(self):
        empty = mock.Mock()
        empty.json.return_value = []
        for address, answer in (('610 Oak Street', exact_reply(house_number='612')), ('611 Oak Street', empty)):
            self.next_second()
            with mock.patch(GET, return_value=answer) as get:
                self.assertIsNone(self.exact(address))
                self.assertIsNone(self.exact(address))
            get.assert_called_once()

    def test_the_same_number_in_another_city_is_not_used(self):
        elsewhere = found(city='Urbana', lat='40.110921', lon='-88.201140')
        with mock.patch(GET, return_value=exact_reply(elsewhere, found())):
            self.assertEqual(self.exact(), {'lat': 40.110375, 'lon': -88.230111})
        self.next_second()
        with mock.patch(GET, return_value=exact_reply(elsewhere)):
            self.assertIsNone(self.exact('612 East Green Street'))

    def test_a_town_or_village_counts_as_the_city(self):
        for number, key in (('11', 'town'), ('12', 'village')):
            self.next_second()
            with mock.patch(GET, return_value=exact_reply(found(number, 'savoy', city_key=key))):
                self.assertIsNotNone(self.exact(f'{number} Main Street', 'Savoy'), key)

    def test_without_a_house_number_or_a_city_nothing_is_asked(self):
        with mock.patch(GET) as get:
            self.assertIsNone(self.exact('East Green Street'))
            self.assertIsNone(self.exact(city=''))
        get.assert_not_called()

    def test_a_saved_answer_is_not_asked_again(self):
        with mock.patch(GET, return_value=exact_reply()) as get:
            first = self.exact()
            self.assertEqual(self.exact('610 east green street'), first)
        get.assert_called_once()

    def test_at_most_one_request_a_second_for_the_whole_site(self):
        with mock.patch(GET, return_value=exact_reply()) as get:
            self.assertIsNotNone(self.exact())
            self.assertIsNone(self.exact('610 Oak Street'))
        get.assert_called_once()

    def test_a_failed_request_gives_none_and_is_not_saved(self):
        with mock.patch(GET, side_effect=requests.Timeout):
            self.assertIsNone(self.exact())
        self.next_second()
        with mock.patch(GET, return_value=exact_reply()):
            self.assertIsNotNone(self.exact())


class ExactPositionViewTests(TestCase):
    def setUp(self):
        self.url = reverse('accounts:address_exact')
        self.query = {'address': '610 East Green Street', 'city': 'Champaign', 'state': 'Illinois'}

    def test_visitors_cannot_use_it(self):
        with mock.patch(GET) as get:
            self.assertEqual(self.client.get(self.url, self.query).status_code, 302)
        get.assert_not_called()

    def test_returns_the_position_or_null(self):
        self.client.force_login(make_user('picker'))
        with mock.patch(GET, return_value=exact_reply()):
            self.assertEqual(self.client.get(self.url, self.query).json(),
                             {'position': {'lat': 40.110375, 'lon': -88.230111}})
        self.assertEqual(self.client.get(self.url).json(), {'position': None})

    @override_settings(ADDRESS_SEARCH_LIMIT_PER_HOUR=1)
    def test_counts_toward_the_same_limit_as_searching(self):
        self.client.force_login(make_user('picker2'))
        with mock.patch(GET, return_value=reply()):
            self.client.get(reverse('accounts:address_search'), {'q': 'oak street'})
        self.assertEqual(self.client.get(self.url, self.query).status_code, 429)


class AddressSearchViewTests(TestCase):
    def setUp(self):
        self.user = make_user('searcher')
        self.url = reverse('accounts:address_search')

    def test_visitors_cannot_search(self):
        with mock.patch(GET) as get:
            self.assertEqual(self.client.get(self.url, {'q': '104 mulberry'}).status_code, 302)
        get.assert_not_called()

    def test_returns_the_matches(self):
        self.client.force_login(self.user)
        with mock.patch(GET, return_value=reply(HOUSE)):
            response = self.client.get(self.url, {'q': '104 mulberry'})
        self.assertEqual(response.json()['results'][0]['city'], 'Chatham')

    def test_an_unreachable_service_answers_503_in_plain_words(self):
        self.client.force_login(self.user)
        with mock.patch(GET, side_effect=requests.ConnectionError):
            response = self.client.get(self.url, {'q': '104 mulberry'})
        self.assertEqual(response.status_code, 503)
        self.assertIn('Drop a pin on the map', response.json()['error'])
        self.assertIn('save without a location', response.json()['error'])

    @override_settings(ADDRESS_SEARCH_LIMIT_PER_HOUR=2)
    def test_searches_are_limited_per_user(self):
        self.client.force_login(self.user)
        with mock.patch(GET, return_value=reply()):
            codes = [self.client.get(self.url, {'q': f'street {n}'}).status_code for n in range(3)]
        self.assertEqual(codes, [200, 200, 429])


class ShopLocationTests(TestCase):
    def setUp(self):
        self.user = make_user('newowner')
        self.client.force_login(self.user)
        self.data = {'name': 'Fruit Bar', 'category': 'cafe', 'address': '1 Green Street', 'city': 'Champaign', 'time_zone': 'America/Chicago',
                     'hours': '', 'typical_order_value': '9', 'latitude': '', 'longitude': ''}
        self.picked = {**self.data, 'latitude': '40.1103', 'longitude': '-88.229'}

    def create(self, data):
        return self.client.post(reverse('accounts:shop_create'), data)

    def edit(self, data):
        return self.client.post(reverse('accounts:shop_edit'), data)

    def fail_a_search(self):
        with mock.patch(GET, side_effect=requests.Timeout):
            self.client.get(reverse('accounts:address_search'), {'q': '104 mulberry'})

    def test_the_form_hides_the_coordinates_and_turns_on_search_for_the_address(self):
        html = self.client.get(reverse('accounts:shop_create')).content.decode()
        self.assertRegex(html, r'<input type="hidden" name="latitude"')
        self.assertRegex(html, r'<input type="hidden" name="longitude"')
        self.assertIn(f'data-address-search="{reverse("accounts:address_search")}"', html)
        self.assertNotIn('>Latitude', html)
        self.assertIn(f'data-address-exact="{reverse("accounts:address_exact")}"', html)

    def tag(self, html, name):
        return re.search(rf'<input[^>]*name="{name}"[^>]*>', html).group()

    def test_only_a_new_shop_has_its_category_filled_from_the_address(self):
        new = self.client.get(reverse('accounts:shop_create')).content.decode()
        self.assertIn('data-fill-category', self.tag(new, 'address'))
        self.create(self.picked)
        edit = self.client.get(reverse('accounts:shop_edit')).content.decode()
        self.assertNotIn('data-fill-category', self.tag(edit, 'address'))

    def test_a_category_the_owner_chose_is_not_replaced_after_a_refused_save(self):
        html = self.create({**self.data, 'category': 'salon'}).content.decode()
        self.assertNotIn('data-fill-category', self.tag(html, 'address'))

    def test_both_shop_forms_can_show_a_map_to_drop_a_pin(self):
        for step in ('new', 'edit'):
            name = 'accounts:shop_create' if step == 'new' else 'accounts:shop_edit'
            html = self.client.get(reverse(name)).content.decode()
            self.assertIn('data-map-center="40.1106,-88.2284"', self.tag(html, 'address'), step)
            self.assertNotIn('data-search-down', html, step)
            self.assertIn(static('vendor/leaflet/leaflet.css'), html, step)
            self.assertLess(html.index(static('vendor/leaflet/leaflet.js')), html.index(static('js/pin_map.js')), step)
            if step == 'new':
                self.create(self.picked)

    def test_the_form_asks_for_the_pin_map_while_search_is_down(self):
        self.fail_a_search()
        html = self.client.get(reverse('accounts:shop_create')).content.decode()
        self.assertIn('data-search-down', self.tag(html, 'address'))

    def test_a_dropped_pin_is_saved_with_a_new_address(self):
        self.create(self.picked)
        self.fail_a_search()
        self.edit({**self.picked, 'address': '9 Far Road', 'latitude': '40.2', 'longitude': '-88.3'})
        shop = Shop.objects.get()
        self.assertEqual((shop.address, shop.latitude, shop.longitude), ('9 Far Road', 40.2, -88.3))

    def test_pin_map_script_credits_the_map_and_uses_the_theme_colours(self):
        script = (settings.BASE_DIR / 'static/js/pin_map.js').read_text()
        self.assertIn("'https://tile.openstreetmap.org/{z}/{x}/{y}.png'", script)
        self.assertIn('\u00a9 OpenStreetMap contributors', script)
        self.assertIn("referrerPolicy: 'origin'", script)
        self.assertIsNone(re.search(r'#[0-9a-fA-F]{3,8}\b', script))

    def test_a_shop_cannot_be_registered_without_choosing_an_address(self):
        response = self.create(self.data)
        self.assertContains(response, 'Choose your address from the list')
        self.assertFalse(Shop.objects.exists())

    def test_a_chosen_address_saves_its_position(self):
        self.create(self.picked)
        shop = Shop.objects.get()
        self.assertEqual((shop.latitude, shop.longitude), (40.1103, -88.229))

    def test_when_search_is_down_the_shop_can_be_saved_without_a_location(self):
        self.fail_a_search()
        self.create(self.data)
        self.assertIsNone(Shop.objects.get().latitude)

    def test_changing_other_details_keeps_the_saved_position(self):
        self.create(self.picked)
        self.edit({**self.picked, 'name': 'Fruit Bar 2'})
        shop = Shop.objects.get()
        self.assertEqual((shop.name, shop.latitude), ('Fruit Bar 2', 40.1103))

    def test_a_new_address_needs_a_new_choice(self):
        self.create(self.picked)
        response = self.edit({**self.picked, 'address': '9 Far Road'})
        self.assertContains(response, 'Choose your address from the list')
        self.assertEqual(Shop.objects.get().address, '1 Green Street')

    def test_a_new_address_saved_while_search_is_down_drops_the_old_position(self):
        self.create(self.picked)
        self.fail_a_search()
        self.edit({**self.picked, 'address': '9 Far Road'})
        shop = Shop.objects.get()
        self.assertEqual((shop.address, shop.latitude, shop.longitude), ('9 Far Road', None, None))

    def test_a_working_search_ends_the_exception(self):
        self.fail_a_search()
        with mock.patch(GET, return_value=reply(HOUSE)):
            self.client.get(reverse('accounts:address_search'), {'q': '104 mulberry'})
        self.create(self.data)
        self.assertFalse(Shop.objects.exists())
