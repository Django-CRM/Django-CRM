"""Which files under MEDIA_ROOT an invoice PDF may load: logos, and only logos."""

from urllib.parse import urlparse

import pytest

from invoices.pdf_render import _allowed_media_file


@pytest.fixture
def media(tmp_path, settings):
    settings.MEDIA_ROOT = str(tmp_path)
    settings.MEDIA_URL = "/media/"
    for name in (
        "org_logos/logo.png",
        "invoice_templates/logos/logo.png",
        "attachments/2026/12/contract.pdf",
    ):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")
    return tmp_path


@pytest.mark.parametrize(
    "path", ["org_logos/logo.png", "invoice_templates/logos/logo.png"]
)
def test_a_logo_is_allowed(media, path):
    assert _allowed_media_file(urlparse(f"file:///media/{path}")) == str(media / path)


@pytest.mark.parametrize(
    "path",
    [
        "attachments/2026/12/contract.pdf",
        "org_logos/../attachments/2026/12/contract.pdf",
        "invoice_templates/logos/../../attachments/2026/12/contract.pdf",
        "org_logos/%2e%2e/attachments/2026/12/contract.pdf",
    ],
)
def test_anything_else_is_refused(media, path):
    assert _allowed_media_file(urlparse(f"file:///media/{path}")) is None


def test_a_link_out_of_the_logo_folder_is_refused(media):
    (media / "org_logos" / "link.pdf").symlink_to(
        media / "attachments/2026/12/contract.pdf"
    )
    assert _allowed_media_file(urlparse("file:///media/org_logos/link.pdf")) is None
