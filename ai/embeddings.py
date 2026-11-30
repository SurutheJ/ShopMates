"""
Compare two shops' descriptions by meaning, for Deal Radar.

An embedding model turns a text into a list of numbers; texts that mean similar
things get lists pointing the same way. Each shop's "{category}. {description}"
is sent once, when it changes, and the numbers are stored on the shop, so a
Radar page makes no model call. The angle between two lists is computed here.

Without a key, or until a shop has its numbers, Radar compares words instead
(ai/radar.py).
"""

import hashlib
import math

from django.conf import settings

from accounts.models import Shop

from .client import AIError, default_client

KEEP = 768       # numbers kept per shop; the model's lists stay meaningful when shortened
BATCH = 50       # shops per request

# The model gives even unrelated shop descriptions a cosine near 0.5, so the useful range is
# stretched to 0..1. Set from 17 real descriptions on 2026-11-29 with gemini-embedding-001: the
# 136 pairs ran from 0.50 to 0.87 with a middle value of 0.63. Measure again for another model.
UNRELATED = 0.50
ALIKE = 0.80


def _text(shop):
    return f'{shop.get_category_display()}. {shop.description.strip()}'


def key_for(shop):
    """Changes when the model, category or description does, which retires the stored numbers."""
    return hashlib.sha256(f'{settings.AI_EMBEDDING_MODEL}\n{_text(shop)}'.encode()).hexdigest()


def vector_of(shop):
    """The stored numbers for the shop's present description, or None."""
    return shop.embedding if shop.embedding and shop.embedding_key == key_for(shop) else None


def waiting(shops):
    """The shops that have a description but no current numbers."""
    return [s for s in shops if s.description.strip() and vector_of(s) is None]


def refresh(shops, client='default'):
    """Fetch and store numbers for the waiting shops. Returns how many were saved; a failed call saves no more."""
    todo = waiting(shops)
    if client == 'default':
        client = default_client()
    if client is None:
        return 0
    saved = 0
    for start in range(0, len(todo), BATCH):
        batch = todo[start:start + BATCH]
        try:
            vectors = client.embed([_text(shop) for shop in batch])
        except AIError:
            break          # the client has logged why
        for shop, vector in zip(batch, vectors):
            shop.embedding = [round(x, 6) for x in vector[:KEEP]]
            shop.embedding_key = key_for(shop)
            Shop.objects.filter(pk=shop.pk).update(embedding=shop.embedding, embedding_key=shop.embedding_key)
            saved += 1
    return saved


def similarity(a, b):
    """0 (unrelated) to 1 (alike) from the two shops' stored numbers, or None when either has none."""
    va, vb = vector_of(a), vector_of(b)
    if va is None or vb is None or len(va) != len(vb):
        return None
    length = math.sqrt(sum(x * x for x in va)) * math.sqrt(sum(x * x for x in vb))
    if not length:
        return None
    cosine = sum(x * y for x, y in zip(va, vb)) / length
    return min(1.0, max(0.0, (cosine - UNRELATED) / (ALIKE - UNRELATED)))
