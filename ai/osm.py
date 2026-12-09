"""
Nearby shops that are not on ShopMates yet, from OpenStreetMap (OSM).

Overpass is OSM's free search service. It can take half a minute or fail when busy,
so the web server never waits for it: the owner's browser sends the query (see
static/js/radar_places.js) and posts the reply back, which is checked here and kept
in OsmQueryCache for 7 days. A reply comes from a browser, so it is not trusted:
only well-formed places are kept, and only the user who sent it sees them.

Only a rounded position (3 decimals, about 100 m) is in the query, with the distance
widened to make up for the rounding. Radar then measures from the real position.
As with the map tiles, OpenStreetMap also sees the browser's own address.
"""

import math
import re
from datetime import timedelta

from django.utils import timezone

from accounts.geo import haversine_miles
from accounts.models import OsmQueryCache

HEADERS = {'User-Agent': 'ShopMates-CoursePilot/1.0 (INFO 490 class project)'}    # for server requests (accounts/geocode.py)
CACHE_DAYS = 7
MOST_PLACES = 60
NAME_LENGTH = 120
SAME_SHOP_METRES = 50
METRES_PER_MILE = 1609.344

ROUNDING_METRES = 75      # the farthest that rounding to 3 decimals moves a point
# Shops, places to eat and drink, and gyms, whether mapped as a point or as a building outline.
_WANTED = ('["shop"]', '["amenity"~"^(cafe|restaurant|fast_food|bar|ice_cream)$"]',
           '["leisure"~"^(fitness_centre|sports_centre)$"]')
QUERY = ('[out:json][timeout:25];\n(\n'
         + ''.join(f'  {kind}(around:{{radius}},{{lat}},{{lon}}){wanted}["name"];\n'
                   for kind in ('node', 'way') for wanted in _WANTED)
         + ');\nout center tags 60;')

_AMENITY = {'cafe': 'cafe', 'restaurant': 'restaurant', 'fast_food': 'restaurant',
            'bar': 'restaurant', 'ice_cream': 'restaurant'}
_SHOP = {'bakery': 'bakery', 'books': 'bookstore', 'florist': 'flowers',
         'hairdresser': 'salon', 'beauty': 'salon'}


def category_for(tags):
    """Our Shop.Category value for a set of OSM tags."""
    tags = {key: value for key, value in tags.items() if isinstance(value, str)}
    if tags.get('amenity') in _AMENITY:
        return _AMENITY[tags['amenity']]
    if tags.get('leisure') in ('fitness_centre', 'sports_centre'):
        return 'fitness'
    if 'shop' in tags:
        return _SHOP.get(tags['shop'], 'retail')
    return 'other'


def query(lat, lon, radius_m):
    """The Overpass query for one area, with the position rounded."""
    return QUERY.format(radius=radius_m + ROUNDING_METRES, lat=f'{lat:.3f}', lon=f'{lon:.3f}')


def _number(value, limit):
    """A coordinate between -limit and limit, else ValueError."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not (math.isfinite(value) and abs(value) <= limit):
        raise ValueError('not a coordinate')
    return value


def _place(element):
    """One Overpass element as our dict, or None when it lacks a name or position or is not well formed."""
    try:
        tags = element['tags']
        position = element.get('center', element)    # a way (a building outline) carries its position under 'center'
        name, kind, number = tags['name'], element['type'], element['id']
        if not (isinstance(name, str) and name.strip() and kind in ('node', 'way') and type(number) is int):
            return None
        return {'name': name[:NAME_LENGTH], 'lat': _number(position['lat'], 90), 'lon': _number(position['lon'], 180),
                'category': category_for(tags), 'osm_type': kind, 'osm_id': number}
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def _places(data):
    """Overpass JSON to our dicts. ValueError when it is not a result at all."""
    if not isinstance(data, dict) or not isinstance(data.get('elements'), list):
        raise ValueError('not an Overpass result')
    if 'remark' in data:          # Overpass reports its own errors and timeouts this way, with status 200
        raise ValueError('Overpass could not finish the search')
    return [place for place in map(_place, data['elements']) if place][:MOST_PLACES]


def _key(user, lat, lon, radius_m):
    return f'overpass:{user.pk}:{lat:.3f},{lon:.3f}:{radius_m}'


def saved(user, lat, lon, radius_m):
    """
    (places, fresh) from this user's saved reply for the area. fresh is False when there is
    none or it is over 7 days old, which means the browser should ask again. An old reply is
    still returned: it is better than nothing if the new search fails.
    """
    entry = OsmQueryCache.objects.filter(key=_key(user, lat, lon, radius_m)).first()
    if entry is None:
        return [], False
    return entry.payload, timezone.now() - entry.fetched_at < timedelta(days=CACHE_DAYS)


def keep(user, lat, lon, radius_m, places):
    """Keep places already in our shape (from the browser's reply or from ai/geoapify.py) for this user and area."""
    OsmQueryCache.objects.update_or_create(
        key=_key(user, lat, lon, radius_m), defaults={'payload': places, 'fetched_at': timezone.now()})
    return places


def save(user, lat, lon, radius_m, reply):
    """Check a reply from the browser and keep its places. ValueError when it cannot be used."""
    return keep(user, lat, lon, radius_m, _places(reply))


def _plain(name):
    return re.sub(r'[^a-z0-9]', '', name.lower())


def drop_registered(places, shops):
    """Leave out OSM places that are already a ShopMates shop: same name (ignoring case and punctuation) within 50 m."""
    shops = list(shops)

    def is_registered(place):
        return any(
            _plain(shop.name) == _plain(place['name'])
            and METRES_PER_MILE * haversine_miles(shop.latitude, shop.longitude, place['lat'], place['lon'])
            <= SAME_SHOP_METRES
            for shop in shops)
    return [place for place in places if not is_registered(place)]
