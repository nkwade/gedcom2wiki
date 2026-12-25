"""Download the photos a tree links to, keeping them between runs."""

import hashlib
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

from gedcom2wiki.gedcom.model import FamilyTree

log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 20
MAX_WORKERS = 8

# How each supported format starts; servers often mislabel images
SIGNATURES = {
    b"\xff\xd8\xff": ".jpg",
    b"\x89PNG\r\n\x1a\n": ".png",
    b"GIF8": ".gif",
}


class PhotoError(Exception):
    pass


def download_photos(
    tree: FamilyTree, folder: Path, client: httpx.Client | None = None
) -> dict[str, str]:
    """Save every photo into folder and return the file name for each URL.

    Photos already in the folder are not downloaded again. Ones that cannot be
    downloaded are logged and left out.
    """
    urls = {url for person in tree.persons.values() for url in person.photo_urls}
    if not urls:
        return {}
    folder.mkdir(parents=True, exist_ok=True)
    client = client or httpx.Client(timeout=TIMEOUT_SECONDS, follow_redirects=True)

    def fetch(url: str) -> tuple[str, str | None]:
        try:
            return url, _fetch(url, folder, client)
        except (httpx.HTTPError, httpx.InvalidURL, PhotoError) as error:
            log.debug("Could not download %s: %s", url, error)
            return url, None

    with client, ThreadPoolExecutor(MAX_WORKERS) as pool:
        saved = {url: name for url, name in pool.map(fetch, sorted(urls)) if name}
    if len(saved) < len(urls):
        log.warning(
            "%d of %d photos could not be downloaded; links in GEDCOM exports often "
            "expire, so try a fresh export",
            len(urls) - len(saved),
            len(urls),
        )
    return saved


def _fetch(url: str, folder: Path, client: httpx.Client) -> str:
    stem = hashlib.sha256(url.encode()).hexdigest()[:16]
    for suffix in SIGNATURES.values():
        if (folder / f"{stem}{suffix}").exists():
            return f"{stem}{suffix}"

    if not url.lower().startswith(("http://", "https://")):
        raise PhotoError("not a web address")
    data = client.get(url).raise_for_status().content
    suffix = next((s for start, s in SIGNATURES.items() if data.startswith(start)), "")
    if not suffix:
        raise PhotoError("not a JPEG, PNG or GIF image")
    partial = folder / f"{stem}.part"  # so an interrupted run leaves no broken photo
    partial.write_bytes(data)
    partial.replace(folder / f"{stem}{suffix}")
    return f"{stem}{suffix}"
