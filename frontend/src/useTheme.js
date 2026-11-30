import { useEffect, useState } from "react";
import { flushSync } from "react-dom";
import { readStorage, writeStorage } from "./storage";

const STORAGE_KEY = "solace.theme";
const REVEAL_MS = 750;
const darkQuery = window.matchMedia("(prefers-color-scheme: dark)");
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

function savedTheme() {
  const value = readStorage(STORAGE_KEY);
  return value === "light" || value === "dark" ? value : null;
}

function revealOrigin(event) {
  const target = event?.currentTarget;
  if (target?.getBoundingClientRect) {
    const box = target.getBoundingClientRect();
    return { x: box.left + box.width / 2, y: box.top + box.height / 2 };
  }
  return { x: window.innerWidth - 40, y: 40 };
}

export default function useTheme() {
  const [chosen, setChosen] = useState(savedTheme);
  const [systemDark, setSystemDark] = useState(darkQuery.matches);

  useEffect(() => {
    const update = (event) => setSystemDark(event.matches);
    darkQuery.addEventListener("change", update);
    return () => darkQuery.removeEventListener("change", update);
  }, []);

  const theme = chosen ?? (systemDark ? "dark" : "light");

  function toggle(event) {
    const next = theme === "dark" ? "light" : "dark";
    const apply = () => {
      flushSync(() => setChosen(next));
      document.documentElement.dataset.theme = next;
    };
    writeStorage(STORAGE_KEY, next);

    if (!document.startViewTransition || reducedMotion.matches) {
      apply();
      return;
    }

    const { x, y } = revealOrigin(event);
    const radius = Math.hypot(
      Math.max(x, window.innerWidth - x),
      Math.max(y, window.innerHeight - y),
    );
    const root = document.documentElement;
    const transition = document.startViewTransition(apply);
    transition.ready
      .then(() =>
        root.animate(
          {
            clipPath: [
              `circle(0px at ${x}px ${y}px)`,
              `circle(${radius}px at ${x}px ${y}px)`,
            ],
          },
          {
            duration: REVEAL_MS,
            easing: "cubic-bezier(0.65, 0, 0.35, 1)",
            pseudoElement: "::view-transition-new(root)",
          },
        ),
      )
      .catch(() => {});
  }

  return { theme, toggle };
}
