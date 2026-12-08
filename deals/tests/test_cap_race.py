import threading
import time
from unittest import mock

from django.db import connection
from django.test import TransactionTestCase, skipUnlessDBFeature

from deals import services
from deals.models import Redemption

from .helpers import DealTestCase


@skipUnlessDBFeature('has_select_for_update')   # Postgres, as on the live site; SQLite skips it
class CapRaceTests(TransactionTestCase):
    def test_two_confirmations_at_the_same_moment_cannot_pass_the_cap(self):
        DealTestCase.setUp(self)
        deal = DealTestCase.active_deal(self, redemption_cap=1)
        codes = [services.issue_voucher(deal, self.cafe).code for _ in range(2)]
        count = services.redemptions_at

        def slow_count(*args):
            found = count(*args)
            time.sleep(0.5)     # hold the gap between counting and saving open
            return found

        def confirm(code):
            try:
                services.redeem_voucher(code, self.books_owner)
            except services.RedeemError:
                pass
            finally:
                connection.close()

        with mock.patch.object(services, 'redemptions_at', slow_count):
            threads = [threading.Thread(target=confirm, args=(code,)) for code in codes]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(Redemption.objects.count(), 1)

    proposed_deal = DealTestCase.proposed_deal
