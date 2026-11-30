"""The demo shops: complete, at Champaign-Urbana addresses, and close enough together for Deal Radar."""
from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings

from accounts.forms import ShopForm
from accounts.models import Shop
from ai.hours import parse_hours
from ai.radar import radar


def seed(command):
    call_command(command, stdout=StringIO())
    return list(Shop.objects.all())


@override_settings(DEBUG=True)
class ShowcaseShopsTests(TestCase):
    def test_every_shop_is_complete_and_in_champaign_or_urbana(self):
        shops = seed('seed_showcase')
        self.assertEqual(len(shops), 16)
        for shop in shops:
            self.assertIn(shop.city, ('Champaign', 'Urbana'), shop)
            self.assertRegex(shop.address, r'^(East|West|North|South) [A-Za-z ]+ (Street|Avenue) \(example\)$', shop)
            self.assertTrue(40.09 < shop.latitude < 40.13 and -88.26 < shop.longitude < -88.19, shop)
            self.assertTrue(shop.description, shop)
            self.assertIsNotNone(parse_hours(shop.hours), shop)
            self.assertEqual(shop.status, Shop.Status.APPROVED)
        self.assertEqual(len({s.name for s in shops}), 16)
        self.assertEqual(len({(s.latitude, s.longitude) for s in shops}), 16)

    def test_saved_hours_can_be_edited_on_the_shop_form(self):
        for shop in seed('seed_showcase'):
            self.assertNotIn('Saved as:', str(ShopForm(instance=shop)['hours']), shop)

    def test_every_shop_has_a_neighbor_within_600_m(self):
        shops = seed('seed_showcase')
        for shop in shops:
            self.assertTrue(radar(shop, [s for s in shops if s.pk != shop.pk], 600), shop)

    def test_a_shop_on_west_stoughton_street_in_urbana_finds_several_neighbors(self):
        shops = seed('seed_showcase')
        newcomer = Shop(name='Newcomer', category='restaurant', latitude=40.113432, longitude=-88.216597)
        self.assertGreaterEqual(len(radar(newcomer, shops, 600)), 6)


@override_settings(DEBUG=True)
class SmallDemoShopsTests(TestCase):
    def test_the_small_set_uses_the_same_addresses_and_can_run_twice(self):
        small = {(s.name, s.address, s.city, s.latitude, s.longitude) for s in seed('seed_demo')}
        self.assertEqual(len(seed('seed_demo')), 6)
        full = {(s.name, s.address, s.city, s.latitude, s.longitude) for s in seed('seed_showcase')}
        self.assertTrue(small <= full)
