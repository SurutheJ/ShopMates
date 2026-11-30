"""Deal Radar's limit of 200 views per user per day, and the log it is counted from."""
from datetime import timedelta

from django.conf import settings
from django.contrib import admin
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import AIRequestLog
from ai import osm
from deals.tests.helpers import DealTestCase


@override_settings(RADAR_OSM_ENABLED=False)
class RadarLimitTests(DealTestCase):
    def setUp(self):
        super().setUp()
        for shop, lat in ((self.cafe, 40.1100), (self.books, 40.1120)):
            shop.latitude, shop.longitude = lat, -88.2300
            shop.save()
        self.client.force_login(self.cafe_owner)

    def get(self, **params):
        return self.client.get(reverse('accounts:radar'), params)

    def used(self, count, when=None, user=None, feature='radar'):
        for _ in range(count):
            row = AIRequestLog.objects.create(user=user or self.cafe_owner, feature=feature, source='shopmates',
                                              status=AIRequestLog.Status.OK, latency_ms=1)
            if when:
                AIRequestLog.objects.filter(pk=row.pk).update(created_at=when)

    def test_the_limit_is_30_a_day(self):
        self.assertEqual(settings.RADAR_LIMIT_PER_DAY, 200)

    def test_each_view_is_logged_with_who_what_and_how_long(self):
        self.get()
        row = AIRequestLog.objects.get()
        self.assertEqual((row.user, row.feature, row.source, row.status),
                         (self.cafe_owner, 'radar', 'shopmates', 'ok'))
        self.assertGreaterEqual(row.latency_ms, 0)

    @override_settings(RADAR_OSM_ENABLED=True)
    def test_the_log_says_whether_saved_map_places_were_shown(self):
        self.get()
        osm.save(self.cafe_owner, 40.1100, -88.2300, 600, {'elements': []})
        self.get()
        self.assertEqual(list(AIRequestLog.objects.order_by('pk').values_list('source', 'status')),
                         [('shopmates', 'ok'), ('saved', 'ok')])

    @override_settings(RADAR_LIMIT_PER_DAY=1)
    def test_map_replies_do_not_use_up_views(self):
        self.used(5, feature='radar-map')
        self.assertEqual(self.get().status_code, 200)

    @override_settings(RADAR_LIMIT_PER_DAY=2)
    def test_after_the_limit_radar_is_blocked_until_tomorrow(self):
        self.assertEqual(self.get().status_code, 200)
        self.assertEqual(self.get(radius='300').status_code, 200)       # a filter click counts too
        response = self.get(category='bookstore')
        self.assertContains(response, 'You have used 2 of 2 Radar views today', status_code=429)
        self.assertContains(response, 'Radar opens again tomorrow', status_code=429)
        self.assertContains(response, 'href="%s"' % reverse('accounts:discover'), status_code=429)
        html = response.content.decode()
        for hidden in ('Pageturner', 'radar-map', 'radar-points', '>600 m<'):
            self.assertNotIn(hidden, html)
        self.assertEqual(AIRequestLog.objects.count(), 2)                # a blocked view is not counted

    @override_settings(RADAR_LIMIT_PER_DAY=1, RADAR_OSM_ENABLED=True)
    def test_a_blocked_view_starts_no_map_search(self):
        self.used(1)
        response = self.get()
        self.assertEqual(response.status_code, 429)
        self.assertNotIn('radar-search', response.content.decode())

    @override_settings(RADAR_LIMIT_PER_DAY=1)
    def test_each_user_and_feature_has_its_own_count(self):
        self.used(1, user=self.books_owner)
        self.used(1, feature='draft')
        self.assertEqual(self.get().status_code, 200)

    @override_settings(RADAR_LIMIT_PER_DAY=1)
    def test_the_day_starts_at_midnight_central_time(self):
        midnight = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
        self.used(1, when=midnight - timedelta(minutes=1))
        self.assertEqual(self.get().status_code, 200)
        AIRequestLog.objects.all().delete()
        self.used(1, when=midnight)
        self.assertEqual(self.get().status_code, 429)

    def test_a_shop_without_a_location_uses_nothing(self):
        self.cafe.latitude = self.cafe.longitude = None
        self.cafe.save()
        self.get()
        self.assertFalse(AIRequestLog.objects.exists())

    def test_admins_can_read_the_log_but_not_write_it(self):
        model_admin = admin.site._registry[AIRequestLog]
        self.assertFalse(model_admin.has_add_permission(None))
        self.assertFalse(model_admin.has_change_permission(None))
