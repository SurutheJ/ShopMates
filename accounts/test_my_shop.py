"""
My shop: only controls that work, what affects matches and what is missing, a grouped edit form,
staff in the Team tab, the owner's public page and their own results.
"""
import re

from django.urls import reverse

from accounts.models import Shop, ShopMembership
from deals import services
from deals.tests.helpers import DealTestCase, make_shop, make_terms, make_user

UNBUILT = ('Pitch and tags', 'pitch and tags', 'AI usage', 'Email me about proposals', 'Remind me before deals end',
           'Terms and Privacy', 'Download my data', 'Delete account', 'coming soon.')


class MyShopCase(DealTestCase):
    def setUp(self):
        super().setUp()
        self.complete(self.cafe)
        self.client.force_login(self.cafe_owner)
        self.url = reverse('accounts:shop_edit')

    def complete(self, shop, **change):
        values = {'latitude': 40.11, 'longitude': -88.23, 'hours': 'Mon-Fri 7am-6pm', 'margin_pct': 60,
                  'description': 'Coffee and light food for students and study groups.', **change}
        for field, value in values.items():
            setattr(shop, field, value)
        shop.save()

    def html(self, **params):
        return self.client.get(self.url, params).content.decode()

    def pane(self, html, letter):
        """The contents of one tab's pane, without the edit sheet."""
        start = html.index(f'data-pane="{letter}"')
        rest = html[start:html.index('id="sheet-edit"')]
        found = rest.find('data-pane="', 10)
        return rest if found < 0 else rest[:found]


class OnlyWorkingControlsTests(MyShopCase):
    def test_no_button_for_a_feature_that_does_not_exist(self):
        html = self.html()
        screen = html[html.index('<section'):html.index('</section>')]
        self.assertNotIn('data-soon', screen)
        for label in UNBUILT:
            self.assertNotIn(label, screen)

    def test_sign_up_no_longer_offers_terms_that_do_not_exist(self):
        self.client.logout()
        self.assertNotIn('Terms and Privacy', self.client.get(reverse('account_signup')).content.decode())

    def test_there_are_four_tabs_and_a_link_can_open_any_of_them(self):
        html = self.html()
        self.assertEqual(re.findall(r'<button role="tab"[^>]*>([^<]+)</button>', html),
                         ['Profile', 'Team', 'Deals', 'Account'])
        for tab, letter in (('profile', 'a'), ('team', 'b'), ('results', 'c'), ('account', 'd'), ('nonsense', 'a')):
            html = self.html(tab=tab)
            for other in 'abcd':
                hidden = re.search(rf'<div class="scroll" data-pane="{other}"( hidden)?>', html).group(1)
                self.assertEqual(hidden is None, other == letter, (tab, other))
            self.assertRegex(html, rf'<button role="tab" aria-selected="true" data-t="{letter}"')

    def test_account_has_the_totals_and_log_out(self):
        pane = self.pane(self.html(), 'd')
        self.assertIn('<h3>All of ShopMates</h3>', pane)
        self.assertIn(f'<form method="post" action="{reverse("account_logout")}"', pane)


class ProfileTests(MyShopCase):
    def test_shows_the_description_and_margin_that_affect_matches_and_deals(self):
        pane = self.pane(self.html(), 'a')
        self.assertIn('Coffee and light food for students and study groups.', pane)
        self.assertRegex(pane, r'<dt>Profit margin</dt><dd>60%</dd>')
        self.assertNotIn('Improve your matches', pane)

    def test_lists_what_is_missing_or_too_thin(self):
        self.complete(self.cafe, latitude=None, longitude=None, hours='', margin_pct=None,
                      description='multi cuisine restaurant')
        pane = self.pane(self.html(), 'a')
        self.assertIn('<h3>Improve your matches</h3>', pane)
        for tip in ('Choose your address from the list', 'Add your opening hours',
                    'Say who visits you. &quot;multi cuisine restaurant&quot; is very short', 'Add your profit margin'):
            self.assertIn(tip, pane)
        self.assertRegex(pane, r'<dt>Profit margin</dt><dd>Not set \(50% assumed\)</dd>')

    def test_an_empty_description_and_unreadable_hours_are_named(self):
        self.complete(self.cafe, description='', hours='Call ahead')
        pane = self.pane(self.html(), 'a')
        self.assertIn('Describe your shop and who visits you', pane)
        self.assertIn('Add your opening hours', pane)
        self.assertNotIn('very short', pane)
        self.assertNotIn('profit margin.', pane)

    def test_links_to_the_page_neighbors_see_which_leads_back_here(self):
        self.assertIn(f'<a class="row" href="{self.cafe.get_absolute_url()}">', self.pane(self.html(), 'a'))
        own = self.client.get(self.cafe.get_absolute_url()).content.decode()
        self.assertRegex(own, r'<a class="btn back" href="%s">' % self.url)
        theirs = self.client.get(self.books.get_absolute_url()).content.decode()
        self.assertRegex(theirs, r'<a class="btn back" href="%s">' % reverse('accounts:discover'))

    def test_staff_looking_at_their_own_shop_go_back_to_discover(self):
        staff = make_user('own_staff')
        ShopMembership.objects.create(user=staff, shop=self.cafe, role=ShopMembership.Role.STAFF)
        self.client.force_login(staff)                              # staff can not open My shop
        own = self.client.get(self.cafe.get_absolute_url()).content.decode()
        self.assertRegex(own, r'<a class="btn back" href="%s">' % reverse('accounts:discover'))

    def test_a_refused_save_still_shows_what_is_saved(self):
        response = self.client.post(self.url, {'name': '', 'category': 'cafe', 'address': 'Elsewhere', 'city': 'x',
                                               'description': '', 'typical_order_value': '9'})
        pane = self.pane(response.content.decode(), 'a')
        self.assertIn('Coffee and light food for students and study groups.', pane)
        self.assertNotIn('Elsewhere', pane)
        self.assertNotIn('Improve your matches', pane)


