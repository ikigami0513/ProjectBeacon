import io
import logging
from pathlib import Path

import pytest
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from PIL import Image, PngImagePlugin

from documents.services import thumbnails
from documents.services.thumbnails import (
    THUMBNAIL_SIZE,
    delete_thumbnails,
    get_or_create_thumbnail,
    thumbnail_name,
)
from documents.tests.factories import DocumentFactory

pytestmark = pytest.mark.django_db


def _image_bytes(fmt: str, size=(640, 480), mode="RGB", color="red", **save_kwargs) -> bytes:
    """Build a fictional image in memory."""
    buffer = io.BytesIO()
    Image.new(mode, size, color).save(buffer, format=fmt, **save_kwargs)
    return buffer.getvalue()


def _image_document(filename="image.png", data=None, **kwargs):
    if data is None:
        data = _image_bytes("PNG")
    return DocumentFactory(file__filename=filename, file__data=data, **kwargs)


def _open_thumbnail(name: str) -> Image.Image:
    with default_storage.open(name, "rb") as stored:
        image = Image.open(io.BytesIO(stored.read()))
        image.load()
    return image


def _thumbnail_files() -> list[Path]:
    root = Path(settings.MEDIA_ROOT) / "thumbnails"
    return sorted(path for path in root.rglob("*") if path.is_file()) if root.exists() else []


class _OpenSpy:
    """Count calls to ``Image.open`` while delegating to the real function."""

    def __init__(self, monkeypatch):
        self.calls = 0
        self._real_open = Image.open
        monkeypatch.setattr(Image, "open", self)

    def __call__(self, *args, **kwargs):
        self.calls += 1
        return self._real_open(*args, **kwargs)


# --- Naming ------------------------------------------------------------------------------------


def test_thumbnail_name_mirrors_source_path_outside_documents():
    assert (
        thumbnail_name("documents/2026/12/ab12cd34.png")
        == "thumbnails/documents/2026/12/ab12cd34-320.webp"
    )


# --- Generation --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("filename", "fmt"),
    [("carte.png", "PNG"), ("carte.jpg", "JPEG"), ("carte.jpeg", "JPEG"), ("carte.webp", "WEBP")],
)
def test_supported_images_produce_a_webp_thumbnail_under_media_root(filename, fmt):
    document = _image_document(filename, _image_bytes(fmt, size=(1000, 500)))

    name = get_or_create_thumbnail(document)

    assert name == thumbnail_name(document.file.name)
    assert name.startswith("thumbnails/documents/")
    assert name.endswith(f"-{THUMBNAIL_SIZE}.webp")
    path = Path(settings.MEDIA_ROOT) / name
    assert path.is_file()
    assert path.resolve().is_relative_to(Path(settings.MEDIA_ROOT).resolve())
    thumbnail = _open_thumbnail(name)
    assert thumbnail.format == "WEBP"
    assert thumbnail.size == (320, 160)


def test_portrait_image_is_limited_on_its_height():
    document = _image_document(data=_image_bytes("PNG", size=(400, 800)))

    assert _open_thumbnail(get_or_create_thumbnail(document)).size == (160, 320)


def test_small_image_is_not_enlarged():
    document = _image_document(data=_image_bytes("PNG", size=(50, 30)))

    assert _open_thumbnail(get_or_create_thumbnail(document)).size == (50, 30)


def test_original_file_is_left_untouched():
    data = _image_bytes("PNG")
    document = _image_document(data=data)

    get_or_create_thumbnail(document)

    with document.file.storage.open(document.file.name, "rb") as stored:
        assert stored.read() == data


# --- Cache -------------------------------------------------------------------------------------


def test_second_call_reuses_the_thumbnail_without_opening_the_source(monkeypatch):
    document = _image_document()
    spy = _OpenSpy(monkeypatch)

    first = get_or_create_thumbnail(document)
    assert spy.calls == 1

    second = get_or_create_thumbnail(document)

    assert second == first
    assert spy.calls == 1
    assert len(_thumbnail_files()) == 1


def test_deleted_thumbnail_is_regenerated(monkeypatch):
    document = _image_document()
    name = get_or_create_thumbnail(document)
    default_storage.delete(name)
    spy = _OpenSpy(monkeypatch)

    assert get_or_create_thumbnail(document) == name
    assert spy.calls == 1
    assert default_storage.exists(name)


def test_concurrent_creation_keeps_expected_name_and_drops_duplicate(monkeypatch):
    document = _image_document()
    name = thumbnail_name(document.file.name)
    # Simulate another request writing the thumbnail between exists() and save().
    real_exists = default_storage.exists
    raced = []

    def exists_then_race(candidate):
        result = real_exists(candidate)
        if candidate == name and not raced:
            raced.append(True)
            default_storage.save(name, ContentFile(b"written by another request"))
        return result

    monkeypatch.setattr(thumbnails.default_storage, "exists", exists_then_race)

    assert get_or_create_thumbnail(document) == name
    assert raced
    assert [path.name for path in _thumbnail_files()] == [Path(name).name]
    with default_storage.open(name, "rb") as stored:
        assert stored.read() == b"written by another request"


