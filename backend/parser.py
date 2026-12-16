import requests
import fitz  # PyMuPDF


def extract_text_from_url(url):
    """Download a PDF and extract its text without writing it to disk."""
    if not isinstance(url, str) or not url.strip():
        raise ValueError("A non-empty PDF URL is required")

    response = requests.get(url, timeout=(5, 30))
    response.raise_for_status()

    with fitz.open(stream=response.content, filetype="pdf") as document:
        return "".join(page.get_text() for page in document)
