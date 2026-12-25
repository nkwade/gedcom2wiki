import httpx
import pytest

from gedcom2wiki.gedcom.model import FamilyTree, Person
from gedcom2wiki.photos import download_photos

PNG = b"\x89PNG\r\n\x1a\n rest of the file"


@pytest.fixture
def server():
    """A fake web server that records which paths were requested."""
    requested: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        requested.append(request.url.path)
        match request.url.path:
            case "/ok":
                return httpx.Response(200, content=PNG)
            case "/page":
                return httpx.Response(200, text="<html>Please log in</html>")
            case "/slow":
                raise httpx.ReadTimeout("too slow")
        return httpx.Response(403)

    def client() -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(handle))

    return client, requested


def tree_with(*urls: str) -> FamilyTree:
    return FamilyTree(persons={"I1": Person("I1", photo_urls=list(urls))})


def test_photos_are_saved_once(tmp_path, server):
    client, requested = server
    tree = tree_with("http://x/ok")
    first = download_photos(tree, tmp_path, client())
    second = download_photos(tree, tmp_path, client())
    assert first == second
    assert (tmp_path / first["http://x/ok"]).read_bytes() == PNG
    assert requested == ["/ok"]


def test_failures_are_left_out(tmp_path, server, caplog):
    client, _ = server
    bad = ["http://x/expired", "http://x/page", "http://x/slow", "C:\\photos\\1.jpg"]
    saved = download_photos(tree_with("http://x/ok", *bad), tmp_path, client())
    assert list(saved) == ["http://x/ok"]
    assert "4 of 5 photos" in caplog.text
    assert len(list(tmp_path.iterdir())) == 1
