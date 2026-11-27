# Fix: `fetch_pdf_images` fails on PDFs with spot-colour images

Implementation guide for the **utkit** repository (`utkit/utils/pdf.py`).

## Problem

`fetch_pdf_images` aborts the whole PDF when one embedded image uses a colour space
that PNG cannot store. Seen in production on an NCERT textbook PDF:

```text
pymupdf.mupdf.FzErrorArgument: code=4: pixmap must be grayscale or rgb to write as png
  pix = Pixmap(Separation(DeviceRGB,Black), (0, 0, 492, 312), 0)
ValueError: Failed to open PDF '/tmp/.../NCERT-Class-10-Science.pdf': code=4: pixmap must be grayscale or rgb to write as png
```

## Root cause (utkit 0.23.0)

| # | Current code | Why it breaks |
|---|---|---|
| 1 | `if pix.n - pix.alpha > 3: pix = fitz.Pixmap(fitz.csRGB, pix)` | Only CMYK-like images (4 channels) are converted. A **Separation** (spot colour) or **DeviceN** image can have 1 channel, so it reaches `pix.save()` unconverted and PNG rejects it. |
| 2 | `try: pix.save(filepath) except OSError: continue` | MuPDF raises `FzErrorArgument`, not `OSError`, so the error escapes the per-image handler. |
| 3 | Outer `except Exception` → `ValueError("Failed to open PDF ...")` | Any per-image error fails the whole document, with a misleading "Failed to open" message. |
| 4 | Loop over `page.get_images()` with no de-duplication | An image reused on many pages (logos, headers) is saved once per page, wasting downstream vision-model calls. |
| 5 | `print(f"Saved: ...")`, `import fitz` | `print` in a library; the `fitz` name is deprecated in PyMuPDF. |

## Implementation steps

### Step 1 — Update imports at the top of `utkit/utils/pdf.py`

Replace:

```python
import os
import fitz
```

with:

```python
import logging
import os

import pymupdf

logger = logging.getLogger(__name__)
```

Then replace the remaining `fitz.open(` calls in `analyze_pdf_pages` and `pdf_to_images`
with `pymupdf.open(`. Those two functions need no other change: `page.get_pixmap()`
always renders Gray/RGB.

> `import pymupdf` needs PyMuPDF ≥ 1.24. utkit's `all` extra already requires `pymupdf>=1.28.0`.

### Step 2 — Replace `fetch_pdf_images` and add two helpers

Replace the whole existing `fetch_pdf_images` function with the following code. The signature
and return value are unchanged, so callers do not change.

```python
_PNG_COLORSPACES = {pymupdf.csGRAY.name, pymupdf.csRGB.name}


def _png_ready(pix: pymupdf.Pixmap) -> pymupdf.Pixmap:
    """Return a pixmap PNG can store: Gray or RGB (with optional alpha).

    PNG cannot store other colour spaces. Separation (spot colour), DeviceN,
    Indexed, CMYK, Lab and ICC-based images are converted to RGB. Checking
    ``pix.n`` is not enough: a Separation image has a single channel.
    """
    if pix.colorspace is None:  # stencil / alpha-only mask: nothing to describe
        raise ValueError("image has no colour space")
    if pix.colorspace.name in _PNG_COLORSPACES:
        return pix
    return pymupdf.Pixmap(pymupdf.csRGB, pix)


def _render_image_area(page: pymupdf.Page, xref: int) -> pymupdf.Pixmap | None:
    """Fallback: rasterise the area of the page where the image is drawn."""
    rects = page.get_image_rects(xref)
    if not rects:
        return None
    return page.get_pixmap(clip=rects[0], dpi=150, colorspace=pymupdf.csRGB, alpha=False)


def fetch_pdf_images(pdf_path, temp_dir):
    """Extract images from a PDF file into the given temp directory.

    Each embedded image is saved once as PNG (images reused on several pages
    are skipped after the first). An image that cannot be converted is logged
    and skipped, so one unusual image never fails the whole document.

    Args:
        pdf_path: Absolute or relative path to the PDF file.
        temp_dir: Directory where extracted images will be saved.

    Returns:
        A list of file paths for the extracted images.

    Raises:
        FileNotFoundError: If the PDF file does not exist.
        ValueError: If the file is not a valid PDF document.
        PermissionError: If the temp directory is not writable.
    """
    if not os.path.isfile(pdf_path):
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    if not os.access(temp_dir, os.W_OK):
        raise PermissionError(f"Temp directory is not writable: {temp_dir}")

    try:
        doc = pymupdf.open(pdf_path)
    except Exception as exc:
        raise ValueError(f"Failed to open PDF '{pdf_path}': {exc}") from exc

    saved_files = []
    seen = set()
    with doc:
        for page_num, page in enumerate(doc, start=1):
            for img in page.get_images(full=True):
                xref = img[0]
                if xref in seen:
                    continue
                seen.add(xref)

                filename = f"page{page_num}_img{len(saved_files) + 1}.png"
                filepath = os.path.join(temp_dir, filename)
                try:
                    try:
                        pix = _png_ready(pymupdf.Pixmap(doc, xref))
                    except Exception:
                        pix = _render_image_area(page, xref)
                        if pix is None:
                            raise
                    pix.save(filepath)
                except Exception as exc:
                    logger.warning(
                        "Skipped image xref=%s on page %s of %s: %s",
                        xref,
                        page_num,
                        os.path.basename(pdf_path),
                        exc,
                    )
                    continue

                saved_files.append(filepath)
                logger.debug("Saved: %s", filename)
    return saved_files
```

