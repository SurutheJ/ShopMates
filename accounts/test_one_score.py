"""One match score everywhere, lists ordered by it, and pros and cons only on the shop page."""
import re

from django.test import override_settings
from django.urls import reverse

from ai import osm
from deals.tests.helpers import DealTestCase, make_shop

LAT, LON = 40.1100, -88.2300
# Anything that argues for or against a pairing. None of it belongs on the Discover or Radar lists.
ARGUMENTS = ('are complementary', 'compete for', 'open together', 'Open together', 'both mention', 'Readers linger',
             'Readers + coffee', 'Similar spend', 'Spend gap', 'typical spend', 'Typical spend', 'similar customers',
             'audience:', 'hours unknown', 'Customers compared', 'Why this match', '>Pros<', '>Cons<')


@override_settings(RADAR_OSM_ENABLED=False)
class OneScoreTests(DealTestCase):
    def setUp(self):
        super().setUp()
        self.place(self.cafe, LAT, 'Mon-Fri 7am-6pm', 'Students and study groups, mostly students.')
        self.place(self.books, 40.1120, 'Mon-Sun 10am-7pm', 'Study groups of students.')
        self.rival = self.place(make_shop('Rival Cafe', category='cafe'), 40.1105, 'Mon-Fri 7am-6pm', 'Espresso bar.')
        self.yoga = self.place(make_shop('Yoga Room', category='fitness'), 40.1130, '', '')
        self.client.force_login(self.cafe_owner)

    def place(self, shop, lat, hours, description):
        shop.latitude, shop.longitude, shop.hours, shop.description = lat, LON, hours, description
        shop.save()
        return shop

    def listed(self, name, **params):
        """[(shop name, score)] in the order the page shows them."""
        html = self.client.get(reverse(name), params).content.decode()
        rows = re.findall(r'<h3>([^<]+)</h3>(.*?)(?=<h3>|\Z)', html, re.S)
        found = []
        for shop, rest in rows:
            score = re.search(r'(\d+) &middot; (?:Great|Good|Possible)</span>', rest)
            if score or shop in ('Pageturner', 'Rival Cafe', 'Yoga Room', 'No Address', 'Another Unplaced'):
                found.append((shop, int(score.group(1)) if score else None))
        return found

    def on_shop_page(self, shop):
        html = self.client.get(shop.get_absolute_url()).content.decode()
        found = re.search(r'<div class="stat"><b>(\d+)</b><span>match</span>', html)
        return int(found.group(1)) if found else None

    def test_discover_radar_and_the_shop_page_give_the_same_score(self):
        discover, radar = dict(self.listed('accounts:discover')), dict(self.listed('accounts:radar', radius='1000'))
        self.assertEqual(discover, radar)
        self.assertEqual(set(discover), {'Pageturner', 'Rival Cafe', 'Yoga Room'})
        for shop in (self.books, self.rival, self.yoga):
            self.assertEqual(self.on_shop_page(shop), discover[shop.name], shop.name)

    def test_searching_or_filtering_does_not_change_a_score(self):
        full = dict(self.listed('accounts:discover'))
        for params in ({'q': 'Page'}, {'category': 'bookstore'}):
            self.assertEqual(self.listed('accounts:discover', **params), [('Pageturner', full['Pageturner'])], params)
        self.assertEqual(self.listed('accounts:radar', category='bookstore'), [('Pageturner', full['Pageturner'])])

    def test_both_lists_put_the_highest_score_first(self):
        for name in ('accounts:discover', 'accounts:radar'):
            scores = [score for _, score in self.listed(name)]
            self.assertEqual(len(scores), 3, name)
            self.assertEqual(scores, sorted(scores, reverse=True), name)

    @override_settings(RADAR_OSM_ENABLED=True)
    def test_radar_orders_map_places_among_shopmates_shops_by_score(self):
        osm.save(self.cafe_owner, LAT, LON, 600, {'elements': [
            {'type': 'node', 'id': n, 'lat': lat, 'lon': LON, 'tags': {'name': f'Place {n}', 'shop': kind}}
            for n, lat, kind in ((1, 40.1101, 'books'), (2, 40.1140, 'florist'), (3, 40.1102, 'bakery'))]})
        listed = self.listed('accounts:radar')
        scores = [score for _, score in listed]
        self.assertEqual(len(scores), 6)
        self.assertEqual(scores, sorted(scores, reverse=True), listed)

    def test_shops_without_a_location_come_last_with_no_score(self):
        make_shop('No Address', category='bookstore')
        make_shop('Another Unplaced', category='bookstore')
        listed = self.listed('accounts:discover')
        self.assertEqual(listed[-2:], [('Another Unplaced', None), ('No Address', None)])
        self.assertTrue(all(score for _, score in listed[:-2]))

    def test_without_my_location_nobody_is_scored_and_discover_says_why(self):
        self.cafe.latitude = self.cafe.longitude = None
        self.cafe.save()
        html = self.client.get(reverse('accounts:discover')).content.decode()
        self.assertIn('Add your shop location in My shop to see match scores', html)
        self.assertEqual(self.listed('accounts:discover'),
                         [('Pageturner', None), ('Rival Cafe', None), ('Yoga Room', None)])
        self.assertIsNone(self.on_shop_page(self.books))

    def test_the_lists_show_no_pros_or_cons(self):
        for name in ('accounts:discover', 'accounts:radar'):
            html = self.client.get(reverse(name)).content.decode()
            body = html[html.index('<section'):html.index('</section>')]
            for words in ARGUMENTS:
                self.assertNotIn(words, body, (name, words))
        self.assertIn('4 min walk', self.client.get(reverse('accounts:radar')).content.decode())

    def test_the_shop_page_lists_pros_and_cons(self):
        html = self.client.get(self.books.get_absolute_url()).content.decode()
        card = html[html.index('<h3>Pros and cons</h3>'):]
        pros, cons = card.split('<h4>Cons</h4>')
        self.assertIn('<h4>Pros</h4>', pros)
        for text in ('Readers linger over coffee', '4 min walk', 'Open together 40 hours a week',
                     'Both descriptions mention &quot;students&quot;'):
            self.assertIn(text, pros)
        self.assertIn('Typical spend differs ($10 vs $20)', cons)
        self.assertIn('Typical spend is not part of the score', cons)
        self.assertNotIn('compared by AI', card)

    def test_your_own_shop_page_has_no_pros_and_cons(self):
        self.assertNotIn('Pros and cons', self.client.get(self.cafe.get_absolute_url()).content.decode())
