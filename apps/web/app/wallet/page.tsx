"use client";
import Link from "next/link";
import { type CSSProperties, useEffect, useRef, useState } from "react";
import { type Locale, labels, navigation, palette, sizes, words } from "../../../../packages/journey/model";
import { useJourney } from "../../../../packages/journey/useJourney";
import "../wallet.css";

function Credential({ qr, locale }: { qr: boolean; locale: Locale }) {
  const w = words[locale];
  return (
    <section className="credential">
      <div aria-hidden="true" className="seal">
        {qr ? "⌗" : "H"}
      </div>
      <strong>{w.sample}</strong>
      <h2>{qr ? w.illustration : w.claim}</h2>
      <span>{qr ? w.inactive : w.issuer}</span>
    </section>
  );
}

export default function Home() {
  const j = useJourney();
  const { screen, locale, w, go, revision } = j;
  const [theme, setTheme] = useState<"dark" | "light">("light");
  const title = useRef<HTMLHeadingElement>(null);

  const colors = palette[theme];
  useEffect(() => {
    document.documentElement.lang = locale;
    document.title = j.title + " · " + w.brand;
    if (revision) title.current?.focus();
  }, [revision, locale, j.title, w.brand]);
  return (
    <div
      className="shell"
      lang={locale}
      style={
        {
          ...Object.fromEntries(Object.entries(colors).map(([k, v]) => ["--" + k, v])),
          "--gap": sizes.gap + "px",
          "--radius": sizes.radius + "px",
          "--touch": sizes.touch + "px",
          "--title": sizes.title + "px",
          "--body": sizes.body + "px",
        } as CSSProperties
      }
    >
      <header>
        <b>
          <span className="logo" aria-hidden="true" /> {w.brand}
        </b>
        <nav aria-label={labels[locale][1]}>
          {navigation.map((key, i) => (
            <button
              type="button"
              key={key}
              aria-current={key === screen ? "page" : undefined}
              onClick={() => go(key)}
            >
              {labels[locale][i]}
            </button>
          ))}
        </nav>
        <button type="button" onClick={() => setTheme(theme === "light" ? "dark" : "light")}>
          {theme === "light" ? w.dark : w.light}
        </button>
        <button type="button" lang={locale === "en" ? "hi" : "en"} onClick={j.switchLanguage}>
          {w.language}
        </button>
      </header>
      <main>
        <div className="copy">
          <strong>{w.demo}</strong>
          <h1 tabIndex={-1} ref={title}>
            {j.title}
          </h1>
          <p>{j.body}</p>
          {j.normal && screen === "otp" && <strong>{w.demoCode}</strong>}
          {j.problem && <p role="alert">{j.problem}</p>}
          {j.normal && ["home", "wallet", "details", "qr", "scan"].includes(screen) && (
            <Credential locale={locale} qr={screen === "qr" || screen === "scan"} />
          )}
        </div>
        <section className="actions" data-screen={screen}>
          <h2>{screen === "home" ? w.quick : w.next}</h2>
          {j.actions.map(({ label, onPress, disabled }) => (
            <button type="button" key={label} disabled={disabled} onClick={onPress}>
              {label}
              <span aria-hidden="true">→</span>
            </button>
          ))}
          {screen !== "home" && (
            <button type="button" onClick={() => go("home")}>
              {labels[locale][0]}
            </button>
          )}
          <p>{w.notice}</p>
          <Link href="/account" className="auth-link">
            {locale === "hi" ? "पासकी खाता खोलें" : "Open passkey account"}
          </Link>
          {screen === "home" && (
            <div>
              <Link href={locale === "hi" ? "/android?lang=hi" : "/android"} className="auth-link">
                {locale === "hi" ? "Android वॉलेट गाइड" : "Android wallet guide"}
              </Link>
            </div>
          )}
          {j.normal && (
            <div className="examples">
              <button type="button" aria-expanded={j.expanded} onClick={j.toggle}>
                {j.expanded ? w.close : w.states}
                <span aria-hidden="true">{j.expanded ? "−" : "+"}</span>
              </button>
              {j.expanded &&
                j.previewOptions.map(({ label, onPress }) => (
                  <button key={label} type="button" onClick={onPress}>
                    {label}
                  </button>
                ))}
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
