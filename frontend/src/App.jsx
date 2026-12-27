import { useEffect, useState } from "react";
import {
  deleteResponse,
  getHistory,
  getMe,
  hasToken,
  login,
  logout,
  register,
  setUnauthorizedHandler,
  submitResponse,
} from "./api";
import Header from "./components/Header";
import Pets from "./components/Pets";
import Radio from "./components/Radio";
import Scenery from "./components/scenery/Scenery";
import { dimensionById } from "./dimensions";
import { formatDate } from "./format";
import { clearDrafts, readDraft, writeDraft } from "./storage";
import useQuestions from "./useQuestions";
import useTheme from "./useTheme";
import DataScreen from "./screens/DataScreen";
import DimensionScreen from "./screens/DimensionScreen";
import HistoryScreen from "./screens/HistoryScreen";
import JournalScreen from "./screens/JournalScreen";
import QuestionsScreen from "./screens/QuestionsScreen";
import ResultScreen from "./screens/ResultScreen";
import { ModeScreen, SignInScreen } from "./screens/StartScreen";
import "./App.css";

// Pages with a check-in in progress, which a refresh comes back to.
const DRAFT_VIEWS = ["survey", "journal"];

const BACK_LABELS = {
  history: "Back to progress",
  mode: "Back to home",
  result: "Back to your results",
};

