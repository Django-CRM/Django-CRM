"""Turn HTML and CSS into PDF bytes, fetching nothing but logos.

`invoices.pdf` calls this for the built-in templates, and runs it as a process
of its own (``python -m invoices.pdf_render``) for an organization's own HTML.
So it may not import models or anything else that needs the app registry.
"""

import io
import json
import os
import resource
import sys
from urllib.parse import unquote, urlparse

from django.conf import settings

try:
    from weasyprint import CSS, HTML
    from weasyprint.text.fonts import FontConfiguration
    from weasyprint.urls import URLFetcher

    WEASYPRINT_AVAILABLE = True
except ImportError:
    WEASYPRINT_AVAILABLE = False

# Exit code of the separate process when Python itself ran out of memory.
OUT_OF_MEMORY = 3
# The settings `_allowed_pdf_url` reads, which the separate process is given.
FETCH_SETTINGS = ("BASE_DIR", "MEDIA_ROOT", "MEDIA_URL", "AWS_S3_CUSTOM_DOMAIN")


def _within(path, root):
    """True only if `path` resolves to a location inside `root`.

    Both are canonicalised with realpath first so that `..` segments and
    symlinks cannot escape `root`.
    """
    if not root:
        return False
    try:
        root_real = os.path.realpath(str(root))
        path_real = os.path.realpath(str(path))
        return os.path.commonpath([root_real, path_real]) == root_real
    except (ValueError, OSError):
        return False


# The ONLY files a PDF render legitimately loads are logos. Restrict local file
# access to these subtrees of MEDIA_ROOT so a crafted template cannot embed
# another tenant's uploaded attachments/documents (MEDIA_ROOT is a flat,
# cross-tenant tree: `attachments/…`, `docs/…` are NOT org-partitioned). Only a
# cross-org LOGO read remains possible, which is low-sensitivity branding.
_ALLOWED_MEDIA_SUBDIRS = ("org_logos/", "invoice_templates/logos/")


def _allowed_media_file(parsed):
    """Map an allowed local MEDIA logo url onto its on-disk path, or return None.

    The url path must sit under MEDIA_URL, and the file it names, once ``..``
    and symlinks are resolved, must sit inside one of the logo subtrees in
    ``_ALLOWED_MEDIA_SUBDIRS``. Checking the subtree on the unresolved path is
    not enough: ``org_logos/../attachments/x`` starts with an allowed one.
    """
    media_root = getattr(settings, "MEDIA_ROOT", "")
    if not media_root or not os.path.isabs(str(media_root)):
        # No usable local MEDIA root (e.g. the S3 marker in prod), no local
        # file is legitimately loadable; the http(s) allowlist handles prod.
        return None

    url_path = unquote(parsed.path or "")
    media_url = getattr(settings, "MEDIA_URL", "/media/") or "/media/"
    prefix = urlparse(media_url).path or media_url
    if not prefix.startswith("/"):
        prefix = "/" + prefix
    if not prefix.endswith("/"):
        prefix += "/"
    if not url_path.startswith(prefix):
        return None

    rel = url_path[len(prefix) :].lstrip("/")
    candidate = os.path.join(str(media_root), rel)
    in_logos = any(
        _within(candidate, os.path.join(str(media_root), subdir))
        for subdir in _ALLOWED_MEDIA_SUBDIRS
    )
    if in_logos and os.path.isfile(candidate):
        return candidate
    return None


def _allowed_pdf_url(url):
    """Return the URL a PDF render may fetch for ``url``, or raise ValueError.

    Invoice templates carry org-authored HTML/CSS (``template_html`` /
    ``template_css``) that is rendered server-side with ``base_url=BASE_DIR``.
    Left unrestricted (the WeasyPrint default fetcher allows ``file://`` and any
    ``http(s)``), an ``<img>`` or CSS ``url()`` in that markup turns PDF
    generation into an SSRF (cloud metadata at 169.254.169.254, localhost,
    internal services) and a local-file read (``/etc/passwd``, app source,
    ``.env``, secret keys). This denies by default and only permits the three
    things a legitimate render actually needs:

    * ``data:`` URIs, inert, no disk or network.
    * A local logo file inside MEDIA_ROOT (see ``_allowed_media_file``), dev.
    * HTTPS to the configured S3 media host only. The org logo in prod.
    """
    parsed = urlparse(url)
    scheme = (parsed.scheme or "").lower()

    if scheme == "data":
        return url

    # http(s), and protocol-relative //host/path, only to the S3 media host.
    if scheme in ("http", "https") or (scheme == "" and parsed.netloc):
        s3_host = (getattr(settings, "AWS_S3_CUSTOM_DOMAIN", "") or "").lower()
        host = (parsed.hostname or "").lower()
        if s3_host and host == s3_host:
            return url
        raise ValueError(f"Blocked non-allowlisted host in PDF template: {url!r}")

    # file:// or a bare local path, only files inside MEDIA_ROOT.
    if scheme in ("", "file"):
        candidate = _allowed_media_file(parsed)
        if candidate:
            return "file://" + candidate
        raise ValueError(f"Blocked local-file access in PDF template: {url!r}")

    # ftp:, gopher:, jar:, dict: .... Deny by default.
    raise ValueError(f"Blocked disallowed URL scheme in PDF template: {url!r}")


if WEASYPRINT_AVAILABLE:

    class SafePdfURLFetcher(URLFetcher):
        """WeasyPrint fetcher that only fetches what ``_allowed_pdf_url`` permits.

        Must be passed to BOTH ``HTML(...)`` and ``CSS(...)``, WeasyPrint resolves
        ``@import`` / ``@font-face`` / ``@color-profile`` at CSS parse time through
        the CSS object's own fetcher, so a CSS() left on the default fetcher would
        reopen the whole SSRF/LFI through ``template_css``.

        Redirects are checked too: urllib's redirect handler re-enters through
        ``open()``, which calls ``fetch()`` for every hop. The fetcher holds
        per-request state, so build a new one for each render.
        """

        def fetch(self, url, headers=None):
            try:
                url = _allowed_pdf_url(url)
            except ValueError:
                # open() parks a redirect hop's Request in self._request for
                # URLFetcher.fetch to send. Drop it, or the next fetch through
                # this instance would send the blocked request.
                self._request = None
                raise
            return super().fetch(url, headers)


def render_pdf(html_content, css_content):
    """Render HTML and CSS to PDF bytes, fetching only what
    `SafePdfURLFetcher` allows."""
    font_config = FontConfiguration()
    url_fetcher = SafePdfURLFetcher()
    html = HTML(
        string=html_content,
        base_url=settings.BASE_DIR,
        url_fetcher=url_fetcher,
    )
    css = CSS(
        string=css_content,
        base_url=settings.BASE_DIR,
        url_fetcher=url_fetcher,
        font_config=font_config,
    )

    pdf_buffer = io.BytesIO()
    html.write_pdf(pdf_buffer, stylesheets=[css], font_config=font_config)
    return pdf_buffer.getvalue()


def main():
    job = json.load(sys.stdin)
    memory, seconds = job["memory"], job["seconds"]
    resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
    # The caller stops a slow render by the clock. This one still holds when
    # the caller itself is gone.
    resource.setrlimit(resource.RLIMIT_CPU, (seconds, seconds + 1))
    settings.configure(**job["settings"])
    try:
        out = render_pdf(job["html"], job["css"])
    except MemoryError:
        sys.exit(OUT_OF_MEMORY)
    sys.stdout.buffer.write(out)


if __name__ == "__main__":
    main()
