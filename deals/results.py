"""One shop's own results, for the Deals and Account tabs on My shop. Never another pair of shops' numbers."""

from decimal import Decimal

from django.db.models import Count, Q

from . import services
from .fairness import CENT, per_redemption
from .models import Deal, Redemption

S = Deal.Status
STARTED = (S.ACCEPTED, S.ACTIVE, S.COMPLETED)
COUNTS = ('running', 'finished', 'received', 'sent')
MONEY = ('my_profit', 'their_profit', 'my_cost')
# What the chart can show: (key, title, (field, legend) for what comes to this shop, then for the partner)
CHARTS = (('customers', 'Customers', (('received', 'You received'), ('sent', 'You sent'))),
          ('profit', 'Estimated profit', (('my_profit', 'Yours'), ('their_profit', 'Theirs'))))


def _text(field, value):
    if field not in MONEY:
        return str(value)
    return f'{"-" if value < 0 else ""}${abs(value).quantize(CENT)}'


def _partners(shop, deals, sent, received):
    """Totals per partner for every deal that has started (or has customers), busiest partner first."""
    found = {}
    for deal in deals:
        out, back = sent.get(deal.pk, 0), received.get(deal.pk, 0)
        if deal.status not in STARTED and not (out or back):
            continue
        partner = deal.partner_of(shop)
        row = found.setdefault(partner.pk, {
            'shop': partner, 'coach': None, 'latest': None,
            **dict.fromkeys(COUNTS, 0), **dict.fromkeys(MONEY, Decimal('0'))})
        discount = deal.current_version.discount_percent
        my_discount, my_profit = per_redemption(shop, discount)
        row['running'] += deal.status in (S.ACCEPTED, S.ACTIVE)
        row['finished'] += deal.status == S.COMPLETED
        row['received'] += back
        row['sent'] += out
        row['my_profit'] += back * my_profit
        row['my_cost'] += back * my_discount
        row['their_profit'] += out * per_redemption(partner, discount)[1]
        if row['latest'] is None or deal.pk > row['latest'].pk:
            row['latest'] = deal
        if deal.status in (S.ACTIVE, S.COMPLETED) and (row['coach'] is None or deal.pk > row['coach'].pk):
            row['coach'] = deal
    return sorted(found.values(), key=lambda r: (-(r['received'] + r['sent']), r['shop'].name.lower()))


def _chart(partners, series):
    """Bar positions as percentages of one shared scale, with room left of zero only if something is negative."""
    values = [row[field] for row in partners for field, _ in series]
    low, high = min([0, *values]), max([0, *values])
    span = float(high - low) or 1.0

    def bar(row, field):
        value = row[field]
        return {'left': f'{(float(min(value, 0)) - float(low)) / span * 100:.2f}',
                'width': f'{abs(float(value)) / span * 100:.2f}', 'negative': value < 0, 'text': _text(field, value)}
    return {'zero': f'{-float(low) / span * 100:.2f}',
            'legend': [label for _, label in series],
            'rows': [{'shop': row['shop'], 'bars': [{**bar(row, field), 'label': label, 'series': 'ab'[i]}
                                                     for i, (field, label) in enumerate(series)]}
                     for row in partners]}


def shop_results(shop):
    """
    {'running', 'waiting', 'finished': numbers of deals; 'sent', 'received': customers;
    'rows': [{'deal', 'partner', 'sent', 'received'}] for deals that have started or are agreed}.
    "Sent" are customers this shop sent that its partner served; "received" the other way round.
    """
    deals = list(Deal.visible_to(shop).select_related('proposer', 'recipient', 'turn').prefetch_related('versions'))
    services.sync_all(deals)      # expire, start and finish deals that are due, as the inbox does
    counted = (Redemption.objects
               .filter(Q(voucher__referring_shop=shop) | Q(voucher__honoring_shop=shop))
               .values('voucher__deal', 'voucher__referring_shop').annotate(n=Count('id')))
    sent, received = {}, {}
    for row in counted:
        side = sent if row['voucher__referring_shop'] == shop.pk else received
        side[row['voucher__deal']] = row['n']
    rows = [{'deal': deal, 'partner': deal.partner_of(shop),
             'sent': sent.get(deal.pk, 0), 'received': received.get(deal.pk, 0)}
            for deal in deals if deal.status in (S.ACCEPTED, S.ACTIVE, S.COMPLETED)]
    partners = _partners(shop, deals, sent, received)
    total = {field: sum((row[field] for row in partners), Decimal('0') if field in MONEY else 0)
             for field in (*COUNTS, *MONEY)}
    for row in (total, *partners):
        row['text'] = {field: _text(field, row[field]) for field in MONEY}
    return {
        'partners': partners,
        'total': total,
        'charts': [{'key': key, 'title': title, **_chart(partners, series)} for key, title, series in CHARTS],
        'margin_assumed': bool(partners) and any(
            s.margin_pct is None for s in (shop, *(row['shop'] for row in partners))),
        'running': sum(deal.status in (S.ACCEPTED, S.ACTIVE) for deal in deals),
        'waiting': sum(deal.status in Deal.OPEN_NEGOTIATION for deal in deals),
        'finished': sum(deal.status == S.COMPLETED for deal in deals),
        'sent': sum(sent.values()),
        'received': sum(received.values()),
        'rows': rows,
    }