export default function App() {
  const { data: meta, error: metaError } = useQuestions();
  const { theme, toggle: toggleTheme } = useTheme();
  const [view, setView] = useState(hasToken() ? "restoring" : "sign-in");
  const [username, setUsername] = useState(null);
  const [history, setHistory] = useState([]);
  const [result, setResult] = useState(null);
  const [sharedJournal, setSharedJournal] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [deletingId, setDeletingId] = useState(null);
  const [dimension, setDimension] = useState(null);
  const [dimensionFrom, setDimensionFrom] = useState("mode");

  function go(next) {
    setError(null);
    setView(next);
    window.scrollTo(0, 0);
  }

  function openDimension(id) {
    if (view !== "dimension") setDimensionFrom(view);
    setDimension(id);
    go("dimension");
  }

  // So a refresh comes back to a check-in or a dimension's page.
  useEffect(() => {
    if (username && view !== "restoring") {
      const saved = DRAFT_VIEWS.includes(view)
        ? view
        : view === "dimension"
          ? `dimension:${dimension}`
          : null;
      writeDraft(`${username}.view`, saved);
    }
  }, [username, view, dimension]);

  // The check-in list as the server has it now, so a check-in just saved (or deleted
  // elsewhere) shows up. Keeps the list it has if the server can't be reached.
  async function refreshHistory() {
    try {
      const { responses } = await getHistory();
      setHistory(responses);
      return responses;
    } catch {
      return history;
    }
  }

  async function home() {
    const responses = await refreshHistory();
    go(responses.length ? "history" : "mode");
  }

  function signedOut(message = null) {
    setUsername(null);
    setHistory([]);
    setResult(null);
    setNotice(message);
    go("sign-in");
  }

  async function enter(name) {
    const { responses } = await getHistory();
    setUsername(name);
    setHistory(responses);
    setNotice(null);
    const unfinished = readDraft(`${name}.view`);
    const homeView = responses.length ? "history" : "mode";
    const savedDimension =
      typeof unfinished === "string" && unfinished.startsWith("dimension:")
        ? dimensionById(unfinished.slice("dimension:".length))
        : null;
    if (savedDimension) {
      setDimension(savedDimension.id);
      setDimensionFrom(homeView);
      go("dimension");
    } else {
      go(DRAFT_VIEWS.includes(unfinished) ? unfinished : homeView);
    }
  }

  useEffect(() => {
    setUnauthorizedHandler((message) =>
      signedOut(message || "Please sign in again."),
    );
    if (hasToken()) {
      getMe()
        .then((me) => enter(me.username))
        .catch(() => signedOut());
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function signIn(mode, name, password) {
    setBusy(true);
    setError(null);
    try {
      const session = await (mode === "register" ? register : login)(
        name,
        password,
      );
      await enter(session.username);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    if (username) clearDrafts(username);
    await logout().catch(() => {});
    signedOut();
  }

  async function submit(answers, journal = null, journalEntries = null) {
    setBusy(true);
    setError(null);
    try {
      const source = journal ? "journal" : "survey";
      setResult(await submitResponse({ answers, source, journal }));
      clearDrafts(username);
      setSharedJournal(journalEntries);
      refreshHistory();
      go("result");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function deleteCheckIn(response) {
    const when = formatDate(response.created_at);
    if (
      !window.confirm(
        `Delete your check-in from ${when}? This can't be undone.`,
      )
    ) {
      return;
    }
    setDeletingId(response.id);
    setError(null);
    try {
      await deleteResponse(response.id);
      const remaining = history.filter((r) => r.id !== response.id);
      setHistory(remaining);
      if (!remaining.length) go("mode");
    } catch (err) {
      setError(err.message);
    } finally {
      setDeletingId(null);
    }
  }

  async function viewHistory() {
    await refreshHistory();
    go("history");
  }

  async function viewData() {
    await refreshHistory();
    go("data");
  }

  const header = (
    <Header
      theme={theme}
      onToggleTheme={toggleTheme}
      username={username}
      onHome={username ? home : () => {}}
      onYourData={viewData}
      onSignOut={signOut}
    />
  );

  if (metaError || !meta || view === "restoring") {
    return (
      <div className="app">
        <Scenery theme={theme} />
        {header}
        <main className="screen">
          {metaError ? (
            <p className="status error">
              Couldn't reach the wellbeing service: {metaError}
            </p>
          ) : (
            <p className="status">Loading…</p>
          )}
        </main>
      </div>
    );
  }

  const screens = {
    "sign-in": (
      <SignInScreen
        onSubmit={signIn}
        busy={busy}
        error={error}
        notice={notice}
      />
    ),
    mode: (
      <ModeScreen
        username={username}
        isFirst={!history.length}
        onChoose={go}
        onBack={() => go("history")}
        onOpenDimension={openDimension}
      />
    ),
    history: (
      <HistoryScreen
        responses={history}
        onStart={go}
        onDelete={deleteCheckIn}
        onOpenDimension={openDimension}
        deletingId={deletingId}
        error={error}
      />
    ),
    data: (
      <DataScreen
        username={username}
        count={history.length}
        onBack={home}
        onDeleted={() => {
          clearDrafts(username);
          signedOut("Your account and all your data were deleted.");
        }}
      />
    ),
    survey: (
      <QuestionsScreen
        questions={meta.questions}
        onSubmit={(answers) => submit(answers)}
        onBack={home}
        submitting={busy}
        error={error}
        draftKey={`${username}.survey`}
      />
    ),
    journal: (
      <JournalScreen
        meta={meta}
        onSubmit={submit}
        onBack={home}
        submitting={busy}
        error={error}
        draftKey={`${username}.journal`}
      />
    ),
    result: result && (
      <ResultScreen
        result={result}
        journalEntries={sharedJournal}
        onViewHistory={viewHistory}
        onNewCheckIn={async () => {
          await refreshHistory();
          go("mode");
        }}
        onOpenDimension={openDimension}
      />
    ),
    dimension: (
      <DimensionScreen
        id={dimension}
        onOpen={openDimension}
        onBack={() =>
          dimensionFrom === "history" || dimensionFrom === "mode"
            ? home()
            : go(dimensionFrom)
        }
        backLabel={BACK_LABELS[dimensionFrom] ?? "Back"}
      />
    ),
  };

  return (
    <div className="app">
      <Scenery theme={theme} />
      {header}
      <main>
        {screens[view]}
        {view === "result" && error && <p className="status error">{error}</p>}
      </main>
      {username && <Pets key={username} />}
      {username && <Radio />}
    </div>
  );
}
