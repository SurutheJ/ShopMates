"""
Comparing shop descriptions by meaning (embeddings) for the match score, and the AI tag on the
deal coach button. No test here uses the network: the model client is always a fake.
"""
from io import StringIO
from unittest import mock

import requests
from django.core.cache import cache
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from accounts.models import Shop
from ai import embeddings
from ai.client import AIError, GeminiClient
from ai.radar import radar
from deals.tests.helpers import DealTestCase, make_shop, make_user

LAT, LON = 40.1100, -88.2300
DEFAULT_CLIENT = 'ai.client.GeminiClient.embed'


class FakeClient:
    def __init__(self, response=None, error=None, vectors=None):
        self.response, self.error, self.vectors = response, error, vectors
        self.prompts, self.embedded = [], []

    def generate_json(self, prompt):
        self.prompts.append(prompt)
        if self.error:
            raise self.error
        return self.response

    def embed(self, texts):
        self.embedded.append(list(texts))
        if self.error:
            raise self.error
        return [(self.vectors or {}).get(text, [1.0, 0.0]) for text in texts]


def with_vector(shop, vector):
    shop.embedding, shop.embedding_key = vector, embeddings.key_for(shop)
    return shop


class EmbedClientTests(SimpleTestCase):
    def client_(self):
        return GeminiClient('k', 'chat-model', 'https://example.test/v1/', 15, embedding_model='embed-model')

    def reply(self, data):
        response = mock.Mock()
        response.json.return_value = data
        return response

    def test_posts_the_texts_and_returns_a_vector_for_each_in_order(self):
        data = {'data': [{'index': 1, 'embedding': [0, 1]}, {'index': 0, 'embedding': [1, 0.5]}]}
        with mock.patch('ai.client.requests.post', return_value=self.reply(data)) as post:
            self.assertEqual(self.client_().embed(['one', 'two']), [[1.0, 0.5], [0.0, 1.0]])
        (url,), kwargs = post.call_args
        self.assertEqual(url, 'https://example.test/v1/embeddings')
        self.assertEqual(kwargs['json'], {'model': 'embed-model', 'input': ['one', 'two']})
        self.assertEqual(kwargs['headers']['Authorization'], 'Bearer k')
        self.assertEqual(kwargs['timeout'], 5)                      # a shop save waits for this

    def test_anything_unusable_is_an_ai_error(self):
        busy = self.reply({})
        busy.raise_for_status.side_effect = requests.HTTPError(response=mock.Mock(status_code=429))
        bad = [{'return_value': busy}, {'side_effect': requests.Timeout}]
        for data in ({}, {'data': 'x'}, {'data': [{'embedding': [1]}]}, {'data': [{'embedding': []}] * 2},
                     {'data': [{'embedding': ['a']}] * 2}, {'data': [{'embedding': [float('nan')]}] * 2},
                     {'data': [{'embedding': [0, 0]}] * 2}):
            bad.append({'return_value': self.reply(data)})
        for failure in bad:
            with mock.patch('ai.client.requests.post', **failure), self.assertLogs('ai', 'WARNING'):
                with self.assertRaises(AIError, msg=failure):
                    self.client_().embed(['one', 'two'])


