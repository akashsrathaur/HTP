"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import "./account.css";
import { Exchange } from "./Exchange";
import { type Desk, Operations } from "./Operations";
import { Organization } from "./Organization";

type Account = Desk & {
  stage: string;
  secret?: string;
  options?: PublicKeyCredentialCreationOptionsJSON | PublicKeyCredentialRequestOptionsJSON;
  reviewer?: boolean;
  counts?: Record<string, number>;
  archive?: unknown;
  kit?: string;
  devices?: Array<{ id: string; current: boolean; created: string }>;
  alerts?: string[];
  backup?: boolean;
  wallet?: Array<{
    id: string;
    kind: string;
    status: string;
    expires: string;
    issuer: string;
    assurance: string;
  }>;
};
const api = "http://localhost:8124/api/v1/account";
async function send(action: string, extras: Record<string, string> = {}): Promise<Account> {
  if (location.origin !== "http://localhost:8123") throw Error("offline");
  const response = await fetch(api, {
    method: "POST",
    credentials: "include",
    cache: "no-store",
    redirect: "error",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action, ...extras }),
    signal: AbortSignal.timeout(12000),
  });
  if (!response.ok) throw Error(response.status === 429 ? "limit" : "denied");
  return response.json();
}
async function ceremony(state: Account) {
  const create = ["enroll", "save_backup", "save_device", "replace"].includes(state.stage);
  if (!window.PublicKeyCredential || !PublicKeyCredential.parseRequestOptionsFromJSON)
    throw Error("unsupported");
  const result = create
    ? await navigator.credentials.create({
        publicKey: PublicKeyCredential.parseCreationOptionsFromJSON(
          state.options as PublicKeyCredentialCreationOptionsJSON,
        ),
      })
    : await navigator.credentials.get({
        publicKey: PublicKeyCredential.parseRequestOptionsFromJSON(
          state.options as PublicKeyCredentialRequestOptionsJSON,
        ),
      });
  if (!result) throw Error("denied");
  return send(state.stage, { proof: JSON.stringify(result) });
}
export default function AccountScreen() {
  const [revision, refresh] = useState(0);
  const [hi, setHi] = useState(false);
  const t = (en: string, hindi: string) => (hi ? hindi : en);
  const [state, set] = useState<Account>({ stage: "loading" });
  const [busy, lock] = useState(false);
  const [error, fail] = useState("");
  const [key, put] = useState("");
  const [intent, select] = useState("");
  const title = useRef<HTMLHeadingElement>(null);
  const stage = state.stage;
  useEffect(() => {
    document.documentElement.lang = hi ? "hi" : "en";
  }, [hi]);
  useEffect(() => {
    if (stage !== "loading") title.current?.focus();
  }, [stage]);
  useEffect(() => {
    let mounted = true;
    send("status")
      .then((s) => {
        if (mounted) set(s);
      })
      .catch(() => {
        if (mounted) set({ stage: "offline" });
      });
    return () => {
      mounted = false;
    };
  }, []);
  async function run(action: string, target = "") {
    if (busy) return;
    lock(true);
    fail("");
    try {
      if (
        [
          "link",
          "clear_device",
          "incident",
          "start_case",
          "resolve_case",
          "accept_change",
          "deny_change",
          "freeze",
          "restore",
          "admin_open",
          "export_data",
          "delete_account",
          "scanner_link",
          "unlink",
          "permit",
          "retire",
          "add",
          "backup",
          "revoke",
          "logout_all",
        ].includes(action)
      )
        select(action);
      const data =
        action === "prompt"
          ? await ceremony(state)
          : await send(action, action === "recover" ? { key } : target ? { target } : {});
      put("");
      set(data.stage === "active" ? await send("status") : data);
    } catch (e) {
      put("");
      const reason = e instanceof Error ? e.message : "";
      fail(reason === "limit" ? "limit" : reason === "unsupported" ? "unsupported" : "denied");
      try {
        set(await send("status"));
      } catch {
        set({ stage: "offline" });
      }
    } finally {
      lock(false);
    }
  }
  const button = (label: string, action: string, target = "") => (
    <button type="button" disabled={busy} onClick={() => run(action, target)}>
      {label}
    </button>
  );
  const steps: Record<string, string> = {
    enroll: t("Create my passkey", "पासकी बनाएँ"),
    signin: t("Use my passkey", "पासकी इस्तेमाल करें"),
    confirm: t("Confirm with passkey", "पासकी से पुष्टि करें"),
    save_backup: t("Create recovery passkey", "रिकवरी पासकी बनाएँ"),
    save_device: t("Create another passkey", "दूसरी पासकी बनाएँ"),
    confirm_backup: t("Use recovery passkey", "रिकवरी पासकी इस्तेमाल करें"),
    replace: t("Create replacement passkey", "नई पासकी बनाएँ"),
  };
  const actions: Record<string, string> = {
    clear_device: t("Request device review", "डिवाइस समीक्षा माँगें"),
    incident: t("Open incident", "घटना दर्ज करें"),
    start_case: t("Start review", "समीक्षा शुरू करें"),
    resolve_case: t("Resolve case", "मामला सुलझाएँ"),
    accept_change: t("Approve change", "मंजूरी दें"),
    deny_change: t("Reject change", "अस्वीकार करें"),
    freeze: t("Request suspension", "निलंबन का अनुरोध"),
    restore: t("Request restoration", "बहाली का अनुरोध"),
    admin_open: t("Open review dashboard", "समीक्षा डैशबोर्ड खोलें"),
    export_data: t("Export my data", "मेरा डेटा डाउनलोड करें"),
    delete_account: t("Permanently delete my account", "मेरा खाता हमेशा के लिए हटाएँ"),
    scanner_link: t("Link mobile scanner", "मोबाइल स्कैनर जोड़ें"),
    unlink: t("Disconnect all mobile links", "सभी मोबाइल लिंक हटाएँ"),
    link: t("Link mobile wallet", "मोबाइल वॉलेट जोड़ें"),
    permit: t("Authorize mobile revocation", "मोबाइल से रद्द करने की अनुमति दें"),
    retire: t("Permanently revoke this demo credential", "यह डेमो प्रमाणपत्र स्थायी रूप से रद्द करें"),
    backup: t("Set up recovery", "रिकवरी सेट करें"),
    add: t("Add a device", "डिवाइस जोड़ें"),
    revoke: t("Remove device", "डिवाइस हटाएँ"),
    logout_all: t("Sign out everywhere", "सभी डिवाइस से साइन आउट करें"),
  };
  const kinds: Record<string, string> = {
    aadhaar: t("Aadhaar", "आधार"),
    pan: t("PAN", "पैन"),
    driving_licence: t("Driving licence", "ड्राइविंग लाइसेंस"),
    passport: t("Passport", "पासपोर्ट"),
    voter_id: t("Voter ID", "मतदाता पहचान पत्र"),
  };
  const statuses: Record<string, string> = {
    unverified: t("Unverified", "असत्यापित"),
    pending: t("Pending", "लंबित"),
    verified: t("Verified", "सत्यापित"),
    expired: t("Expired", "समय समाप्त"),
    failed: t("Failed", "विफल"),
    suspended: t("Suspended", "निलंबित"),
    revoked: t("Revoked", "रद्द"),
  };
  const titles: Record<string, string> = {
    deleted: t("Account deleted", "खाता हटाया गया"),
    download: t("Your export is ready", "आपका डेटा तैयार है"),
    code: t("One-time mobile code", "एक बार का मोबाइल कोड"),
    review:
      state.duty === "reviewer"
        ? t("Organization counts", "संस्थाओं की संख्या")
        : t("Operations desk", "संचालन केंद्र"),
    guest: t("Your account", "आपका खाता"),
    active: t("Security centre", "सुरक्षा केंद्र"),
    loading: t("Opening account…", "खाता खुल रहा है…"),
    offline: t("Local service unavailable", "स्थानीय सेवा उपलब्ध नहीं है"),
    registered: t("Passkey created", "पासकी बन गई"),
    email: t("Confirm email", "ईमेल की पुष्टि करें"),
    mobile: t("Confirm mobile", "मोबाइल की पुष्टि करें"),
    saved: t("Save your recovery key", "रिकवरी कुंजी सहेजें"),
    recover: t("Recover access", "खाता वापस पाएँ"),
  };
  const alerts: Record<string, string> = {
    device_added: t("New passkey registered", "नई पासकी जोड़ी गई"),
    device_removed: t("Device removed", "डिवाइस हटाया गया"),
    recovery_configured: t("Recovery changed", "रिकवरी बदली गई"),
    access_replaced: t("Previous access revoked", "पिछली पहुँच रद्द हुई"),
  };
  const portal = (
    <Organization
      hi={hi}
      load={() => send("organization")}
      confirm={async (action, target) => {
        const result = await ceremony(await send(action, { target }));
        if (result.stage === "review") set(result);
        return result.secret;
      }}
      refresh={() => refresh((v) => v + 1)}
    />
  );
  return (
    <main className="account" lang={hi ? "hi" : "en"}>
      <nav>
        <Link href="/">← HTP</Link>
        <button type="button" onClick={() => setHi(!hi)}>
          {hi ? "English" : "हिन्दी"}
        </button>
      </nav>
      <article aria-busy={busy}>
        <small>{t("LOCAL PREVIEW · SYNTHETIC DATA", "स्थानीय डेमो · काल्पनिक डेटा")}</small>
        <h1 ref={title} tabIndex={-1}>
          {titles[stage] || steps[stage]}
        </h1>
        {error && (
          <p role="alert">
            {error === "limit"
              ? t("Too many attempts. Wait one minute.", "एक मिनट बाद फिर कोशिश करें।")
              : error === "unsupported"
                ? t("Use a browser with passkey support.", "पासकी वाला ब्राउज़र इस्तेमाल करें।")
                : t("That request could not be verified. Please start again.", "पुष्टि नहीं हुई। फिर शुरू करें।")}
          </p>
        )}
        {stage === "offline" && (
          <>
            <p>
              {t(
                "Use the local account server on localhost port 8123.",
                "स्थानीय खाता सेवा के लिए localhost पोर्ट 8123 इस्तेमाल करें।",
              )}
            </p>
            {button(t("Retry", "फिर कोशिश करें"), "status")}
          </>
        )}
        {(stage === "guest" || stage === "registered") && (
          <>
            <p>
              {t(
                "Use a test passkey. No real email or phone number is needed.",
                "टेस्ट पासकी इस्तेमाल करें। असली ईमेल या फ़ोन नंबर की ज़रूरत नहीं है।",
              )}
            </p>
            {button(t("Sign in", "साइन इन करें"), "login")}
            <a href="https://localhost:8443/private">
              {t("Private wallet · HTTPS test", "निजी वॉलेट · HTTPS परीक्षण")}
            </a>
            {button(t("Register demo account", "डेमो खाता बनाएं"), "register")}
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                set({ stage: "recover" });
                fail("");
              }}
            >
              {titles.recover}
            </button>
          </>
        )}
        {(stage === "email" || stage === "mobile") && (
          <>
            <p>
              {t(
                "Use a one-time code from the synthetic inbox. No email or SMS will be sent.",
                "डेमो इनबॉक्स से एक बार इस्तेमाल होने वाला कोड लें। ईमेल या एसएमएस नहीं भेजा जाएगा।",
              )}
            </p>
            {button(t("Use demo code", "डेमो कोड इस्तेमाल करें"), stage)}
          </>
        )}
        {stage === "recover" && (
          <>
            <label>
              {t("Offline recovery key", "ऑफ़लाइन रिकवरी कुंजी")}
              <input
                type="password"
                autoComplete="off"
                maxLength={43}
                value={key}
                onChange={(e) => put(e.target.value)}
              />
            </label>
            <p>
              {t(
                "You also need your separate recovery passkey. Creating a replacement will sign out all devices and retire old keys.",
                "अलग रिकवरी पासकी भी चाहिए। नई पासकी बनाने से पुराने सत्र और कुंजियाँ रद्द हो जाएँगी।",
              )}
            </p>
            {button(t("Continue recovery", "आगे बढ़ें"), "recover")}
          </>
        )}
        {steps[stage] && (
          <>
            <p>
              {stage === "confirm"
                ? actions[intent]
                : stage === "save_backup"
                  ? t(
                      "Keep this passkey separate from your sign-in device. This replaces any existing recovery kit.",
                      "इस पासकी को साइन इन डिवाइस से अलग रखें। पिछली रिकवरी किट बदल जाएगी।",
                    )
                  : t("Approve the system prompt within one minute.", "एक मिनट में सिस्टम संदेश की पुष्टि करें।")}
            </p>
            {button(steps[stage], "prompt")}
          </>
        )}
        {stage === "code" && (
          <>
            <p>
              {t(
                "Enter only in your mobile demo within 60 seconds. Do not share.",
                "60 सेकंड में अपने मोबाइल डेमो में ही दर्ज करें। साझा न करें।",
              )}
            </p>
            <code>{state.kit}</code>
            {button(t("Done", "हो गया"), "status")}
          </>
        )}
        {stage === "saved" && (
          <>
            <p>
              {t(
                "Store this once-only key offline, away from the recovery passkey. Never send it to support.",
                "इस कुंजी को ऑफ़लाइन और रिकवरी पासकी से अलग रखें। इसे किसी को न भेजें।",
              )}
            </p>
            <code>{state.kit}</code>
            {button(t("I saved it", "सहेज लिया"), "status")}
          </>
        )}
        {stage === "deleted" && (
          <>
            <p>
              {t("Your sign-in and mobile links have been removed.", "साइन इन और मोबाइल लिंक हटा दिए गए हैं।")}
            </p>
            <Link href="/">HTP</Link>
          </>
        )}
        {stage === "download" && (
          <>
            <button
              type="button"
              onClick={() => {
                const url = URL.createObjectURL(
                  new Blob([JSON.stringify(state.archive, null, 2)], { type: "application/json" }),
                );
                const a = document.createElement("a");
                a.href = url;
                a.download = "htp-export.json";
                a.click();
                setTimeout(() => URL.revokeObjectURL(url), 1000);
              }}
            >
              {t("Download JSON", "JSON डाउनलोड करें")}
            </button>
            {button(t("Return to dashboard", "डैशबोर्ड पर लौटें"), "status")}
          </>
        )}
        {stage === "review" && (
          <>
            <p>
              {state.duty} · {t("Five-minute session", "पाँच मिनट का सत्र")}
            </p>
            {state.counts && (
              <>
                <ul>
                  <li>
                    {t("Pending", "लंबित")} · {state.counts?.pending ?? 0}
                  </li>
                  <li>
                    {t("Approved", "स्वीकृत")} · {state.counts?.approved ?? 0}
                  </li>
                  <li>
                    {t("Suspended", "निलंबित")} · {state.counts?.suspended ?? 0}
                  </li>
                </ul>
                {portal}
              </>
            )}
            <Operations data={state} button={button} hi={hi} />
            {button(t("Refresh counts", "संख्या अपडेट करें"), "admin_view")}
            {button(t("End review session", "समीक्षा सत्र समाप्त करें"), "admin_end")}
          </>
        )}
        {stage === "active" && (
          <>
            {state.reviewer && button(actions.admin_open, "admin_open")}
            <nav className="sections" aria-label={t("Dashboard", "डैशबोर्ड")}>
              {Object.entries({
                wallet: t("Wallet", "वॉलेट"),
                exchange: t("QR, consent & history", "क्यूआर, अनुमति और इतिहास"),
                devices: t("Devices", "डिवाइस"),
                recovery: t("Recovery", "रिकवरी"),
                notifications: t("Notifications", "सूचनाएँ"),
                privacy: t("Privacy", "गोपनीयता"),
              }).map(([id, text]) => (
                <a key={id} href={"#" + id}>
                  {text}
                </a>
              ))}
            </nav>
            <p>
              {state.backup
                ? t("Recovery kit active", "रिकवरी किट सक्रिय")
                : t("Set up recovery before losing access to this device.", "डिवाइस खोने से पहले रिकवरी सेट करें।")}
            </p>
            {!state.reviewer && portal}
            <h2 id="exchange">{t("QR and consent", "क्यूआर और अनुमति")}</h2>
            <Exchange
              key={revision}
              hi={hi}
              cards={state.wallet ?? []}
              scannerLink={() => run("scanner_link")}
              approve={async (target) => {
                await ceremony(await send("approve_qr", { target }));
              }}
            />
            {button(t("Link Android wallet", "Android वॉलेट जोड़ें"), "link")}
            {button(t("Link iOS wallet", "iOS वॉलेट जोड़ें"), "link")}
            {button(actions.unlink, "unlink")}
            <h2 id="recovery">{t("Account recovery", "खाता रिकवरी")}</h2>
            {button(actions.backup, "backup")}
            <h2 id="devices">{t("Registered passkeys", "पंजीकृत पासकी")}</h2>
            {state.devices?.map((d, i) => (
              <div className="device" key={d.id}>
                {t("Device", "डिवाइस")} {i + 1} ·{" "}
                {new Date(d.created).toLocaleDateString(hi ? "hi-IN" : "en-IN")}{" "}
                {d.current
                  ? t("· Current", "· वर्तमान")
                  : button(actions.revoke + " " + (i + 1), "revoke", d.id)}
              </div>
            ))}
            {button(actions.add, "add")}
            <h2 id="wallet">{t("Synthetic wallet", "डेमो वॉलेट")}</h2>
            <p>
              {t(
                "Fictional credentials only. No document numbers or government checks.",
                "केवल काल्पनिक प्रमाणपत्र। कोई दस्तावेज़ नंबर या सरकारी जाँच नहीं।",
              )}
            </p>
            {Object.entries(kinds).map(([kind, name]) => {
              const card = state.wallet?.find((c) => c.kind === kind);
              return (
                <details key={kind} className="device">
                  <summary>
                    {name} · {card ? statuses[card.status] : t("Not added", "नहीं जोड़ा गया")}
                  </summary>
                  {!card ? (
                    button(t("Add demo ", "डेमो जोड़ें · ") + name, "issue", kind)
                  ) : (
                    <>
                      <p>
                        {t("Issuer", "जारीकर्ता")} · {card.issuer}
                      </p>
                      <p>
                        {t("Assurance", "विश्वास स्तर")} ·{" "}
                        {card.assurance === "synthetic"
                          ? t("Synthetic only", "केवल डेमो")
                          : t("None", "कोई नहीं")}
                      </p>
                      <p>
                        {t("Deadline", "समय सीमा")} ·{" "}
                        {new Date(card.expires).toLocaleString(hi ? "hi-IN" : "en-IN")}
                      </p>
                      {["unverified", "failed", "expired"].includes(card.status) &&
                        button(
                          card.status === "expired"
                            ? t("Renew", "नवीनीकरण करें")
                            : t("Start demo verification", "डेमो सत्यापन शुरू करें"),
                          "submit",
                          card.id,
                        )}
                      {card.status === "pending" &&
                        button(t("Check demo result", "डेमो परिणाम देखें"), "check", card.id)}
                      {!state.reviewer &&
                        card.status === "verified" &&
                        button(
                          t("Report credential misuse", "दुरुपयोग की रिपोर्ट"),
                          "report_credential",
                          card.id,
                        )}
                      {card.status !== "revoked" && button(actions.permit + " · " + name, "permit", card.id)}
                      {card.status !== "revoked" &&
                        button(t("Revoke ", "रद्द करें · ") + name, "retire", card.id)}
                    </>
                  )}
                </details>
              );
            })}
            <h2 id="notifications">{t("Recent alerts", "हाल की सूचनाएँ")}</h2>
            <ul>
              {state.alerts?.map((a, i) => (
                <li key={a + String(i)}>{alerts[a]}</li>
              ))}
            </ul>
            <h2 id="privacy">{t("Privacy centre", "गोपनीयता केंद्र")}</h2>
            <p>
              {t(
                "Export your wallet summary, passkey dates, current alerts and up to 20 recent decisions. Save the file somewhere private.",
                "वॉलेट सारांश, पासकी की तारीखें, सूचनाएँ और अधिकतम 20 हाल के निर्णय निजी स्थान पर सहेजें।",
              )}
            </p>
            {!state.reviewer && (
              <>
                <h2>{t("Help and safety", "सहायता और सुरक्षा")}</h2>
                <p>
                  {t(
                    "Report suspected account misuse or request wallet help. Only the category is sent to the local team.",
                    "संदिग्ध गतिविधि दर्ज करें या सहायता लें। केवल श्रेणी भेजी जाती है।",
                  )}
                </p>
                {button(t("Report suspicious activity", "संदिग्ध गतिविधि दर्ज करें"), "report_fraud")}
                {button(t("Request wallet support", "वॉलेट सहायता माँगें"), "report_support")}
                {state.reports?.map((r, i) => (
                  <p key={r.kind + r.state + String(i)}>
                    {r.kind} · {r.state}
                  </p>
                ))}
              </>
            )}
            {button(actions.export_data, "export_data")}
            <details className="device">
              <summary>{t("Delete account", "खाता हटाएँ")}</summary>
              <p>
                {t(
                  "This permanently removes access, revokes credentials and closes any organization you own. Completed disclosures cannot be recalled. Receipt and audit records remain until expiry. A closed account record remains until the demo ends.",
                  "पहुँच समाप्त होगी, प्रमाणपत्र रद्द होंगे और आपकी संस्था बंद होगी। पहले साझा जानकारी वापस नहीं ली जा सकती। रसीद और ऑडिट रिकॉर्ड समय सीमा तक और बंद खाते का रिकॉर्ड डेमो के अंत तक रहेगा।",
                )}
              </p>
              {button(actions.delete_account, "delete_account")}
            </details>
            {button(t("Sign out", "साइन आउट करें"), "logout")}
            {button(actions.logout_all, "logout_all")}
          </>
        )}
        {["email", "mobile", "recover", ...Object.keys(steps)].includes(stage) &&
          button(t("Cancel", "रद्द करें"), "cancel")}
        <div role="status">{busy ? t("Please wait…", "कृपया प्रतीक्षा करें…") : ""}</div>
      </article>
    </main>
  );
}
