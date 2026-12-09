import json
import time
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from ai import embeddings, geoapify, osm
from ai.matching import pros_and_cons
from ai.radar import radar as radar_results
from deals.results import shop_results
from deals.throttle import allow
from shopmates_project.links import absolute_url

from . import geocode
from .access import approved_shops, get_membership, owner_required, shop_required
from .forms import ShopForm, StaffAddForm
from .models import AIRequestLog, Shop, ShopMembership
from .tips import profile_tips

RADAR_REPLY_BYTES = 300_000      # a full reply of 60 places is about 40 KB
MY_SHOP_TABS = ('profile', 'team', 'results', 'account')


def home(request):
    if not request.user.is_authenticated:
        return render(request, 'home.html')
    if get_membership(request.user):
        return redirect('deals:inbox')
    return render(request, 'welcome.html')


def _compare_by_meaning(user, shop):
    """Fetch the shop's embedding when its description is new (ai/embeddings.py). A failure changes nothing."""
    if embeddings.waiting([shop]) and allow(f'ai-embed:{user.pk}', settings.AI_DRAFT_LIMIT_PER_HOUR):
        embeddings.refresh([shop])


@login_required
def shop_create(request):
    if get_membership(request.user):
        return redirect('accounts:shop_edit')
    form = ShopForm(request.POST or None, location_optional=geocode.was_down(request.user))
    if request.method == 'POST' and form.is_valid():
        shop = form.save(commit=False)
        shop.status = Shop.Status.APPROVED if settings.SHOPS_AUTO_APPROVE else Shop.Status.PENDING
        shop.save()
        ShopMembership.objects.create(user=request.user, shop=shop, role=ShopMembership.Role.OWNER)
        _compare_by_meaning(request.user, shop)
        if shop.is_approved:
            messages.success(request, 'Shop created. You can find neighbors and propose a deal.')
        else:
            messages.success(request, 'Shop created. An admin will approve it before you can propose deals.')
        return redirect('home')
    return render(request, 'accounts/shop_form.html', {'form': form, 'creating': True})


def _my_shop(request, tab='profile', form=None, staff_form=None):
    """The owner's My shop page, with one tab open."""
    saved = Shop.objects.get(pk=request.shop.pk)      # as stored: a refused form changes request.shop in memory
    return render(request, 'accounts/shop_form.html', {
        'creating': False,
        'tab': tab if tab in MY_SHOP_TABS else 'profile',
        'form': form or ShopForm(instance=request.shop, location_optional=geocode.was_down(request.user)),
        'staff_form': staff_form or StaffAddForm(shop=saved),
        'memberships': saved.memberships.select_related('user').order_by('role', 'user__username'),
        'tips': profile_tips(saved),
        'results': shop_results(saved),
    })


@shop_required
def shop_edit(request):
    if request.membership.role != ShopMembership.Role.OWNER:
        return render(request, 'accounts/forbidden.html',
                      {'message': 'Only shop owners can edit the shop.'}, status=403)
    form = ShopForm(request.POST or None, instance=request.shop,
                    location_optional=geocode.was_down(request.user))
    if request.method == 'POST' and form.is_valid():
        _compare_by_meaning(request.user, form.save())
        messages.success(request, 'Shop updated.')
        return redirect('accounts:shop_edit')
    return _my_shop(request, request.GET.get('tab'), form=form)


def _may_search(user):
    return allow(f'address-search:{user.pk}', settings.ADDRESS_SEARCH_LIMIT_PER_HOUR)


@login_required
def address_search(request):
    """Suggestions for the address box on the shop form."""
    if not _may_search(request.user):
        return JsonResponse({'error': 'Too many searches. Try again later.'}, status=429)
    text = request.GET.get('q', '')
    results = geocode.search(text)
    geocode.remember_result(request.user, results is not None)
    if results is None:
        return JsonResponse({'error': 'Address search is unavailable. Drop a pin on the map instead, or save '
                                      'without a location and add it later.'}, status=503)
    return JsonResponse({'results': results})


@login_required
def address_exact(request):
    """The exact position of the suggestion an owner picked, or null."""
    if not _may_search(request.user):
        return JsonResponse({'error': 'Too many searches. Try again later.'}, status=429)
    position = geocode.exact(*(request.GET.get(name, '') for name in ('address', 'city', 'state')))
    return JsonResponse({'position': position})


