from django.http import Http404
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from common.daily_email import profile_id_from_token
from common.models import Profile


# CSRF-exempt: the one-click POST a mail provider sends (RFC 8058) carries no
# CSRF token. The signed token is the authorization, and all it can do is turn
# this email off. GET changes nothing, because mail scanners open every link.
@csrf_exempt
@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def unsubscribe_daily_email(request, token):
    profile_id = profile_id_from_token(token)
    profile = profile_id and Profile.objects.filter(pk=profile_id).first()
    if not profile:
        raise Http404
    if request.method == "POST":
        Profile.objects.filter(pk=profile.pk).update(daily_email=False)
        profile.daily_email = False
    return render(
        request, "daily_email_unsubscribe.html", {"done": not profile.daily_email}
    )
