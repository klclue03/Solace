"""Background music: stations of public-domain and Creative Commons tracks kept on this server.

Stations are listed in music/stations.json, each with a folder under music/. Drop audio files
into a station's folder (sub-folders are fine, e.g. one per album) and they show up the next
time the station list is loaded; there is nothing to register. A station with no files is left
out. Track titles come from the file names, so Bandcamp's "Artist - Album - 01 Title.mp3" and a
plain "Title.mp3" both become "Title".

Set SOLACE_MUSIC_DIR to keep the music somewhere else.
"""

import json
import logging
import os
import re
import threading
from pathlib import Path
from urllib.parse import quote

log = logging.getLogger("solace.radio")

ROOT = Path(__file__).resolve().parent.parent
MUSIC_DIR = Path(os.environ.get("SOLACE_MUSIC_DIR", ROOT / "music"))
AUDIO = {".mp3", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".wav", ".flac", ".webm"}
TRACK_NUMBER = re.compile(r"^\d{1,3}\s*[.\-_)]?\s+")


COLOUR = re.compile(r"#[0-9A-Fa-f]{6}")


def colour(value):
    """A '#rrggbb' colour from stations.json, or None so the player picks one."""
    return value if isinstance(value, str) and COLOUR.fullmatch(value) else None


def track_title(path):
    """'HoliznaCC0 - Night Sky Lofi - 03 Perseus' -> 'Perseus'."""
    title = path.stem.split(" - ")[-1].strip()
    title = TRACK_NUMBER.sub("", title).replace("_", " ").strip()
    return title or path.stem


class Radio:
    def __init__(self, music_dir=MUSIC_DIR):
        self.music_dir = Path(music_dir)
        self.files = {}
        self.lock = threading.Lock()

    def config(self):
        path = self.music_dir / "stations.json"
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)["stations"]
        except FileNotFoundError:
            return []
        except (ValueError, KeyError) as e:
            log.warning("Couldn't read %s: %s", path, e)
            return []

    def scan(self, station):
        folder = (self.music_dir / station["folder"]).resolve()
        if not folder.is_dir() or self.music_dir.resolve() not in folder.parents:
            return {}
        return {p.relative_to(folder).as_posix(): p
                for p in sorted(folder.rglob("*"))
                if p.is_file() and p.suffix.lower() in AUDIO and not p.name.startswith(".")}

    def stations(self):
        """Every station that has at least one track, with its tracks and credits."""
        listed, files = [], {}
        for station in self.config():
            found = self.scan(station)
            if not found:
                continue
            files[station["id"]] = found
            credit = station.get("credit")
            listed.append({
                "id": station["id"],
                "name": station["name"],
                "description": station.get("description", ""),
                "color": colour(station.get("color")),
                "artist": station["artist"],
                "album": station.get("album"),
                "licence": station["licence"],
                "licence_url": station["licence_url"],
                "source_url": station["source_url"],
                "tracks": [{
                    "id": rel,
                    "title": track_title(path),
                    "url": f"/radio/{quote(station['id'])}/{quote(rel)}",
                    "credit": credit.format(title=track_title(path)) if credit else None,
                } for rel, path in found.items()],
            })
        with self.lock:
            self.files = files
        return listed

    def track_path(self, station_id, rel):
        """The file for a track, or None. Only files found by a scan are served, so a path
        can't reach anything else on disk. Rescans once in case files were added since."""
        for attempt in range(2):
            with self.lock:
                path = self.files.get(station_id, {}).get(rel)
            if path is not None or attempt:
                return path
            self.stations()
