import ipaddress
import os
import socket
from urllib.parse import urlparse

import fitz  # PyMuPDF
import requests

MAX_PDF_BYTES = 20 * 1024 * 1024
DOWNLOAD_TIMEOUT = (5, 30)


def _allowed_hosts():
    configured = os.getenv("ALLOWED_PDF_HOSTS", "")
    return {host.strip().lower().rstrip(".") for host in configured.split(",") if host.strip()}


def _validate_pdf_url(url):
    if not isinstance(url, str) or not url.strip():
        raise ValueError("A non-empty PDF URL is required")
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() != "https":
        raise ValueError("PDF URLs must use HTTPS")
    if not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("PDF URL must contain a valid hostname and no credentials")
    if parsed.port not in (None, 443):
        raise ValueError("PDF URLs must use the standard HTTPS port")

    host = parsed.hostname.lower().rstrip(".")
    if host not in _allowed_hosts():
        raise ValueError("PDF host is not in ALLOWED_PDF_HOSTS")

    try:
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError("PDF host could not be resolved") from exc
    if not addresses:
        raise ValueError("PDF host did not resolve to an address")
    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])
        if not ip.is_global:
            raise ValueError("PDF host resolves to a non-public IP address")
    return url.strip()


def extract_text_from_url(url):
    """Download an allowlisted HTTPS PDF with redirect and size protections."""
    safe_url = _validate_pdf_url(url)
    response = requests.get(
        safe_url,
        timeout=DOWNLOAD_TIMEOUT,
        stream=True,
        allow_redirects=False,
    )
    try:
        if 300 <= response.status_code < 400:
            raise ValueError("PDF URL redirects are not allowed")
        response.raise_for_status()

        content_length = response.headers.get("Content-Length")
        if content_length:
            try:
                if int(content_length) > MAX_PDF_BYTES:
                    raise ValueError("PDF exceeds the 20 MiB download limit")
            except ValueError as exc:
                if "download limit" in str(exc):
                    raise
                raise ValueError("Invalid PDF Content-Length header") from exc

        chunks = []
        total = 0
        for chunk in response.iter_content(chunk_size=64 * 1024):
            if not chunk:
                continue
            total += len(chunk)
            if total > MAX_PDF_BYTES:
                raise ValueError("PDF exceeds the 20 MiB download limit")
            chunks.append(chunk)

        pdf_bytes = b"".join(chunks)
        if not pdf_bytes.startswith(b"%PDF-"):
            raise ValueError("The downloaded content is not a PDF")
        with fitz.open(stream=pdf_bytes, filetype="pdf") as document:
            return "".join(page.get_text() for page in document)
    finally:
        response.close()
