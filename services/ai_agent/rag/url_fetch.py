"""One anonymous HTTPS request in a time-limited worker. No proxy or redirects."""

import ipaddress
import socket
import ssl
import sys
from http.client import HTTPException, HTTPSConnection
from urllib.parse import urlsplit

LIMIT = 2 * 1024 * 1024
TYPES = {
    "txt": {"text/plain"},
    "md": {"text/markdown", "text/plain", "text/x-markdown"},
    "json": {"application/json"},
    "pdf": {"application/pdf"},
    "docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
    "xlsx": {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
    "html": {"text/html"},
}


class PublicHTTPS(HTTPSConnection):
    def connect(self):
        answers = socket.getaddrinfo(self.host, 443, type=socket.SOCK_STREAM)
        for _, _, _, _, addr in answers:
            ip = ipaddress.ip_address(addr[0])
            if not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_loopback:
                raise ValueError
        if not answers:
            raise ValueError
        family, kind, proto, _, address = answers[0]
        # Connect to the checked address while validating TLS against the DNS name.
        with socket.socket(family, kind, proto) as raw:
            raw.settimeout(self.timeout)
            raw.connect(address)
            self.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=self.host)


def fetch(url, kind):
    parts = urlsplit(url)
    conn = PublicHTTPS(parts.hostname, timeout=5)
    try:
        conn.request("GET", parts.path, headers={"Accept-Encoding": "identity"})
        with conn.getresponse() as response:
            if response.status in (401, 403, 404, 410):
                raise PermissionError
            if (
                response.status != 200
                or response.headers.get_content_type() not in TYPES[kind]
                or response.getheader("Content-Encoding", "identity").lower() != "identity"
            ):
                raise ValueError
            length = response.getheader("Content-Length")
            if length is not None and not 0 < int(length) <= LIMIT:
                raise ValueError
            data = response.read(LIMIT + 1)
            if not data or len(data) > LIMIT or (length is not None and len(data) != int(length)):
                raise ValueError
            return data
    finally:
        conn.close()


if __name__ == "__main__":
    try:
        sys.stdout.buffer.write(fetch(sys.stdin.readline().strip(), sys.argv[1]))
    except PermissionError:
        sys.exit(3)
    except (ValueError, OSError, HTTPException):
        sys.exit(2)
