"""What makes a signature on an estimate trustworthy: the code sent to the
estimate's own address, the text being the text they read, a copy for each
side, and a record nobody can delete."""

from datetime import timedelta
from decimal import Decimal
from unittest import mock

import pytest
from django.core import mail
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Account
from contacts.models import Contact
from invoices import pdf, signing
from invoices.models import Estimate, EstimateLineItem
from invoices.tasks import send_signed_copies, send_signing_code

TYPED = {"kind": "typed"}


@pytest.fixture
def estimate(org_a, admin_user, admin_profile):
    row = Estimate.objects.create(
        title="Fit-out",
        account=Account.objects.create(name="Northwind", org=org_a),
        client_name="Dana Buyer",
        client_email="dana@buyer.example",
        currency="USD",
        status="Sent",
        terms="Half up front",
        org=org_a,
        created_by=admin_user,
    )
    EstimateLineItem.objects.create(
        estimate=row, org=org_a, description="Work", unit_price=Decimal("1000")
    )
    return row


@pytest.fixture(autouse=True)
def sent():
    """Every (task, args) queued, run by hand where a test needs the email."""
    queued = []
    with (
        mock.patch.object(
            send_signing_code, "delay", lambda *a: queued.append(("code", a))
        ),
        mock.patch.object(
            send_signed_copies, "delay", lambda *a: queued.append(("copies", a))
        ),
    ):
        yield queued


@pytest.fixture
def post(estimate, django_capture_on_commit_callbacks):
    def call(action, **body):
        with django_capture_on_commit_callbacks(execute=True):
            return APIClient().post(
                f"/api/public/estimate/{estimate.public_token}/{action}/",
                body,
                format="json",
                HTTP_USER_AGENT="Firefox on a phone",
            )

    return call


def _public(estimate):
    return APIClient().get(f"/api/public/estimate/{estimate.public_token}/").json()


def _code(sent):
    return [args[3] for task, args in sent if task == "code"][-1]


def _other(code):
    return "000000" if code != "000000" else "111111"


def _accept(post, **body):
    return post("accept", name="Dana Buyer", signature=TYPED, **body)


def test_the_code_goes_to_the_estimates_address_and_confirms_it(estimate, post, sent):
    assert _public(estimate)["confirm_email"] == "d•••@buyer.example"
    assert post("code").status_code == 200
    (task, args), *_ = sent
    assert (task, args[2]) == ("code", "dana@buyer.example")

    code = _code(sent)
    estimate.refresh_from_db()
    assert code not in str(estimate.signing_secret)
    # An address they type is ignored: the confirmed one is recorded.
    res = _accept(post, email="mallory@else.example", code=f"{code[:3]} {code[3:]}")
    assert res.status_code == 200
    estimate.refresh_from_db()
    assert estimate.accepted_by_email == "dana@buyer.example"
    assert estimate.accepted_email_confirmed is True
    assert estimate.signing_secret == {}


def test_nothing_is_accepted_without_the_right_code(estimate, post, sent):
    assert _accept(post, email="dana@buyer.example").status_code == 400
    assert _accept(post, code="123456").status_code == 400  # none was sent
    post("code")
    res = _accept(post, code=_other(_code(sent)))
    assert (res.status_code, res.json()["message"]) == (400, signing.WRONG_CODE)
    estimate.refresh_from_db()
    assert (estimate.status, estimate.accepted_by_name) == ("Sent", "")
    assert not any(task == "copies" for task, _ in sent)
    assert _accept(post, code=_code(sent)).status_code == 200


def test_five_wrong_guesses_spend_the_code(post, sent):
    post("code")
    code = _code(sent)
    for _ in range(signing.MAX_ATTEMPTS):
        assert _accept(post, code=_other(code)).status_code == 400
    assert _accept(post, code=code).status_code == 400


