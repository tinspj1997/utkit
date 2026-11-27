import logging
import os

import pymupdf

logger = logging.getLogger(__name__)


def analyze_pdf_pages(pdf_path: str) -> dict[str, list[int]]:
    """
    Detect different page types in a PDF.

    Returns:
    {
        "image_pages": [...],
        "vector_pages": [...],
        "table_pages": [...],
        "vision_pages": [...]
    }
    """

    image_pages = set()
    vector_pages = set()
    table_pages = set()

    with pymupdf.open(pdf_path) as doc:
        for page_number, page in enumerate(doc, start=1):
            # Embedded images
            if page.get_images(full=True):
                image_pages.add(page_number)

            # Vector graphics
            if page.get_drawings():
                vector_pages.add(page_number)

            # Tables
            if page.find_tables().tables:
                table_pages.add(page_number)

    vision_pages = sorted(
        image_pages | vector_pages | table_pages
    )

    return {
        "image_pages": sorted(image_pages),
        "vector_pages": sorted(vector_pages),
        "table_pages": sorted(table_pages),
        "vision_pages": vision_pages,
    }


def pdf_to_images(pdf_path, output_dir="pages", dpi=300):
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    with pymupdf.open(pdf_path) as doc:
        for i, page in enumerate(doc):
            pix = page.get_pixmap(dpi=dpi)
            path = f"{output_dir}/page_{i+1}.png"
            pix.save(path)
            paths.append(path)
    return paths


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
