"""
My shop, Account tab: the app-wide totals shown in place, and a chart of the owner's own dealings by
partner (customers and estimated profit) with the figures for a chosen shop underneath.
"""
import re

from django.conf import settings
from django.urls import reverse

from deals import services
from deals.tests.helpers import DealTestCase, make_shop, make_terms, make_user


class AccountStatsCase(DealTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.cafe_owner)       # cafe: typical order $10; books: $20; no margins set

    def account(self):
        html = self.client.get(reverse('accounts:shop_edit'), {'tab': 'account'}).content.decode()
        return html[html.index('data-pane="d"'):html.index('id="sheet-edit"')]

    def trade(self, sent=2, received=1, **terms):
        deal = self.active_deal(**terms)
        for _ in range(sent):
            self.redeem_once(deal, self.cafe, self.books_owner)
        for _ in range(received):
            self.redeem_once(deal, self.books, self.cafe_owner)
        return deal

    def figures(self, html, partner):
        """{label: value} in the card for one partner ('all' for every shop together)."""
        card = re.search(rf'<div class="card" data-partner-card="{partner}"( hidden)?>(.*?)</dl>', html, re.S)
        return dict(re.findall(r'<dt>([^<]+)</dt><dd>([^<]+)</dd>', card.group(2)))

    def bars(self, html, metric):
        """[(partner name, first value, second value)] as the chart lists them."""
        chart = html[html.index(f'data-chart="{metric}"'):]
        chart = chart[:chart.index('<!-- end chart -->')]
        return [(name, a, b) for name, a, b in re.findall(
            r'<span class="who">([^<]+)</span>.*?<span class="val">([^<]+)</span>.*?<span class="val">([^<]+)</span>',
            chart, re.S)]


class AppWideTotalsTests(AccountStatsCase):
    def test_are_shown_in_the_tab_instead_of_on_another_page(self):
        self.trade()
        html = self.account()
        self.assertIn('<h3>All of ShopMates</h3>', html)
        tiles = dict((label, value) for value, label in
                     re.findall(r'<div class="stat[^"]*"><b>(\d+)</b><span>([^<]+)</span>', html))
        self.assertEqual((tiles['shops'], tiles['deals started'], tiles['redemptions']), ('2', '1', '3'))
        self.assertIn('so no single shop can be identified', html)
        self.assertNotIn('App-wide stats', html)
        self.assertNotRegex(html, r'<a class="row" href="%s"' % reverse('deals:stats'))
        self.assertIn(f'<form method="post" action="{reverse("account_logout")}"', html)

    def test_the_public_page_still_works_for_visitors(self):
        self.client.logout()
        response = self.client.get(reverse('deals:stats'))
        self.assertContains(response, 'Shopmates in numbers')
        self.assertContains(response, 'so no single shop can be identified')


class MyDealingsTests(AccountStatsCase):
    def test_customers_and_estimated_profit_by_partner(self):
        self.trade()
        html = self.account()
        self.assertEqual(self.bars(html, 'customers'), [('Pageturner', '1', '2')])       # to you, to them
        # Mine: 1 x (50% x $10 - 10% x $10) = $4.00. Theirs: 2 x (50% x $20 - 10% x $20) = $16.00.
        self.assertEqual(self.bars(html, 'profit'), [('Pageturner', '$4.00', '$16.00')])

    def test_figures_for_all_shops_and_for_the_chosen_one(self):
        deal = self.trade()
        html = self.account()
        expected = {'Customers you received': '1', 'Customers you sent': '2', 'Your estimated profit': '$4.00',
                    'Their estimated profit': '$16.00', 'Discounts you gave': '$1.00'}
        for partner in ('all', self.books.pk):
            self.assertLessEqual(expected.items(), self.figures(html, partner).items(), partner)
        self.assertEqual(self.figures(html, 'all')['Running deals'], '1')
        self.assertRegex(html, r'<div class="card" data-partner-card="all">')
        self.assertRegex(html, r'<div class="card" data-partner-card="%s" hidden>' % self.books.pk)
        self.assertIn(f'href="{reverse("deals:summary", args=[deal.pk])}">Deal summary coach', html)

    def test_my_own_margin_is_used_and_an_assumed_one_is_said(self):
        self.trade()
        self.assertIn('50% margin is assumed', self.account())
        for shop in (self.cafe, self.books):
            shop.margin_pct = 60
            shop.save()
        html = self.account()
        self.assertEqual(self.figures(html, 'all')['Your estimated profit'], '$5.00')
        self.assertNotIn('50% margin is assumed', html)

    def test_a_loss_is_shown_as_a_loss_and_bars_stay_inside_the_chart(self):
        self.cafe.margin_pct = 10
        self.cafe.save()
        self.trade(discount_percent=50)
        html = self.account()
        self.assertEqual(self.figures(html, 'all')['Your estimated profit'], '-$4.00')
        spans = re.findall(r'style="left:([\d.]+)%;width:([\d.]+)%"', html)
        self.assertTrue(spans)
        for left, width in spans:
            self.assertLessEqual(float(left) + float(width), 100.01)

    def test_choosing_works_by_chip_or_by_the_bar_row(self):
        self.trade()
        html = self.account()
        self.assertIn('<button class="chip" type="button" data-pick="all" aria-pressed="true">All shops</button>', html)
        self.assertIn(f'<button class="chip" type="button" data-pick="{self.books.pk}" aria-pressed="false">Pageturner</button>', html)
        self.assertEqual(len(re.findall(rf'<button class="bar-row" type="button" data-pick="{self.books.pk}"', html)), 2)
        self.assertIn('data-metric="customers" aria-pressed="true"', html)
        self.assertRegex(html, r'data-chart="profit" hidden')
        self.assertIn('<table class="tbl">', html)

    def test_only_my_own_dealings_appear(self):
        a, b = make_shop('Other One', make_user('other_one')), make_shop('Other Two', make_user('other_two'))
        a_owner = a.memberships.get().user
        deal = services.create_draft(a, b, a_owner, make_terms(), send=True)
        services.accept(deal, b.memberships.get().user)
        services.create_draft(self.cafe, a, self.cafe_owner, make_terms(), send=True)     # waiting: no figures yet
        html = self.account()
        self.assertNotIn('Other Two', html)
        self.assertNotIn('data-pick="%s"' % a.pk, html)
        self.assertIn('No customers to chart yet', html)
        self.assertEqual(self.figures(html, 'all')['Waiting for an answer'], '1')

    def test_the_script_and_the_two_series_colours_are_there(self):
        script = (settings.BASE_DIR / 'static/js/app.js').read_text()
        for hook in ('[data-pick]', '[data-metric]', 'data-partner-card'):
            self.assertIn(hook, script)
        css = (settings.BASE_DIR / 'static/css/app.css').read_text()
        self.assertIn('--series-a:#D9542F', css)
        self.assertIn('--series-b:#2563EB', css)
