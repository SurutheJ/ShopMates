"""Opening hours as ticked days with one opening and closing time, and the shop's time zone."""
import re

from django.test import SimpleTestCase
from django.urls import reverse

from accounts.forms import ShopForm
from accounts.models import Shop
from ai.hours import format_hours, parse_hours
from deals.tests.helpers import DealTestCase, make_user

DAYS = range(7)
BASE = {'name': 'Fruit Bar', 'category': 'cafe', 'address': '1 Green Street', 'city': 'Champaign',
        'time_zone': 'America/Chicago', 'typical_order_value': '9', 'latitude': '40.1103', 'longitude': '-88.229'}


def ticked(*days, start='', end=''):
    """ticked('mon', 'tue', start='07:00', end='18:00') -> the form data."""
    names = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')
    return {**{f'hours_day_{names.index(day)}': 'on' for day in days}, 'hours_from': start, 'hours_to': end}


class FormatHoursTests(SimpleTestCase):
    def test_days_with_the_same_times_are_grouped(self):
        week_hours = {d: [(420, 1080)] for d in range(5)}
        week_hours[5] = [(540, 840)]
        self.assertEqual(format_hours(week_hours), 'Mon-Fri 7am-6pm; Sat 9am-2pm')

    def test_separate_days_minutes_noon_and_midnight(self):
        self.assertEqual(format_hours({0: [(450, 720)], 2: [(450, 720)], 4: [(0, 810)]}),
                         'Mon, Wed 7:30am-12pm; Fri 12am-1:30pm')

    def test_nothing_open_is_empty(self):
        self.assertEqual(format_hours({}), '')

    def test_what_is_written_is_read_back_the_same(self):
        original = {0: [(450, 1320)], 1: [(450, 1320)], 3: [(600, 960)], 6: [(0, 1439)]}
        self.assertEqual(parse_hours(format_hours(original)), original)

    def test_daily_is_read_as_every_day(self):
        self.assertEqual(parse_hours('Daily 6am-9pm'), {d: [(360, 1260)] for d in DAYS})


class HoursFieldTests(SimpleTestCase):
    def form(self, extra, instance=None):
        return ShopForm({**BASE, **extra}, instance=instance)

    def test_one_time_applies_to_every_ticked_day_and_radar_can_read_it(self):
        form = self.form(ticked('mon', 'tue', 'wed', 'sat', start='07:00', end='18:30'))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['hours'], 'Mon-Wed, Sat 7am-6:30pm')
        self.assertEqual(sorted(parse_hours(form.cleaned_data['hours'])), [0, 1, 2, 5])

    def test_hours_stay_optional(self):
        for extra in ({}, ticked()):
            form = self.form(extra)
            self.assertTrue(form.is_valid(), form.errors)
            self.assertEqual(form.cleaned_data['hours'], '')

    def error(self, extra):
        form = self.form(extra)
        self.assertFalse(form.is_valid())
        return form.errors['hours']

    def test_ticked_days_need_both_times(self):
        for times in ({}, {'start': '07:00'}, {'end': '18:00'}, {'start': 'lunch', 'end': '18:00'}):
            self.assertEqual(self.error(ticked('mon', **times)), ['Enter an opening and a closing time.'], times)

    def test_closing_must_be_after_opening(self):
        for start, end in (('18:00', '07:00'), ('09:00', '09:00')):
            self.assertEqual(self.error(ticked('fri', start=start, end=end)),
                             ['Closing time must be after opening time.'])

    def test_times_without_a_day_are_not_silently_dropped(self):
        self.assertEqual(self.error(ticked(start='07:00', end='18:00')),
                         ['Tick the days these hours apply to, or clear both times.'])

    def test_saved_text_with_more_than_one_time_is_kept_when_nothing_is_entered(self):
        for saved in ('Call ahead', 'Mon-Fri 7am-6pm; Sat 9am-2pm', 'Mon 9am-12pm; Mon 1pm-5pm'):
            form = self.form(ticked(), instance=Shop(hours=saved))
            self.assertTrue(form.is_valid(), form.errors)
            self.assertEqual(form.cleaned_data['hours'], saved)

    def test_clearing_days_and_times_clears_hours_the_form_could_show(self):
        form = self.form(ticked(), instance=Shop(hours='Mon-Fri 7am-6pm'))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['hours'], '')

    def test_time_zone_defaults_to_central_and_only_listed_zones_are_accepted(self):
        self.assertEqual(Shop().time_zone, 'America/Chicago')
        self.assertTrue(self.form({'time_zone': 'America/Los_Angeles'}).is_valid())
        form = self.form({'time_zone': 'Mars/Olympus'})
        self.assertFalse(form.is_valid())
        self.assertIn('time_zone', form.errors)


