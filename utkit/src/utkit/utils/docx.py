import os
from datetime import UTC, datetime

from docx import Document


def fetch_docx_images(docx_path, temp_dir):
    """Extract images from a .docx file into the given temp directory.

    Args:
        docx_path: Absolute or relative path to the .docx file.
        temp_dir: Directory where extracted images will be saved.

    Returns:
        A list of file paths for the extracted images.

    Raises:
        FileNotFoundError: If the docx file does not exist.
        ValueError: If the file is not a valid .docx document.
        PermissionError: If the temp directory is not writable.
        OSError: For other I/O related failures.
    """
    if not os.path.isfile(docx_path):
        raise FileNotFoundError(f"Document not found: {docx_path}")

    if not os.access(temp_dir, os.W_OK):
        raise PermissionError(f"Temp directory is not writable: {temp_dir}")

    try:
        doc = Document(docx_path)
    except Exception as exc:
        raise ValueError(f"Failed to open document '{docx_path}': {exc}") from exc

    batch_timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")

    saved_files = []
    count = 1
    for rel in doc.part.rels.values():
        if "image" not in rel.reltype:
            continue

        image_part = rel.target_part
        ext = image_part.partname.split(".")[-1]
        filename = f"img_{batch_timestamp}_{count}.{ext}"
        filepath = os.path.join(temp_dir, filename)

        try:
            with open(filepath, "wb") as f:
                f.write(image_part.blob)
        except OSError:
            continue

        saved_files.append(filepath)
        count += 1

    return saved_files

