"""
The made-up shops used by `seed_demo` and `seed_showcase`.

The addresses are real Champaign and Urbana street addresses, with positions looked up in
OpenStreetMap on 2026-11-29. The shops are fictional: no business at these addresses is
implied, and some may be homes. Development and demos only.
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
    DemoShop('demo_cafe', 'Green Street Cafe', 'cafe', '610 East Green Street', 'Champaign', 40.110375, -88.230111,
             'Mon-Sun 7am-8pm', 9, 'Coffee and light food for students and study groups near campus.'),
    DemoShop('demo_books', 'Pageturner Books', 'bookstore', '505 East Green Street', 'Champaign', 40.10997, -88.231464,
             'Mon-Sat 10am-7pm', 24, 'New and used books for students, readers and families near campus.'),
    DemoShop('demo_bakery', 'Rise Bakery', 'bakery', '110 North Walnut Street', 'Champaign', 40.116676, -88.2424,
             'Tue-Sun 7am-3pm', 8, 'Bread, pastries and cakes for early commuters and weekend families downtown.'),
    DemoShop('demo_flowers', 'Petal and Stem', 'flowers', '112 North Neil Street', 'Champaign', 40.117009, -88.24341,
             'Mon-Sat 9am-6pm', 30, 'Fresh flowers and gifts for celebrations, dates and downtown office workers.'),
    DemoShop('demo_fit', 'Prairie Yoga', 'fitness', '40 East Chester Street', 'Champaign', 40.115941, -88.240469,
             'Daily 6am-9pm', 15, 'Small yoga classes for office workers and students who want to unwind.'),
    DemoShop('demo_coffee2', 'Daily Grind Coffee', 'cafe', '63 East Chester Street', 'Champaign', 40.115696, -88.239464,
             'Mon-Fri 6:30am-5pm', 7, 'Quick coffee for commuters and office workers on weekday mornings.'),
]

# Only the showcase loads these: more downtown, one more on Green Street and a West Urbana group.
MORE_SHOPS = [
    DemoShop('demo_salon', 'Studio Twelve Salon', 'salon', '12 East University Avenue', 'Champaign', 40.116396, -88.241634,
             'Tue-Sat 9am-7pm', 45, 'Haircuts and styling for professionals and students downtown.'),
    DemoShop('demo_resto', 'Prairie Table', 'restaurant', '203 North Neil Street', 'Champaign', 40.117591, -88.243639,
             'Daily 11am-10pm', 22, 'Casual dinners for families, couples and groups of friends downtown.'),
    DemoShop('demo_thread', 'Campus Thread', 'retail', '618 East Green Street', 'Champaign', 40.110377, -88.230013,
             'Mon-Sun 10am-7pm', 28, 'Casual clothing and campus gifts for students and visitors.'),
    DemoShop('demo_lantern', 'Lantern Books', 'bookstore', '602 West Main Street', 'Urbana', 40.114203, -88.214981,
             'Mon-Sat 10am-6pm', 18, 'Used books and a reading corner for neighbors, families and students.'),
    DemoShop('demo_oven', 'Little Oven Bakery', 'bakery', '804 West Main Street', 'Urbana', 40.114823, -88.217836,
             'Tue-Sun 7am-3pm', 9, 'Neighborhood bakery with bread and pastries for families and morning walkers.'),
    DemoShop('demo_maple', 'Maple Corner Coffee', 'cafe', '706 West Green Street', 'Urbana', 40.110872, -88.216698,
             'Mon-Sun 7am-5pm', 7, 'Quiet neighborhood coffee for remote workers and students.'),
    DemoShop('demo_bloom', 'Bloom and Branch', 'flowers', '702 West University Avenue', 'Urbana', 40.11653, -88.215909,
             'Mon-Sat 9am-6pm', 26, 'Flowers and plants for neighbors, dinner guests and celebrations.'),
    DemoShop('demo_stillwater', 'Stillwater Fitness', 'fitness', '810 West University Avenue', 'Urbana', 40.116732, -88.21878,
             'Mon-Sat 6am-8pm', 16, 'Strength and stretch classes for neighbors after work.'),
    DemoShop('demo_hair', 'Goodwin Hair Studio', 'salon', '905 West Springfield Avenue', 'Urbana', 40.112522, -88.219945,
             'Tue-Sat 9am-6pm', 35, 'Friendly haircuts for students, families and neighbors.'),
    DemoShop('demo_porch', 'Porchlight Goods', 'retail', '502 West University Avenue', 'Urbana', 40.116569, -88.212965,
             'Mon-Sat 10am-6pm', 20, 'Home goods and small gifts for neighbors and families.'),
]

SHOPS = CORE_SHOPS + MORE_SHOPS
