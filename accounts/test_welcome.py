"""The first page: visitors get the landing page, a signed-in person without a shop gets a welcome screen."""
import re

from django.urls import reverse

from deals.tests.helpers import DealTestCase, make_user


class WelcomeScreenTests(DealTestCase):
    def home(self, user=None):
        if user:
            self.client.force_login(user)
        return self.client.get(reverse('home'))

    def test_someone_without_a_shop_is_welcomed_by_name(self):
        html = self.home(make_user('newcomer')).content.decode()
        self.assertIn('<h1>Welcome, newcomer</h1>', html)
        self.assertIn(f'<a class="btn block" href="{reverse("accounts:shop_create")}">Set up your shop</a>', html)
        self.assertIn('Joining a shop as staff? Ask the owner to add your username.', html)
        self.assertRegex(html, rf'<a [^>]*href="{reverse("demo")}">See how a deal works</a>')

    def test_the_welcome_screen_does_not_repeat_the_sales_page(self):
        html = self.home(make_user('newcomer')).content.decode()
        self.assertNotIn('Neighboring shops promote each other.', html)
        self.assertNotIn('class="steps"', html)

    def test_they_can_log_out_from_it(self):
        html = self.home(make_user('newcomer')).content.decode()
        top = re.search(r'<header class="topbar">(.*?)</header>', html, re.S).group(1)
        self.assertIn(reverse('account_logout'), top)

    def test_visitors_still_get_the_landing_page(self):
        html = self.home().content.decode()
        self.assertIn('Neighboring shops promote each other.', html)
        self.assertIn('See a worked example', html)
        self.assertIn(reverse('account_signup'), html)
        self.assertNotIn('Welcome,', html)

    def test_someone_with_a_shop_still_goes_to_the_inbox(self):
        self.assertRedirects(self.home(self.cafe_owner), reverse('deals:inbox'))
