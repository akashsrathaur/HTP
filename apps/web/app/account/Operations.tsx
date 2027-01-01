"use client";
import type { ReactNode } from "react";

export type Desk = {
  duty?: string;
  holds?: string[];
  queue?: { id: string; kind: string; state: string }[];
  pending?: { id: string; operation: string; target: string; mine: boolean }[];
  history?: { at: string; event: string; actor: string; target: string }[];
  provider?: Record<string, number>;
  denials?: number;
  issuerFailures?: number;
  reports?: { kind: string; state: string }[];
};
export function Operations({
  data,
  button,
  hi,
}: {
  data: Desk;
  button: (label: string, action: string, target?: string) => ReactNode;
  hi: boolean;
}) {
  const t = (a: string, b: string) => (hi ? b : a);
  const names: Record<string, string> = {
    dev_approve: t("Approve API request · No live access", "एपीआई मंजूरी · लाइव पहुँच नहीं"),
    dev_decline: t("Decline API request", "एपीआई अनुरोध अस्वीकार करें"),
    clear_device: t("Lift device hold", "डिवाइस प्रतिबंध हटाएँ"),
    freeze: t("Suspend", "निलंबित करें"),
    restore: t("Restore", "बहाल करें"),
    approve_org: t("Approve organization", "संस्था स्वीकार करें"),
    reject_org: t("Decline application", "आवेदन अस्वीकार करें"),
    pause_org: t("Suspend organization", "संस्था निलंबित करें"),
    resume_org: t("Restore organization", "संस्था बहाल करें"),
  };
  return (
    <>
      {data.duty === "risk" && (
        <>
          {Boolean(data.holds?.length) && (
            <>
              <h2>{t("Device holds", "प्रतिबंधित डिवाइस")}</h2>
              <p>
                {t(
                  "Confirm a false alarm independently. Clearing a hold still requires a fresh passkey sign-in.",
                  "गलत चेतावनी की स्वतंत्र पुष्टि करें। फिर भी पासकी से साइन इन करना होगा।",
                )}
              </p>
              {data.holds?.map((id) => (
                <div className="device" key={id}>
                  {id}
                  {!data.pending?.some((p) => p.target === id) &&
                    button(t("Request device review", "डिवाइस समीक्षा माँगें"), "clear_device", id)}
                </div>
              ))}
            </>
          )}
          <h2>{t("Security signals", "सुरक्षा संकेत")}</h2>
          <p>
            {t("Denied account requests in 10 minutes", "10 मिनट में अस्वीकृत अनुरोध")} · {data.denials}
          </p>
          {(data.denials ?? 0) >= 3 && (
            <strong role="status">{t("Repeated denials · Investigate", "बार-बार अस्वीकृति · जाँचें")}</strong>
          )}
          <h2>{t("Demo issuer · Credential status", "डेमो जारीकर्ता · स्थिति")}</h2>
          <p>
            {t("Failed checks in the last hour", "पिछले घंटे में विफल जाँच")} · {data.issuerFailures}
          </p>
          {Object.entries(data.provider ?? {}).map(([k, v]) => (
            <p key={k}>
              {k} · {v}
            </p>
          ))}
          {!Object.keys(data.provider ?? {}).length && (
            <p>{t("No credentials issued", "कोई प्रमाणपत्र नहीं")}</p>
          )}
          {button(t("Open incident", "घटना दर्ज करें"), "incident")}
        </>
      )}
      {data.pending && (
        <>
          <h2>{t("Second approval", "दूसरी मंजूरी")}</h2>
          <p>
            {t(
              "Requests expire in 10 minutes. Check the reference before signing.",
              "अनुरोध 10 मिनट में समाप्त होते हैं। संदर्भ जाँचें।",
            )}
          </p>
          {!data.pending.length && <p>{t("Nothing pending", "कुछ लंबित नहीं")}</p>}
          {data.pending.map((p) => (
            <div className="device" key={p.id}>
              <strong>{names[p.operation]}</strong> · {p.target}
              {p.mine ? (
                <p>{t("Awaiting another operator", "दूसरे अधिकारी की प्रतीक्षा")}</p>
              ) : (
                <>
                  {button(t("Approve change", "मंजूरी दें"), "accept_change", p.id)}
                  {button(t("Reject change", "अस्वीकार करें"), "deny_change", p.id)}
                </>
              )}
            </div>
          ))}
        </>
      )}
      {data.queue && (
        <>
          <h2>{t("Case queue", "मामले")}</h2>
          {!data.queue.length && <p>{t("No open cases", "कोई खुला मामला नहीं")}</p>}
          {data.queue.map((c) => (
            <div key={c.id} className="device">
              <strong>
                {c.kind} · {c.state}
              </strong>
              <br />
              {c.id}
              {c.state === "open" && button(t("Start review", "समीक्षा शुरू करें"), "start_case", c.id)}
              {c.state === "working" &&
                !data.pending?.some((p) => p.target === c.id) &&
                button(t("Resolve case", "मामला सुलझाएँ"), "resolve_case", c.id)}
              {["fraud", "credential"].includes(c.kind) &&
                c.state !== "open" &&
                !data.pending?.some((p) => p.target === c.id) &&
                (c.state === "held"
                  ? button(t("Request restoration", "बहाली का अनुरोध"), "restore", c.id)
                  : button(t("Request suspension", "निलंबन का अनुरोध"), "freeze", c.id))}
            </div>
          ))}
        </>
      )}
      {data.history && (
        <>
          <h2>{t("Security events · Latest 50", "सुरक्षा घटनाएँ · नवीनतम 50")}</h2>
          {data.history.map((e) => (
            <div className="device" key={e.at + e.event + e.actor + e.target}>
              <strong>{e.event.replaceAll("_", " ")}</strong>
              <br />
              {new Date(e.at).toLocaleString()}
              <br />
              {e.actor} → {e.target || "—"}
            </div>
          ))}
        </>
      )}
    </>
  );
}
