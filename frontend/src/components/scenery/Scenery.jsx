import { useLayoutEffect, useRef } from "react";
import CityScene from "./CityScene";
import ParkScene from "./ParkScene";
import "./Scenery.css";

// Time each scene has been shown (ms), so switching theme and back resumes its animations.
const shownFor = { light: 0, dark: 0 };

export default function Scenery({ theme }) {
  const scenery = useRef(null);

  useLayoutEffect(() => {
    const ahead = shownFor[theme];
    if (ahead) {
      for (const animation of scenery.current.getAnimations({
        subtree: true,
      })) {
        if (
          animation.animationName !== "scene-in" &&
          animation.currentTime != null
        ) {
          animation.currentTime += ahead;
        }
      }
    }
    const started = performance.now();
    return () => {
      shownFor[theme] += performance.now() - started;
    };
  }, [theme]);

  return (
    <div ref={scenery} className={`scenery ${theme}`} aria-hidden="true">
      {theme === "dark" ? <CityScene /> : <ParkScene />}
    </div>
  );
}
