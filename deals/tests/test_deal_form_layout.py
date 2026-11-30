"""The send buttons are pinned in an action bar below the one scroll region (design rule 2), not at the end of a long form."""
import re

from django.urls import reverse

from accounts.models import ShopMembership

from .helpers import DealTestCase, make_user


class PinnedActionBarTests(DealTestCase):
    def bar(self, html):
        match = re.search(r'<div class="actionbar">(.*?)</div>', html, re.S)
        self.assertIsNotNone(match, 'no action bar')
        return match.group(1)

    def test_save_draft_and_send_are_both_pinned_in_the_bar(self):
        self.client.force_login(self.cafe_owner)
        html = self.client.get(reverse('deals:new', args=[self.books.pk])).content.decode()
        bar = self.bar(html)
        self.assertIn('form="deal-form" name="action" value="send"', bar)
        self.assertGreater(html.index('class="actionbar"'), html.index('</form>'))   # the bar is outside the form and its scroll panes
        self.assertIn('form="deal-form" name="action" value="save"', bar)
        # Save comes first, so pressing Enter in a field saves a draft and never sends.
        self.assertLess(bar.index('value="save"'), bar.index('value="send"'))

    def test_counter_button_is_in_the_action_bar(self):
        deal = self.proposed_deal()
        self.client.force_login(self.books_owner)
        html = self.client.get(reverse('deals:counter', args=[deal.pk])).content.decode()
        self.assertIn('Send counter<', self.bar(html))
        self.assertIn('form="deal-form"', self.bar(html))

    def test_page_still_has_one_visible_scroll_region_and_one_visible_h1(self):
        self.client.force_login(self.cafe_owner)
        html = self.client.get(reverse('deals:new', args=[self.books.pk])).content.decode()
        panes = re.split(r'(?=<div class="scroll")', html)[1:]
        visible = [p for p in panes if ' hidden' not in p[:p.index('>')]]
        self.assertEqual(len(visible), 1)
        self.assertEqual(len(re.findall(r'<h1[ >]', visible[0])), 1)

    def test_posting_the_form_with_the_bar_button_value_sends_the_proposal(self):
        from deals.models import Deal
        from .helpers import make_terms
        self.client.force_login(self.cafe_owner)
        data = {k: v for k, v in make_terms().items()}
        data['action'] = 'send'
        response = self.client.post(reverse('deals:new', args=[self.books.pk]), data)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Deal.objects.get().status, Deal.Status.PROPOSED)


class FieldLayoutTests(DealTestCase):
    """The deal forms follow the phone layout: the AI helper first, the whole offer visible, a real Back button."""

    def pages(self):
        deal = self.proposed_deal()
        self.client.force_login(self.cafe_owner)
        new = self.client.get(reverse('deals:new', args=[self.books.pk])).content.decode()
        self.client.force_login(self.books_owner)
        counter = self.client.get(reverse('deals:counter', args=[deal.pk])).content.decode()
        return new, counter

    def test_the_offer_box_is_tall_enough_for_the_default_text(self):
        new, counter = self.pages()
        for html in (new, counter):
            self.assertRegex(html, r'<textarea name="offer_text"[^>]*rows="3"')

    def test_draft_with_ai_comes_before_the_offer_field(self):
        new, counter = self.pages()
        self.assertLess(new.index('id="ai-draft"'), new.index('id="id_offer_text"'))
        self.assertNotIn('id="ai-draft"', counter)

    def test_draft_with_ai_is_a_full_width_button_with_a_status_line(self):
        new, _ = self.pages()
        self.assertRegex(new, r'<button[^>]*id="ai-draft"[^>]*class="[^"]*\bblock\b')
        self.assertIn('id="ai-status"', new)

    def test_back_is_a_design_back_button(self):
        new, counter = self.pages()
        for html in (new, counter):
            self.assertRegex(html, r'<a class="btn back" href="[^"]*">')

    def test_every_term_field_uses_the_design_input_class(self):
        new, counter = self.pages()
        for html in (new, counter):
            for name in ('offer_text', 'discount_percent', 'redemption_cap', 'start_date', 'end_date', 'terms'):
                self.assertRegex(html, r'<(input|textarea)[^>]*name="%s"[^>]*class="input"' % name)


