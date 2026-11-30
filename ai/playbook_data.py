"""
The Shopmates playbook: a short, hand-written guide to cross-promotion deal types.

The deal advice is our own domain knowledge, written by the team. The local
Champaign and Urbana passages state facts from a public source, named in `source`.
Kept small on purpose so retrieval stays fast on free hosting and every answer
can cite exactly which passage it came from. See ai/playbook.py for retrieval.

`tags` are shop categories the passage is most relevant to.
"""

PASSAGES = [
    {
        'id': 'reciprocal-discount',
        'title': 'Reciprocal discount',
        'tags': [],
        'text': (
            'Each shop gives customers sent by the other a percentage off one purchase. It is the '
            'simplest deal to explain and to verify with a receipt or code. It is fair when both '
            'shops have a similar typical spend. When spend differs a lot, the same percentage costs '
            'the cheaper shop far less, so add a redemption cap or use a smaller percentage at the '
            'higher-priced shop. Typical range is 10 to 15 percent for 30 days.'
        ),
    },
    {
        'id': 'purchase-triggered',
        'title': 'Purchase-triggered benefit',
        'tags': [],
        'text': (
            'A customer who buys at shop A receives a free small item or a bonus at shop B, such as '
            'a free cookie with a book purchase. The benefit costs the honoring shop only the item, '
            'not a percentage of the basket, which protects margins on expensive baskets. It works '
            'best when the free item is cheap to make and brings the customer through the door.'
        ),
    },
    {
        'id': 'bundled-experience',
        'title': 'Bundled experience',
        'tags': [],
        'text': (
            'Two shops package one outing at a fixed price: for example a class plus a smoothie, or '
            'dinner plus flowers. Bundles raise the average order for both shops but need more '
            'coordination on pricing and who keeps what. Run it as a short pilot weekend before '
            'committing to a longer deal.'
        ),
    },
    {
        'id': 'cafe-bookstore',
        'title': 'Cafe and bookstore pairing',
        'tags': ['cafe', 'bookstore'],
        'text': (
            'Cafes and bookstores share customers who stay a long time. A good deal is a drink '
            'discount with a book receipt and a book discount with a cafe receipt. Readers linger, '
            'so redemption rates are usually high and steady on weekends. Because books cost more '
            'than coffee, cap the bookstore discount lower or limit redemptions to keep costs even.'
        ),
    },
    {
        'id': 'bakery-flowers',
        'title': 'Bakery and flower shop pairing',
        'tags': ['bakery', 'flowers'],
        'text': (
            'Bakeries and flower shops both sell gifts for birthdays, anniversaries and holidays. '
            'Offer a cake or pastry discount with a flower purchase and the reverse. Demand peaks '
            'around holidays, so schedule the deal to cover them and raise the cap for that week. '
            'Flower orders are higher value, so a free pastry from the bakery balances a percentage '
            'off from the florist.'
        ),
    },
    {
        'id': 'cafe-fitness',
        'title': 'Cafe and fitness studio pairing',
        'tags': ['cafe', 'fitness'],
        'text': (
            'Studios send customers to a cafe right after class. A smoothie or coffee discount for '
            'members and a free class pass for cafe regulars both work. Class times drive demand, so '
            'the cafe sees bursts in the morning and early evening. Staff should know the class '
            'schedule so the line is ready.'
        ),
    },
    {
        'id': 'salon-retail',
        'title': 'Salon and boutique pairing',
        'tags': ['salon', 'retail'],
        'text': (
            'Salon visits leave customers with waiting time and an appearance-minded mood. Salons '
            'can hand a boutique discount card to customers and the boutique can hand out a salon '
            'trial offer. Appointments are high value, so keep the salon side to a fixed-amount '
            'credit rather than a large percentage.'
        ),
    },
    {
        'id': 'restaurant-flowers',
        'title': 'Restaurant and flower shop pairing',
        'tags': ['restaurant', 'flowers'],
        'text': (
            'Restaurants and florists meet at date nights and celebrations. A restaurant can offer a '
            'dessert or drink with a flower purchase, and the florist can discount a bouquet for '
            'diners. Promote it around Valentine\'s Day, Mother\'s Day and anniversaries.'
        ),
    },
    {
        'id': 'lopsided-deals',
        'title': 'Fixing a lopsided deal',
        'tags': [],
        'text': (
            'A deal is lopsided when one shop sends noticeably more customers than it receives, or '
            'one shop pays much more in discounts. Resentful deals quietly lapse. Fixes: raise the '
            'cap or discount for the shop that sends more, shorten the term, add a fixed-value '
            'perk from the shop that receives more, or promote the deal harder at the quieter shop. '
            'Review after at least a few redemptions, not after the first one.'
        ),
    },
    {
        'id': 'caps-and-dates',
        'title': 'Choosing caps and dates',
        'tags': [],
        'text': (
            'A redemption cap limits how much a deal can cost. Pick a cap the shop could afford if '
            'every code were used, for example fifty redemptions at ten percent. Thirty days is long '
            'enough to measure results and short enough to adjust. Start a deal on a Monday so staff '
            'have the whole week to learn it.'
        ),
    },
    {
        'id': 'staff-training',
        'title': 'Training staff to redeem codes',
        'tags': [],
        'text': (
            'Redemptions fail at the counter, not on screen. Show every staff member where the '
            'redeem page is, how to enter a code, and what to say when a code is expired or already '
            'used. Keep the printed QR code next to the register so customers see it. Staff confirm '
            'each code once; a second confirmation of the same code does nothing.'
        ),
    },
    {
        'id': 'measuring-fairness',
        'title': 'Measuring fairness',
        'tags': [],
        'text': (
            'Count customers sent and received by each shop and estimate the discount each shop paid '
            'as redemptions honored times the discount times typical spend. Equal counts do not mean '
            'equal cost when typical spend differs, so look at both. A gap of forty percent or more '
            'of total redemptions, with at least four redemptions, is a sign to renegotiate.'
        ),
    },
    {
        'id': 'seasonal-timing',
        'title': 'Seasonal timing',
        'tags': [],
        'text': (
            'Campus-area shops see surges at move-in, parents weekend, finals and graduation, and '
            'slow periods over breaks. Time a deal to cover a surge and cap it so a rush does not '
            'exhaust the budget. Avoid starting a deal the week before a long break.'
        ),
    },
    {
        'id': 'competing-categories',
        'title': 'Avoiding competitor pairings',
        'tags': ['cafe', 'bakery', 'restaurant'],
        'text': (
            'Two shops that sell the same thing, such as two cafes, compete for the same customer, '
            'so a referral deal mostly moves sales around instead of creating new ones. Prefer a '
            'neighbor in a different category whose customers would not otherwise visit you. If you '
            'do pair similar shops, differentiate the offer, for example pastries from one and '
            'coffee from the other.'
        ),
    },
    # Champaign and Urbana. Facts come from the named source; a sentence starting "Suggestion" is our own advice.
    {
        'id': 'area-campustown',
        'title': 'Campustown',
        'tags': ['campus', 'campustown', 'town', 'students', 'university'],
        'text': (
            'Campustown is the district centred along Green Street beside the University of Illinois, with high-rise apartments and a mix of places to eat and shop. Suggestion: plan around the student calendar, and keep an offer quick to use between classes.'
        ),
        'source': 'Champaign Center Partnership (champaigncenter.com/district/campustown), read 30 Nov 2026',
    },
    {
        'id': 'area-champaign-downtown',
        'title': 'Downtown and Midtown Champaign',
        'tags': ['downtown', 'midtown', 'champaign'],
        'text': (
            'Downtown Champaign has places to eat and drink, boutiques and parks. Midtown sits between Downtown and Campustown, especially along First Street. Suggestion: look for a partner within a short walk, so a customer can use the offer on the same visit.'
        ),
        'source': 'Champaign Center Partnership (champaigncenter.com), read 30 Nov 2026',
    },
    {
        'id': 'area-champaign-streets',
        'title': 'Where businesses cluster in Champaign',
        'tags': ['champaign', 'streets', 'businesses', 'cluster'],
        'text': (
            'Champaign streets with the most mapped shops, eating places and gyms: South Neil Street (about 110), North Neil Street (100), North Prospect Avenue (80), East Green Street (70) and West Springfield Avenue (45). The map is made by volunteers, so counts are a guide, not a full list.'
        ),
        'source': 'Street figures counted from OpenStreetMap data (c) OpenStreetMap contributors, 30 Nov 2026',
    },
    {
        'id': 'area-urbana',
        'title': 'Urbana',
        'tags': ['urbana', 'streets', 'businesses', 'cluster', 'market'],
        'text': (
            'Urbana streets with the most mapped shops, eating places and gyms: North Cunningham Avenue (about 50), East University Avenue, South Broadway Avenue, West University Avenue and West Main Street (about 20 each). Market at the Square runs Saturdays 7 a.m. to noon, from the first Saturday of May to the last Saturday of October, at Illinois and Vine Streets.'
        ),
        'source': 'City of Urbana (urbanail.gov/node/1576), read 30 Nov 2026; street figures counted from OpenStreetMap data (c) OpenStreetMap contributors, 30 Nov 2026',
    },
    {
        'id': 'calendar-winter-2026',
        'title': 'Student calendar: December 2026 and January 2027',
        'tags': ['calendar', 'december', 'january', 'exams', 'winter'],
        'text': (
            'University of Illinois fall final exams run December 11 to 17, 2026. The winter session from December 18 to January 15 follows, and spring instruction begins January 19, 2027. Suggestion: expect fewer students in town between those dates, and do not count on them for a new offer.'
        ),
        'source': 'University of Illinois Academic Senate, 2026-2027 academic calendar (senate.illinois.edu), read 30 Nov 2026',
    },
    {
        'id': 'calendar-spring-2027',
        'title': 'Student calendar: spring 2027',
        'tags': ['calendar', 'spring', 'break', 'commencement'],
        'text': (
            'Spring break starts March 13, 2027 at 1 p.m. and instruction resumes March 22. Instruction ends May 5, final exams run May 7 to 13, commencement is May 15 and the first summer session starts May 17. Suggestion: end student-focused offers before spring break or restart them after it.'
        ),
        'source': 'University of Illinois Academic Senate, 2026-2027 academic calendar (senate.illinois.edu), read 30 Nov 2026',
    },
]
