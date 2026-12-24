import { useEffect, useId, useRef, useState } from "react";
import {
  deletePetPhoto,
  getMyPets,
  getPetGallery,
  petPhotoUrl,
  uploadPetPhoto,
} from "../api";
import { formatDate } from "../format";
import { readStorage, writeStorage } from "../storage";
import "./Pets.css";

// Uploads are shrunk in the browser first: smaller to send and store, and re-drawing the
// photo leaves its metadata (such as where it was taken) behind.
const MAX_SIDE = 1600;
const MAX_BYTES = 3 * 1024 * 1024;

async function shrink(file) {
  let image;
  try {
    image = await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    throw new Error("That file couldn't be opened as a photo.");
  }
  const scale = Math.min(1, MAX_SIDE / Math.max(image.width, image.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(image.width * scale);
  canvas.height = Math.round(image.height * scale);
  canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
  image.close?.();
  for (const quality of [0.85, 0.7, 0.55]) {
    const blob = await new Promise((resolve) =>
      canvas.toBlob(resolve, "image/jpeg", quality),
    );
    if (blob && blob.size <= MAX_BYTES) return blob;
  }
  throw new Error("That photo is too large to upload.");
}

const capitalised = (text) => text.charAt(0).toUpperCase() + text.slice(1);

function Icon({ name }) {
  const paths = {
    paw: (
      <>
        <ellipse cx="7" cy="9" rx="2" ry="2.6" className="fill" />
        <ellipse cx="11" cy="6.3" rx="2" ry="2.6" className="fill" />
        <ellipse cx="15.5" cy="6.8" rx="2" ry="2.6" className="fill" />
        <ellipse cx="18.6" cy="10.6" rx="1.9" ry="2.4" className="fill" />
        <path
          d="M12.4 11.4c-2.6 0-5.4 3.6-5.4 5.9 0 1.6 1.2 2.4 2.6 2.4 1.2 0 1.8-.6 2.8-.6s1.7.6 2.9.6c1.4 0 2.5-.8 2.5-2.4 0-2.3-2.8-5.9-5.4-5.9z"
          className="fill"
        />
      </>
    ),
    previous: <path d="M15 5l-7 7 7 7" />,
    next: <path d="M9 5l7 7-7 7" />,
    close: <path d="M6 6l12 12M18 6L6 18" />,
    plus: <path d="M12 5v14M5 12h14" />,
  };
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="pets-icon">
      {paths[name]}
    </svg>
  );
}

// The user's own photos, loaded with their sign-in token into local object URLs.
function useMyPets() {
  const [photos, setPhotos] = useState(null);
  const [limit, setLimit] = useState(null);
  const urls = useRef([]);

  async function load() {
    const { photos: listed, max_photos } = await getMyPets();
    const loaded = await Promise.all(
      listed.map(async (p) => ({
        ...p,
        url: await petPhotoUrl(p.id).catch(() => null),
      })),
    );
    urls.current.push(...loaded.map((p) => p.url).filter(Boolean));
    setLimit(max_photos);
    setPhotos(loaded.filter((p) => p.url));
  }

  async function add(file) {
    const jpeg = await shrink(file);
    const saved = await uploadPetPhoto(jpeg);
    const url = URL.createObjectURL(jpeg);
    urls.current.push(url);
    setPhotos((current) => [...(current ?? []), { ...saved, url }]);
    return saved;
  }

  async function remove(id) {
    await deletePetPhoto(id);
    setPhotos((current) => current.filter((p) => p.id !== id));
  }

  useEffect(() => {
    const created = urls.current;
    return () => created.forEach((url) => URL.revokeObjectURL(url));
  }, []);

  return { photos, limit, load, add, remove };
}

function Credit({ photo }) {
  if (photo.mine) {
    return (
      <p className="pets-credit">
        Your photo · {formatDate(photo.uploaded_at)}
      </p>
    );
  }
  return (
    <p className="pets-credit">
      Photo by{" "}
      <a href={photo.photographer_url} target="_blank" rel="noreferrer">
        {photo.photographer}
      </a>{" "}
      on{" "}
      <a href={photo.photo_url} target="_blank" rel="noreferrer">
        Unsplash
      </a>
    </p>
  );
}

// How the widget picks what to show, remembered on this device.
const MODE_KEY = "solace.pets.mode";
const MODES = [
  {
    id: "all",
    label: "All pets",
    hint: "Your photos and the gallery, in turn.",
  },
  { id: "mine", label: "My pets", hint: "Only the photos you've uploaded." },
  {
    id: "surprise",
    label: "Surprise me",
    hint: "A random pet each time you ask.",
  },
];
const keyOf = (photo) => (photo.mine ? `mine-${photo.id}` : photo.id);

const PINNED_KEY = "solace.pets.pinned";
const CYCLE_KEY = "solace.pets.cycle";
// How often "Surprise me" can change the photo by itself, in seconds.
const CYCLE_OPTIONS = [
  [10, "10 seconds"],
  [30, "30 seconds"],
  [60, "1 minute"],
  [300, "5 minutes"],
];

function storedCycle() {
  const saved = Number(readStorage(CYCLE_KEY));
  return CYCLE_OPTIONS.some(([s]) => s === saved) ? saved : null;
}

function storedMode() {
  const saved = readStorage(MODE_KEY);
  return MODES.some((m) => m.id === saved) ? saved : "all";
}

function randomOther(photos, current) {
  const others = photos.filter((p) => keyOf(p) !== current);
  return others.length
    ? keyOf(others[Math.floor(Math.random() * others.length)])
    : current;
}

function PetsPanel({
  id,
  mode,
  setMode,
  photos,
  photo,
  mine,
  show,
  onNext,
  onPrevious,
  canGoBack,
  pinned,
  setPinned,
  cycle,
  setCycle,
  onClose,
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const fileInput = useRef(null);
  const full = mine.limit !== null && (mine.photos?.length ?? 0) >= mine.limit;
  const current = photo && keyOf(photo);

  async function upload(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const saved = await mine.add(file);
      show(`mine-${saved.id}`);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!window.confirm("Delete this photo? This can't be undone.")) return;
    setBusy(true);
    setError(null);
    try {
      const i = photos.indexOf(photo);
      const neighbour = photos[i + 1] ?? photos[i - 1];
      await mine.remove(photo.id);
      show(neighbour ? keyOf(neighbour) : null);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="pets-panel" id={id} role="dialog" aria-label="Pet photos">
      <div className="pets-stage">
        {photo ? (
          <img
            key={photo.url}
            src={photo.url}
            alt={photo.mine ? "Your pet" : capitalised(photo.alt)}
          />
        ) : (
          <p className="pets-empty">
            {mode === "mine"
              ? "Add a photo of your pet to see it here."
              : "No pet photos yet. Add one of yours below."}
          </p>
        )}
        <button
          type="button"
          className="pets-button pets-close"
          onClick={onClose}
          aria-label="Close pet photos"
        >
          <Icon name="close" />
        </button>
        {photos.length > 1 && (
          <>
            <button
              type="button"
              className="pets-button pets-step previous"
              onClick={onPrevious}
              disabled={!canGoBack}
              aria-label="Previous photo"
            >
              <Icon name="previous" />
            </button>
            <button
              type="button"
              className="pets-button pets-step next"
              onClick={onNext}
              aria-label={mode === "surprise" ? "Surprise me" : "Next photo"}
            >
              <Icon name={mode === "surprise" ? "paw" : "next"} />
            </button>
          </>
        )}
      </div>

      {photo && (
        <div className="pets-caption">
          <Credit photo={photo} />
          {photo.mine && (
            <button
              type="button"
              className="link pets-delete"
              onClick={remove}
              disabled={busy}
            >
              Delete
            </button>
          )}
        </div>
      )}

      <div className="pets-modes" role="radiogroup" aria-label="Show">
        {MODES.map((m) => (
          <button
            key={m.id}
            type="button"
            role="radio"
            aria-checked={mode === m.id}
            className="pets-mode"
            onClick={() => setMode(m.id)}
          >
            {m.label}
          </button>
        ))}
      </div>
      <p className="pets-note">
        {MODES.find((m) => m.id === mode).hint}{" "}
        {mode !== "mine" &&
          `${photos.length} ${photos.length === 1 ? "photo" : "photos"}`}
        {mode === "mine" && `${photos.length} of ${mine.limit ?? "–"} photos`}
      </p>

      <div className="pets-options">
        <label className="pets-option">
          <input
            type="checkbox"
            checked={pinned}
            onChange={(event) => setPinned(event.target.checked)}
          />
          Keep the photo on screen
        </label>
        {mode === "surprise" && (
          <div className="pets-option">
            <label>
              <input
                type="checkbox"
                checked={cycle !== null}
                onChange={(event) =>
                  setCycle(event.target.checked ? CYCLE_OPTIONS[1][0] : null)
                }
              />
              Change the photo every
            </label>
            <select
              value={cycle ?? CYCLE_OPTIONS[1][0]}
              onChange={(event) => setCycle(Number(event.target.value))}
              aria-label="How often to change the photo"
            >
              {CYCLE_OPTIONS.map(([seconds, label]) => (
                <option key={seconds} value={seconds}>
                  {label}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      <div className="pets-grid">
        {photos.map((p) => (
          <button
            key={keyOf(p)}
            type="button"
            className="pets-thumb"
            aria-pressed={keyOf(p) === current}
            aria-label={p.mine ? "Your photo" : capitalised(p.alt)}
            onClick={() => show(keyOf(p))}
          >
            <img src={p.mine ? p.url : p.thumb} alt="" loading="lazy" />
          </button>
        ))}
        {!full && (
          <button
            type="button"
            className="pets-thumb pets-add"
            onClick={() => fileInput.current?.click()}
            disabled={busy}
          >
            <Icon name="plus" />
            <span>{busy ? "Adding…" : "Add photo"}</span>
          </button>
        )}
      </div>
      <input
        ref={fileInput}
        type="file"
        accept="image/*"
        hidden
        onChange={upload}
      />

      <p className="pets-note">
        {full
          ? `You've reached the limit of ${mine.limit} photos. Delete one to add another.`
          : "Photos you add are saved to your account without location or camera details, and only you can see them."}
      </p>
      {error && <p className="pets-error">{error}</p>}
    </div>
  );
}

export default function Pets() {
  const [gallery, setGallery] = useState([]);
  const [open, setOpen] = useState(false);
  const [mode, setModeState] = useState(storedMode);
  // The photo on show, by key, so it stays put when photos are added or removed. Until one
  // is chosen, a random one (fixed for the visit) is shown.
  const [chosen, setChosen] = useState(null);
  const [seed] = useState(Math.random);
  // Photos shown before the current one in "Surprise me", for the back button.
  const [history, setHistory] = useState([]);
  const [pinned, setPinnedState] = useState(
    () => readStorage(PINNED_KEY) === "1",
  );
  const [cycle, setCycleState] = useState(storedCycle);
  const panelId = useId();
  const dock = useRef(null);
  const mine = useMyPets();
  const loadMine = useRef(mine.load);

  useEffect(() => {
    let cancelled = false;
    getPetGallery()
      .then((data) => !cancelled && setGallery(data.photos))
      .catch(() => {});
    loadMine.current().catch(() => {});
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

  const own = (mine.photos ?? []).map((p) => ({ ...p, mine: true }));
  const photos = mode === "mine" ? own : [...own, ...gallery];
  const photo =
    photos.find((p) => keyOf(p) === chosen) ??
    photos[Math.floor(seed * photos.length)] ??
    null;
  const current = photo && keyOf(photo);
  const position = photo ? photos.indexOf(photo) : -1;

  function setMode(next) {
    if (next === mode) return;
    writeStorage(MODE_KEY, next);
    setModeState(next);
    setHistory([]);
    if (next === "surprise") setChosen(randomOther(photos, current));
  }

  function show(key) {
    if (mode === "surprise" && current && key !== current) {
      setHistory((h) => [...h, current]);
    }
    setChosen(key);
  }

  function next() {
    if (photos.length < 2) return;
    if (mode === "surprise") show(randomOther(photos, current));
    else setChosen(keyOf(photos[(position + 1) % photos.length]));
  }

  function previous() {
    if (mode === "surprise") {
      const known = history.filter((k) => photos.some((p) => keyOf(p) === k));
      if (!known.length) return;
      setHistory(known.slice(0, -1));
      setChosen(known[known.length - 1]);
    } else if (photos.length > 1) {
      setChosen(keyOf(photos[(position - 1 + photos.length) % photos.length]));
    }
  }

  function setPinned(value) {
    writeStorage(PINNED_KEY, value ? "1" : null);
    setPinnedState(value);
  }

  function setCycle(seconds) {
    writeStorage(CYCLE_KEY, seconds === null ? null : String(seconds));
    setCycleState(seconds);
  }

  // "Surprise me" with cycling on: a new photo every few seconds. The timer starts again
  // whenever the photo changes (so picking one yourself gives it the full time), and it
  // doesn't run while the tab is in the background.
  const nextRef = useRef(next);
  useEffect(() => {
    nextRef.current = next;
  });
  const cycling = mode === "surprise" && cycle !== null && photos.length > 1;
  useEffect(() => {
    if (!cycling) return;
    const timer = setInterval(() => {
      if (!document.hidden) nextRef.current();
    }, cycle * 1000);
    return () => clearInterval(timer);
  }, [cycling, cycle, current]);

  const modeLabel = MODES.find((m) => m.id === mode).label;

  return (
    <div className="pets" ref={dock}>
      {open && (
        <PetsPanel
          id={panelId}
          mode={mode}
          setMode={setMode}
          photos={photos}
          photo={photo}
          mine={mine}
          show={show}
          onNext={next}
          onPrevious={previous}
          canGoBack={mode !== "surprise" || history.length > 0}
          pinned={pinned}
          setPinned={setPinned}
          cycle={cycle}
          setCycle={setCycle}
          onClose={() => setOpen(false)}
        />
      )}
      {pinned && !open && photo && (
        <div className="pets-frame">
          <button
            type="button"
            className="pets-frame-photo"
            onClick={() => setOpen(true)}
            aria-label="Open pet photos"
          >
            <img
              key={photo.url}
              src={photo.url}
              alt={photo.mine ? "Your pet" : capitalised(photo.alt)}
            />
          </button>
          <button
            type="button"
            className="pets-button pets-unpin"
            onClick={() => setPinned(false)}
            aria-label="Stop keeping the photo on screen"
          >
            <Icon name="close" />
          </button>
        </div>
      )}
      <div className="pets-dock">
        <button
          type="button"
          className="pets-dock-info"
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
          aria-controls={panelId}
          aria-label={`Pet photos: ${modeLabel}. Open the gallery`}
        >
          <span className="pets-dock-photo">
            {photo ? (
              <img src={photo.mine ? photo.url : photo.thumb} alt="" />
            ) : (
              <Icon name="paw" />
            )}
          </span>
          <span className="pets-dock-text">
            <span className="pets-dock-label">{modeLabel}</span>
            <span className="pets-dock-caption">
              {photo
                ? photo.mine
                  ? "Your photo"
                  : `By ${photo.photographer}`
                : "Add your pet"}
            </span>
          </span>
        </button>
        <button
          type="button"
          className="pets-button paw"
          onClick={next}
          disabled={photos.length < 2}
          aria-label={
            mode === "surprise"
              ? "Surprise me with another pet"
              : "Show the next pet"
          }
        >
          <Icon name="paw" />
        </button>
      </div>
    </div>
  );
}
