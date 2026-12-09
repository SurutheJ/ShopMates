"""
Address search for the shop form, so owners pick an address and never type coordinates.

With a Geoapify key (ai/geoapify.py) the suggestions come from Geoapify, and Photon below is the fallback.
Without one, two free OpenStreetMap services, neither needing a key, each for what it does well:

- Photon (https://photon.komoot.io) suggests addresses while the owner types, and copes
  with typos. It sometimes knows only the street, which can put a pin hundreds of
  metres from the shop. It receives the typed text and a fixed area to favour.
- Nominatim (https://nominatim.openstreetmap.org) often knows the exact house. Its usage
  policy forbids search-as-you-type and allows one request a second, so it is asked once,
  only when an owner picks a street-only suggestion. It receives that address.

Answers from both are saved for a day, and the views limit requests per user.
"""

import hashlib
import logging
import re

import requests
from django.conf import settings
from django.core.cache import cache

from ai import geoapify
from ai.osm import HEADERS, category_for

logger = logging.getLogger('accounts')

TIMEOUT_SECONDS = 5
SAVE_SECONDS = 24 * 3600
DOWN_SECONDS = 15 * 60      # how long after a failed search a shop may be saved without a location
MIN_LENGTH = 4
ASK_FOR = 10                # some answers are dropped (cities, repeats), so ask for more than are shown
SHOW = 5
BUSY_KEY = 'address-exact-busy'
BUSY_SECONDS = 2            # the database cache rounds expiry down to a whole second, so 2 means at least 1


def _category(found):
    """Our category for a suggestion that is a business, or '' (for a plain address, a bank, an empty shop)."""
    key, value = found.get('osm_key'), found.get('osm_value')
    if key not in ('amenity', 'shop', 'leisure') or value == 'vacant':
        return ''
    category = category_for({key: value})
    return '' if category == 'other' else category


def _place(feature, typed_number):
    """One Photon answer as our dict, or None when it is not a street or a building."""
    found = feature['properties']
    kind, street, number = found.get('type'), found.get('street'), found.get('housenumber')
    name = found.get('name', '')
    if kind not in ('house', 'street') and not street:
        return None
    street = street or name
    if not street:
        return None
    approximate = not number
    if kind == 'street':
        number = typed_number    # the map knows the street only, so keep the number the owner typed
    address = f'{number} {street}' if number else street
    city = found.get('city', '')
    region = ' '.join(part for part in (found.get('state'), found.get('postcode')) if part)
    label = ', '.join(part for part in (address, city, region) if part)
    if name and name != street:
        label = f'{label} ({name})'
    lon, lat = feature['geometry']['coordinates']
    return {'label': label, 'address': address[:200], 'city': city[:80], 'state': found.get('state', ''),
            'lat': round(float(lat), 6), 'lon': round(float(lon), 6), 'approximate': approximate,
            'category': _category(found)}


def _geoapify_place(feature, typed_number):
    """One Geoapify suggestion as our dict, or None when it is not a street or a building."""
    found = feature['properties']
    kind, street, number = found.get('result_type'), found.get('street'), found.get('housenumber')
    name = found.get('name', '')
    if kind not in ('building', 'amenity', 'street') or not street:
        return None
    approximate = not number
    if approximate:
        number = typed_number    # the map knows the street only, so keep the number the owner typed
    address = f'{number} {street}' if number else street
    city = found.get('city', '')
    region = ' '.join(part for part in (found.get('state'), found.get('postcode')) if part)
    label = ', '.join(part for part in (address, city, region) if part)
    if kind == 'amenity' and name and name != street:
        label = f'{label} ({name})'
    category = geoapify.category_for([found.get('category')]) if kind == 'amenity' else 'other'
    return {'label': label, 'address': address[:200], 'city': city[:80], 'state': found.get('state', ''),
            'lat': round(float(found['lat']), 6), 'lon': round(float(found['lon']), 6), 'approximate': approximate,
            'category': '' if category == 'other' else category}


