"""The Terms and Conditions page, the demo video, and smooth scrolling."""
import re

from django.conf import settings
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from accounts.test_public_screens import PortedScreenMixin
from deals.tests.helpers import DealTestCase, make_shop, make_user


class TermsPageTests(PortedScreenMixin, TestCase):
    def sign_in_owner(self):
        owner = make_user('owner')
        make_shop('Cafe', owner)
        self.client.force_login(owner)

    def test_terms_need_a_signed_in_user(self):
        response = self.client.get('/terms/')
        self.assertRedirects(response, f"{reverse('account_login')}?next=/terms/")

    def test_terms_carry_no_class_project_or_lawyer_note(self):
        self.sign_in_owner()
        html = self.page('/terms/')
        self.assert_ported(html)
        self.assertIn('<h1>Terms and Conditions</h1>', html)
        for words in ('class project', 'INFO 490', 'lawyer'):
            self.assertNotIn(words, html)

    def test_terms_name_every_outside_service_that_receives_data(self):
        self.sign_in_owner()
        html = self.page('/terms/')
        for service in ('Gemini', 'Photon', 'Nominatim', 'Geoapify', 'OpenStreetMap', 'Google', 'Render'):
            self.assertIn(service, html)

    def test_the_only_link_is_on_the_my_shop_account_tab(self):
        self.assertNotIn('/terms/', self.page(reverse('home')))
        self.sign_in_owner()
        html = self.page(reverse('accounts:shop_edit') + '?tab=account')
        self.assertIn('href="/terms/"', html)

    def test_sign_up_asks_for_no_consent(self):
        html = self.page(reverse('account_signup'))
        self.assertNotIn('Terms', html)
        self.assertNotIn('type="checkbox"', html)


class DemoVideoTests(PortedScreenMixin, TestCase):
    def test_the_landing_page_plays_the_video_by_itself_and_on_a_loop(self):
        html = self.page(reverse('home'))
        self.assert_ported(html)
        video = re.search(r'<video[^>]*>', html).group()
        for attribute in ('autoplay', 'muted', 'loop', 'playsinline', 'controls'):
            self.assertIn(attribute, video)
        self.assertIn('video/shopmates', html)
        self.assertTrue((settings.BASE_DIR / 'static' / 'video' / 'shopmates.mp4').is_file())

    def test_small_screens_get_a_button_that_opens_the_video(self):
        html = self.page(reverse('home'))
        self.assertIn('popovertarget="watch"', html)
        self.assertIn('id="watch" popover', html)

    def test_someone_without_a_shop_can_watch_it_too(self):
        self.client.force_login(make_user('newcomer'))
        self.assertIn('popovertarget="watch"', self.page(reverse('home')))

    def test_the_worked_example_page_is_gone(self):
        self.assertEqual(self.client.get('/demo/').status_code, 404)


class SmoothScrollTests(TestCase):
    def test_the_scroll_region_is_smooth_only_for_people_who_allow_motion(self):
        css = (settings.BASE_DIR / 'static' / 'css' / 'app.css').read_text()
        self.assertIn('@media (prefers-reduced-motion:no-preference){.scroll{scroll-behavior:smooth}}', css)


class NoRepeatedAccountButtonsTests(TestCase):
    """The landing, sign-up and log-in pages have their own buttons, so the top bar does not repeat them."""

    def top_bar(self, url):
        return re.search(r'<header class="topbar">(.*?)</header>', self.client.get(url).content.decode(), re.S).group(1)

    def test_top_bar_has_no_log_in_or_sign_up_there(self):
        for url in (reverse('home'), reverse('account_signup'), reverse('account_login')):
            top = self.top_bar(url)
            self.assertNotIn(f'href="{reverse("account_login")}"', top, url)
            self.assertNotIn(f'href="{reverse("account_signup")}"', top, url)

    def test_the_landing_button_is_short_enough_for_one_line(self):
        html = self.client.get(reverse('home')).content.decode()
        self.assertIn(f'<a class="btn" href="{reverse("account_signup")}">Sign up</a>', html)


class AuthFormSpacingTests(TestCase):
    def test_fields_on_sign_up_and_log_in_are_spaced_apart(self):
        css = (settings.BASE_DIR / 'static' / 'css' / 'app.css').read_text()
        self.assertIn('#signup-form,#login-form{display:flex;flex-direction:column;gap:var(--s-3)}', css)


class NarrowTopBarTests(TestCase):
    def test_a_narrow_phone_drops_the_wordmark_when_the_top_bar_has_buttons(self):
        css = (settings.BASE_DIR / 'static' / 'css' / 'app.css').read_text()
        self.assertIn('@media (max-width:389px){.topbar:has(.btn) .wordmark{display:none}}', css)


class TermsBackButtonTests(DealTestCase):
    def test_an_owner_goes_back_to_the_account_tab(self):
        self.client.force_login(self.cafe_owner)
        self.assertContains(self.client.get(reverse('terms')),
                            f'<a class="btn ghost block" href="{reverse("accounts:shop_edit")}?tab=account">Back to My shop</a>')

    def test_someone_without_a_shop_goes_back_home(self):
        self.client.force_login(make_user('no_shop'))
        self.assertContains(self.client.get(reverse('terms')), f'<a class="btn ghost block" href="{reverse("home")}">Back</a>')


class NarrowPhoneWrapTests(TestCase):
    def test_tabs_and_the_discover_title_stay_on_one_line_on_a_narrow_phone(self):
        css = (settings.BASE_DIR / 'static' / 'css' / 'app.css').read_text()
        self.assertIn('#s-discover h1{font-size:var(--fs-lg)}', css)
        self.assertIn('.seg button{white-space:nowrap;padding-inline:2px;font-size:var(--fs-sm)}', css)

    def test_the_four_inbox_tabs_stay_on_one_line_on_phones_and_in_the_wide_list_pane(self):
        # "Your turn · 1" wrapped its count onto a second line from 390 to 430 px (phones) and again from 1100 px up,
        # where the two-column Inbox gives the tabs a list pane only 420 px wide.
        css = (settings.BASE_DIR / 'static' / 'css' / 'app.css').read_text()
        self.assertIn('#s-inbox .seg button{white-space:nowrap;padding-inline:2px}', css)
        self.assertIn('@media (max-width:520px){#s-inbox .seg button{font-size:var(--fs-sm)}}', css)


class PageTransitionTests(SimpleTestCase):
    def test_pages_animate_into_each_other_only_when_motion_is_welcome(self):
        css = (settings.BASE_DIR / 'static' / 'css' / 'app.css').read_text()
        block = css.split('/* Page transitions')[-1]
        self.assertIn('@media (prefers-reduced-motion:no-preference)', block)
        self.assertIn('@view-transition{navigation:auto}', block)
