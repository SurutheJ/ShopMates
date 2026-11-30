"""
The opening hours control on the shop form: tick the days, then give one opening and one
closing time for all of them. It is saved as the same short text as before
("Mon-Sat 7am-6pm"), which pages show and Deal Radar reads (ai/hours.py).

Saved text this control cannot show (free words, or different times on different days) is
displayed beside it and kept unless new hours are entered.
"""

from datetime import datetime

from django import forms

from ai.hours import format_hours, parse_hours

DAY_NAMES = ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')


def _one_time(text):
    """(days, start, end) when the saved text has the same single span on each of its days, else None."""
    hours = parse_hours(text)
    if hours is None:
        return None
    spans = {tuple(day_spans) for day_spans in hours.values()}
    if len(spans) != 1 or len(next(iter(spans))) != 1:
        return None
    (start, end), = next(iter(spans))
    return sorted(hours), start, end


def _cannot_show(text):
    return bool(text) and _one_time(text) is None


def _minutes(text):
    """'07:30' from a time input -> 450. None when it is empty or not a time."""
    for pattern in ('%H:%M', '%H:%M:%S'):
        try:
            time = datetime.strptime(text, pattern)
        except ValueError:
            continue
        return time.hour * 60 + time.minute
    return None


class HoursWidget(forms.Widget):
    template_name = 'widgets/hours.html'
    saved = ''      # the stored text, set by the form

    def value_from_datadict(self, data, files, name):
        """(ticked days with Monday as 0, opening, closing)."""
        return ([day for day in range(7) if f'{name}_day_{day}' in data],
                data.get(f'{name}_from', ''), data.get(f'{name}_to', ''))

    def value_omitted_from_data(self, data, files, name):
        return False

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        if isinstance(value, (tuple, list)):            # what was just submitted
            days, start, end = value
        else:
            saved = _one_time(value or '')
            days = saved[0] if saved else []
            start, end = (f'{m // 60:02d}:{m % 60:02d}' for m in saved[1:]) if saved else ('', '')
        context['widget'].update(
            days=[{'number': day, 'name': full, 'short': full[:3], 'ticked': day in days}
                  for day, full in enumerate(DAY_NAMES)],
            start=start, end=end, unread=self.saved if _cannot_show(self.saved) else '')
        return context


class HoursField(forms.Field):
    widget = HoursWidget

    def clean(self, value):
        days, start, end = value
        if not days:
            if start or end:
                raise forms.ValidationError('Tick the days these hours apply to, or clear both times.')
            return self.widget.saved if _cannot_show(self.widget.saved) else ''
        start, end = _minutes(start), _minutes(end)
        if start is None or end is None:
            raise forms.ValidationError('Enter an opening and a closing time.')
        if end <= start:
            raise forms.ValidationError('Closing time must be after opening time.')
        return format_hours({day: [(start, end)] for day in days})

    def has_changed(self, initial, data):
        try:
            return self.clean(data) != (initial or '')
        except forms.ValidationError:
            return True