def test_replacing_the_file_gives_a_new_thumbnail_path():
    document = _image_document()
    old_name = get_or_create_thumbnail(document)

    document.file.save("nouvelle.png", ContentFile(_image_bytes("PNG", color="blue")))
    new_name = get_or_create_thumbnail(document)

    assert new_name != old_name
    assert _open_thumbnail(new_name).convert("RGB").getpixel((0, 0)) == pytest.approx(
        (0, 0, 255), abs=8
    )


# --- Image modes and metadata ------------------------------------------------------------------


def test_exif_orientation_is_applied_and_exif_is_dropped():
    exif = Image.Exif()
    exif[0x0112] = 6  # Orientation: rotate 90° clockwise to display.
    exif[0x010F] = "Fictional camera"  # Make.
    data = _image_bytes("JPEG", size=(400, 200), exif=exif.tobytes())
    document = _image_document("photo.jpg", data)

    thumbnail = _open_thumbnail(get_or_create_thumbnail(document))

    assert thumbnail.size == (160, 320)
    assert "exif" not in thumbnail.info
    assert len(thumbnail.getexif()) == 0


def test_transparent_palette_png_keeps_alpha():
    image = Image.new("P", (40, 40), 0)
    image.putpalette([255, 0, 0, 0, 255, 0])
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", transparency=0)
    document = _image_document("palette.png", buffer.getvalue())

    thumbnail = _open_thumbnail(get_or_create_thumbnail(document))

    assert thumbnail.mode == "RGBA"
    assert thumbnail.getpixel((0, 0))[3] == 0


@pytest.mark.parametrize(
    ("filename", "fmt", "mode", "expected_mode"),
    [
        ("cmjn.jpg", "JPEG", "CMYK", "RGB"),
        ("gris.png", "PNG", "LA", "RGBA"),
        ("gris.png", "PNG", "L", "RGB"),
        ("palette.png", "PNG", "P", "RGB"),
    ],
)
def test_other_modes_are_converted(filename, fmt, mode, expected_mode):
    document = _image_document(filename, _image_bytes(fmt, size=(64, 64), mode=mode, color=0))

    assert _open_thumbnail(get_or_create_thumbnail(document)).mode == expected_mode


def test_16_bit_grayscale_is_scaled_not_clipped():
    image = Image.new("I;16", (64, 64), 32768)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    document = _image_document("profondeur.png", buffer.getvalue())

    thumbnail = _open_thumbnail(get_or_create_thumbnail(document))

    assert thumbnail.mode == "RGB"
    red, green, blue = thumbnail.getpixel((0, 0))
    assert red == pytest.approx(128, abs=4)
    assert red == green == blue


def test_animated_webp_uses_first_frame_only():
    frames = [Image.new("RGB", (64, 64), color) for color in ("red", "blue", "green")]
    buffer = io.BytesIO()
    frames[0].save(buffer, format="WEBP", save_all=True, append_images=frames[1:], lossless=True)
    document = _image_document("anime.webp", buffer.getvalue())

    thumbnail = _open_thumbnail(get_or_create_thumbnail(document))

    assert getattr(thumbnail, "n_frames", 1) == 1
    assert thumbnail.convert("RGB").getpixel((0, 0)) == pytest.approx((255, 0, 0), abs=8)


# --- Excluded documents ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("filename", "data"),
    [
        ("dessin.svg", b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'),
        ("plan.pdf", b"%PDF-1.4 fictif"),
        ("notes.txt", b"Contenu fictif."),
        ("notes.md", b"# Titre fictif"),
    ],
)
def test_non_raster_documents_return_none_without_creating_files(filename, data, monkeypatch):
    document = _image_document(filename, data)
    spy = _OpenSpy(monkeypatch)

    assert get_or_create_thumbnail(document) is None
    assert spy.calls == 0
    assert _thumbnail_files() == []


def test_document_without_file_returns_none():
    document = _image_document()
    document.file = None

    assert get_or_create_thumbnail(document) is None


# --- Errors ------------------------------------------------------------------------------------


def _assert_warned_and_nothing_created(caplog, slug):
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert slug in warnings[0].getMessage()
    assert _thumbnail_files() == []


def test_missing_file_returns_none_with_warning(caplog):
    document = _image_document(slug="image-disparue")
    document.file.storage.delete(document.file.name)

    with caplog.at_level(logging.WARNING, logger="documents.services.thumbnails"):
        assert get_or_create_thumbnail(document) is None

    _assert_warned_and_nothing_created(caplog, "image-disparue")


def test_corrupted_content_returns_none_with_warning(caplog):
    document = _image_document("faux.png", b"not an image at all", slug="image-corrompue")

    with caplog.at_level(logging.WARNING, logger="documents.services.thumbnails"):
        assert get_or_create_thumbnail(document) is None

    _assert_warned_and_nothing_created(caplog, "image-corrompue")


