# Music

Background music for the in-app radio. Each station in `stations.json` plays the audio files in its folder here, in shuffled order. Sub-folders are fine, for example one per album.

You don't need to register files or restart anything. Files dropped into a folder show up the next time the player loads its station list. A station with no files is hidden. The audio files aren't committed to git; only this README and `stations.json` are.

Track titles come from the file names. Bandcamp's `Artist - Album - 01 Title.mp3` and a plain `Title.mp3` both show as "Title". MP3, M4A, OGG, Opus, WAV and FLAC all work; MP3 is the smallest.

## Downloading it

The fastest way is the script, which fills every folder and skips anything it has already downloaded:

```
brew install yt-dlp     # once
music/download.sh       # everything
music/download.sh calm  # or only the stations you name
```

The Bandcamp albums arrive as Bandcamp's 128 kbps streaming MP3s, which is plenty for background music. For higher quality, use the album's "name your price" download instead, as described below. The Kevin MacLeod station is a shortlist of calm tracks; to change it, edit the `CALM` list in the script.

## Where to get each station's music

| Folder | Music | Licence | Download |
| --- | --- | --- | --- |
| `lofi/` | HoliznaCC0, *Public Domain Lo-fi* | CC0 | <https://holiznacc0.bandcamp.com/album/public-domain-lo-fi> |
| `night/` | HoliznaCC0, *Night Sky Lofi* | CC0 | <https://holiznacc0.bandcamp.com/album/night-sky-lofi> |
| `jazz/` | HoliznaCC0, *Lofi Jazz Guitar* | CC0 | <https://holiznacc0.bandcamp.com/album/lofi-jazz-guitar> |
| `piano/` | Kimiko Ishizaka, *Open Goldberg Variations* | Public domain | <https://kimikoishizaka.bandcamp.com/album/j-s-bach-open-goldberg-variations-bwv-988-piano> |
| `ambient/` | John Oestmann: *Disk Drive Ambient*, *Soundworlds Datapedia: Ardune Ambient* and *Sigmir Ambient* | CC0 (stated in each album's description) | <https://johnoestmannmusic.bandcamp.com/> |
| `calm/` | Kevin MacLeod | CC BY 4.0 | <https://incompetech.com/music/royalty-free/music.html> |

On Bandcamp, use **Buy Digital Album**, enter 0 (or any amount) as the price, and choose MP3 V0 or MP3 320. Then unzip the download into the station's folder.

## Licences and credit

- The CC0 and public-domain music needs no credit. The player still shows the artist, album and licence, with links.
- Kevin MacLeod's music is CC BY 4.0, which requires a credit. The `credit` line for the `calm` station in `stations.json` fills in each track's title, and the player shows it while that track plays. Keep that line if you rename or add stations that use his music.
- HoliznaCC0's album text says CC0, while the Bandcamp page also shows a CC BY 4.0 badge. Because the player always shows a credit, both readings are covered.

## Adding a station

Add an entry to `stations.json`, using the existing ones as a guide. `id` and `folder` must be unique, and `folder` must be inside this directory. Give it a `color` (`#rrggbb`), which is used for its boombox and genre button. Add a `credit` template, with `{title}` where the track title goes, if the licence requires a per-track credit. Then create the folder and add files.