def _team_tab():
    return redirect(f"{reverse('accounts:shop_edit')}?tab=team")


@owner_required
def shop_staff(request):
    """Adds a staff member from the Team tab."""
    if request.method != 'POST':
        return _team_tab()
    form = StaffAddForm(request.POST, shop=request.shop)
    if form.is_valid():
        ShopMembership.objects.create(
            user=form.user_to_add, shop=request.shop, role=ShopMembership.Role.STAFF)
        messages.success(request, f'{form.user_to_add.username} added as staff.')
        return _team_tab()
    return _my_shop(request, 'team', staff_form=form)


@owner_required
@require_POST
def shop_staff_remove(request, pk):
    membership = get_object_or_404(
        ShopMembership, pk=pk, shop=request.shop, role=ShopMembership.Role.STAFF)
    membership.delete()
    messages.success(request, 'Staff member removed.')
    return _team_tab()


def _match_scores(shop):
    """
    (every other approved shop, {pk: Radar result}) for `shop`, at any distance. Discover, the shop
    page and Radar all score against this same list, so one pair has one score everywhere.
    A shop without a position has no entry.
    """
    everyone = list(approved_shops().exclude(pk=shop.pk))
    return everyone, {r['shop'].pk: r for r in radar_results(shop, everyone, float('inf'))}


@shop_required
def discover(request):
    q = request.GET.get('q', '').strip()
    category = request.GET.get('category', '').strip()
    sort = request.GET.get('sort', 'match')
    shops = approved_shops().exclude(pk=request.shop.pk)
    if q:
        shops = shops.filter(Q(name__icontains=q) | Q(address__icontains=q))
    if category in Shop.Category.values:
        shops = shops.filter(category=category)
    scores = _match_scores(request.shop)[1]      # scored before searching, so filters never change a score
    results = [{'shop': s, 'distance': request.shop.distance_miles_to(s), 'match': scores.get(s.pk)} for s in shops]
    if sort == 'distance':
        # Nearest first when we know distances, otherwise by name.
        results.sort(key=lambda r: (r['distance'] is None, r['distance'] or 0, r['shop'].name.lower()))
    else:
        # Highest score first; shops with no score (no location) last.
        results.sort(key=lambda r: (r['match'] is None, -r['match']['score'] if r['match'] else 0,
                                    r['shop'].name.lower()))
    return render(request, 'accounts/discover.html', {
        'results': results,
        'q': q,
        'category': category,
        'sort': sort,
        'categories': [(value, label.split(' and ')[0]) for value, label in Shop.Category.choices],
        'can_propose': request.shop.is_approved,
        'has_location': _has_location(request.shop),
    })


def _radar_filters(request):
    radius = request.GET.get('radius', '')
    radius = int(radius) if radius in ('300', '600', '1000') else 600
    category = request.GET.get('category', '').strip()
    return radius, category if category in Shop.Category.values else ''


def _has_location(shop):
    return shop.latitude is not None and shop.longitude is not None


def _radar_context(request, radius, category, places):
    """The ranked list and map points, for the page and for the part of it that arrives later."""
    if places:
        places = osm.drop_registered(places, Shop.objects.exclude(latitude=None).exclude(longitude=None))
    # Every shop is scored before the category filter, so a shop's score does not change with the filter.
    results = radar_results(request.shop, approved_shops().exclude(pk=request.shop.pk), radius, places)
    if category:
        results = [r for r in results if r['shop'].category == category]
    return {
        'results': results,
        'site_url': absolute_url(request, '/'),
        'points': {
            'me': {'name': request.shop.name, 'lat': request.shop.latitude, 'lon': request.shop.longitude},
            'shops': [{
                'id': r['shop'].pk if r['registered'] else f"{r['place']['osm_type']}/{r['place']['osm_id']}",
                'name': r['shop'].name, 'lat': r['shop'].latitude, 'lon': r['shop'].longitude,
                'score': r['score'], 'tier': r['tier'], 'registered': r['registered'],
            } for r in results],
        },
        'radius': radius,
        'radii': [300, 600, 1000],
        'category': category,
        'categories': [(value, label.split(' and ')[0]) for value, label in Shop.Category.choices],
        'has_location': _has_location(request.shop),
        'few_results': 0 < len(results) < 3,
        'shop_approved': request.shop.is_approved,
        'can_propose': request.shop.is_approved and request.membership.role == ShopMembership.Role.OWNER,
    }