class EditFormTests(MyShopCase):
    def forms(self):
        yield self.html()[self.html().index('id="sheet-edit"'):]
        self.client.force_login(make_user('setting_up'))
        yield self.client.get(reverse('accounts:shop_create')).content.decode()

    def test_the_form_is_grouped_and_labelled_in_plain_words(self):
        for html in self.forms():
            order = [html.index(text) for text in (
                '<h3 class="form-group">Basics</h3>', 'name="name"', 'name="address"',
                '<h3 class="form-group">Hours</h3>', 'name="time_zone"',
                '<h3 class="form-group">Matching and fairness</h3>', 'name="description"',
                'name="typical_order_value"', 'name="margin_pct"')]
            self.assertEqual(order, sorted(order))
            self.assertRegex(html, r'<textarea name="description"[^>]*rows="3"')
            self.assertIn('>Profit margin (%)</label>', html)
            self.assertIn('>Typical order value ($)</label>', html)
            self.assertNotIn('Margin pct', html)

    def test_help_text_is_styled_small(self):
        from django.conf import settings
        css = (settings.BASE_DIR / 'static/css/app.css').read_text()
        self.assertRegex(css, r'\.field \.help\{font-size:var\(--fs-xs\);color:var\(--muted\)')


class TeamTabTests(MyShopCase):
    def add(self, who):
        return self.client.post(reverse('accounts:shop_staff'), {'identifier': who})

    def team_url(self):
        return self.url + '?tab=team'

    def test_staff_are_added_and_removed_inside_the_tab(self):
        make_user('helper')
        pane = self.pane(self.html(), 'b')
        self.assertIn(f'<form method="post" id="staff-form" action="{reverse("accounts:shop_staff")}"', pane)
        self.assertIn('name="identifier"', pane)
        self.assertRegex(pane, r'<button class="btn block" type="submit">Add staff</button>')
        self.assertNotIn('Manage staff', pane)
        self.assertEqual(pane.count('Remove</button>'), 0)
        self.assertRedirects(self.add('helper'), self.team_url())
        membership = ShopMembership.objects.get(user__username='helper')
        pane = self.pane(self.html(), 'b')
        self.assertEqual(pane.count('Remove</button>'), 1)
        remove = reverse('accounts:shop_staff_remove', args=[membership.pk])
        self.assertIn(f'action="{remove}"', pane)
        self.assertRedirects(self.client.post(remove), self.team_url())
        self.assertFalse(ShopMembership.objects.filter(pk=membership.pk).exists())

    def test_a_refused_name_is_explained_with_the_team_tab_open(self):
        html = self.add('nobody').content.decode()
        self.assertRegex(html, r'<div class="scroll" data-pane="b">')
        self.assertIn('No account found', self.pane(html, 'b'))
        self.assertNotIn('sheet-backdrop open', html)

    def test_the_old_staff_page_leads_to_the_tab(self):
        self.assertRedirects(self.client.get(reverse('accounts:shop_staff')), self.team_url())

    def test_a_shop_waiting_for_approval_cannot_add_staff_yet(self):
        self.cafe.status = Shop.Status.PENDING
        self.cafe.save()
        pane = self.pane(self.html(), 'b')
        self.assertNotIn('name="identifier"', pane)
        self.assertIn('once your shop is approved', pane)


class ResultsTabTests(MyShopCase):
    def tiles(self, html):
        return {label: value for value, label in
                re.findall(r'<div class="stat[^"]*"><b>(\d+)</b><span>([^<]+)</span>', self.pane(html, 'c'))}

    def test_nothing_yet_says_where_to_start(self):
        html = self.html()
        self.assertEqual(self.tiles(html), {'running deals': '0', 'customers sent': '0', 'customers received': '0'})
        self.assertIn(f'href="{reverse("accounts:discover")}"', self.pane(html, 'c'))

    def test_shows_my_own_customers_in_total_and_per_deal(self):
        deal = self.active_deal()
        for _ in range(2):
            self.redeem_once(deal, self.cafe, self.books_owner)      # I sent them, honored by my partner
        self.redeem_once(deal, self.books, self.cafe_owner)          # sent to me
        html = self.html()
        self.assertEqual(self.tiles(html), {'running deals': '1', 'customers sent': '2', 'customers received': '1'})
        pane = self.pane(html, 'c')
        self.assertIn(f'<a class="row" href="{deal.get_absolute_url()}">', pane)
        self.assertIn('<h3>Pageturner</h3>', pane)
        self.assertIn('Sent 2 &middot; received 1', pane)

    def test_counts_waiting_deals_but_never_a_neighbors_unsent_draft(self):
        services.create_draft(self.books, self.cafe, self.books_owner, make_terms(), send=False)
        other = make_shop('Other Co', make_user('other_owner'))
        services.create_draft(self.cafe, other, self.cafe_owner, make_terms(), send=True)
        pane = self.pane(self.html(), 'c')
        self.assertIn('1 waiting for an answer', pane)
        self.assertNotIn('Pageturner', pane)
