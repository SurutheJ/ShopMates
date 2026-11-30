"""The app-wide totals are for the site admin. A shop owner sees only their own figures."""
from django.urls import reverse

from .helpers import DealTestCase, make_admin, make_user


class StatsAdminOnlyTests(DealTestCase):
    def test_my_shop_shows_own_dealings_and_no_app_wide_totals(self):
        self.client.force_login(self.cafe_owner)
        html = self.client.get(reverse('accounts:shop_edit') + '?tab=account').content.decode()
        self.assertIn('Your dealings', html)
        for words in ('All of ShopMates', 'By shop category', '/api/stats/'):
            self.assertNotIn(words, html)

    def test_a_signed_out_visitor_is_sent_to_log_in(self):
        response = self.client.get(reverse('deals:stats'))
        self.assertRedirects(response, f"{reverse('account_login')}?next={reverse('deals:stats')}")

    def test_a_shop_owner_is_refused(self):
        self.client.force_login(self.cafe_owner)
        self.assertEqual(self.client.get(reverse('deals:stats')).status_code, 403)

    def test_an_admin_sees_the_page(self):
        admin = make_user('boss')
        admin.is_staff = True
        admin.save()
        self.client.force_login(admin)
        self.assertContains(self.client.get(reverse('deals:stats')), 'Shopmates in numbers')

    def test_nobody_else_is_offered_a_stats_link(self):
        self.client.force_login(make_user('newcomer'))
        self.assertNotIn(f'href="{reverse("deals:stats")}"', self.client.get(reverse('home')).content.decode())


class StatsApiAdminOnlyTests(DealTestCase):
    def test_the_totals_api_is_for_the_admin_only(self):
        url = reverse('deals:api_stats')
        self.assertEqual(self.client.get(url).status_code, 401)
        self.client.force_login(self.cafe_owner)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(make_admin())
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn('totals', response.json())
        self.assertNotIn('Access-Control-Allow-Origin', response)
