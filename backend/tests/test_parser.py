import os
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

# Make the backend module importable whether pytest is launched from the
# repository root or from the backend directory.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from parser import _validate_pdf_url, extract_text_from_url


class PdfParserSecurityTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"ALLOWED_PDF_HOSTS": "files.example.com"})
        env.start()
        self.addCleanup(env.stop)
        dns = patch(
            "parser.socket.getaddrinfo",
            return_value=[(None, None, None, None, ("93.184.216.34", 443))],
        )
        dns.start()
        self.addCleanup(dns.stop)

    def test_rejects_non_https_url(self):
        with self.assertRaises(ValueError):
            _validate_pdf_url("http://files.example.com/policy.pdf")

    def test_rejects_host_not_in_allowlist(self):
        with self.assertRaises(ValueError):
            _validate_pdf_url("https://example.org/policy.pdf")

    def test_rejects_private_ip_resolution(self):
        with patch("parser.socket.getaddrinfo", return_value=[(None, None, None, None, ("127.0.0.1", 443))]):
            with self.assertRaises(ValueError):
                _validate_pdf_url("https://files.example.com/policy.pdf")

    def test_download_disables_redirects_and_closes_response(self):
        response = Mock()
        response.status_code = 200
        response.headers = {"Content-Length": "5"}
        response.iter_content.return_value = [b"%PDF-"]
        with patch("parser.requests.get", return_value=response) as get_request, patch("parser.fitz.open") as open_pdf:
            open_pdf.return_value.__enter__.return_value = []
            extract_text_from_url("https://files.example.com/policy.pdf")
        self.assertFalse(get_request.call_args.kwargs["allow_redirects"])
        response.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
