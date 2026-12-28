import { Capacitor } from "@capacitor/core";

// True inside the iOS/Android app. While developing, add ?app to the URL to preview it.
export const isApp =
  Capacitor.isNativePlatform() ||
  (import.meta.env.DEV && new URLSearchParams(location.search).has("app"));