class HoursScreenTests(DealTestCase):
    def setUp(self):
        super().setUp()
        self.cafe.hours = 'Mon-Fri 7am-6pm'
        self.cafe.latitude, self.cafe.longitude = 40.1103, -88.229
        self.cafe.save()
        self.client.force_login(self.cafe_owner)

    def edit_page(self):
        return self.client.get(reverse('accounts:shop_edit')).content.decode()

    def tag(self, html, name):
        return re.search(rf'<input[^>]*name="{name}"[^>]*>', html).group()

    def test_new_shop_form_has_seven_days_one_time_pair_and_a_time_zone(self):
        self.client.force_login(make_user('hours_new'))
        html = self.client.get(reverse('accounts:shop_create')).content.decode()
        for day, name in enumerate(('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')):
            tag = self.tag(html, f'hours_day_{day}')
            self.assertIn('type="checkbox"', tag)
            self.assertIn(f'aria-label="{name}"', tag)
            self.assertNotIn('checked', tag)
        self.assertEqual(html.count('type="time"'), 2)
        self.assertIn('type="time"', self.tag(html, 'hours_from'))
        self.assertIn('type="time"', self.tag(html, 'hours_to'))
        self.assertRegex(html, r'<select name="time_zone"')
        self.assertRegex(html, r'<option value="America/Chicago" selected>Central')

    def test_saved_hours_come_back_as_ticked_days_and_times(self):
        html = self.edit_page()
        self.assertIn('checked', self.tag(html, 'hours_day_0'))
        self.assertIn('checked', self.tag(html, 'hours_day_4'))
        self.assertNotIn('checked', self.tag(html, 'hours_day_5'))
        self.assertIn('value="07:00"', self.tag(html, 'hours_from'))
        self.assertIn('value="18:00"', self.tag(html, 'hours_to'))

    def test_saved_hours_the_form_cannot_show_appear_as_text(self):
        self.cafe.hours = 'Mon-Fri 7am-6pm; Sat 9am-2pm'
        self.cafe.save()
        self.assertIn('Saved as: Mon-Fri 7am-6pm; Sat 9am-2pm', self.edit_page())

    def test_saving_updates_hours_and_time_zone_and_shows_them(self):
        data = {**BASE, 'name': self.cafe.name, 'address': self.cafe.address, 'city': self.cafe.city,
                'time_zone': 'America/New_York', **ticked('sun', start='10:00', end='16:00')}
        self.assertRedirects(self.client.post(reverse('accounts:shop_edit'), data), reverse('accounts:shop_edit'))
        self.cafe.refresh_from_db()
        self.assertEqual((self.cafe.hours, self.cafe.time_zone), ('Sun 10am-4pm', 'America/New_York'))
        self.assertIn('Sun 10am-4pm (Eastern time)', self.edit_page())
        shop_page = self.client.get(self.cafe.get_absolute_url()).content.decode()
        self.assertIn('Sun 10am-4pm (Eastern time)', shop_page)

    def test_a_refused_save_keeps_what_was_entered(self):
        data = {**BASE, 'name': '', **ticked('tue', start='08:00', end='12:00')}
        html = self.client.post(reverse('accounts:shop_edit'), data).content.decode()
        self.assertIn('checked', self.tag(html, 'hours_day_1'))
        self.assertIn('value="08:00"', self.tag(html, 'hours_from'))
