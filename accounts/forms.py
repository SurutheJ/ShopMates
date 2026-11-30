from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse

from .hours_field import HoursField
from .models import Shop, ShopMembership


class ShopForm(forms.ModelForm):
    hours = HoursField(required=False, help_text='Tick the days you are open. The same times apply to each of them.')

    class Meta:
        model = Shop
        fields = ['name', 'category', 'address', 'city', 'hours', 'time_zone', 'description', 'typical_order_value',
                  'margin_pct', 'latitude', 'longitude']
        # Filled by the address search (static/js/app.js), never typed.
        widgets = {'latitude': forms.HiddenInput, 'longitude': forms.HiddenInput,
                   'description': forms.Textarea(attrs={'rows': 3})}
        labels = {'typical_order_value': 'Typical order value ($)', 'margin_pct': 'Profit margin (%)'}
        help_texts = {
            'address': 'Start typing, then choose your address from the list.',
            'margin_pct': 'The share of a sale left after the cost of what you sold. Only used for the '
                          'fairness estimate, which assumes 50% if this is empty.',
        }

    def __init__(self, *args, location_optional=False, **kwargs):
        """location_optional: the address search is not working, so a shop may be saved without a position."""
        super().__init__(*args, **kwargs)
        self.location_optional = location_optional
        self.fields['hours'].widget.saved = self.instance.hours
        for field in self.fields.values():
            field.widget.attrs['class'] = 'input'   # the designv2 field style
        address = self.fields['address'].widget.attrs
        address.update(
            {'data-address-search': reverse('accounts:address_search'),
             'data-address-exact': reverse('accounts:address_exact'), 'autocomplete': 'off',
             'data-map-center': ','.join(map(str, settings.ADDRESS_SEARCH_NEAR))})     # for dropping a pin
        if location_optional:
            address['data-search-down'] = True
        # A new shop's category follows a picked business, unless the owner has chosen another one.
        if self.instance.pk is None and self['category'].value() == Shop.Category.CAFE:
            address['data-fill-category'] = True

    def clean(self):
        cleaned = super().clean()
        lat, lon = cleaned.get('latitude'), cleaned.get('longitude')
        if (lat is None) != (lon is None):
            raise forms.ValidationError('Enter both latitude and longitude, or leave both blank.')
        if lat is not None and not (-90 <= lat <= 90):
            self.add_error('latitude', 'Latitude must be between -90 and 90.')
        if lon is not None and not (-180 <= lon <= 180):
            self.add_error('longitude', 'Longitude must be between -180 and 180.')
        # A saved position belongs to the saved address: new text with the old position is out of date.
        changed = set(self.changed_data)
        stale = (self.instance.pk is not None and bool(changed & {'address', 'city'})
                 and not changed & {'latitude', 'longitude'})
        if stale and self.location_optional:
            cleaned['latitude'] = cleaned['longitude'] = None
        elif (stale or lat is None) and not self.location_optional:
            self.add_error('address', 'Choose your address from the list so your shop appears on the map.')
        return cleaned


class StaffAddForm(forms.Form):
    identifier = forms.CharField(
        label='Username or email of an existing account',
        max_length=150,
    )

    def __init__(self, *args, shop=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.shop = shop
        self.fields['identifier'].widget.attrs['class'] = 'input'

    def clean_identifier(self):
        value = self.cleaned_data['identifier'].strip()
        User = get_user_model()
        user = (User.objects.filter(username__iexact=value).first()
                or User.objects.filter(email__iexact=value).first())
        if user is None:
            raise forms.ValidationError('No account found. Ask them to sign up first.')
        if ShopMembership.objects.filter(user=user).exists():
            raise forms.ValidationError('That account already belongs to a shop.')
        self.user_to_add = user
        return value