def _ask(url, params, convert, number, headers=None):
    """
    The suggestions {label: dict} from one search service, or None when it fails. `convert` turns one answer into
    our dict. Only the error type and status are logged: never the text the owner typed, or the key in the address.
    """
    try:
        response = requests.get(url, headers=headers, timeout=TIMEOUT_SECONDS, params=params)
        response.raise_for_status()
        places = {}
        for feature in response.json()['features']:
            place = convert(feature, number.group() if number else '')
            if place:
                places.setdefault(place['label'], place)
        return places
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as exc:
        status = getattr(getattr(exc, 'response', None), 'status_code', None)
        logger.warning('address search failed: %s, HTTP status %s', type(exc).__name__, status)
        return None


def search(text):
    """
    Up to 5 places for the typed text, as dicts with label, address, city, state, lat, lon,
    approximate and category (for a business). An empty list means no match (or too little text). None means the
    search service could not be used.
    """
    text = ' '.join(text.split())[:200]
    if len(text) < MIN_LENGTH:
        return []
    key = 'address:' + hashlib.sha256(text.lower().encode()).hexdigest()
    saved = cache.get(key)
    if saved is not None:
        return saved
    lat, lon = settings.ADDRESS_SEARCH_NEAR
    number = re.match(r'\d+[A-Za-z]?(?=\s)', text)
    places = None
    if settings.GEOAPIFY_API_KEY:
        places = _ask(settings.GEOAPIFY_ADDRESS_URL, {
            'text': text, 'limit': ASK_FOR, 'lang': 'en', 'format': 'geojson', 'filter': 'countrycode:us',
            'bias': f'proximity:{lon},{lat}', 'apiKey': settings.GEOAPIFY_API_KEY}, _geoapify_place, number)
    if places is None:       # no key, or Geoapify failed
        places = _ask(settings.ADDRESS_SEARCH_URL, {'q': text, 'limit': ASK_FOR, 'lang': 'en', 'lat': lat, 'lon': lon},
                      _place, number, headers=HEADERS)
        if places is None:
            return None
    results = list(places.values())[:SHOW]
    cache.set(key, results, SAVE_SECONDS)
    return results


def _is_house(found, number, city):
    """Nominatim also returns the same house number in neighboring cities, so both must match."""
    town = found.get('city') or found.get('town') or found.get('village') or found.get('hamlet') or ''
    return found.get('house_number', '').lower() == number.lower() and town.lower() == city.lower()


def exact(address, city, state):
    """
    {'lat', 'lon'} of one street address the owner picked, or None when the house is not
    known, the text has no house number or city, or Nominatim cannot be used right now.
    """
    address, city, state = (' '.join(value.split())[:200] for value in (address, city, state))
    number = re.match(r'(\d+[A-Za-z]?)\s', address)
    if not number or not city:
        return None
    key = 'address-exact:' + hashlib.sha256(f'{address}|{city}|{state}'.lower().encode()).hexdigest()
    saved = cache.get(key)
    if saved is not None:
        return saved or None            # {} is a saved "not found"
    if not cache.add(BUSY_KEY, True, BUSY_SECONDS):
        return None
    try:
        response = requests.get(
            settings.ADDRESS_EXACT_URL, headers=HEADERS, timeout=TIMEOUT_SECONDS,
            params={'street': address, 'city': city, 'state': state, 'countrycodes': 'us',
                    'format': 'jsonv2', 'addressdetails': 1, 'limit': 10})
        response.raise_for_status()
        position = next(
            ({'lat': round(float(found['lat']), 6), 'lon': round(float(found['lon']), 6)}
             for found in response.json() if _is_house(found['address'], number.group(1), city)), {})
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
        return None
    cache.set(key, position, SAVE_SECONDS)
    return position or None


def _down_key(user):
    return f'address-down:{user.pk}'


def remember_result(user, worked):
    """Note whether this user's last search worked."""
    if worked:
        cache.delete(_down_key(user))
    else:
        cache.set(_down_key(user), True, DOWN_SECONDS)


def was_down(user):
    return bool(cache.get(_down_key(user)))
