"""
The made-up shops used by `seed_demo` and `seed_showcase`.

The shops are fictional. Each address names a real Champaign or Urbana street with no house
number, so no demo shop sits at a real business or home, and says "(example)". Positions are
points on those streets from OpenStreetMap (c) its contributors, looked up on 2026-11-30.
Development and demos only.
"""

from typing import NamedTuple


class DemoShop(NamedTuple):
    username: str
    name: str
    category: str
    address: str
    city: str
    latitude: float
    longitude: float
    hours: str
    typical_order_value: int
    description: str

    def shop_fields(self):
        """Everything but the owner's username, as Shop model fields."""
        return {field: value for field, value in self._asdict().items() if field != 'username'}


# Both seed commands load these six.
CORE_SHOPS = [
    DemoShop('demo_cafe', 'Green Street Cafe', 'cafe', 'East Green Street (example)', 'Champaign', 40.110297, -88.230304,
             'Mon-Sun 7am-8pm', 9, 'Coffee and light food for students and study groups near campus.'),
    DemoShop('demo_books', 'Pageturner Books', 'bookstore', 'East Green Street (example)', 'Champaign', 40.110286, -88.231252,
             'Mon-Sat 10am-7pm', 24, 'New and used books for students, readers and families near campus.'),
    DemoShop('demo_bakery', 'Rise Bakery', 'bakery', 'North Walnut Street (example)', 'Champaign', 40.116598, -88.242544,
             'Tue-Sun 7am-3pm', 8, 'Bread, pastries and cakes for early commuters and weekend families downtown.'),
    DemoShop('demo_flowers', 'Petal and Stem', 'flowers', 'North Neil Street (example)', 'Champaign', 40.116824, -88.243526,
             'Mon-Sat 9am-6pm', 30, 'Fresh flowers and gifts for celebrations, dates and downtown office workers.'),
    DemoShop('demo_fit', 'Prairie Yoga', 'fitness', 'East Chester Street (example)', 'Champaign', 40.115983, -88.240436,
             'Daily 6am-9pm', 15, 'Small yoga classes for office workers and students who want to unwind.'),
    DemoShop('demo_coffee2', 'Daily Grind Coffee', 'cafe', 'East Chester Street (example)', 'Champaign', 40.115812, -88.239585,
             'Mon-Fri 6:30am-5pm', 7, 'Quick coffee for commuters and office workers on weekday mornings.'),
]

# Only the showcase loads these: more downtown, one more on Green Street and a West Urbana group.
MORE_SHOPS = [
    DemoShop('demo_salon', 'Studio Twelve Salon', 'salon', 'East University Avenue (example)', 'Champaign', 40.116315, -88.241702,
             'Tue-Sat 9am-7pm', 45, 'Haircuts and styling for professionals and students downtown.'),
    DemoShop('demo_resto', 'Prairie Table', 'restaurant', 'North Neil Street (example)', 'Champaign', 40.117462, -88.243538,
             'Daily 11am-10pm', 22, 'Casual dinners for families, couples and groups of friends downtown.'),
    DemoShop('demo_thread', 'Campus Thread', 'retail', 'East Green Street (example)', 'Champaign', 40.110301, -88.229779,
             'Mon-Sun 10am-7pm', 28, 'Casual clothing and campus gifts for students and visitors.'),
    DemoShop('demo_lantern', 'Lantern Books', 'bookstore', 'West Main Street (example)', 'Urbana', 40.113923, -88.214738,
             'Mon-Sat 10am-6pm', 18, 'Used books and a reading corner for neighbors, families and students.'),
    DemoShop('demo_oven', 'Little Oven Bakery', 'bakery', 'West Main Street (example)', 'Urbana', 40.114475, -88.218428,
             'Tue-Sun 7am-3pm', 9, 'Neighborhood bakery with bread and pastries for families and morning walkers.'),
    DemoShop('demo_maple', 'Maple Corner Coffee', 'cafe', 'West Green Street (example)', 'Urbana', 40.110627, -88.216169,
             'Mon-Sun 7am-5pm', 7, 'Quiet neighborhood coffee for remote workers and students.'),
    DemoShop('demo_bloom', 'Bloom and Branch', 'flowers', 'West University Avenue (example)', 'Urbana', 40.116453, -88.215885,
             'Mon-Sat 9am-6pm', 26, 'Flowers and plants for neighbors, dinner guests and celebrations.'),
    DemoShop('demo_stillwater', 'Stillwater Fitness', 'fitness', 'West University Avenue (example)', 'Urbana', 40.116433, -88.218795,
             'Mon-Sat 6am-8pm', 16, 'Strength and stretch classes for neighbors after work.'),
    DemoShop('demo_hair', 'Goodwin Hair Studio', 'salon', 'West Green Street (example)', 'Urbana', 40.110566, -88.219736,
             'Tue-Sat 9am-6pm', 35, 'Friendly haircuts for students, families and neighbors.'),
    DemoShop('demo_porch', 'Porchlight Goods', 'retail', 'West University Avenue (example)', 'Urbana', 40.116481, -88.212955,
             'Mon-Sat 10am-6pm', 20, 'Home goods and small gifts for neighbors and families.'),
]

SHOPS = CORE_SHOPS + MORE_SHOPS
