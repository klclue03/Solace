"""Picks pet photos for the pet widget from Unsplash and saves them to pets/photos.json.

    UNSPLASH_ACCESS_KEY=... python3 pets/fetch_photos.py
    UNSPLASH_ACCESS_KEY=... python3 pets/fetch_photos.py --per-search 4

The access key comes from a free Unsplash developer app (unsplash.com/oauth/applications).
It's only used here, never stored, and the app itself doesn't need it.

As the Unsplash API guidelines ask, nothing is downloaded: photos.json keeps Unsplash's image
links, which the browser loads, plus each photographer's name and links for the credit the
widget shows. Unsplash+ (paid) photos are skipped. Re-running replaces the list; edit SEARCHES
below to change which animals appear, or delete entries from photos.json to drop a photo.
"""

import argparse
import json
import os
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.unsplash.com/search/photos"

OUT = Path(__file__).resolve().parent / "photos.json"
# Unsplash asks for these on links back to it, naming the app.
UTM = {"utm_source": "solace", "utm_medium": "referral"}
# What to search for, and how many photos of each to keep.
SEARCHES = [
    ("dog", 6), ("cat", 6), ("puppy", 3), ("kitten", 3), ("rabbit", 3),
    ("hamster", 2), ("guinea pig", 2), ("parrot", 2), ("tortoise", 1), ("goldfish", 1),
]


def with_utm(url):
    parts = urllib.parse.urlsplit(url)
    query = urllib.parse.parse_qsl(parts.query) + list(UTM.items())
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query)))


def tls_context():
    """Python from python.org has no certificates until its 'Install Certificates' step is
    run; certifi's bundle (installed with requests and most HTTP libraries) works without it."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def search(key, query, wanted, seen):
    params = urllib.parse.urlencode({"query": query, "per_page": 30, "orientation": "landscape",
                                     "content_filter": "high"})
    request = urllib.request.Request(f"{API}?{params}", headers={
        "Authorization": f"Client-ID {key}", "Accept-Version": "v1"})
    with urllib.request.urlopen(request, timeout=30, context=tls_context()) as response:
        results = json.load(response)["results"]
    photos = []
    for r in results:
        if r.get("premium") or r.get("plus") or r["id"] in seen:  # Unsplash+ needs a licence
            continue
        photos.append({
            "id": r["id"],
            "url": r["urls"]["regular"],
            "thumb": r["urls"]["small"],
            "alt": (r.get("alt_description") or r.get("description") or query).strip(),
            "photographer": r["user"]["name"],
            "photographer_url": with_utm(r["user"]["links"]["html"]),
            "photo_url": with_utm(r["links"]["html"]),
            "search": query,
        })
        if len(photos) == wanted:
            break
    return photos


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--per-search", type=int,
                        help="photos to keep from every search, instead of the counts in "
                             "SEARCHES")
    args = parser.parse_args()
    key = os.environ.get("UNSPLASH_ACCESS_KEY")
    if not key:
        sys.exit("Set UNSPLASH_ACCESS_KEY to your Unsplash app's access key.")
    photos, seen = [], set()
    for query, wanted in SEARCHES:
        try:
            found = search(key, query, args.per_search or wanted, seen)
        except urllib.error.HTTPError as e:
            sys.exit(f"Unsplash refused the search for {query!r} ({e.code}): check the key, "
                     "or wait an hour if you've hit the hourly limit.")
        new = [p for p in found if p["id"] not in seen]
        seen.update(p["id"] for p in new)
        photos += new
        print(f"  {query}: {len(new)}")
    OUT.write_text(json.dumps({
        "_note": "Written by fetch_photos.py. Images load from Unsplash; show the credit with "
                 "each photo.",
        "photos": photos}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved {len(photos)} photos to {OUT}")


if __name__ == "__main__":
    main()