class RefreshTests(TestCase):
    def setUp(self):
        self.cafe = make_shop('Green Cafe', category='cafe', description='Coffee for students.')
        self.quiet = make_shop('No Words', category='retail')

    def test_only_shops_with_a_new_description_are_sent_in_one_request(self):
        client = FakeClient(vectors={'Cafe. Coffee for students.': [0.123456789, 1.0]})
        self.assertEqual(embeddings.refresh([self.cafe, self.quiet], client=client), 1)
        self.assertEqual(client.embedded, [['Cafe. Coffee for students.']])
        stored = Shop.objects.get(pk=self.cafe.pk)
        self.assertEqual(embeddings.vector_of(stored), [0.123457, 1.0])
        self.assertEqual(embeddings.refresh([stored], client=client), 0)
        self.assertEqual(len(client.embedded), 1)

    def test_a_changed_description_category_or_model_makes_the_old_vector_unused(self):
        embeddings.refresh([self.cafe], client=FakeClient())
        for change in ({'description': 'Tea for retirees.'}, {'category': 'bakery'}):
            shop = Shop.objects.get(pk=self.cafe.pk)
            self.assertIsNotNone(embeddings.vector_of(shop))
            for field, value in change.items():
                setattr(shop, field, value)
            self.assertIsNone(embeddings.vector_of(shop), change)
        with override_settings(AI_EMBEDDING_MODEL='another-model'):
            self.assertIsNone(embeddings.vector_of(Shop.objects.get(pk=self.cafe.pk)))

    def test_a_long_vector_is_shortened(self):
        client = FakeClient(vectors={'Cafe. Coffee for students.': [0.5] * 3072})
        embeddings.refresh([self.cafe], client=client)
        self.assertEqual(len(Shop.objects.get(pk=self.cafe.pk).embedding), 768)

    def test_many_shops_go_in_batches(self):
        shops = [make_shop(f'S{n}', description=f'Shop number {n}.') for n in range(60)]
        client = FakeClient()
        self.assertEqual(embeddings.refresh(shops, client=client), 60)
        self.assertEqual([len(batch) for batch in client.embedded], [50, 10])

    @override_settings(AI_API_KEY='')
    def test_without_a_key_or_when_the_call_fails_nothing_changes(self):
        self.assertEqual(embeddings.refresh([self.cafe]), 0)
        self.assertEqual(embeddings.refresh([self.cafe], client=FakeClient(error=AIError('busy'))), 0)
        self.assertIsNone(Shop.objects.get(pk=self.cafe.pk).embedding)

    @override_settings(AI_API_KEY='')
    def test_the_command_says_when_ai_is_not_set_up(self):
        out = StringIO()
        call_command('embed_shops', stdout=out)
        self.assertIn('AI is not configured', out.getvalue())

    @override_settings(AI_API_KEY='test-key')
    def test_the_command_updates_waiting_shops_and_reports_failures(self):
        with mock.patch(DEFAULT_CLIENT, side_effect=AIError('The AI is busy right now.')):
            out = StringIO()
            call_command('embed_shops', stdout=out)
        self.assertIn('0 shops updated, 1 still waiting', out.getvalue())
        with mock.patch(DEFAULT_CLIENT, return_value=[[1.0, 0.0]]):
            out = StringIO()
            call_command('embed_shops', stdout=out)
        self.assertIn('1 shop updated, 0 still waiting', out.getvalue())


class SimilarityTests(SimpleTestCase):
    def shop(self, vector, name='A', description='words'):
        return with_vector(Shop(name=name, category='cafe', description=description), vector)

    def at(self, cosine):
        """Two shops whose vectors have this cosine."""
        return self.shop([1.0, 0.0]), self.shop([cosine, (1 - cosine ** 2) ** 0.5])

    def test_the_usable_range_of_cosines_is_stretched_to_0_to_1(self):
        middle = (embeddings.UNRELATED + embeddings.ALIKE) / 2
        for cosine, expected in ((embeddings.UNRELATED - 0.1, 0.0), (embeddings.UNRELATED, 0.0), (middle, 0.5),
                                 (embeddings.ALIKE, 1.0), (1.0, 1.0)):
            self.assertAlmostEqual(embeddings.similarity(*self.at(cosine)), expected, places=4, msg=cosine)

    def test_none_unless_both_have_a_current_vector_of_the_same_length(self):
        a = self.shop([1.0, 0.0])
        self.assertIsNone(embeddings.similarity(a, Shop(name='B', category='cafe', description='words')))
        self.assertIsNone(embeddings.similarity(a, self.shop([1.0, 0.0, 0.0])))
        stale = self.shop([1.0, 0.0])
        stale.description = 'other words'
        self.assertIsNone(embeddings.similarity(a, stale))