def test_an_old_code_stops_working(estimate, post, sent):
    post("code")
    first = _code(sent)
    later = timezone.now() + signing.CODE_TTL + timedelta(seconds=1)
    with mock.patch.object(signing.timezone, "now", return_value=later):
        assert (
            signing.code_is_right(Estimate.objects.get(pk=estimate.pk), first) is False
        )
    with mock.patch.object(
        signing.secrets, "randbelow", return_value=int(_other(first))
    ):
        post("code")
    assert _accept(post, code=first).status_code == 400
    assert _accept(post, code=_code(sent)).status_code == 200


def test_a_code_dies_with_the_address_it_was_sent_to(estimate, post, sent):
    post("code")
    Estimate.objects.filter(pk=estimate.pk).update(client_email="new@buyer.example")
    assert _accept(post, code=_code(sent)).status_code == 400


def test_a_code_for_one_estimate_does_not_open_another(estimate, post, sent):
    post("code")
    code = _code(sent)
    other = Estimate.objects.create(
        title="Other",
        client_email="dana@buyer.example",
        status="Sent",
        org=estimate.org,
    )
    res = APIClient().post(
        f"/api/public/estimate/{other.public_token}/accept/",
        {"name": "Dana", "code": code},
        format="json",
    )
    assert res.status_code == 400


def test_codes_are_limited(estimate, post, sent):
    for _ in range(signing.MAX_PER_HOUR):
        assert post("code").status_code == 200
    assert post("code").status_code == 429
    assert len(sent) == signing.MAX_PER_HOUR

    hours = [timezone.now() - timedelta(hours=h) for h in range(2, 12)]
    Estimate.objects.filter(pk=estimate.pk).update(
        signing_secret={"sent": [at.isoformat() for at in hours]}
    )
    assert post("code").status_code == 429  # ten in the day


@pytest.mark.parametrize("state", ["Draft", "Accepted", "Declined", "expired", "off"])
def test_no_code_for_an_estimate_that_cannot_be_accepted(estimate, post, sent, state):
    change = {"status": state}
    if state == "expired":
        change = {"expiry_date": timezone.localdate() - timedelta(days=2)}
    if state == "off":
        change = {"public_link_enabled": False}
    Estimate.objects.filter(pk=estimate.pk).update(**change)
    assert post("code").status_code == (404 if state == "off" else 400)
    assert sent == []


@pytest.mark.parametrize("why", ["setting", "no address"])
def test_without_a_code_they_type_an_address_which_is_not_confirmed(
    estimate, post, sent, why
):
    if why == "setting":
        estimate.org.confirm_signer_email = False
        estimate.org.save()
    else:
        Estimate.objects.filter(pk=estimate.pk).update(client_email="")
    assert _public(estimate)["confirm_email"] is None
    assert post("code").status_code == 400
    assert _accept(post).status_code == 400
    assert _accept(post, email="sam@buyer.example").status_code == 200
    estimate.refresh_from_db()
    assert estimate.accepted_by_email == "sam@buyer.example"
    assert estimate.accepted_email_confirmed is False


def test_the_contacts_address_is_used_when_the_estimate_has_none(estimate, post, sent):
    contact = Contact.objects.create(
        first_name="Lee", email="lee@buyer.example", org=estimate.org
    )
    Estimate.objects.filter(pk=estimate.pk).update(client_email="", contact=contact)
    post("code")
    assert sent[0][1][2] == "lee@buyer.example"


def test_an_estimate_changed_since_they_opened_it_is_refused(
    estimate, post, sent, admin_client
):
    opened = _public(estimate)["version"]
    assert _public(estimate)["version"] == opened  # opening it changes nothing
    post("code")
    body = {"terms": "All up front"}
    url = f"/api/invoices/estimates/{estimate.pk}/"
    assert admin_client.put(url, body, format="json").status_code == 200

    res = _accept(post, code=_code(sent), version=opened)
    assert (res.status_code, res.json()["message"]) == (409, signing.CHANGED)
    estimate.refresh_from_db()
    assert estimate.status == "Viewed"
    # Read again, the same code still works.
    now = _public(estimate)["version"]
    assert now != opened
    assert _accept(post, code=_code(sent), version=now).status_code == 200


