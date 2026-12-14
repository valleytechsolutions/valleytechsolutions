from hashlib import sha256
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from zlib import crc32

from scripts import update_wardriving as cards


class WardrivingTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        (root / "assets").mkdir()
        self.readme = root / "README.md"
        self.readme.write_bytes(b"before\r\n<!-- WARDRIVING:START -->old<!-- WARDRIVING:END -->\r\nafter")
        self.svg = root / "assets/wdgwars.svg"
        self.png = root / "assets/wigle.png"
        assets = Path(__file__).parents[1] / "assets"
        self.wars = (assets / self.svg.name).read_bytes()
        self.wigle = (assets / self.png.name).read_bytes()
        # Make distinct, valid older copies without depending on specific scores.
        self.old_wars = self.wars + b"\n"
        chunk = b"tEXtComment\0old"
        text = (len(chunk) - 4).to_bytes(4, "big") + chunk + crc32(chunk).to_bytes(4, "big")
        self.old_wigle = self.wigle[:-12] + text + self.wigle[-12:]
        self.svg.write_bytes(self.old_wars)
        self.png.write_bytes(self.old_wigle)
        override = patch.object(cards, "ROOT", root)
        override.start()
        self.addCleanup(override.stop)

    def refresh(self, wars, wigle):
        def fetch(url):
            response = {cards.WDGWARS: wars, cards.WIGLE: wigle}[url]
            if isinstance(response, Exception):
                raise response
            return response

        # Simulated failures should not emit warnings in the real workflow.
        with patch.object(cards, "fetch", side_effect=fetch), patch("builtins.print"):
            return cards.main()

    def assert_cards(self, wars, wigle):
        readme = self.readme.read_bytes().decode()
        for path, data in ((self.svg, wars), (self.png, wigle)):
            self.assertEqual(path.read_bytes(), data)
            version = sha256(data).hexdigest()[:16]
            self.assertEqual(readme.count(f'assets/{path.name}?v={version}"'), 1)

    def test_changed_images_get_stable_versions_and_larger_wigle_badge(self):
        self.assertTrue(self.refresh(self.wars, self.wigle))
        self.assert_cards(self.wars, self.wigle)
        first = self.readme.read_bytes()
        self.assertTrue(first.startswith(b"before\r\n<!-- WARDRIVING:START -->\r\n"))
        self.assertTrue(first.endswith(b"<!-- WARDRIVING:END -->\r\nafter"))
        self.assertNotIn(b"\n", first.replace(b"\r\n", b""))
        self.assertRegex(first, rb'<img (?=[^>]*wigle\.png)[^>]*width="400"')
        self.assertTrue(self.refresh(self.wars, self.wigle))
        self.assertEqual(self.readme.read_bytes(), first)
        self.assert_cards(self.wars, self.wigle)

    def test_wrong_account_keeps_previous_wars_but_updates_wigle(self):
        wrong = re.sub(b"valleytechsolutions", b"other", self.wars, flags=re.I)
        self.assertNotEqual(wrong, self.wars)
        self.assertFalse(self.refresh(wrong, self.wigle))
        self.assert_cards(self.old_wars, self.wigle)

    def test_corrupt_png_or_outage_keeps_previous_wigle_but_updates_wars(self):
        damaged = bytearray(self.wigle)
        damaged[len(damaged) // 2] ^= 1
        for response in (bytes(damaged), self.wigle[:-12], TimeoutError()):
            with self.subTest(response=type(response).__name__):
                self.svg.write_bytes(self.old_wars)
                self.assertFalse(self.refresh(self.wars, response))
                self.assert_cards(self.wars, self.old_wigle)

    def test_both_sites_unavailable_preserves_published_profile(self):
        self.assertTrue(self.refresh(self.wars, self.wigle))
        published = self.readme.read_bytes()
        self.assertFalse(self.refresh(TimeoutError(), TimeoutError()))
        self.assertEqual(self.readme.read_bytes(), published)
        self.assert_cards(self.wars, self.wigle)

    def test_download_retries_a_timeout_and_preserves_the_wigle_url(self):
        response = MagicMock(status=200)
        response.__enter__.return_value = response
        response.geturl.return_value = cards.WIGLE
        response.headers.get_content_type.return_value = "image/png"
        response.read.return_value = self.wigle
        with patch.object(cards.urllib.request, "urlopen", side_effect=[TimeoutError(), response]) as opener:
            with patch.object(cards.time, "sleep"):
                self.assertEqual(cards.fetch(cards.WIGLE), self.wigle)
        self.assertEqual(opener.call_count, 2)
        request = opener.call_args.args[0]
        self.assertEqual(request.full_url, cards.WIGLE)
        self.assertNotIn("Authorization", request.headers)

    def test_invalid_markers_fail_before_download_or_write(self):
        original = b"<!-- WARDRIVING:END --><!-- WARDRIVING:START -->"
        self.readme.write_bytes(original)
        with patch.object(cards, "fetch") as fetch, self.assertRaises(ValueError):
            cards.main()
        fetch.assert_not_called()
        self.assertEqual(self.readme.read_bytes(), original)
        self.assertEqual(self.svg.read_bytes(), self.old_wars)
        self.assertEqual(self.png.read_bytes(), self.old_wigle)