class RadarByMeaningTests(SimpleTestCase):
    def pair(self, cosine, their_words='Novels and a reading corner.'):
        mine = Shop(name='Green Cafe', category='cafe', latitude=LAT, longitude=LON, description='A quiet study spot.')
        other = Shop(name='Pageturner', category='bookstore', latitude=40.1120, longitude=LON, description=their_words)
        with_vector(mine, [1.0, 0.0])
        with_vector(other, [cosine, (1 - cosine ** 2) ** 0.5])
        return mine, other

    def test_alike_by_meaning_raises_the_score_even_with_no_shared_word(self):
        # similarity 1.0: fit = 0.90, score = 40.5 + 20.965 + 12.5 = 73.97 -> 74 (54 by shared words alone)
        mine, other = self.pair(embeddings.ALIKE)
        (r,) = radar(mine, [other], 1000)
        self.assertEqual(r['score'], 74)
        self.assertTrue(r['by_meaning'])
        self.assertEqual(r['reason'], '4 min walk, cafe + books are complementary, similar customers')

    def test_unrelated_by_meaning_adds_no_clause(self):
        mine, other = self.pair(embeddings.UNRELATED)
        (r,) = radar(mine, [other], 1000)
        self.assertEqual(r['score'], 54)           # fit 0.45
        self.assertTrue(r['by_meaning'])
        self.assertNotIn('similar customers', r['reason'])

    def test_without_vectors_words_are_compared_as_before(self):
        mine, other = self.pair(1.0)
        other.embedding = None
        (r,) = radar(mine, [other], 1000)
        self.assertEqual((r['score'], r['by_meaning']), (54, False))


@override_settings(AI_API_KEY='test-key')
class ShopSaveEmbedsTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = make_user('newowner')
        self.client.force_login(self.user)
        self.data = {'name': 'Fruit Bar', 'category': 'cafe', 'address': '1 Green Street', 'city': 'Champaign',
                     'time_zone': 'America/Chicago', 'hours': '', 'typical_order_value': '9',
                     'latitude': '40.1103', 'longitude': '-88.229', 'description': 'Fruit cups for students.'}

    def test_saving_a_description_embeds_it_once(self):
        with mock.patch(DEFAULT_CLIENT, return_value=[[1.0, 0.0]]) as embed:
            self.client.post(reverse('accounts:shop_create'), self.data)
            self.client.post(reverse('accounts:shop_edit'), {**self.data, 'name': 'Fruit Bar 2'})
        embed.assert_called_once_with(['Cafe. Fruit cups for students.'])
        self.assertIsNotNone(embeddings.vector_of(Shop.objects.get()))

    def test_a_failed_call_does_not_stop_the_save(self):
        with mock.patch(DEFAULT_CLIENT, side_effect=AIError('busy')):
            response = self.client.post(reverse('accounts:shop_create'), self.data)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Shop.objects.get().description, 'Fruit cups for students.')

    @override_settings(AI_DRAFT_LIMIT_PER_HOUR=1)
    def test_repeated_edits_are_limited(self):
        with mock.patch(DEFAULT_CLIENT, return_value=[[1.0, 0.0]]) as embed:
            self.client.post(reverse('accounts:shop_create'), self.data)
            self.client.post(reverse('accounts:shop_edit'), {**self.data, 'description': 'Smoothies.'})
        self.assertEqual(embed.call_count, 1)
        self.assertEqual(Shop.objects.get().description, 'Smoothies.')


class CoachTagTests(DealTestCase):
    def test_the_deal_summary_coach_button_carries_an_ai_tag(self):
        deal = self.active_deal()
        self.client.force_login(self.cafe_owner)
        html = self.client.get(deal.get_absolute_url()).content.decode()
        self.assertIn('<a class="btn ghost block has-tag" href="%s">Deal summary coach <span class="badge ai">AI</span></a>'
                      % reverse('deals:summary', args=[deal.pk]), html)
