import { useState } from "react";
import DailyQuote from "../components/DailyQuote";
import DimensionList from "../components/DimensionList";
import { FullLogo } from "../components/Logo";

const USERNAME_PATTERN = /^[A-Za-z0-9_.-]{3,100}$/;
const MIN_PASSWORD = 8;

function problemWith(mode, username, password, confirm) {
  if (!USERNAME_PATTERN.test(username)) {
    return "Usernames are 3+ characters: letters, numbers, dots, dashes or underscores.";
  }
  if (mode === "register") {
    if (password.length < MIN_PASSWORD) {
      return `Passwords need at least ${MIN_PASSWORD} characters.`;
    }
    if (password !== confirm) return "Passwords don't match.";
  }
  return null;
}

export function SignInScreen({
  onSubmit,
  busy = false,
  error = null,
  notice = null,
}) {
  const [mode, setMode] = useState("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [touched, setTouched] = useState(false);

  const registering = mode === "register";
  const problem = problemWith(mode, username, password, confirm);

  function handleSubmit(event) {
    event.preventDefault();
    setTouched(true);
    if (!problem && password) onSubmit(mode, username, password);
  }

  function switchMode() {
    setMode(registering ? "login" : "register");
    setConfirm("");
    setTouched(false);
  }

  return (
    <section className="screen auth-screen">
      <FullLogo />
      <form className="card auth-card" onSubmit={handleSubmit} noValidate>
        <div className="stack-tight">
          <h1>{registering ? "Create your account" : "Welcome back"}</h1>
          <p className="muted">
            {registering
              ? "Your check-ins stay private to your account."
              : "Sign in to see your progress or start a new check-in."}
          </p>
        </div>
        {notice && <p className="notice">{notice}</p>}

        <label className="field">
          <span>Username</span>
          <input
            value={username}
            onChange={(event) => setUsername(event.target.value.trim())}
            autoComplete="username"
            autoCapitalize="none"
            autoFocus
          />
        </label>
        <label className="field">
          <span>Password</span>
          <input
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete={registering ? "new-password" : "current-password"}
          />
        </label>
        {registering && (
          <label className="field">
            <span>Confirm password</span>
            <input
              type="password"
              value={confirm}
              onChange={(event) => setConfirm(event.target.value)}
              autoComplete="new-password"
            />
          </label>
        )}

        {touched && problem && <p className="hint">{problem}</p>}
        {error && <p className="status error">{error}</p>}

        <button
          type="submit"
          className="primary wide"
          disabled={busy || !username || !password}
        >
          {busy ? "Please wait…" : registering ? "Create account" : "Sign in"}
        </button>
        <p className="hint centered">
          {registering ? "Already have an account? " : "New to Solace? "}
          <button type="button" className="link" onClick={switchMode}>
            {registering ? "Sign in" : "Create an account"}
          </button>
        </p>
      </form>
    </section>
  );
}

export function ModeScreen({
  username,
  isFirst,
  onChoose,
  onBack,
  onOpenDimension,
}) {
  return (
    <section className="screen">
      <header>
        {!isFirst && (
          <button type="button" className="link back" onClick={onBack}>
            ← Back to progress
          </button>
        )}
        <h1>{isFirst ? `Welcome, ${username}` : "New check-in"}</h1>
        <p>How would you like to check in today?</p>
      </header>
      <DailyQuote />
      <div className="mode-options">
        <button
          type="button"
          className="mode-card"
          onClick={() => onChoose("survey")}
        >
          <span className="mode-dot" style={{ background: "var(--brand)" }} />
          <strong>Check-in</strong>
          <span>Answer 18 quick questions on a scale. About 3 minutes.</span>
        </button>
        <button
          type="button"
          className="mode-card"
          onClick={() => onChoose("journal")}
        >
          <span className="mode-dot" style={{ background: "var(--coral)" }} />
          <strong>Journal</strong>
          <span>
            Write about your recent days in your own words, then confirm what we
            picked up.
          </span>
        </button>
      </div>
      <DimensionList onOpen={onOpenDimension} />
    </section>
  );
}
