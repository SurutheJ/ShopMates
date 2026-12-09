"""
Address suggestions from Geoapify when GEOAPIFY_API_KEY is set, with Photon as the fallback. No test here uses
the network: `accounts.geocode.requests.get` is always replaced by a fake.
"""
from unittest import mock

import requests
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts import geocode
from accounts.test_address import HOUSE as PHOTON_HOUSE
from accounts.test_address import reply as photon_reply
from deals.tests.helpers import make_user

GET = 'accounts.geocode.requests.get'
KEY = 'test-key-4f9d1c'


def suggestion(result_type='building', lon=-88.2301, lat=40.1104, **properties):
    return {'type': 'Feature', 'properties': {'result_type': result_type, 'lon': lon, 'lat': lat, **properties},
            'geometry': {'type': 'Point', 'coordinates': [lon, lat]}}


BUILDING = suggestion(housenumber='610', street='East Green Street', city='Champaign', state='Illinois',
                      state_code='IL', postcode='61820', address_line1='610 East Green Street',
                      formatted='610 East Green Street, Champaign, IL 61820, United States of America')
SHOP = suggestion('amenity', name='Green Street Cafe', housenumber='610', street='East Green Street',
                  city='Champaign', state='Illinois', postcode='61820', category='catering.cafe')
STREET = suggestion('street', name='East Green Street', street='East Green Street', city='Champaign',
                    state='Illinois', postcode='61820')
CITY = suggestion('city', name='Champaign', city='Champaign', state='Illinois')


def reply(*features):
    response = mock.Mock()
    response.json.return_value = {'type': 'FeatureCollection', 'features': list(features)}
    return response


@override_settings(GEOAPIFY_API_KEY=KEY)
class GeoapifySearchTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_a_house_gives_its_address_city_and_position(self):
        with mock.patch(GET, return_value=reply(BUILDING)):
            (place,) = geocode.search('610 east green')
        self.assertEqual(place, {
            'label': '610 East Green Street, Champaign, Illinois 61820', 'address': '610 East Green Street',
            'city': 'Champaign', 'state': 'Illinois', 'lat': 40.1104, 'lon': -88.2301,
            'approximate': False, 'category': ''})

    def test_a_business_brings_its_name_and_category(self):
        with mock.patch(GET, return_value=reply(SHOP)):
            (place,) = geocode.search('green street cafe')
        self.assertEqual(place['label'], '610 East Green Street, Champaign, Illinois 61820 (Green Street Cafe)')
        self.assertEqual((place['category'], place['approximate']), ('cafe', False))

    def test_a_business_that_is_not_one_we_know_has_no_category(self):
        bank = suggestion('amenity', name='First Bank', housenumber='1', street='Oak Street', city='Champaign',
                          category='service.financial.bank')
        with mock.patch(GET, return_value=reply(bank)):
            (place,) = geocode.search('1 oak street')
        self.assertEqual(place['category'], '')

    def test_a_street_match_keeps_the_typed_number_and_says_it_is_approximate(self):
        with mock.patch(GET, return_value=reply(STREET)):
            (place,) = geocode.search('610 east green street')
        self.assertEqual(place['address'], '610 East Green Street')
        self.assertTrue(place['approximate'])

    def test_cities_and_repeats_are_left_out_and_at_most_five_are_returned(self):
        houses = [suggestion(housenumber=str(n), street='Oak Street', city='Champaign') for n in range(8)]
        with mock.patch(GET, return_value=reply(CITY, houses[0], *houses)):
            places = geocode.search('oak street')
        self.assertEqual([p['address'] for p in places], [f'{n} Oak Street' for n in range(5)])

    def test_the_request_is_us_only_favours_the_area_and_sends_only_the_typed_text(self):
        with mock.patch(GET, return_value=reply()) as get:
            geocode.search('  610   East Green  ')
        (url,), kwargs = get.call_args
        self.assertEqual(url, 'https://api.geoapify.com/v1/geocode/autocomplete')
        self.assertEqual(kwargs['params'], {
            'text': '610 East Green', 'limit': 10, 'lang': 'en', 'format': 'geojson', 'filter': 'countrycode:us',
            'bias': 'proximity:-88.2284,40.1106', 'apiKey': KEY})
        self.assertEqual(kwargs['timeout'], 5)
        get.assert_called_once()

    def test_no_match_is_an_empty_list_and_does_not_ask_photon(self):
        with mock.patch(GET, return_value=reply()) as get:
            self.assertEqual(geocode.search('zzzz qqqq'), [])
        get.assert_called_once()

    def test_short_text_makes_no_request(self):
        with mock.patch(GET) as get:
            self.assertEqual(geocode.search(' 61 '), [])
        get.assert_not_called()

    def test_an_answer_is_saved_so_the_same_text_is_asked_once(self):
        with mock.patch(GET, return_value=reply(BUILDING)) as get:
            first = geocode.search('610 East Green')
            self.assertEqual(geocode.search('610 east green'), first)
        get.assert_called_once()


