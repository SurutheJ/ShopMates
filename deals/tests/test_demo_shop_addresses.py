"""The demo shops are made up, so none of them may sit at a real house number."""
import re

from django.test import SimpleTestCase

from deals.demo_shops import SHOPS


class DemoShopAddressTests(SimpleTestCase):
    def test_no_demo_shop_has_a_house_number(self):
        for shop in SHOPS:
            self.assertNotRegex(shop.address, r'\d', shop.username)

    def test_every_demo_address_says_it_is_an_example(self):
        for shop in SHOPS:
            self.assertTrue(shop.address.endswith(' (example)'), shop.address)
