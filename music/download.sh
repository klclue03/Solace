#!/usr/bin/env bash
# Downloads the radio's music into the station folders next to this script.
#
#   music/download.sh            fill every station
#   music/download.sh night calm only the stations named
#
# Safe to re-run: anything already downloaded is skipped. Needs yt-dlp for the Bandcamp
# albums (brew install yt-dlp) and curl for the Incompetech tracks.
#
# Bandcamp albums come as the 128 kbps MP3s Bandcamp streams, which is plenty for background
# music. For higher quality, use the album's "name your price" download instead. See README.md
# for each source's licence.
set -euo pipefail

MUSIC="$(cd "$(dirname "$0")" && pwd)"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

# station folder | Bandcamp album URL
ALBUMS=(
  "lofi|https://holiznacc0.bandcamp.com/album/public-domain-lo-fi"
  "night|https://holiznacc0.bandcamp.com/album/night-sky-lofi"
  "jazz|https://holiznacc0.bandcamp.com/album/lofi-jazz-guitar"
  "piano|https://kimikoishizaka.bandcamp.com/album/j-s-bach-open-goldberg-variations-bwv-988-piano"
  # John Oestmann: each album's own description dedicates it to CC0 / the public domain.
  "ambient|https://johnoestmannmusic.bandcamp.com/album/disk-drive-ambient"
  "ambient|https://johnoestmannmusic.bandcamp.com/album/soundworlds-datapedia-ardune-ambient"
  "ambient|https://johnoestmannmusic.bandcamp.com/album/soundworlds-datapedia-sigmir-ambient"
)

# Kevin MacLeod (CC BY 4.0): a shortlist of calm pieces. Names must match incompetech's files.
CALM=(
  "Meditation Impromptu 01"
  "Meditation Impromptu 02"
  "Meditation Impromptu 03"
  "Gymnopedie No 1"
  "Gymnopedie No 2"
  "Gymnopedie No 3"
  "Dreamer"
  "Healing"
  "Clean Soul"
  "Floating Cities"
  "Bathed in the Light"
  "Wholesome"
  "Frost Waltz"
  "Relaxing Piano Music"
  "Garden Music"
  "At Rest"
)
INCOMPETECH="https://incompetech.com/music/royalty-free/mp3-royaltyfree"

wanted() { [ $# -eq 0 ] || [[ " $* " == *" $STATION "* ]]; }

album() {
  local folder="$1" url="$2"
  mkdir -p "$MUSIC/$folder"
  echo "→ $folder: $url"
  # Album name in a sub-folder keeps albums apart; the archive file makes re-runs skip
  # tracks already fetched.
  yt-dlp --quiet --no-warnings \
    --download-archive "$MUSIC/.downloaded" \
    --replace-in-metadata track '^0x[0-9A-Fa-f]+ *\| *' '' \
    -o "$MUSIC/$folder/%(album)s/%(playlist_index)02d %(track)s.%(ext)s" \
    "$url"
}

calm() {
  mkdir -p "$MUSIC/calm"
  for title in "${CALM[@]}"; do
    local file="$MUSIC/calm/$title.mp3"
    if [ -s "$file" ]; then continue; fi
    echo "→ calm: $title"
    local encoded
    encoded="$(python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$title")"
    curl -fsSL --retry 2 -o "$file.part" "$INCOMPETECH/$encoded.mp3" \
      && mv "$file.part" "$file" \
      || { rm -f "$file.part"; echo "  couldn't download \"$title\"" >&2; }
  done
}

if ! command -v yt-dlp >/dev/null; then
  echo "yt-dlp is needed for the Bandcamp albums: brew install yt-dlp" >&2
  exit 1
fi

for entry in "${ALBUMS[@]}"; do
  STATION="${entry%%|*}"
  wanted "$@" && album "$STATION" "${entry#*|}"
done
STATION=calm
wanted "$@" && calm

echo "Done. Reload the app to hear the new music."
