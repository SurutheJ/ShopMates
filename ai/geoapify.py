"""
Nearby places from Geoapify (https://www.geoapify.com), used only when GEOAPIFY_API_KEY is set.

Geoapify is a paid-for service with a free plan, built on OpenStreetMap data. Unlike the Overpass search in
ai/osm.py it answers in a second or two, so the web server asks it itself, with a short timeout: the key
never reaches a browser. Its places are turned into the same dicts ai/osm.py saves, and are kept in the same
OsmQueryCache for 7 days (its docs allow storing results, with the credit shown). When it fails, Radar falls back to the
browser's Overpass search. Only a rounded position (3 decimals, about 100 m) is sent, as with Overpass.

An error from `requests` carries the address it asked for, and that address holds the key. So a failure is
logged as its type and HTTP status only, never as the error's own text.
"""

import logging
import zlib

import requests
from django.conf import settings

from ai.osm import MOST_PLACES, NAME_LENGTH, ROUNDING_METRES, _number

logger = logging.getLogger('ai')

TIMEOUT_SECONDS = 4      # the page waits for this, so it is short
# Shops, places to eat and drink, beauty services and gyms, like the Overpass query in ai/osm.py.
CATEGORIES = 'commercial,catering,service.beauty,sport.fitness'
_OSM_TYPES = {'n': 'node', 'w': 'way'}


def category_for(categories):
    """Our Shop.Category value for the category keys of a Geoapify place, e.g. ['catering', 'catering.cafe']."""
    keys = [key for key in categories if isinstance(key, str)] if isinstance(categories, (list, tuple)) else []

    def has(*prefixes):
        return any(key.startswith(prefix) for key in keys for prefix in prefixes)

    if has('catering.cafe'):
        return 'cafe'
    if has('catering'):
        return 'restaurant'
    if has('commercial.food_and_drink.bakery'):
        return 'bakery'
    if has('commercial.books'):
        return 'bookstore'
    if has('commercial.florist'):
        return 'flowers'
    if has('service.beauty') or any('hairdresser' in key for key in keys):
        return 'salon'
    if has('sport.fitness', 'sport.sports_centre'):
        return 'fitness'
    if has('commercial'):
        return 'retail'
    return 'other'


def _osm_id(properties):
    """('node' or 'way', its OpenStreetMap number) when Geoapify says, else a steady number from its own id."""
    raw = (properties.get('datasource') or {}).get('raw') or {}
    kind, number = _OSM_TYPES.get(raw.get('osm_type')), raw.get('osm_id')
    if kind and type(number) is int:
        return kind, number
    return 'geoapify', zlib.crc32(properties['place_id'].encode())


def _place(feature):
    """One Geoapify place as our dict, or None when it lacks a name or position or is not well formed."""
    try:
        properties = feature['properties']
        name = properties['name']
        if not (isinstance(name, str) and name.strip()):
            return None
        lon, lat = feature.get('geometry', {}).get('coordinates', (None, None))
        kind, number = _osm_id(properties)
        return {'name': name[:NAME_LENGTH], 'lat': _number(properties.get('lat', lat), 90),
                'lon': _number(properties.get('lon', lon), 180), 'category': category_for(properties.get('categories')),
                'osm_type': kind, 'osm_id': number}
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def _places(data):
    """Geoapify JSON to our dicts. ValueError when it is not a list of places at all."""
    if not isinstance(data, dict) or not isinstance(data.get('features'), list):
        raise ValueError('not a Geoapify result')
    return [place for place in map(_place, data['features']) if place][:MOST_PLACES]


def nearby(lat, lon, radius_m):
    """Named places around a position, or None when there is no key or Geoapify can not be used right now."""
    if not settings.GEOAPIFY_API_KEY:
        return None
    try:
        response = requests.get(settings.GEOAPIFY_PLACES_URL, timeout=TIMEOUT_SECONDS, params={
            'categories': CATEGORIES, 'filter': f'circle:{lon:.3f},{lat:.3f},{radius_m + ROUNDING_METRES}',
            'limit': MOST_PLACES, 'lang': 'en', 'apiKey': settings.GEOAPIFY_API_KEY})
        response.raise_for_status()
        return _places(response.json())
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as exc:
        status = getattr(getattr(exc, 'response', None), 'status_code', None)
        logger.warning('Geoapify places failed: %s, HTTP status %s', type(exc).__name__, status)
        return None
