import { useEffect, useId, useRef, useState } from "react";
import { getStations, trackUrl } from "../api";
import Boombox from "./Boombox";
import { readStorage, writeStorage } from "../storage";
import "./Radio.css";

const STATION_KEY = "solace.radio.station";
const VOLUME_KEY = "solace.radio.volume";
const DEFAULT_VOLUME = 0.5;
// Used for stations that don't set a colour in stations.json.
const COLOURS = [
  "#8b6cf0",
  "#3f63c9",
  "#d9822b",
  "#c2506f",
  "#1f9a96",
  "#5f9a45",
];

const colourOf = (station, stations) =>
  station.color ?? COLOURS[stations.indexOf(station) % COLOURS.length];

function shuffled(items) {
  const copy = [...items];
  for (let i = copy.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [copy[i], copy[j]] = [copy[j], copy[i]];
  }
  return copy;
}

function storedVolume() {
  const value = Number(readStorage(VOLUME_KEY));
  return readStorage(VOLUME_KEY) !== null && value >= 0 && value <= 1
    ? value
    : DEFAULT_VOLUME;
}

const clock = (seconds) => {
  if (!Number.isFinite(seconds)) return "0:00";
  const s = Math.floor(seconds);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
};

function Icon({ name }) {
  const paths = {
    play: <path d="M8 5.5v13l10.5-6.5z" className="fill" />,
    pause: (
      <>
        <rect x="6.5" y="5" width="4" height="14" rx="1" className="fill" />
        <rect x="13.5" y="5" width="4" height="14" rx="1" className="fill" />
      </>
    ),
    next: (
      <>
        <path d="M6 6v12l8.5-6z" className="fill" />
        <rect x="16" y="6" width="2.5" height="12" rx="1" className="fill" />
      </>
    ),
    previous: (
      <>
        <path d="M18 6v12l-8.5-6z" className="fill" />
        <rect x="5.5" y="6" width="2.5" height="12" rx="1" className="fill" />
      </>
    ),
    volume: (
      <>
        <path d="M4 9.5h3.5L12 6v12l-4.5-3.5H4z" className="fill" />
        <path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11" />
      </>
    ),
    muted: (
      <>
        <path d="M4 9.5h3.5L12 6v12l-4.5-3.5H4z" className="fill" />
        <path d="M16 9.5l5 5M21 9.5l-5 5" />
      </>
    ),
    close: <path d="M6 6l12 12M18 6L6 18" />,
  };
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="radio-icon">
      {paths[name]}
    </svg>
  );
}

