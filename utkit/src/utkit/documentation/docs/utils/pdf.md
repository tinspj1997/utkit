---
icon: lucide/file-text
---

# PDF utilities

The `utkit.utils.pdf` module provides utilities for analyzing and converting PDF documents: detecting page types (images, vector graphics, tables), rendering pages as images, and extracting embedded images.

---

## Installation

`PyMuPDF` (imported as `pymupdf`, version 1.28 or later) is required for all PDF operations. Install it with pip:

```bash
pip install utkit[all]
```

Or with [uv](https://docs.astral.sh/uv/):

```bash
uv add "utkit[all]"
```

> `PyMuPDF` is now included in the `all` extra category, which combines all optional dependencies.

---

## Quick start

```python
from utkit.utils.pdf import analyze_pdf_pages, pdf_to_images

# Analyze a PDF to find pages with images, vectors, or tables
result = analyze_pdf_pages("document.pdf")
print(result)
# {
#     "image_pages": [1, 3],
#     "vector_pages": [2],
#     "table_pages": [4, 5],
#     "vision_pages": [1, 2, 3, 4, 5]
# }

# Convert all pages to PNG images
paths = pdf_to_images("document.pdf", output_dir="pages", dpi=200)
print(paths)  # ["pages/page_1.png", "pages/page_2.png", ...]
```

---

## `analyze_pdf_pages`

Detect different page types in a PDF by scanning each page for embedded images, vector drawings, and tables.

```python
def analyze_pdf_pages(pdf_path: str) -> dict[str, list[int]]
```

| Parameter | Type | Description |
|---|---|---|
| `pdf_path` | `str` | Path to the PDF file to analyze. |

**Returns:** `dict[str, list[int]]` — A dictionary with four keys, each containing a sorted list of 1-based page numbers:

| Key | Description |
|---|---|
| `image_pages` | Pages that contain embedded raster images. |
| `vector_pages` | Pages that contain vector graphics (drawings, shapes). |
| `table_pages` | Pages that contain tabular data detected by PyMuPDF. |
| `vision_pages` | Union of all the above — pages that likely need visual inspection. |

### Basic analysis

```python
from utkit.utils.pdf import analyze_pdf_pages

result = analyze_pdf_pages("report.pdf")
print(result)
# {
#     "image_pages": [1, 3, 7],
#     "vector_pages": [2, 8],
#     "table_pages": [4, 5, 6],
#     "vision_pages": [1, 2, 3, 4, 5, 6, 7, 8]
# }
```

### Filtering pages that need visual processing

```python
from utkit.utils.pdf import analyze_pdf_pages

result = analyze_pdf_pages("document.pdf")

# Pages that contain tables — may need structured extraction
table_pages = result["table_pages"]

# Pages with images or vector graphics — may need OCR
vision_pages = result["vision_pages"]

print(f"Tables found on pages: {table_pages}")
print(f"Vision processing needed for pages: {vision_pages}")
```

---

## `pdf_to_images`

Convert every page of a PDF to a PNG image at the specified DPI. Useful for OCR pipelines, preview generation, or archival purposes.

```python
def pdf_to_images(pdf_path: str, output_dir: str = "pages", dpi: int = 300) -> list[str]
```

| Parameter | Type | Default | Description |
|---|---|---|---|
| `pdf_path` | `str` | — | Path to the PDF file to convert. |
| `output_dir` | `str` | `"pages"` | Directory where the PNG images will be saved. Created automatically if it doesn't exist. |
| `dpi` | `int` | `300` | Output resolution in dots per inch. Higher values produce larger, sharper images. |

**Returns:** `list[str]` — List of absolute or relative paths to the generated PNG files, one per page.

### Default conversion (300 DPI)

```python
from utkit.utils.pdf import pdf_to_images

paths = pdf_to_images("document.pdf")
print(paths)
# ["pages/page_1.png", "pages/page_2.png", ...]
```

### Custom output directory and DPI

```python
from utkit.utils.pdf import pdf_to_images

paths = pdf_to_images("scan.pdf", output_dir="output", dpi=150)
print(paths)
# ["output/page_1.png", "output/page_2.png", ...]
```

### Using with `analyze_pdf_pages` for selective conversion

```python
from utkit.utils.pdf import analyze_pdf_pages, pdf_to_images

# First, find which pages need visual processing
result = analyze_pdf_pages("document.pdf")

# Convert only the vision-relevant pages
all_images = pdf_to_images("document.pdf", output_dir="vision_pages")
vision_images = [all_images[i - 1] for i in result["vision_pages"]]

print(f"Converting {len(vision_images)} vision-relevant pages")
for path in vision_images:
    print(path)
```
---

## `fetch_pdf_images`

Extract the embedded images from a PDF file into a directory, as PNG files, for post-processing (upload, OCR, vision models, and so on).

```python
def fetch_pdf_images(pdf_path: str, temp_dir: str) -> list[str]
```

| Parameter | Type | Description |
|---|---|---|
| `pdf_path` | `str` | Path to the PDF file to extract images from. |
| `temp_dir` | `str` | Existing, writable directory where extracted images will be saved. |

**Returns:** `list[str]` — List of file paths for the extracted images (PNG format), in page order.

**Raises:**

- `FileNotFoundError` — If the PDF file does not exist.
- `ValueError` — If the file cannot be opened as a PDF document.
- `PermissionError` — If the temp directory is not writable.

An image that cannot be extracted does **not** raise. It is skipped and logged as a warning (see [Skipped images and logging](#skipped-images-and-logging)).

### How images are saved

- **Each image is saved once.** An image reused on several pages (a logo, a header) is saved only for the first page it appears on.
- **File names** follow `page{N}_img{M}.png`, where `N` is the 1-based page number and `M` counts the saved images across the whole document, with no gaps. For example: `page1_img1.png`, `page1_img2.png`, `page3_img3.png`.
- **Every file is a Gray or RGB PNG** (with alpha when the source image has transparency). See [Colour spaces](#colour-spaces).

### Basic usage

```python
import shutil
import tempfile

from utkit.utils.pdf import fetch_pdf_images

temp_dir = tempfile.mkdtemp(prefix="pdf_images_")

try:
    saved_files = fetch_pdf_images("document.pdf", temp_dir)
    print(f"Extracted {len(saved_files)} images")

    for filepath in saved_files:
        print(f"Image: {filepath}")
finally:
    shutil.rmtree(temp_dir, ignore_errors=True)
```

### With post-processing operations

Using `tempfile.TemporaryDirectory` removes the images automatically when the block ends:

```python
import tempfile

from utkit.utils.pdf import fetch_pdf_images

with tempfile.TemporaryDirectory(prefix="pdf_images_") as temp_dir:
    saved_files = fetch_pdf_images("scan.pdf", temp_dir)

    # --- Post-processing operations (images are accessible here) ---
    for filepath in saved_files:
        print(f"Post-processing: {filepath}")
        # Your operations here (upload, resize, OCR, etc.)

# The directory and its images are deleted here.
```

### Colour spaces

PNG can only store grayscale and RGB images, but PDFs (especially print-ready ones such as textbooks) often contain images in other colour spaces. `fetch_pdf_images` converts every image that is not Gray or RGB to RGB before saving:

| Colour space in the PDF | Saved as |
|---|---|
| DeviceGray, DeviceRGB | Unchanged (Gray / RGB) |
| DeviceCMYK | RGB |
| Separation (spot colour) | RGB |
| DeviceN | RGB |
| Indexed (palette) | RGB |
| Lab, ICC-based | RGB |

If an image cannot be converted directly, the area of the page where it is drawn is rendered at 150 DPI instead. If that also fails, the image is skipped.

```python
import tempfile

from utkit.utils.pdf import fetch_pdf_images

# CMYK and spot-colour images are converted to RGB automatically
with tempfile.TemporaryDirectory(prefix="pdf_images_") as temp_dir:
    saved_files = fetch_pdf_images("print_document.pdf", temp_dir)

    for filepath in saved_files:
        print(f"PNG saved: {filepath}")
```

### Skipped images and logging

One unusual or damaged image never fails the whole document. When an image cannot be extracted, it is left out of the returned list and a `WARNING` is logged through the standard `logging` module, under the logger name `utkit.utils.pdf`:

```text
WARNING utkit.utils.pdf: Skipped image xref=42 on page 7 of book.pdf: <reason>
```

Each saved image is also logged at `DEBUG` level (`Saved: page1_img1.png`). To see these messages, configure logging in your application:

```python
import logging

logging.basicConfig(level=logging.INFO)  # shows warnings for skipped images
logging.getLogger("utkit.utils.pdf").setLevel(logging.DEBUG)  # also shows each saved image
```

### Error handling

Only problems with the PDF file or the output directory raise. Problems with individual images are logged and skipped, so `saved_files` may contain fewer images than the PDF holds.

```python
import tempfile

from utkit.utils.pdf import fetch_pdf_images

with tempfile.TemporaryDirectory(prefix="pdf_images_") as temp_dir:
    try:
        saved_files = fetch_pdf_images("document.pdf", temp_dir)
    except FileNotFoundError as e:
        print(f"File not found: {e}")
    except ValueError as e:
        print(f"Invalid PDF: {e}")
    except PermissionError as e:
        print(f"Permission error: {e}")
```

### Changes in 0.24.0

- Images in Separation, DeviceN, Indexed, Lab and other non-Gray/RGB colour spaces are converted to RGB. Previously these failed with `pixmap must be grayscale or rgb to write as png`.
- An image that cannot be extracted is skipped with a warning. Previously the whole call raised `ValueError("Failed to open PDF ...")`.
- `OSError` is no longer raised for individual image write failures.
- Images reused on several pages are saved once, and the `M` in `page{N}_img{M}.png` no longer has gaps.
- Progress messages go to `logging` instead of being printed.
