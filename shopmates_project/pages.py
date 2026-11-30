"""Public information pages: Terms and Conditions, and one worked example of a deal."""
from decimal import Decimal

from django.shortcuts import render

from deals.fairness import fairness


def terms(request):
    return render(request, 'terms.html')


def _example_shop(name, ticket, margin):
    return {'name': name, 'ticket': Decimal(ticket), 'margin_pct': Decimal(margin),
            'discount_percent': Decimal(10), 'cap': 50}


def demo(request):
    """Two made-up shops. The figures come from the same calculator owners use; nothing is read or saved."""
    result = fairness(_example_shop('Example Cafe', 6, 65), _example_shop('Example Bookstore', 24, 35), months=2)
    apart = round(result['imbalance'] * 100)
    return render(request, 'demo.html', {'result': result, 'apart': apart})
