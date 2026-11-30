"""
Fetch the numbers Deal Radar uses to compare shop descriptions by meaning, for every shop still
waiting. Saving a shop does this for that shop, so run this after seeding or for older shops.
It sends each waiting shop's category and description to the AI provider.
"""
from django.core.management.base import BaseCommand

from accounts.models import Shop
from ai import embeddings
from ai.client import default_client


class Command(BaseCommand):
    help = 'Compare shop descriptions by meaning: update every shop that is waiting.'

    def handle(self, *args, **options):
        if default_client() is None:
            self.stdout.write('AI is not configured (AI_API_KEY is empty). Radar compares words instead.')
            return
        shops = list(Shop.objects.all())
        saved = embeddings.refresh(shops)
        self.stdout.write(f'{saved} shop{"" if saved == 1 else "s"} updated, '
                          f'{len(embeddings.waiting(shops))} still waiting.')