What changed, by root-cause number:

1. `_png_ready` converts **every** colour space other than Gray/RGB, by checking the colour
   space name rather than the channel count.
2. and 3. Each image has its own `try`/`except Exception`. A failure is logged and only
   that image is skipped. If direct conversion fails, the image area is rendered from the
   page as a fallback before giving up.
3. Only `pymupdf.open()` is wrapped in `ValueError("Failed to open PDF ...")`.
4. `seen` (by image `xref`) saves each image once.
5. `logging` replaces `print`, and `pymupdf` replaces `fitz`.

Behaviour notes for the changelog:
- Images that fail are now **skipped with a warning** instead of raising `ValueError`.
  `ValueError` is raised only when the file can't be opened as a PDF.
- `OSError` is no longer listed in the docstring's `Raises`, because write errors for
  individual images are skipped.
- File names stay `page{N}_img{M}.png`. `M` now counts saved images, so it has no gaps.

### Step 3 — Add tests: `tests/test_fetch_pdf_images.py`

The tests build their PDFs in code, so they need no fixture files. They need `pytest`,
`pymupdf` and `Pillow`.

```python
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
```

Expected result:

| Code | Result |
|---|---|
| utkit 0.23.0 (before the fix) | **3 failed, 4 passed**: separation, reused image, failing image |
| With Steps 1 and 2 applied | **7 passed** |

Both results were checked against PyMuPDF 1.28 / Python 3.12.

### Step 4 — Version, changelog and release

1. Bump the version (minor, since the error behaviour changed), for example `0.23.0` → `0.24.0`
   in `pyproject.toml`.
2. Changelog entry:

   ```text
   ### Fixed
   - fetch_pdf_images: convert images in Separation, DeviceN, Indexed, Lab and other
     non-Gray/RGB colour spaces to RGB before saving as PNG ("pixmap must be grayscale
     or rgb to write as png").
   - fetch_pdf_images: a single image that cannot be extracted is skipped with a warning
     instead of failing the whole PDF.
   ### Changed
   - fetch_pdf_images: images reused on several pages are saved once.
   - utils.pdf: use `import pymupdf` and `logging` instead of `fitz` and `print`.
   ```
3. Run the tests, build and publish to PyPI.

## Acceptance criteria

- [ ] A PDF with a Separation (spot colour) image extracts without error, and the image is saved as RGB PNG.
- [ ] One image that cannot be extracted is skipped with a `WARNING` log. The other images are still returned.
- [ ] An image used on several pages is saved once.
- [ ] A non-PDF file raises `ValueError("Failed to open PDF ...")`, and a missing file raises `FileNotFoundError`.
- [ ] `tests/test_fetch_pdf_images.py` passes (7 tests).
- [ ] The new version is published to PyPI.

## Follow-up in smart-learning (after the release)

The consumer currently uses a local workaround (`consumer/src/core/lib/pdf.py`). Once the new utkit is on PyPI:

```bash
cd consumer
uv add "utkit[all]>=0.24.0"   # updates pyproject.toml and uv.lock
```

1. In `consumer/src/service/extraction.py`:
   - Replace `from src.core.lib.pdf import extract_pdf_images` with `from utkit.utils.pdf import fetch_pdf_images`.
   - Replace `extract_pdf_images(str(download_path), temp_dir)` with `fetch_pdf_images(str(download_path), temp_dir)`.
2. Delete `consumer/src/core/lib/pdf.py`.
3. Redeploy the consumer. Re-process the affected file (NCERT Class 10 Science) to get its chunks and topics.
