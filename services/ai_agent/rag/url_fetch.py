"""One anonymous HTTPS request. No ambient proxies or redirects."""

import ipaddress
import os
import socket
import ssl
import sys
from http.client import HTTPException, HTTPSConnection
from urllib.parse import urlsplit

LIMIT = 2 * 1024 * 1024
TYPES = {
    "sitemap": {"application/xml", "text/xml"},
    "txt": {"text/plain"},
    "md": {"text/markdown", "text/plain", "text/x-markdown"},
    "json": {"application/json"},
    "pdf": {"application/pdf"},
    "docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
    "xlsx": {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
    "html": {"text/html"},
}


class PublisherRemoval(PermissionError):
    pass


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


def connection(host):
    proxy = os.getenv("AI_URL_PROXY")
    if not proxy:
        return PublicHTTPS(host, timeout=5)
    # Only operator-selected hosts reach this path. The proxy resolves the
    # publisher and enforces public-only egress. TLS still verifies the publisher.
    address, port = proxy.rsplit(":", 1)
    if not 1 <= int(port) <= 65535:
        raise ValueError
    conn = HTTPSConnection(str(ipaddress.ip_address(address)), int(port), timeout=5)
    conn.set_tunnel(host, 443)
    return conn


def fetch(url, kind):
    parts = urlsplit(url)
    conn = connection(parts.hostname)
    try:
        conn.request("GET", parts.path, headers={"Accept-Encoding": "identity"})
        with conn.getresponse() as response:
            if response.status in (404, 410):
                raise PublisherRemoval
            if response.status in (401, 403):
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
    except PublisherRemoval:
        sys.exit(4)
    except PermissionError:
        sys.exit(3)
    except socket.gaierror:
        sys.exit(5)
    except ssl.SSLError:
        sys.exit(6)
    except TimeoutError:
        sys.exit(7)
    except OSError:
        sys.exit(8)
    except (ValueError, HTTPException):
        sys.exit(2)
