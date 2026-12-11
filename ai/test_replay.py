"""Saved AI replies (AI_REPLAY_HOURS): a repeated request shows the stored reply instead of calling the model."""
from django.core.cache import cache
from django.test import TestCase, override_settings

from accounts.models import Shop

from .client import AIError
from .services import answer_playbook, draft_deal

GOOD = {'offer_text': '10% off one purchase', 'discount_percent': 10, 'redemption_cap': 20,
        'suggested_duration_days': 30, 'message_to_neighbor': 'Want to team up?'}
BAD = {**GOOD, 'discount_percent': 90}


class FakeClient:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), 0

    def generate_json(self, prompt):
        self.calls += 1
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class ReplayTests(TestCase):
    def setUp(self):
        cache.clear()
        self.cafe = Shop.objects.create(name='Cafe', address='x')
        self.books = Shop.objects.create(name='Books', address='y', category='bookstore')

    @override_settings(AI_REPLAY_HOURS=24)
    def test_second_draft_reuses_the_saved_reply(self):
        client = FakeClient(GOOD)
        first = draft_deal(self.cafe, self.books, client=client)
        second = draft_deal(self.cafe, self.books, client=client)
        self.assertEqual(client.calls, 1)
        self.assertEqual(second, first)
        self.assertEqual(second['source'], 'ai')

    @override_settings(AI_REPLAY_HOURS=24)
    def test_rejected_and_failed_replies_are_not_saved(self):
        client = FakeClient(BAD, AIError('The AI is busy right now.'), GOOD)
        sources = [draft_deal(self.cafe, self.books, client=client)['source'] for _ in range(3)]
        self.assertEqual(sources, ['fallback', 'fallback', 'ai'])
        self.assertEqual(client.calls, 3)

    @override_settings(AI_REPLAY_HOURS=24)
    def test_playbook_saves_per_question(self):
        reply = {'answer': 'Keep it short.', 'used': []}
        client = FakeClient(reply, reply)
        for question in ('how do I pick a cap', 'how do I pick a cap', 'is our deal fair'):
            self.assertEqual(answer_playbook(question, client=client)['source'], 'ai')
        self.assertEqual(client.calls, 2)

    def test_off_by_default(self):
        client = FakeClient(GOOD, GOOD)
        draft_deal(self.cafe, self.books, client=client)
        draft_deal(self.cafe, self.books, client=client)
        self.assertEqual(client.calls, 2)
