import os
import fitz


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

    with fitz.open(pdf_path) as doc:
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
    with fitz.open(pdf_path) as doc:
        for i, page in enumerate(doc):
            pix = page.get_pixmap(dpi=dpi)
            path = f"{output_dir}/page_{i+1}.png"
            pix.save(path)
            paths.append(path)
    return paths


def fetch_pdf_images(pdf_path, temp_dir):
    """Extract images from a PDF file into the given temp directory.

    Args:
        pdf_path: Absolute or relative path to the PDF file.
        temp_dir: Directory where extracted images will be saved.

    Returns:
        A list of file paths for the extracted images.

    Raises:
        FileNotFoundError: If the PDF file does not exist.
        ValueError: If the file is not a valid PDF document.
        PermissionError: If the temp directory is not writable.
        OSError: For other I/O related failures.
    """
    if not os.path.isfile(pdf_path):
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    if not os.access(temp_dir, os.W_OK):
        raise PermissionError(f"Temp directory is not writable: {temp_dir}")

    try:
        with fitz.open(pdf_path) as doc:
            saved_files = []
            count = 1
            for page_num, page in enumerate(doc, start=1):
                for img in page.get_images():
                    xref = img[0]
                    pix = fitz.Pixmap(doc, xref)

                    # convert CMYK/other colorspaces to RGB before saving
                    if pix.n - pix.alpha > 3:
                        pix = fitz.Pixmap(fitz.csRGB, pix)

                    filename = f"page{page_num}_img{count}.png"
                    filepath = os.path.join(temp_dir, filename)

                    try:
                        pix.save(filepath)
                    except OSError:
                        continue

                    saved_files.append(filepath)
                    print(f"Saved: {filename}")
                    count += 1
    except Exception as exc:
        raise ValueError(f"Failed to open PDF '{pdf_path}': {exc}") from exc
    return saved_files
