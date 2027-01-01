import { useEffect, useState } from "react";
import {
  isExpired,
  type Locale,
  localPage,
  type Screen,
  type Situation,
  scenarios,
  situations,
  timed,
  words,
} from "./model";

export function useJourney() {
  const [screen, setScreen] = useState<Screen>("home");
  const [locale, setLocale] = useState<Locale>("en");
  const [preview, setPreview] = useState<Situation | null>(null);
  const [expanded, setExpanded] = useState(false);
  const [invalid, setInvalid] = useState(false);
  const [start, setStart] = useState(0);
  const [expired, setExpired] = useState(false);
  const [revision, revise] = useState(0);
  const w = words[locale];
  const page = localPage(screen, locale);
  const index = locale === "en" ? 0 : 1;
  const refresh = () => revise((v) => v + 1);
  function go(next: Screen) {
    setScreen(next);
    setStart(Date.now());
    setExpanded(false);
    setPreview(null);
    setExpired(false);
    setInvalid(false);
    refresh();
  }
  useEffect(() => {
    if (!timed(screen)) return;
    const timer = setTimeout(
      () => {
        setExpired(true);
        setExpanded(false);
        revise((v) => v + 1);
      },
      Math.max(0, start + 60000 - Date.now()),
    );
    return () => clearTimeout(timer);
  }, [screen, start]);
  function act(target: Screen) {
    if (preview || expired) return;
    if (isExpired(screen, start, Date.now())) {
      setExpired(true);
      refresh();
      return;
    }
    go(target);
  }
  const [title, body] = expired
    ? [w.expired, w.timed]
    : preview
      ? situations[preview][index]
      : [page.title, page.body];
  const normal = !expired && !preview;
  const actions: { label: string; onPress: () => void; disabled?: boolean }[] = normal
    ? page.actions.map(({ text, target }) => ({ label: text, onPress: () => act(target) }))
    : [];
  if (normal && screen === "otp") actions.push({ label: w.invalid, onPress: () => setInvalid(true) });
  if (expired) actions.push({ label: w.again, onPress: () => go(screen) });
  else if (preview) {
    if (preview === "disabled" || preview === "loading")
      actions.push({ label: page.actions[0].text, onPress: () => {}, disabled: true });
    const recovery =
      preview === "session"
        ? w.login
        : preview === "permission" || preview === "error" || preview === "offline"
          ? w.retry
          : preview === "loading"
            ? w.cancel
            : w.reset;
    actions.push({
      label: recovery,
      onPress: () => {
        if (preview === "session") go("login");
        else {
          setPreview(null);
          refresh();
        }
      },
    });
  }
  return {
    screen,
    title,
    body,
    locale,
    w,
    go,
    revision,
    normal,
    actions,
    expanded,
    switchLanguage: () => {
      setLocale(locale === "en" ? "hi" : "en");
      refresh();
    },
    problem: normal && invalid ? w.wrong : null,
    toggle: () => setExpanded(!expanded),
    previewOptions: scenarios.map((k) => ({
      label: situations[k][index][0],
      onPress: () => {
        setPreview(k);
        setInvalid(false);
        setExpanded(false);
        refresh();
      },
    })),
  };
}
