import { useRef } from "react";
import { Wordmark } from "./Logo";
import "./Header.css";

const today = () =>
  new Date().toLocaleDateString(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
  });

function SunIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </svg>
  );
}

function MoonIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M20.5 14.5A8.5 8.5 0 0 1 9.5 3.5a8.5 8.5 0 1 0 11 11z" />
    </svg>
  );
}

function AccountMenu({ username, onYourData, onSignOut }) {
  const menu = useRef(null);
  const close = (action) => () => {
    menu.current?.removeAttribute("open");
    action();
  };

  return (
    <details className="account-menu" ref={menu}>
      <summary aria-label={`Account menu for ${username}`}>
        <span className="avatar" aria-hidden="true">
          {username.charAt(0).toUpperCase()}
        </span>
      </summary>
      <div className="menu-panel" role="menu">
        <p className="menu-user">
          Signed in as <strong>{username}</strong>
        </p>
        <button type="button" role="menuitem" onClick={close(onYourData)}>
          Your data
        </button>
        <button type="button" role="menuitem" onClick={close(onSignOut)}>
          Sign out
        </button>
      </div>
    </details>
  );
}

export default function Header({
  theme,
  onToggleTheme,
  username,
  onHome,
  onYourData,
  onSignOut,
}) {
  const dark = theme === "dark";
  return (
    <header className="site-header">
      {username ? (
        <button
          type="button"
          className="home-link"
          onClick={onHome}
          aria-label="Solace home"
        >
          <Wordmark />
        </button>
      ) : (
        <span />
      )}
      <div className="header-right">
        <span className="header-date">{today()}</span>
        <button
          type="button"
          className="icon-button"
          onClick={onToggleTheme}
          aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
          title={dark ? "Light mode" : "Dark mode"}
        >
          {dark ? <SunIcon /> : <MoonIcon />}
        </button>
        {username && (
          <AccountMenu
            username={username}
            onYourData={onYourData}
            onSignOut={onSignOut}
          />
        )}
      </div>
    </header>
  );
}
