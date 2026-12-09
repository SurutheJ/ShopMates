"""Information pages: Terms and Conditions (signed in)."""
from django.contrib.auth.decorators import login_required
from django.shortcuts import render


@login_required
def terms(request):
    return render(request, 'terms.html')
