"""The rules behind the pros and cons on a shop page. No model call and no network."""
from django.test import SimpleTestCase

from accounts.models import Shop
from ai import embeddings, matching, radar


def shop(category='cafe', lat=40.1100, hours='Mon-Fri 7am-6pm', description='Coffee for students.', value=10, name='A'):
    return Shop(name=name, category=category, latitude=lat, longitude=-88.23 if lat is not None else None,
                hours=hours, description=description, typical_order_value=value)


def both(mine, theirs):
    return matching.pros_and_cons(mine, theirs, [theirs])


class ProsAndConsTests(SimpleTestCase):
    def test_a_good_pairing_is_all_pros(self):
        out = both(shop(description='Students and study groups, mostly students.'),
                   shop('bookstore', 40.1120, description='Study groups of students.', value=12, name='B'))
        self.assertEqual(out['pros'], [
            'Readers linger over coffee, and cafe guests browse books',
            '4 min walk, close enough for customers to visit both',
            'Open together 55 hours a week',
            'Both descriptions mention "students"',
            'Similar typical spend ($10 vs $12), so a shared discount costs you about the same'])
        self.assertEqual((out['cons'], out['by_meaning']), ([], False))

    def test_a_poor_pairing_is_listed_as_cons(self):
        out = both(shop(), shop('cafe', 40.1300, hours='Sat-Sun 7am-6pm', description='Late night desserts.', value=40))
        self.assertEqual(out['pros'], [])
        self.assertEqual(out['cons'], [
            'Same category, so you may compete for the same customers',
            '36 min walk, too far for most walk-in customers',
            'Never open at the same time',
            'Typical spend differs ($10 vs $40), so the same discount costs one of you more. Consider a lower cap'])

    def test_a_few_shared_hours_are_a_con(self):
        out = both(shop(), shop('bookstore', hours='Fri 12pm-10pm; Sat-Sun 10am-8pm'))
        self.assertIn('Open together only 6 hours a week', out['cons'])

    def test_neutral_and_competing_kinds_of_shop(self):
        self.assertIn('No strong natural pairing between these two kinds of shop',
                      both(shop(), shop('other'))['cons'])
        self.assertIn('Overlapping menus, so keep the offers different', both(shop(), shop('bakery'))['cons'])

    def test_every_pair_that_complements_or_competes_has_its_own_sentence(self):
        for mine in Shop.Category.values:
            for theirs in Shop.Category.values:
                out = both(shop(mine), shop(theirs))
                self.assertTrue(out['pros'] or out['cons'], (mine, theirs))

    def test_what_is_missing_says_who_can_add_it(self):
        bare = shop('bookstore', lat=None, hours='', description='', name='B')
        cons = both(shop(), bare)['cons']
        for text in ('They have not set a location yet', 'Their opening hours are not listed',
                     'They have not described their customers yet'):
            self.assertIn(text, cons)
        cons = both(shop(lat=None, hours='', description=''), shop('bookstore'))['cons']
        for text in ('Add your shop location to see the walking distance', 'Add your opening hours to compare them',
                     'Add a short description of your customers to compare them'):
            self.assertIn(text, cons)

    def test_comparing_by_meaning_is_said_to_be_ai(self):
        for cosine, side, text in ((embeddings.ALIKE, 'pros', 'Your shop descriptions are alike (compared by AI)'),
                                   (embeddings.UNRELATED, 'cons', 'Your shop descriptions have little in common (compared by AI)')):
            mine, theirs = shop(), shop('bookstore', description='Novels.')
            for s, vector in ((mine, [1.0, 0.0]), (theirs, [cosine, (1 - cosine ** 2) ** 0.5])):
                s.embedding, s.embedding_key = vector, embeddings.key_for(s)
            out = both(mine, theirs)
            self.assertIn(text, out[side])
            self.assertTrue(out['by_meaning'])

    def test_the_same_facts_feed_the_score(self):
        mine, theirs = shop(), shop('bookstore', 40.1120, name='B')
        facts = radar.compare(mine, theirs, radar.word_weights([mine, theirs]))
        self.assertEqual((facts['prior'], round(facts['together'] / 60), facts['hours']), (0.9, 55, 1.0))
