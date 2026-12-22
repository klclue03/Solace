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
import Radio from "./components/Radio";
import Scenery from "./components/scenery/Scenery";
import { formatDate } from "./format";
import useQuestions from "./useQuestions";
import useTheme from "./useTheme";
import DataScreen from "./screens/DataScreen";
import HistoryScreen from "./screens/HistoryScreen";
import JournalScreen from "./screens/JournalScreen";
import QuestionsScreen from "./screens/QuestionsScreen";
import ResultScreen from "./screens/ResultScreen";
import { ModeScreen, SignInScreen } from "./screens/StartScreen";
import "./App.css";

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

  function go(next) {
    setError(null);
    setView(next);
    window.scrollTo(0, 0);
  }

  function home() {
    go(history.length ? "history" : "mode");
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
    go(responses.length ? "history" : "mode");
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
    await logout().catch(() => {});
    signedOut();
  }

  async function submit(answers, journal = null, journalEntries = null) {
    setBusy(true);
    setError(null);
    try {
      const source = journal ? "journal" : "survey";
      setResult(await submitResponse({ answers, source, journal }));
      setSharedJournal(journalEntries);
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
    try {
      const { responses } = await getHistory();
      setHistory(responses);
      go("history");
    } catch (err) {
      setError(err.message);
    }
  }

  async function viewData() {
    const data = await getHistory().catch(() => null);
    if (data) setHistory(data.responses);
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
      />
    ),
    history: (
      <HistoryScreen
        responses={history}
        onStart={go}
        onDelete={deleteCheckIn}
        deletingId={deletingId}
        error={error}
      />
    ),
    data: (
      <DataScreen
        username={username}
        count={history.length}
        onBack={home}
        onDeleted={() =>
          signedOut("Your account and all your data were deleted.")
        }
      />
    ),
    survey: (
      <QuestionsScreen
        questions={meta.questions}
        onSubmit={(answers) => submit(answers)}
        onBack={home}
        submitting={busy}
        error={error}
      />
    ),
    journal: (
      <JournalScreen
        meta={meta}
        onSubmit={submit}
        onBack={home}
        submitting={busy}
        error={error}
      />
    ),
    result: result && (
      <ResultScreen
        result={result}
        journalEntries={sharedJournal}
        onViewHistory={viewHistory}
        onNewCheckIn={() => go("mode")}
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
      {username && <Radio />}
    </div>
  );
}
