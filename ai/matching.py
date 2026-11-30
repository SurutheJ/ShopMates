"""
Pros and cons of pairing two shops, listed on the shop page. Plain rules on the same facts as the
match score (ai/radar.py), plus the difference in typical spend, which the score does not count.
No model call: when both shops have embeddings, comparing customers uses those stored numbers.
"""

from .radar import MAX_WALK_MINUTES, compare, walk_minutes, word_weights

COMPLEMENT, COMPETE = 0.6, 0.4          # category values from this table up, or below it (ai/radar.py)
SHARED_HOURS = 0.5                      # of the shorter-open shop's hours
ALIKE, DIFFERENT = 0.5, 0.25            # customer similarity
SIMILAR_SPEND = 0.6                     # smaller typical spend divided by the larger

# One sentence for each pair of categories that complement or compete.
_PAIRS = {
    ('cafe', 'bookstore'): 'Readers linger over coffee, and cafe guests browse books',
    ('cafe', 'fitness'): 'Post-workout coffee is a natural second stop',
    ('cafe', 'retail'): 'Shoppers take coffee breaks between stores',
    ('cafe', 'salon'): 'Appointment waits and coffee go together',
    ('cafe', 'flowers'): 'Gift shoppers often grab a coffee',
    ('cafe', 'bakery'): 'Overlapping menus, so keep the offers different',
    ('cafe', 'restaurant'): 'Similar visit, so the audience overlaps',
    ('bakery', 'bookstore'): 'A treat and a browse make an easy afternoon',
    ('bakery', 'flowers'): 'Both sell gifts for the same occasions',
    ('bakery', 'salon'): 'Occasion-driven visits overlap',
    ('bookstore', 'retail'): 'Browsers visit both',
    ('bookstore', 'restaurant'): 'A meal and a browse make a quiet evening out',
    ('bookstore', 'flowers'): 'Books and flowers are both easy gifts',
    ('fitness', 'retail'): 'Customers shop for activewear and gear',
    ('fitness', 'salon'): 'Self-care customers overlap strongly',
    ('salon', 'retail'): 'Both draw appearance-minded shoppers',
    ('salon', 'restaurant'): 'Customers get ready, then go out to eat',
    ('salon', 'flowers'): 'Gifts and pampering share occasions',
    ('restaurant', 'retail'): 'Customers shop, then eat',
    ('restaurant', 'flowers'): 'Date nights and celebrations bring both kinds of customers',
    ('retail', 'flowers'): 'Both fit a gift shopping trip',
}
_PAIRS = {frozenset(pair): text for pair, text in _PAIRS.items()}


def pros_and_cons(mine, theirs, everyone):
    """
    {'pros': [text], 'cons': [text], 'by_meaning': bool} for `mine` pairing with `theirs`.
    `everyone` is the same list of other shops the score is computed against.
    """
    facts = compare(mine, theirs, word_weights([mine, *everyone]))
    pros, cons = [], []

    prior = facts['prior']
    if mine.category == theirs.category:
        cons.append('Same category, so you may compete for the same customers')
    elif prior >= COMPLEMENT or prior < COMPETE:
        (pros if prior >= COMPLEMENT else cons).append(_PAIRS[frozenset((mine.category, theirs.category))])
    else:
        cons.append('No strong natural pairing between these two kinds of shop')

    minutes = walk_minutes(mine, theirs)
    if minutes is None:
        cons.append('Add your shop location to see the walking distance' if mine.latitude is None
                    else 'They have not set a location yet')
    elif minutes < MAX_WALK_MINUTES:
        pros.append(f'{round(minutes)} min walk, close enough for customers to visit both')
    else:
        cons.append(f'{round(minutes)} min walk, too far for most walk-in customers')

    if facts['together'] is None:
        cons.append('Add your opening hours to compare them' if not facts['my_hours']
                    else 'Their opening hours are not listed')
    else:
        hours = round(facts['together'] / 60)
        if facts['hours'] >= SHARED_HOURS:
            pros.append(f'Open together {hours} hours a week')
        elif facts['together']:
            cons.append(f'Open together only {hours} hours a week')
        else:
            cons.append('Never open at the same time')

    similarity, by_meaning = facts['similarity'], facts['by_meaning']
    if similarity is None:
        cons.append('Add a short description of your customers to compare them' if not mine.description.strip()
                    else 'They have not described their customers yet')
    elif similarity > ALIKE:
        pros.append('Your shop descriptions are alike (compared by AI)' if by_meaning
                    else f'Both descriptions mention "{facts["word"]}"')
    elif similarity < DIFFERENT and by_meaning:      # word matching is too blunt to say descriptions differ
        cons.append('Your shop descriptions have little in common (compared by AI)')

    a, b = float(mine.typical_order_value), float(theirs.typical_order_value)
    if min(a, b) / max(a, b) >= SIMILAR_SPEND:
        pros.append(f'Similar typical spend (${a:.0f} vs ${b:.0f}), so a shared discount costs you about the same')
    else:
        cons.append(f'Typical spend differs (${a:.0f} vs ${b:.0f}), so the same discount costs one of you more. '
                    f'Consider a lower cap')
    return {'pros': pros, 'cons': cons, 'by_meaning': facts['by_meaning']}