@override_settings(GEOAPIFY_API_KEY=KEY)
class FallbackToPhotonTests(TestCase):
    def setUp(self):
        cache.clear()

    def failing(self):
        refused = mock.Mock()
        refused.raise_for_status.side_effect = requests.HTTPError(
            f'403 for url: https://api.geoapify.com/v1/geocode/autocomplete?text=610&apiKey={KEY}',
            response=mock.Mock(status_code=403))
        no_features = mock.Mock()
        no_features.json.return_value = {'message': 'no features here'}
        not_json = mock.Mock()
        not_json.json.side_effect = ValueError('not json')
        return [requests.Timeout(f'apiKey={KEY}'), refused, no_features, not_json]

    def test_when_geoapify_fails_photon_answers(self):
        for failure in self.failing():
            cache.clear()
            answers = [failure, photon_reply(PHOTON_HOUSE)]
            with mock.patch(GET, side_effect=answers) as get, self.assertLogs('accounts', 'WARNING'):
                (place,) = geocode.search('104 mulberry')
            self.assertEqual(place['label'], '104 East Mulberry Street, Chatham, Illinois 62629 (The Tap Room)')
            self.assertEqual([call.args[0] for call in get.call_args_list],
                             ['https://api.geoapify.com/v1/geocode/autocomplete', 'https://photon.komoot.io/api/'])

    def test_the_log_has_the_error_type_and_status_but_never_the_key_or_the_typed_text(self):
        for failure in self.failing():
            cache.clear()
            with mock.patch(GET, side_effect=[failure, photon_reply()]), self.assertLogs('accounts', 'WARNING') as logs:
                geocode.search('104 secret mulberry')
            text = '\n'.join(logs.output)
            self.assertNotIn(KEY, text)
            self.assertNotIn('secret', text)
        with mock.patch(GET, side_effect=[self.failing()[1], photon_reply()]), self.assertLogs('accounts', 'WARNING') as logs:
            cache.clear()
            geocode.search('104 mulberry')
        self.assertIn('HTTPError', logs.output[0])
        self.assertIn('403', logs.output[0])

    def test_when_both_fail_the_answer_is_none(self):
        with mock.patch(GET, side_effect=requests.Timeout), self.assertLogs('accounts', 'WARNING'):
            self.assertIsNone(geocode.search('104 mulberry'))
        with mock.patch(GET, return_value=reply(BUILDING)):
            self.assertEqual(len(geocode.search('104 mulberry')), 1)      # nothing was saved by the failure

    @override_settings(GEOAPIFY_API_KEY='')
    def test_without_a_key_only_photon_is_asked(self):
        with mock.patch(GET, return_value=photon_reply(PHOTON_HOUSE)) as get:
            geocode.search('104 mulberry')
        get.assert_called_once()
        self.assertEqual(get.call_args.args[0], 'https://photon.komoot.io/api/')
        self.assertNotIn('apiKey', str(get.call_args))


@override_settings(GEOAPIFY_API_KEY=KEY)
class AddressSearchViewTests(TestCase):
    def test_the_owner_gets_the_same_json_shape(self):
        cache.clear()
        self.client.force_login(make_user('searcher'))
        with mock.patch(GET, return_value=reply(BUILDING)):
            body = self.client.get(reverse('accounts:address_search'), {'q': '610 east green'}).json()
        self.assertEqual(list(body), ['results'])
        self.assertEqual(sorted(body['results'][0]), ['address', 'approximate', 'category', 'city', 'label', 'lat', 'lon', 'state'])
        self.assertNotIn(KEY, str(body))
