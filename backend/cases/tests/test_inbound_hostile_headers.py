"""An email's headers are a stranger's text: no shape of them stalls or crashes us."""

import time

import pytest
from django.utils import timezone

from cases.inbound.parser import parse_parts, parse_raw_email
from cases.inbound.threading import MAX_REFERENCES, find_existing_case
from cases.models import Case, EmailMessage

SHAPES = ("(", "(a)", '"', "<", ":", ";", ",", "[", "@", "\\", "a ", "=?utf-8?q?a?= ")
HEADERS = ("To", "From", "Cc", "Subject", "Content-Type", "Delivered-To", "Date")


@pytest.mark.parametrize("header", HEADERS)
def test_a_long_header_is_read_quickly_and_never_raises(header):
    for shape in SHAPES:
        value = shape * (60_000 // len(shape))
        started = time.process_time()
        parsed = parse_raw_email(f"{header}: {value}\r\n\r\nhello".encode())
        assert time.process_time() - started < 5, shape  # was 30 s and more
        assert parsed.body_text.strip() == "hello"
        parse_parts([(header, value)], text="hello")


def test_many_long_headers_share_one_limit():
    to = b"To: " + b"(a)" * 1_300 + b"\r\n"
    part = (
        b"--q\r\nContent-Type: text/plain; " + b"(a)" * 600 + b"\r\n"
        b"Content-Disposition: attachment; filename=" + b'"' * 900 + b"\r\n\r\nx\r\n"
    )
    started = time.process_time()
    parse_raw_email(to * 1_000 + b"\r\nx")
    parse_raw_email(
        b"Content-Type: multipart/mixed; boundary=q\r\n\r\n" + part * 1_000 + b"--q--"
    )
    assert time.process_time() - started < 8


def test_an_ordinary_busy_email_is_read_whole():
    people = [f"Person Number {n} <person{n}@example.com>" for n in range(150)]
    files = "".join(
        '--q\r\nContent-Type: application/pdf; name="file%d.pdf"\r\n'
        'Content-Disposition: attachment; filename="file%d.pdf"\r\n\r\nx\r\n' % (n, n)
        for n in range(60)
    )
    parsed = parse_raw_email(
        "From: Priya <priya@example.com>\r\n"
        "To: " + ",\r\n ".join(people) + "\r\n"
        "Subject: =?utf-8?q?Caf=C3=A9?=\r\n"
        "Message-ID: <m1@example.com>\r\n"
        "References: " + "\r\n ".join(f"<r{n}@example.com>" for n in range(80)) + "\r\n"
        "Content-Type: multipart/mixed; boundary=q\r\n\r\n"
        "--q\r\nContent-Type: text/plain\r\n\r\nhello\r\n" + files + "--q--"
    )
    assert parsed.from_address == "priya@example.com"
    assert parsed.to_addresses == [f"person{n}@example.com" for n in range(150)]
    assert parsed.subject == "Café"
    assert len(parsed.references) == 80
    assert [a.filename for a in parsed.attachments] == [
        f"file{n}.pdf" for n in range(60)
    ]


@pytest.mark.django_db
def test_only_so_many_references_are_looked_up(org_a, django_assert_max_num_queries):
    case = Case.objects.create(
        name="First", org=org_a, status="New", priority="Low", external_thread_id="r0@x"
    )
    other = Case.objects.create(name="Late", org=org_a, status="New", priority="Low")
    ids = [f"r{n}@x" for n in range(5_000)]

    def email_with(references):
        return parse_raw_email(
            "From: a@b.co\r\nReferences: " + " ".join(references) + "\r\n\r\nx"
        )

    parsed = email_with([])
    parsed.references = ids[1:] + ["none@x"]
    with django_assert_max_num_queries(MAX_REFERENCES + 3):
        assert find_existing_case(parsed, org_a) is None
    # The one that began the thread and the nearest one still find the ticket.
    parsed.references = ids
    assert find_existing_case(parsed, org_a).case == case
    EmailMessage.objects.create(
        org=org_a,
        case=other,
        message_id="late@x",
        direction="inbound",
        received_at=timezone.now(),
    )
    parsed.references = ids[1:] + ["late@x"]
    assert find_existing_case(parsed, org_a).case == other