def _html(estimate, **options):
    with (
        mock.patch.object(pdf, "check_weasyprint"),
        mock.patch.object(pdf, "_render_apart", return_value=b"%PDF-") as write,
    ):
        pdf.generate_estimate_pdf(estimate, **options)
    return write.call_args.args[0]


def test_the_record_is_for_the_two_sides_and_never_on_the_public_link(
    estimate, post, sent, admin_client
):
    assert "Signing record" not in _html(estimate, signing_record=True)
    post("code")
    _accept(post, code=_code(sent))
    estimate.refresh_from_db()
    html = _html(estimate, signing_record=True)
    for part in (
        "Signing record",
        "dana@buyer.example",
        "Confirmed with a code",
        "Typed name",
        "127.0.0.1",
        "Firefox on a phone",
    ):
        assert part in html

    with (
        mock.patch.object(pdf, "check_weasyprint"),
        mock.patch.object(pdf, "_render_apart", return_value=b"%PDF-") as write,
    ):
        staff = admin_client.get(f"/api/invoices/estimates/{estimate.pk}/pdf/")
        public = APIClient().get(f"/api/public/estimate/{estimate.public_token}/pdf/")
    assert (staff.status_code, public.status_code) == (200, 200)
    for_staff, for_link = (call.args[0] for call in write.call_args_list)
    assert "127.0.0.1" in for_staff
    assert "Signing record" not in for_link and "127.0.0.1" not in for_link
    assert "signing_secret" not in str(_public(estimate))


def test_both_sides_are_emailed_the_signed_copy(estimate, post, sent, admin_user):
    post("code")
    _accept(post, code=_code(sent))
    assert [task for task, _ in sent] == ["code", "copies"]
    for task, args in sent:
        run = send_signing_code if task == "code" else send_signed_copies
        with mock.patch.object(
            pdf, "generate_estimate_pdf", return_value=b"%PDF-"
        ) as made:
            run(*args)
    assert made.call_args.kwargs == {"signing_record": True}

    code, client, team = mail.outbox
    assert code.to == ["dana@buyer.example"] and _code(sent) in code.body
    assert client.to == ["dana@buyer.example"] and team.to == [admin_user.email]
    for message in (client, team):
        assert message.attachments[0][2] == "application/pdf"
    assert estimate.public_token in client.body
    assert estimate.public_token not in team.body


def test_one_copy_that_fails_does_not_stop_the_other(estimate, post, sent):
    post("code")
    _accept(post, code=_code(sent))
    with (
        mock.patch.object(pdf, "generate_estimate_pdf", side_effect=RuntimeError),
        mock.patch(
            "invoices.tasks.EmailMessage.send", side_effect=[OSError, 1]
        ) as send,
    ):
        send_signed_copies(*sent[-1][1])
    assert send.call_count == 2


def test_a_signed_estimate_cannot_be_deleted(estimate, post, sent, admin_client):
    url = f"/api/invoices/estimates/{estimate.pk}/"
    post("code")
    _accept(post, code=_code(sent))
    assert admin_client.delete(url).status_code == 409
    assert Estimate.objects.filter(pk=estimate.pk).exists()

    # Marked accepted by staff, with no client behind it, it still can be.
    Estimate.objects.filter(pk=estimate.pk).update(accepted_by_name="")
    assert admin_client.delete(url).status_code == 200


def test_only_an_admin_turns_the_code_off(admin_client, user_client, org_a):
    url = "/api/org/settings/"
    assert admin_client.get(url).json()["confirm_signer_email"] is True
    off = {"confirm_signer_email": False}
    assert user_client.patch(url, off, format="json").status_code == 403
    assert admin_client.patch(url, off, format="json").status_code == 200
    org_a.refresh_from_db()
    assert org_a.confirm_signer_email is False


def test_the_record_page_renders(estimate, post, sent):
    pytest.importorskip("weasyprint")
    post("code")
    _accept(post, code=_code(sent))
    estimate.refresh_from_db()
    plain = pdf.generate_estimate_pdf(estimate)
    with_record = pdf.generate_estimate_pdf(estimate, signing_record=True)
    assert plain.startswith(b"%PDF-") and len(with_record) > len(plain)
