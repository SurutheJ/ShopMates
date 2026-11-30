"""The playbook's Champaign and Urbana passages: findable, sourced, and kept out of deal drafts."""
from itertools import product

from django.test import SimpleTestCase
from django.urls import reverse

from accounts.models import Shop
from ai import playbook
from ai.playbook_data import PASSAGES
from deals.tests.helpers import DealTestCase

LOCAL = [p for p in PASSAGES if p['id'].startswith(('area-', 'calendar-'))]

QUESTIONS = [
    ('What should a Campustown shop plan around?', 'area-campustown'),
    ('deals in campus town near Green Street', 'area-campustown'),
    ('where do shops cluster in Urbana', 'area-urbana'),
    ('Saturday market in Urbana', 'area-urbana'),
    ('finding a partner in downtown Champaign', 'area-champaign-downtown'),
    ('which streets in Champaign have the most businesses', 'area-champaign-streets'),
    ('when is spring break', 'calendar-spring-2027'),
    ('when are fall final exams in December', 'calendar-winter-2026'),
]


class LocalGuideTests(SimpleTestCase):
    def test_local_questions_find_their_passage_first(self):
        for question, expected in QUESTIONS:
            found = [p['id'] for p in playbook.search(question)]
            self.assertEqual(found[:1], [expected], question)

    def test_every_local_passage_names_its_source(self):
        self.assertEqual(len(LOCAL), 6)
        for passage in LOCAL:
            self.assertTrue(passage.get('source'), passage['id'])

    def test_drafting_a_deal_never_pulls_in_a_local_passage(self):
        local = {p['id'] for p in LOCAL}
        for a, b in product(Shop.Category.values, repeat=2):
            pair = (Shop(category=a), Shop(category=b))
            self.assertFalse(local & {p['id'] for p in playbook.passages_for_pair(*pair)}, (a, b))


class LocalGuidePageTests(DealTestCase):
    def test_the_playbook_page_shows_the_source(self):
        self.client.force_login(self.cafe_owner)
        response = self.client.get(reverse('deals:playbook'), {'q': 'when is spring break'})
        self.assertContains(response, 'Source: University of Illinois')
