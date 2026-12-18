"""Internet Archive Wayback Machine availability check (free, no key).

  GET https://archive.org/wayback/available?url=<url>
  → {"archived_snapshots": {"closest": {"available": true, "url": "http://web.archive.org/web/<ts>/<url>",
                                        "timestamp": "YYYYMMDDhhmmss", "status": "200"}}}

Archived copies are kept by the Internet Archive, independently of the original website, so a page can be removed
from a site and still be readable in the archive. We only ask whether a copy exists; we never fetch its content.
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.providers.http import PublicApi

SOURCE = {"name": "Internet Archive Wayback Machine", "url": "https://web.archive.org"}
HELP_URL = "https://help.archive.org/help/how-do-i-request-to-remove-something-from-archive-org/"
# From HELP_URL (read 18 Dec 2026): exclusion and other removal requests go to this address; requests about
# non-consensual intimate images have their own page.
REMOVAL_EMAIL = "info@archive.org"
INTIMATE_IMAGES_URL = "https://help.archive.org/help/how-do-i-request-removal-of-intimate-images-of-me-published-without-my-consent/"


def removal_draft(original_url: str, snapshot_url: str) -> dict:
    """Request text following the Internet Archive's published instructions. The user reviews and sends it."""
    body = (
        "Hello,\n\n"
        "I am asking you to exclude the following archived page from the Wayback Machine because it shows my "
        "personal information.\n\n"
        f"Archived copy: {snapshot_url}\n"
        f"Original page: {original_url}\n\n"
        "Time period I would like excluded: [all captures of this page / from DATE to DATE]\n"
        "My connection to the site: [I did not control this site / I controlled it from DATE to DATE]\n"
        "Why I am asking: [briefly describe the personal information shown, e.g. my home address and phone number]\n\n"
        "Thank you,\n[Your name]"
    )
    return {"to": REMOVAL_EMAIL, "subject": "Exclusion request: archived page showing my personal information", "body": body}


def parse_available(data: object) -> dict | None:
    """The closest archived copy, or None if there is none."""
    if not isinstance(data, dict):
        return None
    closest = (data.get("archived_snapshots") or {}).get("closest")
    if not isinstance(closest, dict) or not closest.get("available"):
        return None
    url = str(closest.get("url") or "")
    if not url.startswith(("http://web.archive.org/", "https://web.archive.org/")):
        return None
    captured = None
    try:
        captured = datetime.strptime(str(closest.get("timestamp")), "%Y%m%d%H%M%S").replace(tzinfo=UTC)
    except ValueError:
        pass
    return {"snapshot_url": "https://" + url.split("://", 1)[1], "captured_at": captured.isoformat() if captured else None}


class WaybackArchive(PublicApi):
    code = "wayback"
    budget = (300, 3600)

    def closest(self, url: str) -> dict | None:
        """Raises ProviderError when the archive can't be asked; returns None when no copy exists."""
        return parse_available(self.get_json("https://archive.org/wayback/available", {"url": url}))
