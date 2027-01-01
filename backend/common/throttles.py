"""Rate limits for the anonymous sign-in request endpoints, and the mixin every
view pairing a per-client throttle with a shared one uses.

`MagicLinkRequestView` and `PortalLoginRequestView` each mint a token and send
an email for a caller nobody has authenticated. Their own per-recipient check
(5 an hour per email or contact) caps what one inbox receives but not what one
caller sends: a fresh address is a fresh bucket. These layers sit in front of
it:

- Per client, bucketed on `common.request_meta.client_ip`. Both web pages call
  the API from the SvelteKit server, so every web visitor shares that server's
  bucket unless it sends their address signed with `RELAY_SECRET`. The default
  rates leave room for that, and `.env.example` says so.
- `MagicLinkGlobalThrottle`, across every caller. The magic link mails any
  address (sign-in also registers), so this is the backstop for a sender spread
  over many addresses.
- `PortalLoginOrgThrottle`, per org. The portal only mails an existing contact
  of that org, so the per-org cap is the useful backstop there.

All of them need the shared cache `crm/settings.py` builds from `CACHE_URL`.
"""

from rest_framework import throttling

from common.request_meta import client_ip


class CountedThrottleMixin:
    """Counts each request in one step of the cache.

    DRF reads the list of past requests and then writes it back, so requests
    sent at the same moment all read the same list and all pass, whatever the
    limit. Here the count is of this period plus what is left of the last one,
    weighted by how much of it still lies inside the window.
    """

    def allow_request(self, request, view):
        key = self.get_cache_key(request, view)
        if self.rate is None or key is None:
            return True
        now = self.timer()
        period, into = divmod(now, self.duration)
        period = int(period)
        self.left_in_period = self.duration - into
        before = min(self.cache.get(f"{key}:{period - 1}", 0), self.num_requests)
        carried = before * self.left_in_period / self.duration
        this = f"{key}:{period}"
        self.cache.add(this, 0, self.duration * 2)
        if self.cache.incr(this) + carried <= self.num_requests:
            return True
        # A refused request uses up nothing.
        self.before, self.count = before, self.cache.decr(this)
        return False

    def wait(self):
        """Until the weighted count leaves room for one more request."""
        room = self.num_requests - 1 - self.count
        if room >= 0:
            # What is left of the last period has to fade that far.
            return self.left_in_period - room * self.duration / self.before
        # This period is full: wait for it to end, then to fade by one.
        return self.left_in_period + self.duration / self.num_requests


class SimpleRateThrottle(CountedThrottleMixin, throttling.SimpleRateThrottle):
    """Use these two, never DRF's own."""


class UserRateThrottle(CountedThrottleMixin, throttling.UserRateThrottle):
    pass


class FirstRefusalThrottleMixin:
    """Stop at the first throttle that refuses, and list the per-client one first.

    DRF's `check_throttles` consults every throttle even after one refuses, and
    a throttle counts each request it allows. So a request the
    per-client limit refused still counted toward the shared one, and a single
    address could fill the shared bucket alone and lock every other visitor
    out of signing in.
    """

    def check_throttles(self, request):
        for throttle in self.get_throttles():
            if not throttle.allow_request(request, self):
                self.throttled(request, throttle.wait())


class _ClientIPThrottle(SimpleRateThrottle):
    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": client_ip(request) or "unknown",
        }


class MagicLinkIPThrottle(_ClientIPThrottle):
    scope = "magic_link_ip"


class MagicLinkGlobalThrottle(SimpleRateThrottle):
    scope = "magic_link_global"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": "all"}


class PortalLoginIPThrottle(_ClientIPThrottle):
    """Not bucketed per org, unlike the web form limit: an org id is not secret
    (it is in every portal email), so a per-org IP bucket would let one caller
    multiply their allowance by the number of org ids they hold."""

    scope = "portal_login_ip"


class PortalLoginOrgThrottle(SimpleRateThrottle):
    scope = "portal_login_org"

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": str(view.kwargs.get("org_id")),
        }


class ImportThrottle(UserRateThrottle):
    """Spreadsheet imports parse an upload and write up to a whole file of rows,
    so they are metered per signed-in user, one bucket across the contact, lead
    and ticket preview and commit views and all of their modes."""

    scope = "csv_import"


class AutomationButtonThrottle(UserRateThrottle):
    """Clicks on record buttons, per signed-in user across every button."""

    scope = "automation_button"


class PublicPdfThrottle(SimpleRateThrottle):
    """PDF downloads of one shared invoice or estimate, across every caller:
    each one is seconds of a worker, and the link needs no sign-in."""

    scope = "public_pdf"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": view.kwargs["token"]}


class SentEmailThrottle(UserRateThrottle):
    """Emails one person sends to customers by hand, across account mail,
    invoices and estimates."""

    scope = "sent_email"


class OrgSentEmailThrottle(SimpleRateThrottle):
    """The same emails, per org. Every org on a server sends from one address,
    so one that spams spoils delivery for all of them."""

    scope = "sent_email_org"

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": str(request.profile.org_id),
        }


class LimitsSentEmail(FirstRefusalThrottleMixin):
    throttle_classes = (SentEmailThrottle, OrgSentEmailThrottle)