@shop_required
def radar(request):
    """The Radar page. It never waits for OpenStreetMap: nearby places come from this user's saved reply."""
    radius, category = _radar_filters(request)
    has_location = _has_location(request.shop)
    limit = settings.RADAR_LIMIT_PER_DAY
    if has_location and AIRequestLog.used_today(request.user, 'radar') >= limit:
        return render(request, 'accounts/radar.html',
                      {'limit_reached': limit, 'shop_approved': request.shop.is_approved}, status=429)
    started = time.monotonic()
    places, fresh, search, asked = [], False, None, False
    if settings.RADAR_OSM_ENABLED and has_location:
        area = (request.shop.latitude, request.shop.longitude, radius)
        places, fresh = osm.saved(request.user, *area)
        if not fresh and settings.GEOAPIFY_API_KEY and allow(f'radar-places:{request.user.pk}', settings.RADAR_PLACES_LIMIT_PER_HOUR):
            found = geoapify.nearby(*area)      # the server asks, quickly (ai/geoapify.py); None means it failed
            if found is not None:
                places, fresh, asked = osm.keep(request.user, *area, found), True, True
        if not fresh:      # the page asks the browser to search (static/js/radar_places.js)
            search = {'url': settings.RADAR_OSM_URL, 'query': osm.query(*area), 'have_saved': bool(places),
                      'save': f"{reverse('accounts:radar_places')}?{urlencode({'radius': radius, 'category': category})}"}
    context = _radar_context(request, radius, category, places)
    if has_location:
        AIRequestLog.objects.create(
            user=request.user, feature='radar', source='geoapify' if asked else 'saved' if places or fresh else 'shopmates',
            status=AIRequestLog.Status.OK, latency_ms=round((time.monotonic() - started) * 1000))
    return render(request, 'accounts/radar.html', {**context, 'search': search})


@shop_required
@require_POST
def radar_places(request):
    """
    Takes the OpenStreetMap reply the browser fetched, saves its places and returns the new
    list. Body: {"reply": <Overpass JSON, or null if the search failed>, "ms": how long it took}.
    """
    if not settings.RADAR_OSM_ENABLED or not _has_location(request.shop):
        return HttpResponse(status=404)
    if not allow(f'radar-places:{request.user.pk}', settings.RADAR_PLACES_LIMIT_PER_HOUR):
        return HttpResponse(status=429)
    if len(request.body) > RADAR_REPLY_BYTES:
        return HttpResponse(status=413)
    radius, category = _radar_filters(request)
    try:
        sent = json.loads(request.body)
        reply, took = sent['reply'], sent.get('ms')
    except (ValueError, KeyError, TypeError, AttributeError):
        reply, took = None, None
    try:
        places = osm.save(request.user, request.shop.latitude, request.shop.longitude, radius, reply)
    except ValueError:
        places = None
    AIRequestLog.objects.create(
        user=request.user, feature='radar-map', source='openstreetmap',
        status=AIRequestLog.Status.FALLBACK if places is None else AIRequestLog.Status.OK,
        latency_ms=min(max(took, 0), 600000) if type(took) is int else 0)
    if places is None:
        return HttpResponse(status=422)
    return render(request, 'accounts/_radar_update.html', _radar_context(request, radius, category, places))


@shop_required
def shop_detail(request, pk):
    shop = get_object_or_404(Shop, pk=pk)
    # Unapproved shops are only visible to their own members.
    if not shop.is_approved and shop.pk != request.shop.pk:
        return render(request, 'accounts/forbidden.html', {'message': 'Shop not found.'}, status=404)
    match = fit = None
    if shop.pk != request.shop.pk:
        everyone, scores = _match_scores(request.shop)
        match, fit = scores.get(shop.pk), pros_and_cons(request.shop, shop, everyone)
    return render(request, 'accounts/shop_detail.html', {
        'shop': shop,
        'distance': request.shop.distance_miles_to(shop),
        'match': match,
        'fit': fit,
        'is_mine': shop.pk == request.shop.pk,
        'can_propose': request.shop.is_approved and shop.is_approved and shop.pk != request.shop.pk,
    })
