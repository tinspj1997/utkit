"""Tests for utkit.utils.pdf.fetch_pdf_images.

The PDFs are built in code. Two PyMuPDF quirks matter when building them:
- ``doc.new_page()`` detaches previously returned Page objects, so create all
  pages first and then use ``doc[i]``.
- ``insert_image`` de-duplicates identical pixel data into one image object,
  so images that are modified afterwards must have different pixels.
"""

from pathlib import Path

import pymupdf
import pytest
from PIL import Image

from utkit.utils.pdf import fetch_pdf_images

SEPARATION_BLACK = (
    "[/Separation /Black /DeviceRGB "
    "<< /FunctionType 2 /Domain [0 1] /C0 [1 1 1] /C1 [0 0 0] /N 1 >>]"
)


def _pixmap(colorspace: pymupdf.Colorspace, seed: int = 0) -> pymupdf.Pixmap:
    """A 300x200 image with enough detail to look like a real picture."""
    pix = pymupdf.Pixmap(colorspace, pymupdf.IRect(0, 0, 300, 200), False)
    n = colorspace.n
    for x in range(0, 300, 2):
        for y in range(0, 200, 2):
            pix.set_pixel(
                x, y, tuple((x * (i + 3) + y * (i + 7) + seed) % 256 for i in range(n))
            )
    return pix


def _build(path: Path, pages: int, fill) -> Path:
    doc = pymupdf.open()
    for _ in range(pages):
        doc.new_page()
    fill(doc)
    doc.save(path)
    return path


RECT = pymupdf.Rect(20, 20, 320, 220)
RECT_2 = pymupdf.Rect(20, 260, 320, 460)


def test_separation_colorspace_image_is_converted(tmp_path):
    """Regression: 'pixmap must be grayscale or rgb to write as png'."""

    def fill(doc):
        doc[0].insert_image(RECT, pixmap=_pixmap(pymupdf.csGRAY))
        xref = doc[0].get_images()[0][0]
        doc.xref_set_key(xref, "ColorSpace", SEPARATION_BLACK)
        doc[0].insert_image(RECT_2, pixmap=_pixmap(pymupdf.csRGB))

    pdf = _build(tmp_path / "separation.pdf", 1, fill)
    assert pymupdf.open(pdf)[0].get_images(full=True)[0][5] == "Separation"

    out = tmp_path / "out"
    out.mkdir()
    saved = fetch_pdf_images(str(pdf), str(out))

    assert len(saved) == 2
    for path in saved:
        assert Image.open(path).mode in {"L", "LA", "RGB", "RGBA"}


def test_cmyk_and_indexed_images_are_converted(tmp_path):
    def fill(doc):
        doc[0].insert_image(RECT, pixmap=_pixmap(pymupdf.csCMYK))
        doc[1].insert_image(RECT, pixmap=_pixmap(pymupdf.csGRAY, seed=5))
        xref = doc[1].get_images()[0][0]
        palette = "".join(f"{i * 3 % 256:02x}{i * 5 % 256:02x}{i * 7 % 256:02x}" for i in range(256))
        doc.xref_set_key(xref, "ColorSpace", f"[/Indexed /DeviceRGB 255 <{palette}>]")

    pdf = _build(tmp_path / "mixed.pdf", 2, fill)
    out = tmp_path / "out"
    out.mkdir()
    saved = fetch_pdf_images(str(pdf), str(out))

    assert [Path(p).name for p in saved] == ["page1_img1.png", "page2_img2.png"]
    assert all(Image.open(p).mode in {"L", "LA", "RGB", "RGBA"} for p in saved)


def test_image_reused_on_several_pages_is_saved_once(tmp_path):
    def fill(doc):
        doc[0].insert_image(RECT, pixmap=_pixmap(pymupdf.csRGB))
        xref = doc[0].get_images()[0][0]
        doc[1].insert_image(RECT, xref=xref)
        doc[2].insert_image(RECT, xref=xref)

    pdf = _build(tmp_path / "reused.pdf", 3, fill)
    out = tmp_path / "out"
    out.mkdir()

    assert len(fetch_pdf_images(str(pdf), str(out))) == 1


def test_one_failing_image_does_not_fail_the_document(tmp_path, monkeypatch, caplog):
    def fill(doc):
        doc[0].insert_image(RECT, pixmap=_pixmap(pymupdf.csRGB))
        doc[0].insert_image(RECT_2, pixmap=_pixmap(pymupdf.csRGB, seed=9))

    pdf = _build(tmp_path / "two.pdf", 1, fill)
    out = tmp_path / "out"
    out.mkdir()

    real_save = pymupdf.Pixmap.save
    calls = {"n": 0}

    def save_failing_first(self, filename, *args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("code=4: pixmap must be grayscale or rgb to write as png")
        return real_save(self, filename, *args, **kwargs)

    monkeypatch.setattr(pymupdf.Pixmap, "save", save_failing_first)
    with caplog.at_level("WARNING"):
        saved = fetch_pdf_images(str(pdf), str(out))

    assert len(saved) == 1
    assert "Skipped image" in caplog.text


def test_pdf_without_images_returns_empty_list(tmp_path):
    pdf = _build(tmp_path / "empty.pdf", 1, lambda doc: None)
    out = tmp_path / "out"
    out.mkdir()

    assert fetch_pdf_images(str(pdf), str(out)) == []


def test_invalid_pdf_raises_value_error(tmp_path):
    bogus = tmp_path / "bogus.pdf"
    bogus.write_text("not a pdf")

    with pytest.raises(ValueError, match="Failed to open PDF"):
        fetch_pdf_images(str(bogus), str(tmp_path))


def test_missing_pdf_raises_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        fetch_pdf_images(str(tmp_path / "missing.pdf"), str(tmp_path))
