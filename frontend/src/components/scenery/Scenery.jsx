import CityScene from "./CityScene";
import ParkScene from "./ParkScene";
import "./Scenery.css";

export default function Scenery({ theme }) {
  return (
    <div className={`scenery ${theme}`} aria-hidden="true">
      {theme === "dark" ? <CityScene /> : <ParkScene />}
    </div>
  );
}
