"""Refresh the two public scorecards independently and version their image URLs."""

from hashlib import sha256
from http.client import HTTPException
import re
from struct import pack
import time
import urllib.request
import xml.etree.ElementTree as ET
import zlib

from scripts.update_stats import ASSETS, OWNER, ROOT, replace_block


WDGWARS = "https://wdgwars.pl/card/120-ADR244HN.svg"
WIGLE = "https://wigle.net/bi/xAlGbUBy3Vhx6N+F7uChmg.png"
MAX_BYTES = 256 * 1024


def fetch(url):
    mime = "image/png" if url == WIGLE else "image/svg+xml"
    headers = {"User-Agent": "Valleytech-profile", "Accept": mime, "Cache-Control": "no-cache"}
    request = urllib.request.Request(url, headers=headers)
    for attempt in range(2):
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                if (response.status != 200 or response.geturl() != url
                        or response.headers.get_content_type() != mime):
                    raise ValueError("Unexpected scorecard response")
                data = response.read(MAX_BYTES + 1)
                if not 0 < len(data) <= MAX_BYTES:
                    raise ValueError("Unexpected scorecard size")
                return data
        except (OSError, HTTPException, ValueError):
            if attempt:
                raise
            time.sleep(2)


def check_wdgwars(data):
    svg = data.decode("utf-8")
    if not svg.startswith("<svg ") or "<!" in svg or "<?" in svg:
        raise ValueError("Unexpected SVG markup")
    root = ET.fromstring(svg)
    ns = "{http://www.w3.org/2000/svg}"
    tags = "svg defs linearGradient stop pattern clipPath style g rect path circle text"
    allowed = {ns + tag for tag in tags.split()}
    if root.tag != ns + "svg" or root.get("aria-label") != "WDGWars":
        raise ValueError("Missing WDGWars card")
    for node in root.iter():
        if node.tag not in allowed or any(k.lower().startswith("on") or k.endswith("href") for k in node.attrib):
            raise ValueError("Unexpected SVG element or attribute")
    # The card uses local gradients and clip paths, with no external resources.
    if re.search(r"@import|url\s*\((?!#)|\\|&#", svg, re.I):
        raise ValueError("Unexpected SVG resource")
    labels = {node.text.strip().casefold() for node in root.iter(ns + "text") if node.text}
    if not {OWNER, "wi-fi", "bluetooth", "total"} <= labels:
        raise ValueError("Unexpected account or missing WDGWars statistics")


def check_wigle(data):
    # Check the native 200 x 50 badge and every PNG chunk before replacing it.
    header = b"\x89PNG\r\n\x1a\n" + pack(">I4sII", 13, b"IHDR", 200, 50)
    if not data.startswith(header):
        raise ValueError("Unexpected WiGLE badge format")
    pos = 8
    pixels = bytearray()
    while pos + 12 <= len(data):
        size = int.from_bytes(data[pos:pos + 4], "big")
        kind = data[pos + 4:pos + 8]
        end = pos + 8 + size
        checksum = int.from_bytes(data[end:end + 4], "big")
        if end + 4 > len(data) or zlib.crc32(data[pos + 4:end]) != checksum:
            raise ValueError("Damaged PNG chunk")
        if kind == b"IDAT":
            pixels.extend(data[pos + 8:end])
        pos = end + 4
        if kind == b"IEND" and size == 0 and pos == len(data):
            decoder = zlib.decompressobj()
            if decoder.decompress(pixels, MAX_BYTES) and decoder.eof:
                return
    raise ValueError("Incomplete WiGLE badge")


def refresh(url, filename, validate):
    path = ROOT / "assets" / filename
    try:
        data = fetch(url)
        validate(data)
    except (OSError, HTTPException, ValueError, ET.ParseError, zlib.error) as error:
        print(f"::warning::Kept the previous {filename} ({error})")
        data = path.read_bytes()
        validate(data)
        success = False
    else:
        success = True
        if not path.exists() or path.read_bytes() != data:
            path.write_bytes(data)
            print(f"Updated {filename}")
        else:
            print(f"Verified {filename}, unchanged")
    version = sha256(data).hexdigest()[:16]
    return f"{ASSETS}/{filename}?v={version}", success


def main():
    readme = ROOT / "README.md"
    original = readme.read_bytes().decode("utf-8")
    replace_block(original, "WARDRIVING", "")  # Verify markers before fetching either card.
    wdg, wdg_ok = refresh(WDGWARS, "wdgwars.svg", check_wdgwars)
    wigle, wigle_ok = refresh(WIGLE, "wigle.png", check_wigle)
    cards = f'''<p align="center">
  <a href="https://wdgwars.pl/">
    <img src="{wdg}" width="480" alt="Valleytechsolutions on WDGWars — level, Wi-Fi, Bluetooth and total discoveries"/>
  </a>
</p>

<p align="center">
  <a href="https://wigle.net/">
    <img src="{wigle}" width="400" alt="WiGLE Wi-Fi networks found by valleytechsolutions"/>
  </a>
</p>'''
    updated = replace_block(original, "WARDRIVING", cards)
    if original != updated:
        readme.write_bytes(updated.encode("utf-8"))
    return wdg_ok and wigle_ok


if __name__ == "__main__" and not main():
    raise SystemExit("A scorecard could not be refreshed. Kept its last verified image.")