@pytest.mark.parametrize(("filename", "fmt"), [("coupe.jpg", "JPEG"), ("coupe.png", "PNG")])
def test_truncated_image_returns_none_with_warning(filename, fmt, caplog):
    image = Image.effect_noise((256, 256), 64).convert("RGB")
    buffer = io.BytesIO()
    image.save(buffer, format=fmt)
    data = buffer.getvalue()
    document = _image_document(filename, data[: len(data) // 2], slug="image-tronquee")

    with caplog.at_level(logging.WARNING, logger="documents.services.thumbnails"):
        assert get_or_create_thumbnail(document) is None

    _assert_warned_and_nothing_created(caplog, "image-tronquee")


def test_image_in_another_format_than_allowed_is_rejected(caplog):
    data = _image_bytes("GIF", size=(64, 64), mode="P")
    document = _image_document("deguise.png", data, slug="gif-deguise")

    with caplog.at_level(logging.WARNING, logger="documents.services.thumbnails"):
        assert get_or_create_thumbnail(document) is None

    _assert_warned_and_nothing_created(caplog, "gif-deguise")


def test_png_with_oversized_compressed_text_returns_none_with_warning(caplog):
    info = PngImagePlugin.PngInfo()
    info.add_itxt("XML:com.adobe.xmp", "a" * (PngImagePlugin.MAX_TEXT_CHUNK + 1), zip=True)
    document = _image_document(data=_image_bytes("PNG", pnginfo=info), slug="texte-enorme")

    with caplog.at_level(logging.WARNING, logger="documents.services.thumbnails"):
        assert get_or_create_thumbnail(document) is None  # Pillow raises ValueError.

    _assert_warned_and_nothing_created(caplog, "texte-enorme")


@pytest.mark.parametrize(("filename", "fmt"), [("photo.webp", "WEBP"), ("photo.png", "PNG")])
def test_malformed_exif_returns_none_with_warning(filename, fmt, caplog):
    data = _image_bytes(fmt, exif=b"Exif\x00\x00not a TIFF header")
    document = _image_document(filename, data, slug="exif-abime")

    with caplog.at_level(logging.WARNING, logger="documents.services.thumbnails"):
        assert get_or_create_thumbnail(document) is None  # Pillow raises SyntaxError.

    _assert_warned_and_nothing_created(caplog, "exif-abime")


# pyproject.toml turns RuntimeWarning (parent of DecompressionBombWarning) into an error: restore
# the default behaviour so that this test proves the service handles the warning by itself.
@pytest.mark.filterwarnings("default::PIL.Image.DecompressionBombWarning")
@pytest.mark.parametrize(
    "size",
    [(15, 10), (40, 40)],  # 150 px: between 1x and 2x the limit (warning); 1600 px: beyond 2x.
    ids=["between-1x-and-2x", "beyond-2x"],
)
def test_decompression_bomb_returns_none_without_file(size, monkeypatch, caplog):
    document = _image_document(data=_image_bytes("PNG", size=size), slug="bombe")
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100)

    with caplog.at_level(logging.WARNING, logger="documents.services.thumbnails"):
        assert get_or_create_thumbnail(document) is None

    _assert_warned_and_nothing_created(caplog, "bombe")
    assert Image.MAX_IMAGE_PIXELS == 100  # Never changed by the service.


# --- Deletion ----------------------------------------------------------------------------------


def test_delete_thumbnails_removes_thumbnail_and_keeps_original():
    document = _image_document()
    name = get_or_create_thumbnail(document)

    delete_thumbnails(document.file.name)

    assert not default_storage.exists(name)
    assert document.file.storage.exists(document.file.name)


def test_delete_thumbnails_removes_every_size_but_not_other_stems():
    document = _image_document()
    name = get_or_create_thumbnail(document)
    other_size = name.replace(f"-{THUMBNAIL_SIZE}.webp", "-640.webp")
    neighbour = name.replace(f"-{THUMBNAIL_SIZE}.webp", "x-320.webp")
    not_numeric = name.replace(f"-{THUMBNAIL_SIZE}.webp", "-grand.webp")
    for extra in (other_size, neighbour, not_numeric):
        default_storage.save(extra, ContentFile(b"fictif"))

    delete_thumbnails(document.file.name)

    assert not default_storage.exists(name)
    assert not default_storage.exists(other_size)
    assert default_storage.exists(neighbour)
    assert default_storage.exists(not_numeric)


def test_delete_thumbnails_after_replacement_purges_the_old_one_only():
    document = _image_document()
    old_source = document.file.name
    old_name = get_or_create_thumbnail(document)
    document.file.save("nouvelle.png", ContentFile(_image_bytes("PNG")))
    new_name = get_or_create_thumbnail(document)

    delete_thumbnails(old_source)

    assert not default_storage.exists(old_name)
    assert default_storage.exists(new_name)


@pytest.mark.parametrize("source_name", ["documents/2026/12/absent00.png", "racine.png", ""])
def test_delete_thumbnails_without_thumbnail_does_nothing(source_name):
    delete_thumbnails(source_name)  # Thumbnail directory does not even exist.

    assert _thumbnail_files() == []


def test_delete_thumbnails_in_existing_directory_without_match_does_nothing():
    document = _image_document()
    name = get_or_create_thumbnail(document)

    delete_thumbnails(str(Path(document.file.name).with_name("autre000.png")))

    assert default_storage.exists(name)
