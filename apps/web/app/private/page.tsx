"use client";
import { QRCodeSVG } from "qrcode.react";
import { useEffect, useRef, useState } from "react";
import { details, type Scope } from "../../../../packages/journey/consent";
import "../account/account.css";
import "./private.css";

type Decision = Scope & { state: string; decided: string; withdraw: string | null };
type Card = { kind: string; status: string };

async function send(action: string, body: object = {}) {
  if (location.protocol !== "https:") throw new Error("offline");
  const response = await fetch(`/api/v1/identity/${action}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    credentials: "same-origin",
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.timeout(10000),
  });
  if (!response.ok) throw new Error(String(response.status));
  return response.json();
}

export default function PrivateAccount() {
  const [hi, language] = useState(false);
  const t = (en: string, hn: string) => (hi ? hn : en);
  const [cards, setCards] = useState<Card[]>();
  const [review, setReview] = useState<{ id: string; name: string; expires: string } | null>(null);
  const [items, history] = useState<Decision[]>([]);
  const [code, setCode] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef(false);
  const [secure, setSecure] = useState(false);
  const [resume, setResume] = useState(false);
  useEffect(() => {
    setSecure(location.protocol === "https:");
  }, []);
  useEffect(() => {
    if (!code) return;
    const timer = setTimeout(() => setCode(""), 59000);
    return () => clearTimeout(timer);
  }, [code]);
  useEffect(() => {
    if (!cards) return;
    const timer = setTimeout(() => {
      setCards(undefined);
      history([]);
      setReview(null);
      setCode("");
      setResume(true);
    }, 60000);
    return () => clearTimeout(timer);
  }, [cards]);
  async function run(action: string) {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setError("");
    setCode("");
    setConfirm("");
    try {
      if (review && ["approve", "decline"].includes(action)) {
        const id = review.id;
        if (action === "approve") {
          const options = await send("approve-begin", { id });
          const credential = await navigator.credentials.get({
            publicKey: PublicKeyCredential.parseRequestOptionsFromJSON(options),
          });
          if (!credential) throw Error("cancelled");
          await send("approve", { id, credential });
        } else await send("decline", { id });
      }
      if (["finish", "link", "logout-all"].includes(action)) {
        const start = action === "finish" ? "begin" : action === "link" ? "link-begin" : "step-up";
        const options = await send(start);
        const credential = await navigator.credentials.get({
          publicKey: PublicKeyCredential.parseRequestOptionsFromJSON(options),
          signal: AbortSignal.timeout(85000),
        });
        if (!credential) throw new Error("403");
        const result = await send(action, { credential });
        if (action === "link") {
          setCode(result.code);
          return;
        }
      }
      if (action === "logout") await send("logout");
      if (action.startsWith("logout")) {
        setCards(undefined);
        history([]);
        setReview(null);
        setResume(false);
        return;
      }
      if (action === "withdraw") await send("withdraw", { transaction: confirm });
      const wallet = await send("wallet");
      const decisions = await send("history");
      setCards(wallet.credentials);
      history(decisions.decisions);
      setReview((await send("review")).review);
      setResume(false);
    } catch (e) {
      const kind = e instanceof Error ? e.message : "";
      setError(
        kind === "403"
          ? t("Access denied or expired. Sign in again.", "अनुमति नहीं मिली। फिर साइन इन करें।")
          : kind === "429"
            ? t("Wait one minute before retrying.", "एक मिनट बाद फिर कोशिश करें।")
            : t(
                "Could not complete the request. Refresh to check your account.",
                "अनुरोध पूरा नहीं हुआ। खाता फिर देखें।",
              ),
      );
      setCards(undefined);
      history([]);
      setReview(null);
      setResume(true);
    } finally {
      setBusy(false);
      pending.current = false;
    }
  }
  const btn = (label: string, action: string) => (
    <button type="button" disabled={busy} onClick={() => void run(action)}>
      {label}
    </button>
  );
  return (
    <main className="account private" lang={hi ? "hi" : "en"}>
      <nav>
        <strong>HTP / {t("Private access", "निजी पहुँच")}</strong>
        <button type="button" onClick={() => language(!hi)}>
          {t("हिन्दी", "English")}
        </button>
      </nav>
      <article aria-busy={busy}>
        <small>{t("PRIVATE STAGING · SYNTHETIC DATA", "निजी परीक्षण · काल्पनिक डेटा")}</small>
        <h1>{t("Private wallet", "निजी वॉलेट")}</h1>
        {error && <p role="alert">{error}</p>}
        {busy && <p role="status">{t("Checking…", "जाँच जारी…")}</p>}
        {!secure ? (
          <p>
            {t("Open the secure local test site to continue.", "जारी रखने के लिए सुरक्षित स्थानीय साइट खोलें।")}{" "}
            <a href="https://localhost:8443/private">HTP HTTPS</a>
          </p>
        ) : !cards ? (
          <>
            <p>
              {t(
                "Use your enrolled test passkey to review your credentials and sharing decisions.",
                "प्रमाणपत्र और सहमति देखने के लिए अपनी टेस्ट पासकी इस्तेमाल करें।",
              )}
            </p>
            {btn(t("Sign in with passkey", "पासकी से साइन इन करें"), "finish")}
            {resume && btn(t("Refresh", "ताज़ा करें"), "refresh")}
          </>
        ) : (
          <>
            {review && (
              <section className="device">
                <h2>{review.name}</h2>
                <p>
                  {t(
                    "For demo entry, confirm only whether your test credential is valid. No name or document number. The request expires at",
                    "डेमो प्रवेश के लिए केवल प्रमाणपत्र की वैधता जाँचें। नाम या दस्तावेज़ नंबर नहीं। समय सीमा",
                  )}{" "}
                  {new Date(review.expires).toLocaleTimeString()}.
                </p>
                {btn(t("Approve with passkey", "पासकी से अनुमति दें"), "approve")}
                {btn(t("Decline", "अस्वीकार करें"), "decline")}
              </section>
            )}
            {cards.map((card, i) => (
              <div className="device" key={card.kind + String(i)}>
                <strong>{card.kind === "passport" ? t("Passport", "पासपोर्ट") : card.kind}</strong> ·{" "}
                {card.status === "verified" ? t("Verified", "सत्यापित") : card.status}
              </div>
            ))}
            {!cards.length && <p>{t("No credentials", "कोई प्रमाणपत्र नहीं")}</p>}
            <h2>{t("Android access", "Android पहुँच")}</h2>
            <p>
              {t(
                "Allow your phone to view the wallet, create and scan codes and withdraw approvals until the session expires. The app shows the time limit. Signing out ends access.",
                "सत्र समाप्त होने तक वॉलेट देखने, कोड बनाने, स्कैन करने और अनुमति वापस लेने की पहुँच दें। साइन आउट करने पर पहुँच समाप्त होगी।",
              )}
            </p>
            {code ? (
              <section aria-live="polite">
                <p>
                  {t(
                    "Open HTP and scan within a minute. Keep both codes private.",
                    "एक मिनट में HTP में क्यूआर स्कैन करें या कोड भरें। दोनों गोपनीय रखें।",
                  )}
                </p>
                <div style={{ background: "white", padding: 12, width: "fit-content", borderRadius: 14 }}>
                  <QRCodeSVG
                    value={`htp:link:${code}`}
                    size={176}
                    marginSize={4}
                    title={t("One-time Android link", "Android लिंक")}
                  />
                </div>
                <p>{t("Or enter this code", "या यह कोड डालें")}</p>
                <code>{code}</code>
                <button type="button" onClick={() => setCode("")}>
                  {t("Hide code", "कोड छिपाएँ")}
                </button>
              </section>
            ) : (
              btn(t("Link Android", "Android जोड़ें"), "link")
            )}
            <h2>{t("Consent history", "सहमति इतिहास")}</h2>
            {!items.length && <p>{t("No decisions yet", "अभी कोई निर्णय नहीं")}</p>}
            {items.map((item) => (
              <section className="device" key={item.decided}>
                <div style={{ whiteSpace: "pre-line" }}>{details(item, hi)}</div>
                <p>
                  {item.state === "revoked"
                    ? t("Withdrawn", "वापस ली गई")
                    : item.state === "approved"
                      ? t("Approved", "स्वीकृत")
                      : item.state}{" "}
                  · {new Date(item.decided).toLocaleString(hi ? "hi-IN" : "en-GB")}
                </p>
                {item.withdraw &&
                  (confirm === item.withdraw ? (
                    <>
                      {btn(t("Confirm withdrawal", "वापसी की पुष्टि करें"), "withdraw")}
                      <button type="button" onClick={() => setConfirm("")}>
                        {t("Cancel", "रद्द करें")}
                      </button>
                    </>
                  ) : (
                    <button type="button" disabled={busy} onClick={() => setConfirm(item.withdraw ?? "")}>
                      {t("Withdraw approval", "अनुमति वापस लें")}
                    </button>
                  ))}
              </section>
            ))}
            {btn(t("Refresh", "ताज़ा करें"), "refresh")}
            {btn(t("Sign out", "साइन आउट करें"), "logout")}
            {btn(t("Sign out everywhere", "हर जगह साइन आउट करें"), "logout-all")}
          </>
        )}
      </article>
    </main>
  );
}