class OneScreenProposalTests(DealTestCase):
    """New and edit proposals are one screen: no steps to page through before sending."""

    def new_html(self, **post):
        self.client.force_login(self.cafe_owner)
        url = reverse('deals:new', args=[self.books.pk])
        response = self.client.post(url, post) if post else self.client.get(url)
        return response.content.decode()

    def assert_one_screen(self, html):
        for gone in ('data-wizard', 'data-step', 'class="stepper"', 'data-next', 'data-prev', 'Who is it with'):
            self.assertNotIn(gone, html)
        self.assertEqual(len(re.findall(r'<div class="scroll"', html)), 1)
        form = html[html.index('<form method="post" id="deal-form">'):]
        form = form[:form.index('</form>')]
        for part in ('id="ai-draft"', 'name="offer_text"', 'name="discount_percent"', 'name="redemption_cap"',
                     'name="start_date"', 'name="end_date"', 'name="terms"', 'data-fairness=', 'name="message"'):
            self.assertIn(part, form)

    def test_everything_needed_to_send_is_on_one_screen(self):
        html = self.new_html()
        self.assert_one_screen(html)
        self.assertIn('<h1>Propose to Pageturner</h1>', html)

    def test_editing_a_draft_is_the_same_one_screen(self):
        self.new_html(**dict(self.terms(), action='save'))
        from deals.models import Deal
        html = self.client.get(reverse('deals:edit', args=[Deal.objects.get().pk])).content.decode()
        self.assert_one_screen(html)

    def terms(self, **change):
        from .helpers import make_terms
        return {**make_terms(), **change}

    def test_a_big_spend_gap_gets_a_warning_and_equal_spends_do_not(self):
        self.assertIn('class="callout warn"', self.new_html())
        self.books.typical_order_value = self.cafe.typical_order_value
        self.books.save()
        self.assertNotIn('class="callout warn"', self.new_html())

    def test_an_invalid_form_shows_the_error_and_keeps_what_was_typed(self):
        html = self.new_html(**self.terms(redemption_cap=0, offer_text='Ten off tea', action='send'))
        self.assert_one_screen(html)
        self.assertIn('class="err"', html)
        self.assertIn('Ten off tea', html)

    def test_counter_is_one_screen_with_a_diff_against_their_offer(self):
        deal = self.proposed_deal(discount_percent=15, redemption_cap=40)
        self.client.force_login(self.books_owner)
        html = self.client.get(reverse('deals:counter', args=[deal.pk])).content.decode()
        self.assertNotIn('data-wizard', html)
        self.assertIn('class="diff"', html)
        self.assertRegex(html, r'data-diff="id_discount_percent" data-orig="15"')
        self.assertRegex(html, r'data-diff="id_redemption_cap" data-orig="40"')
        self.assertIn('Counter Green Cafe', html)


class ProposeFromDiscoverTests(DealTestCase):
    """An opened Discover tile goes straight to the proposal, without the shop page in between."""

    def html(self, user):
        self.client.force_login(user)
        return self.client.get(reverse('accounts:discover')).content.decode()

    def link(self):
        return f'href="{reverse("deals:new", args=[self.books.pk])}"'

    def test_an_owner_can_propose_from_the_tile(self):
        html = self.html(self.cafe_owner)
        self.assertIn(self.link(), html)
        self.assertIn('View shop', html)

    def test_a_shop_waiting_for_approval_gets_no_propose_link(self):
        self.cafe.status = self.cafe.Status.PENDING
        self.cafe.save()
        self.assertNotIn(self.link(), self.html(self.cafe_owner))

    def test_staff_get_no_propose_link(self):
        staff = make_user('tile_staff')
        ShopMembership.objects.create(user=staff, shop=self.books, role=ShopMembership.Role.STAFF)
        self.assertNotIn(reverse('deals:new', args=[self.cafe.pk]), self.html(staff))
