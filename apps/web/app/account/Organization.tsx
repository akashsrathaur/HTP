"use client";
import { useState } from "react";
import { claimLabel } from "../../../../packages/journey/consent";

type Profile = { name: string; profile: string; choices: string[]; category: string };
type Panel = Partial<Profile> & {
  mode: string;
  status: string;
  active: boolean;
  developer?: { active: boolean; review: string; used: number };
  address?: string;
  profiles?: Profile[];
  inbox?: (Profile & { id: string })[];
  reviews?: (Profile & {
    id: string;
    status: string;
    matched: boolean;
    verified: boolean;
    production?: string;
  })[];
  staff?: { id: string; role: string; active: boolean }[];
  sent?: string[];
};
export function Organization({
  hi,
  load,
  confirm,
  refresh,
}: {
  hi: boolean;
  load: () => Promise<unknown>;
  confirm: (action: string, target: string) => Promise<string | undefined>;
  refresh: () => void;
}) {
  const t = (en: string, hindi: string) => (hi ? hindi : en);
  const [data, set] = useState<Panel>();
  const [busy, lock] = useState(false);
  const [error, fail] = useState(false);
  const [secret, show] = useState<string>();
  const [code, input] = useState("");
  const labels: Record<string, string> = {
    venue: t("Event venue", "कार्यक्रम स्थल"),
    delivery: t("Delivery service", "डिलीवरी सेवा"),
    compliance: t("Sandbox reviewer", "डेमो समीक्षक"),
    owner: t("Owner", "मालिक"),
    scanner: t("Scan only", "केवल स्कैन"),
    records: t("Own receipts only", "केवल अपनी रसीदें"),
    verifier: t("Scan and own receipts", "स्कैन और अपनी रसीदें"),
    approved: t("Approved", "स्वीकृत"),
    pending: t("Under review", "समीक्षा जारी"),
    suspended: t("Suspended", "निलंबित"),
    closed: t("Declined", "अस्वीकृत"),
  };
  async function run(action = "", target = "") {
    if (busy) return;
    lock(true);
    fail(false);
    try {
      show(undefined);
      if (action) show(await confirm(action, target));
      input("");
      set((await load()) as Panel);
      if (action === "join_staff") refresh();
    } catch {
      show(undefined);
      fail(true);
      set(undefined);
      input("");
    } finally {
      lock(false);
    }
  }
  const button = (text: string, action = "", target = "") => (
    <button type="button" disabled={busy} onClick={() => void run(action, target)}>
      {text}
    </button>
  );
  const profile = (p: Partial<Profile>) => (
    <>
      <strong>{p.name}</strong> · {labels[p.category ?? ""]}
      <p>{p.choices?.map((k) => claimLabel(k, hi)).join(" · ")}</p>
    </>
  );
  return (
    <section aria-label={t("Organization portal", "संस्था पोर्टल")}>
      {button(data ? t("Refresh organization", "संस्था फिर देखें") : t("Organization portal", "संस्था पोर्टल"))}
      {busy && <p role="status">{t("Please wait…", "प्रतीक्षा करें…")}</p>}
      {error && (
        <p role="alert">
          {t(
            "Action unavailable. Refresh and check your access or code.",
            "कार्रवाई उपलब्ध नहीं। अनुमति या कोड जाँचें।",
          )}
        </p>
      )}
      {data && (
        <>
          <h2>{t("Organization portal", "संस्था पोर्टल")}</h2>
          <p>
            {t(
              "Fictional organizations only. Confirm changes with your passkey.",
              "केवल काल्पनिक संस्थाएँ। बदलाव पासकी से पुष्टि करें।",
            )}
          </p>
          {data.mode === "start" && (
            <>
              <h3>{t("Join a team", "टीम में शामिल हों")}</h3>
              {data.inbox?.map((p) => (
                <div className="device" key={p.id}>
                  {profile(p)}
                  <p>{t("Scan only · Invitation valid for one hour", "केवल स्कैन · आमंत्रण एक घंटे के लिए")}</p>
                  {button(t("Accept invitation", "आमंत्रण स्वीकार करें"), "join_staff", p.id)}
                  {button(t("Decline invitation", "आमंत्रण अस्वीकार करें"), "decline_invite", p.id)}
                </div>
              ))}
              <p>
                {t(
                  "Give your code to your demo organization owner. It expires in 10 minutes and can be used once.",
                  "डेमो संस्था के मालिक को कोड दें। यह 10 मिनट तक एक बार उपयोग के लिए है।",
                )}
              </p>
              {data.address && <code>{data.address}</code>}
              {button(t("Create staff code", "कर्मचारी कोड बनाएँ"), "staff_code")}
              <h3>{t("Apply as an owner", "मालिक के रूप में आवेदन")}</h3>
              {data.profiles?.map((p) => (
                <div key={p.profile} className="device">
                  {profile(p)}
                  {button(t("Apply for ", "आवेदन करें · ") + p.name, "apply_org", p.profile)}
                </div>
              ))}
            </>
          )}
          {data.mode === "review" && (
            <>
              <h3>{t("Business review", "व्यावसायिक समीक्षा")}</h3>
              {!data.reviews?.length && <p>{t("No open applications", "कोई खुला आवेदन नहीं")}</p>}
              {data.reviews?.map((p) => (
                <div key={p.id} className="device">
                  {profile(p)}
                  <p>
                    {labels[p.status]} · {p.id}
                  </p>
                  {p.status === "approved" && p.production === "pending" && (
                    <>
                      <p>{t("Production access requested · Review only", "उत्पादन अनुरोध · केवल समीक्षा")}</p>
                      {button(t("Recommend API approval", "एपीआई मंजूरी सुझाएँ"), "dev_approve", p.id)}
                      {button(t("Recommend API rejection", "एपीआई अस्वीकृति सुझाएँ"), "dev_decline", p.id)}
                    </>
                  )}
                  {p.status === "pending" ? (
                    <>
                      <p>
                        {p.verified
                          ? t("Registry checked", "रजिस्ट्री जाँची गई")
                          : t(
                              "Review this fictional registry listing and confirm the applicant is the owner.",
                              "डेमो रजिस्ट्री और आवेदक की स्वामित्व भूमिका जाँचें।",
                            )}
                      </p>
                      {p.matched &&
                        (p.verified
                          ? button(t("Approve organization", "संस्था स्वीकार करें"), "approve_org", p.id)
                          : button(t("Check registry", "रजिस्ट्री जाँचें"), "verify_org", p.id))}
                      {button(t("Decline application", "आवेदन अस्वीकार करें"), "reject_org", p.id)}
                    </>
                  ) : p.status === "approved" ? (
                    button(t("Suspend organization", "संस्था निलंबित करें"), "pause_org", p.id)
                  ) : (
                    button(t("Restore organization", "संस्था फिर सक्रिय करें"), "resume_org", p.id)
                  )}
                </div>
              ))}
            </>
          )}
          {data.name && (
            <div className="device">
              {profile(data)}
              <p>
                {labels[data.mode]} · {labels[data.status]}
              </p>
              {!data.active && <strong>{t("Staff access suspended", "कर्मचारी अनुमति निलंबित")}</strong>}
            </div>
          )}
          {data.mode === "owner" && data.active && data.status === "approved" && (
            <>
              <details>
                <summary>{t("Developer access", "डेवलपर पहुँच")}</summary>
                <p>
                  {t(
                    "Local sandbox only. Protect your key. Approval does not enable live access.",
                    "केवल स्थानीय परीक्षण। कुंजी सुरक्षित रखें। मंजूरी से लाइव पहुँच नहीं मिलती।",
                  )}
                </p>
                {!data.developer ? (
                  button(t("Register developer", "डेवलपर पंजीकरण"), "dev_enroll")
                ) : (
                  <>
                    <p>
                      {t("Requests", "अनुरोध")} · {data.developer.used} / 100
                    </p>
                    <p>
                      {t("Production review", "उत्पादन समीक्षा")} · {data.developer.review}
                    </p>
                    {button(
                      data.developer.active
                        ? t("Rotate sandbox key", "कुंजी बदलें")
                        : t("Create sandbox key", "कुंजी बनाएँ"),
                      "dev_rotate",
                    )}
                    {secret && (
                      <>
                        <label>
                          {t("One-time sandbox key", "एक बार दिखाई जाने वाली कुंजी")}
                          <input
                            readOnly
                            type="password"
                            autoComplete="off"
                            value={secret}
                            onFocus={(e) => e.currentTarget.select()}
                          />
                        </label>
                        <button
                          type="button"
                          onClick={async () => {
                            try {
                              await navigator.clipboard.writeText(secret);
                              show(undefined);
                            } catch {
                              fail(true);
                            }
                          }}
                        >
                          {t("Copy and hide", "कॉपी करके छिपाएँ")}
                        </button>
                      </>
                    )}
                    {data.developer.active && button(t("Revoke sandbox key", "कुंजी रद्द करें"), "dev_revoke")}
                    {["none", "declined"].includes(data.developer.review) &&
                      button(t("Request production review", "उत्पादन समीक्षा माँगें"), "dev_request")}
                  </>
                )}
              </details>
              <label>
                {t("Staff code", "कर्मचारी कोड")}
                <input
                  maxLength={36}
                  autoComplete="off"
                  value={code}
                  onChange={(e) => input(e.target.value.trim())}
                />
              </label>
              {button(t("Invite staff", "आमंत्रण भेजें"), "invite_staff", code)}
              {data.sent?.map((id) => (
                <div className="device" key={id}>
                  {t("Invitation pending", "आमंत्रण लंबित")} · {id}
                  {button(t("Cancel invitation", "आमंत्रण रद्द करें"), "cancel_invite", id)}
                </div>
              ))}
              {data.staff?.map((s, i) => (
                <div key={s.id} className="device">
                  <strong>
                    {t("Staff", "कर्मचारी")} {i + 1} · {labels[s.role]}
                  </strong>
                  <p>{s.id}</p>
                  {s.active ? (
                    <>
                      {["scanner", "records", "verifier"]
                        .filter((role) => role !== s.role)
                        .map((role) => (
                          <div key={role}>{button(labels[role], "role_" + role, s.id)}</div>
                        ))}
                      {button(t("Suspend employee", "कर्मचारी निलंबित करें"), "pause_staff", s.id)}
                    </>
                  ) : (
                    button(t("Restore employee", "कर्मचारी फिर सक्रिय करें"), "resume_staff", s.id)
                  )}
                </div>
              ))}
            </>
          )}
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              show(undefined);
              set(undefined);
              input("");
            }}
          >
            {t("Close portal", "पोर्टल बंद करें")}
          </button>
        </>
      )}
    </section>
  );
}
