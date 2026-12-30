"""Ensure the compliance audit uses installed dependencies and checks source pins."""

import json
import unittest
from unittest.mock import Mock, patch

from scripts.python_sbom import inventory


class Inventory(unittest.TestCase):
    def test_pins_extras_and_cycles(self):
        manifest = Mock()
        manifest.read_text.return_value = "root[images]==1\n"
        packages = {
            "root": Mock(
                version="1",
                requires=[
                    "extra-lib; extra == 'images'",
                    "unused; extra == 'video'",
                    "base>=2",
                ],
            ),
            "base": Mock(version="2", requires=["root"]),
            "extra-lib": Mock(version="1.2.dev0", requires=[]),
        }
        with patch("scripts.python_sbom.distribution", side_effect=packages.__getitem__):
            self.assertEqual(
                [item["purl"] for item in inventory(manifest)["components"]],
                ["pkg:pypi/base@2", "pkg:pypi/extra-lib@1.2.dev0", "pkg:pypi/root@1"],
            )
            packages["base"].version = "1"
            with self.assertRaises(ValueError):
                inventory(manifest)

    def test_archive_origin_and_hash(self):
        url = "https://example.invalid/source.tar.gz"
        digest = "a" * 64
        manifest = Mock()
        manifest.read_text.return_value = f"pillow @ {url}#sha256={digest}"
        with patch("scripts.python_sbom.distribution") as lookup:
            package = lookup.return_value
            package.version = "13.1.0.dev0"
            package.requires = []
            for origin, checksum in [(url, digest), (url, "b" * 64), (url + "x", digest)]:
                package.read_text.return_value = json.dumps(
                    {"url": origin, "archive_info": {"hashes": {"sha256": checksum}}}
                )
                if origin == url and checksum == digest:
                    self.assertEqual(
                        inventory(manifest)["components"][0]["version"], package.version
                    )
                else:
                    with self.assertRaises(ValueError):
                        inventory(manifest)
            package.read_text.return_value = None
            with self.assertRaises(ValueError):
                inventory(manifest)