// One audio element for the whole session, so music carries on between screens.
function useRadio(stations) {
  const audio = useRef(null);
  // Created on first use (in an effect or a click), never while rendering.
  const getAudio = () => {
    if (!audio.current) {
      audio.current = new Audio();
      audio.current.preload = "none";
    }
    return audio.current;
  };
  // Whether the listener wants music on. Kept apart from the element's paused
  // state, which also turns true between tracks.
  const wanted = useRef(false);
  const [stationId, setStationId] = useState(() => readStorage(STATION_KEY));
  const [queue, setQueue] = useState([]);
  const [position, setPosition] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [volume, setVolume] = useState(storedVolume);
  const [muted, setMuted] = useState(false);
  const [time, setTime] = useState({ current: 0, duration: 0 });
  const [failed, setFailed] = useState(0);

  const station =
    stations.find((s) => s.id === stationId) ?? stations[0] ?? null;
  const track = queue[position] ?? null;

  if (station && queue.length && queue[0].station !== station.id) {
    // The station changed (or the list loaded): start its shuffled queue.
    setQueue([]);
  }
  if (station && !queue.length) {
    setQueue(
      shuffled(station.tracks).map((t) => ({ ...t, station: station.id })),
    );
    setPosition(0);
  }
  if (queue.length && position >= queue.length) {
    // End of the queue: reshuffle and go round again.
    setQueue(shuffled(queue));
    setPosition(0);
  }

  useEffect(() => {
    const el = getAudio();
    const update = () =>
      setTime({ current: el.currentTime, duration: el.duration || 0 });
    const onPlay = () => setPlaying(true);
    const onPause = () => setPlaying(false);
    const onEmptied = () => setTime({ current: 0, duration: 0 });
    const onEnded = () => setPosition((p) => p + 1);
    const onPlaying = () => setFailed(0);
    const onError = () => {
      setFailed((n) => n + 1);
      setPosition((p) => p + 1);
    };
    const events = {
      timeupdate: update,
      durationchange: update,
      loadedmetadata: update,
      emptied: onEmptied,
      play: onPlay,
      pause: onPause,
      ended: onEnded,
      playing: onPlaying,
      error: onError,
    };
    for (const [name, handler] of Object.entries(events)) {
      el.addEventListener(name, handler);
    }
    return () => {
      for (const [name, handler] of Object.entries(events)) {
        el.removeEventListener(name, handler);
      }
      el.pause();
    };
  }, []);

  // Load the current track; keep playing if music was already on. Runs on each
  // move through the queue, so a track that comes round again restarts.
  useEffect(() => {
    const el = getAudio();
    if (!track) return;
    const src = trackUrl(track.url);
    if (el.getAttribute("src") === src) {
      if (!wanted.current || !el.paused) return;
      el.currentTime = 0;
    } else {
      el.src = src;
    }
    if (wanted.current) start(el);
  }, [track, position, queue]);

  // Every track failing in a row (e.g. files removed): stop instead of looping.
  useEffect(() => {
    if (queue.length && failed >= queue.length) {
      wanted.current = false;
      getAudio().pause();
      getAudio().removeAttribute("src");
    }
  }, [failed, queue.length]);

  useEffect(() => {
    getAudio().volume = volume;
    writeStorage(VOLUME_KEY, String(volume));
  }, [volume]);

  useEffect(() => {
    getAudio().muted = muted;
  }, [muted]);

  // If the browser refuses to play, treat the music as off so the next click
  // tries again rather than "pausing" silence.
  function start(el) {
    el.play().catch(() => {
      wanted.current = false;
      setPlaying(false);
    });
  }

  function play() {
    const el = getAudio();
    if (!track) return;
    wanted.current = true;
    setFailed(0);
    if (!el.getAttribute("src")) el.src = trackUrl(track.url);
    start(el);
  }

  function pause() {
    wanted.current = false;
    getAudio().pause();
  }

  const toggle = () => (wanted.current ? pause() : play());

  function skip(step) {
    const el = getAudio();
    // Like most players, "previous" restarts a track that's been playing a while.
    if (step < 0 && el.currentTime > 3) {
      el.currentTime = 0;
      return;
    }
    setPosition((p) => Math.max(0, p + step));
  }

  function chooseStation(id) {
    if (id === station?.id) return;
    writeStorage(STATION_KEY, id);
    setStationId(id);
    setQueue([]);
  }

  function seek(seconds) {
    if (Number.isFinite(seconds)) {
      getAudio().currentTime = seconds;
    }
  }

  // System media controls (keyboard media keys, lock screen, headphones).
  useEffect(() => {
    if (!("mediaSession" in navigator) || !track || !station) return;
    navigator.mediaSession.metadata = new window.MediaMetadata({
      title: track.title,
      artist: station.artist,
      album: station.album ?? station.name,
    });
    const handlers = {
      play,
      pause,
      nexttrack: () => setPosition((p) => p + 1),
      previoustrack: () => setPosition((p) => Math.max(0, p - 1)),
    };
    for (const [action, handler] of Object.entries(handlers)) {
      try {
        navigator.mediaSession.setActionHandler(action, handler);
      } catch {
        // Not every browser supports every action.
      }
    }
    // play and pause only use refs and the current track, which is a dependency.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [track, station]);

  return {
    station,
    track,
    playing,
    volume,
    muted,
    time,
    stopped: queue.length > 0 && failed >= queue.length,
    canGoBack: position > 0,
    toggle,
    skip,
    seek,
    chooseStation,
    setVolume,
    setMuted,
  };
}

function Credit({ station, track }) {
  if (track.credit) {
    return (
      <p className="radio-credit">
        {track.credit.split("\n")[0]} ·{" "}
        <a href={station.licence_url} target="_blank" rel="noreferrer">
          {station.licence}
        </a>
      </p>
    );
  }
  return (
    <p className="radio-credit">
      <a href={station.source_url} target="_blank" rel="noreferrer">
        {station.album
          ? `${station.album} by ${station.artist}`
          : station.artist}
      </a>{" "}
      ·{" "}
      <a href={station.licence_url} target="_blank" rel="noreferrer">
        {station.licence}
      </a>
    </p>
  );
}

function RadioPanel({ id, radio, stations, onClose }) {
  const { station, track, time } = radio;
  return (
    <div className="radio-panel" id={id} role="dialog" aria-label="Music">
      <div className="radio-stage">
        <button
          type="button"
          className="radio-button radio-close"
          onClick={onClose}
          aria-label="Close music player"
        >
          <Icon name="close" />
        </button>
        <Boombox playing={radio.playing} className="radio-boombox" />
        <p className={radio.playing ? "radio-on-air live" : "radio-on-air"}>
          <span aria-hidden="true" />
          {radio.playing ? "On air" : "Paused"} · {station.name}
        </p>
      </div>

      <div className="radio-now">
        <p className="radio-title">{track?.title ?? "—"}</p>
        <p className="radio-artist">
          {station.artist}
          {station.album && ` · ${station.album}`}
        </p>
      </div>

      <div className="radio-progress">
        <input
          type="range"
          min={0}
          max={time.duration || 0}
          step={1}
          value={Math.min(time.current, time.duration || 0)}
          onChange={(event) => radio.seek(Number(event.target.value))}
          disabled={!time.duration}
          aria-label="Position in track"
          aria-valuetext={`${clock(time.current)} of ${clock(time.duration)}`}
          style={{
            "--fill": `${time.duration ? (time.current / time.duration) * 100 : 0}%`,
          }}
        />
        <span>{clock(time.current)}</span>
        <span>{clock(time.duration)}</span>
      </div>

      <div className="radio-controls">
        <button
          type="button"
          className="radio-button"
          onClick={() => radio.skip(-1)}
          disabled={!radio.canGoBack && time.current <= 3}
          aria-label="Previous track"
        >
          <Icon name="previous" />
        </button>
        <button
          type="button"
          className="radio-button play"
          onClick={radio.toggle}
          aria-label={radio.playing ? "Pause" : "Play"}
        >
          <Icon name={radio.playing ? "pause" : "play"} />
        </button>
        <button
          type="button"
          className="radio-button"
          onClick={() => radio.skip(1)}
          aria-label="Next track"
        >
          <Icon name="next" />
        </button>
      </div>

      <div className="radio-volume">
        <button
          type="button"
          className="radio-button small"
          onClick={() => radio.setMuted(!radio.muted)}
          aria-label={radio.muted ? "Unmute" : "Mute"}
          aria-pressed={radio.muted}
        >
          <Icon name={radio.muted || radio.volume === 0 ? "muted" : "volume"} />
        </button>
        <input
          type="range"
          min={0}
          max={1}
          step={0.05}
          value={radio.muted ? 0 : radio.volume}
          onChange={(event) => {
            radio.setMuted(false);
            radio.setVolume(Number(event.target.value));
          }}
          aria-label="Volume"
          style={{ "--fill": `${(radio.muted ? 0 : radio.volume) * 100}%` }}
        />
      </div>

      <section className="radio-genres">
        <h3>Genres</h3>
        <div className="radio-stations" role="radiogroup" aria-label="Genre">
          {stations.map((s) => (
            <button
              key={s.id}
              type="button"
              role="radio"
              aria-checked={s.id === station.id}
              className="radio-station"
              style={{ "--genre": colourOf(s, stations) }}
              onClick={() => radio.chooseStation(s.id)}
            >
              <Boombox className="radio-station-icon" />
              <span>
                <strong>{s.name}</strong>
                <small>{s.description}</small>
              </span>
            </button>
          ))}
        </div>
      </section>

      {radio.stopped && (
        <p className="radio-error">
          This station's tracks couldn't be played. Try another genre.
        </p>
      )}
      {track && <Credit station={station} track={track} />}
    </div>
  );
}

export default function Radio() {
  const [stations, setStations] = useState([]);
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const radio = useRadio(stations);
  const dock = useRef(null);

  useEffect(() => {
    let cancelled = false;
    getStations()
      .then((data) => !cancelled && setStations(data.stations))
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!open) return;
    function onKey(event) {
      if (event.key === "Escape") setOpen(false);
    }
    function onPointer(event) {
      if (!dock.current?.contains(event.target)) setOpen(false);
    }
    window.addEventListener("keydown", onKey);
    window.addEventListener("pointerdown", onPointer);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("pointerdown", onPointer);
    };
  }, [open]);

  if (!radio.station) return null;

  return (
    <div
      className="radio"
      ref={dock}
      style={{ "--genre": colourOf(radio.station, stations) }}
    >
      {open && (
        <RadioPanel
          id={panelId}
          radio={radio}
          stations={stations}
          onClose={() => setOpen(false)}
        />
      )}
      <div className="radio-dock">
        <button
          type="button"
          className="radio-button play"
          onClick={radio.toggle}
          aria-label={radio.playing ? "Pause music" : "Play music"}
        >
          <Icon name={radio.playing ? "pause" : "play"} />
        </button>
        <button
          type="button"
          className="radio-dock-info"
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
          aria-controls={panelId}
          aria-label={`Music: ${radio.station.name}${radio.track ? `, ${radio.track.title}` : ""}. Open player`}
        >
          <Boombox playing={radio.playing} className="radio-dock-boombox" />
          <span className="radio-dock-text">
            <span className="radio-dock-station">{radio.station.name}</span>
            <span className="radio-dock-track">
              {radio.playing || radio.time.current > 0
                ? radio.track?.title
                : "Play some music"}
            </span>
          </span>
        </button>
      </div>
    </div>
  );
}
