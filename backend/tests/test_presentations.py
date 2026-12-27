from collections.abc import Iterator
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.api.presentations import MAX_FILE_BYTES
from app.config import get_settings
from app.main import app
from app.processing.pdf import DECK_FILE, MAX_IMAGE_SIDE, MAX_PAGES


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    # Shared, because starting the worker process is slow
    with TestClient(app) as client:
        yield client


@pytest.fixture(autouse=True)
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    path = tmp_path / "data"
    monkeypatch.setenv("DATA_DIR", str(path))
    get_settings.cache_clear()
    yield path
    get_settings.cache_clear()


def make_pdf(
    pages: int = 2, size: tuple[float, float] = (960, 540), **save_options
) -> bytes:
    with pymupdf.open() as doc:
        for number in range(1, pages + 1):
            page = doc.new_page(width=size[0], height=size[1])
            page.insert_text((20, 50), f"Slide {number}")
        return doc.tobytes(**save_options)


def upload(client: TestClient, data: bytes, name: str = "deck.pdf"):
    return client.post("/presentations", files={"file": (name, data)})


def assert_rejected(response, status: int, message: str, data_dir: Path) -> None:
    assert response.status_code == status
    assert message in response.json()["detail"]
    assert not data_dir.exists()


def test_valid_deck(client: TestClient) -> None:
    response = upload(client, make_pdf())
    assert response.status_code == 201
    deck = response.json()
    assert deck["page_count"] == 2
    assert [page["text"] for page in deck["pages"]] == ["Slide 1", "Slide 2"]
    assert client.get(f"/presentations/{deck['id']}").json() == deck

    image = client.get(f"/presentations/{deck['id']}/pages/2/image")
    assert image.headers["content-type"] == "image/png"
    pixmap = pymupdf.Pixmap(image.content)
    assert (pixmap.width, pixmap.height) == (1600, 900)


@pytest.mark.parametrize("size", [(5000, 3000), (333.3, 777.7), (100, 100)])
def test_image_side_is_capped(client: TestClient, size: tuple[float, float]) -> None:
    page = upload(client, make_pdf(1, size)).json()["pages"][0]
    assert max(page["width"], page["height"]) == MAX_IMAGE_SIDE


def test_reupload_is_not_processed_again(client: TestClient, data_dir: Path) -> None:
    data = make_pdf()
    first = upload(client, data)
    image = data_dir / first.json()["id"] / "1.png"
    image.write_bytes(b"marker")

    second = upload(client, data, "renamed.pdf")
    assert second.status_code == 200
    assert second.json() == first.json()
    assert image.read_bytes() == b"marker"


def test_unfinished_deck_is_processed_again(client: TestClient, data_dir: Path) -> None:
    data = make_pdf()
    deck_id = upload(client, data).json()["id"]
    (data_dir / deck_id / DECK_FILE).unlink()
    assert client.get(f"/presentations/{deck_id}").status_code == 404
    assert upload(client, data).status_code == 201


def test_filename_is_not_used_as_a_path(client: TestClient, data_dir: Path) -> None:
    deck = upload(client, make_pdf(1), "../../evil.pdf").json()
    files = {path.name for path in data_dir.parent.rglob("*") if path.is_file()}
    assert files == {"1.png", DECK_FILE}
    assert [path.name for path in data_dir.iterdir()] == [deck["id"]]


def test_page_limit_is_inclusive(client: TestClient) -> None:
    assert upload(client, make_pdf(MAX_PAGES)).json()["page_count"] == MAX_PAGES


def test_rejects_too_many_pages(client: TestClient, data_dir: Path) -> None:
    response = upload(client, make_pdf(MAX_PAGES + 1))
    assert_rejected(response, 422, "31 pages", data_dir)


@pytest.mark.parametrize("data", [b"", b"just text", b"\x89PNG\r\n\x1a\n"])
def test_rejects_non_pdf(client: TestClient, data_dir: Path, data: bytes) -> None:
    assert_rejected(upload(client, data), 415, "not a PDF", data_dir)


def test_rejects_large_file(client: TestClient, data_dir: Path) -> None:
    data = make_pdf().ljust(MAX_FILE_BYTES + 1, b"\0")
    assert_rejected(upload(client, data), 413, "20 MB", data_dir)


@pytest.mark.parametrize("passwords", [{"user_pw": "u", "owner_pw": "o"}, {"owner_pw": "o"}])
def test_rejects_encrypted(
    client: TestClient, data_dir: Path, passwords: dict[str, str]
) -> None:
    data = make_pdf(encryption=pymupdf.PDF_ENCRYPT_AES_256, **passwords)
    assert_rejected(upload(client, data), 422, "encrypted", data_dir)


@pytest.mark.parametrize("data", [b"%PDF-1.7 junk", make_pdf()[:100]])
def test_rejects_corrupt(client: TestClient, data_dir: Path, data: bytes) -> None:
    assert_rejected(upload(client, data), 422, "corrupt", data_dir)


def test_unknown_deck_and_page(client: TestClient) -> None:
    assert client.get(f"/presentations/{'0' * 64}").status_code == 404
    assert client.get("/presentations/not-a-hash").status_code == 422
    deck_id = upload(client, make_pdf(1)).json()["id"]
    for number in (0, 2):
        response = client.get(f"/presentations/{deck_id}/pages/{number}/image")
        assert response.status_code == 404
