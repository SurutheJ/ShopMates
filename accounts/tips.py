"""What an owner could add or improve so that matches and estimates have more to go on. Shown on My shop."""

from ai.hours import parse_hours

SHORT_WORDS = 6      # a description with fewer words rarely says who the customers are


def profile_tips(shop):
    tips = []
    if shop.latitude is None or shop.longitude is None:
        tips.append('Choose your address from the list. Without a location you get no match scores.')
    if parse_hours(shop.hours) is None:
        tips.append('Add your opening hours. Time you are open together with a neighbor counts toward the score.')
    description = shop.description.strip()
    if not description:
        tips.append("Describe your shop and who visits you. It is compared with your neighbors' descriptions.")
    elif len(description.split()) < SHORT_WORDS:
        tips.append(f'Say who visits you. "{description}" is very short: mention your customers, '
                    f'such as students or families.')
    if shop.margin_pct is None:
        tips.append('Add your profit margin. The fairness estimate assumes 50% until you do.')
    return tips
