"""Pet photos: a gallery of Unsplash photos, and checks for the photos people upload of their own.

The gallery is pets/photos.json, written by pets/fetch_photos.py. Following the Unsplash API
guidelines, the images aren't copied here: each entry keeps Unsplash's own image links, which the
browser loads, and the photographer credit the widget shows. Set SOLACE_PETS_DIR to keep the
list somewhere else.

Uploads are kept in the database with the account (see WellbeingService). Only JPEGs are
accepted, which is what the app sends after shrinking a photo in the browser, and metadata
segments (EXIF, which can hold where a phone photo was taken) are removed before saving.
"""

import json
import logging
import os
from pathlib import Path
from urllib.parse import urlparse

log = logging.getLogger("solace.pets")

ROOT = Path(__file__).resolve().parent.parent
PETS_DIR = Path(os.environ.get("SOLACE_PETS_DIR", ROOT / "pets"))
IMAGE_HOST = "images.unsplash.com"
SITE_HOST = "unsplash.com"

MAX_PHOTO_BYTES = 3 * 1024 * 1024
MAX_PHOTOS = 24


def _https(url, host):
    """url, if it is an https link to host (or a sub-domain of it), else None."""
    if not isinstance(url, str):
        return None
    parsed = urlparse(url)
    ok = parsed.scheme == "https" and (parsed.hostname == host
                                       or (parsed.hostname or "").endswith("." + host))
    return url if ok else None


class Gallery:
    def __init__(self, pets_dir=PETS_DIR):
        self.path = Path(pets_dir) / "photos.json"

    def photos(self):
        """The gallery's photos, skipping any entry without Unsplash image links and a credit."""
        try:
            with open(self.path, encoding="utf-8") as f:
                entries = json.load(f)["photos"]
        except FileNotFoundError:
            return []
        except (ValueError, KeyError, TypeError) as e:
            log.warning("Couldn't read %s: %s", self.path, e)
            return []
        photos = []
        for entry in entries if isinstance(entries, list) else []:
            if not isinstance(entry, dict):
                continue
            photo = {
                "id": str(entry.get("id", "")),
                "url": _https(entry.get("url"), IMAGE_HOST),
                "thumb": _https(entry.get("thumb"), IMAGE_HOST),
                "alt": str(entry.get("alt") or "A pet"),
                "photographer": str(entry.get("photographer") or ""),
                "photographer_url": _https(entry.get("photographer_url"), SITE_HOST),
                "photo_url": _https(entry.get("photo_url"), SITE_HOST),
            }
            if all(photo[k] for k in ("id", "url", "thumb", "photographer",
                                      "photographer_url", "photo_url")):
                photos.append(photo)
        return photos


class PhotoError(ValueError):
    pass


def clean_jpeg(data):
    """The JPEG without its metadata segments (EXIF, XMP, comments). Raises PhotoError if it
    isn't a JPEG. Keeps the JFIF header (APP0) and colour profile (APP2), which only affect
    how it looks."""
    if len(data) > MAX_PHOTO_BYTES:
        raise PhotoError(f"Photos can be up to {MAX_PHOTO_BYTES // (1024 * 1024)} MB.")
    if not data.startswith(b"\xff\xd8"):
        raise PhotoError("Only JPEG photos can be uploaded.")
    out, i = bytearray(b"\xff\xd8"), 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            raise PhotoError("That photo couldn't be read.")
        marker = data[i + 1]
        if marker == 0xFF:  # padding
            i += 1
            continue
        if marker == 0xDA:  # start of the image data: the rest is kept as it is
            out += data[i:]
            return bytes(out)
        length = int.from_bytes(data[i + 2:i + 4], "big")
        if length < 2 or i + 2 + length > len(data):
            raise PhotoError("That photo couldn't be read.")
        segment = data[i:i + 2 + length]
        metadata = (0xE1 <= marker <= 0xEF and marker != 0xE2) or marker == 0xFE
        if not metadata:
            out += segment
        i += 2 + length
    raise PhotoError("That photo couldn't be read.")
