"use client";
import jsQR from "jsqr";
import { QRCodeCanvas } from "qrcode.react";
import { useCallback, useEffect, useRef, useState } from "react";
import { claimLabel, details, purposes, type Scope } from "../../../../packages/journey/consent";

type Entry = Scope & {
  withdraw: string | null;
  organization: string;
  decided: string;
  approved: boolean;
  state: string;
  receipt: string | null;
};
type RecordEntry = Scope & { completed: string; receipt: string };
type Result = Partial<Scope> & {
  canRead?: boolean;
  records?: RecordEntry[];
  choices?: string[];
  purposes?: Record<string, string>;
  resultMs?: number;
  history?: Entry[];
  claim?: Record<string, string | boolean>;
  id: string;
  state: string;
  remaining: number;
  request?: string;
  organization?: string;
  reference?: string;
  receipt?: string;
  scanner?: boolean;
};
async function call(action: string, data: Record<string, string> = {}): Promise<Result> {
  const response = await fetch("http://localhost:8124/api/v1/qr", {
    method: "POST",
    credentials: "include",
    cache: "no-store",
    redirect: "error",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action, ...data }),
    signal: AbortSignal.timeout(4500),
  });
  if (!response.ok) throw Error(response.status === 403 ? "denied" : "offline");
  return response.json();
}
function Camera({
  accept,
  stop,
  hi,
}: {
  accept: (code: string) => void;
  stop: (error: boolean) => void;
  hi: boolean;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const callbacks = useRef({ accept, stop });
  callbacks.current = { accept, stop };
  useEffect(() => {
    let closed = false,
      media: MediaStream | undefined,
      timer = 0;
    function close() {
      closed = true;
      window.clearTimeout(timer);
      for (const track of media?.getTracks() ?? []) track.stop();
    }
    function cancel() {
      close();
      callbacks.current.stop(true);
    }
    const canvas = document.createElement("canvas");
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    let attempt = 0;
    const read = () => {
      if (closed) return;
      try {
        const v = video.current;
        if (v && ctx && v.videoWidth && v.readyState >= 2) {
          // Vary sampling to avoid aliasing at fixed module boundaries.
          const size = Math.min([640, 480, 800, 360][attempt++ % 4], v.videoWidth);
          canvas.width = size;
          canvas.height = Math.round((size * v.videoHeight) / v.videoWidth);
          ctx.drawImage(v, 0, 0, size, canvas.height);
          const qr = jsQR(ctx.getImageData(0, 0, size, canvas.height).data, size, canvas.height);
          if (qr) {
            close();
            if (/^[A-Za-z0-9_-]{43}$/.test(qr.data)) callbacks.current.accept(qr.data);
            else callbacks.current.stop(true);
            return;
          }
        }
        timer = window.setTimeout(read, 200);
      } catch {
        cancel();
      }
    };
    async function start() {
      try {
        media = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: "environment" } },
          audio: false,
        });
        if (closed || !video.current) {
          close();
          return;
        }
        video.current.srcObject = media;
        await video.current.play();
        read();
      } catch {
        if (!closed) cancel();
      }
    }
    void start();
    document.addEventListener("visibilitychange", cancel);
    return () => {
      document.removeEventListener("visibilitychange", cancel);
      close();
    };
  }, []);
  return (
    <>
      <video ref={video} muted playsInline style={{ width: "100%", borderRadius: 12 }} />
      <button type="button" onClick={() => stop(false)}>
        {hi ? "कैमरा बंद करें" : "Stop camera"}
      </button>
    </>
  );
}

export function Exchange({
  hi,
  cards,
  approve,
  scannerLink,
}: {
  hi: boolean;
  cards: { kind: string; id: string; status: string }[];
  scannerLink: () => void;
  approve: (request: string) => Promise<void>;
}) {
  const t = (en: string, hindi: string) => (hi ? hindi : en);
  const [entries, history] = useState<Entry[]>();
  const [purposeKeys, setPurposeKeys] = useState<Record<string, string>>({});
  const [choices, options] = useState<string[]>([]);
  const [choice, pick] = useState("");
  const [canRead, permitRead] = useState(false);
  const [records, list] = useState<RecordEntry[]>();
  const [scanner, allow] = useState(false);
  const [camera, open] = useState(false);
  const [remote, watch] = useState(false);
  const [item, set] = useState<Result>();
  const [busy, lock] = useState(false);
  const [error, fail] = useState(false);
  const [seconds, count] = useState(0);
  const retry = useRef("");
  const generation = useRef(0);
  const deadline = useRef(0);
  const live = item && ["generated", "pending", "approved"].includes(item.state);
  const id = item?.id;
  useEffect(() => {
    call("access")
      .then((r) => {
        allow(!!r.scanner);
        permitRead(!!r.canRead);
        setPurposeKeys(r.purposes ?? {});
        options(r.choices ?? []);
        pick(r.choices?.[0] ?? "");
      })
      .catch(() => fail(true));
  }, []);
  useEffect(() => {
    if (!item?.resultMs) return;
    const timer = setTimeout(
      () => set((current) => (current ? { ...current, claim: undefined, resultMs: undefined } : current)),
      item.resultMs,
    );
    return () => clearTimeout(timer);
  }, [item?.resultMs]);
  const show = useCallback((r: Result) => {
    deadline.current = performance.now() + r.remaining;
    count(Math.ceil(r.remaining / 1000));
    set((old) => ({
      ...r,
      reference: r.state === "generated" ? (r.reference ?? old?.reference) : undefined,
    }));
    fail(false);
  }, []);
  useEffect(() => {
    if (!id || !live || busy) return;
    const version = generation.current;
    let cancelled = false,
      polling = false;
    const clock = setInterval(
      () => count(Math.max(0, Math.ceil((deadline.current - performance.now()) / 1000))),
      250,
    );
    const timer = setInterval(async () => {
      if (polling) return;
      polling = true;
      try {
        const r = await call(remote ? "watch" : "status", { target: id });
        if (!cancelled && version === generation.current) show(r);
      } catch (e) {
        if (!cancelled && version === generation.current) {
          fail(true);
          if (e instanceof Error && e.message === "denied") set(undefined);
        }
      } finally {
        polling = false;
      }
    }, 1200);
    return () => {
      cancelled = true;
      clearInterval(clock);
      clearInterval(timer);
    };
  }, [id, live, busy, remote, show]);
  async function act(action: string, target = id, reference = "") {
    if (busy) return;
    generation.current++;
    lock(true);
    open(false);
    fail(false);
    try {
      history(undefined);
      list(undefined);
      if (action === "staff_history") {
        list((await call(action)).records);
        return;
      }
      if (action === "history" || action === "withdraw") {
        history((await call(action, target ? { target } : {})).history);
        return;
      }
      if (action === "approve" && item?.request) {
        await approve(item.request);
        action = "status";
      }
      const r = await call(action, {
        ...(target ? { target } : {}),
        ...(reference ? { reference, claim: choice } : {}),
        ...(action === "consume" ? { retry: retry.current } : {}),
      });
      if (action === "scan") {
        watch(true);
        retry.current = crypto.randomUUID();
      }
      if (action === "issue") watch(false);
      show(r);
    } catch {
      fail(true);
    } finally {
      lock(false);
    }
  }
  const states: Record<string, string> = {
    generated: t("Ready to scan", "स्कैन के लिए तैयार"),
    pending: t("Awaiting consent", "अनुमति की प्रतीक्षा"),
    approved: t("Approved", "स्वीकृत"),
    consumed: t("Completed", "पूर्ण"),
    expired: t("Expired", "समय समाप्त"),
    revoked: t("Revoked", "रद्द"),
    cancelled: t("Cancelled", "रद्द किया गया"),
    rejected: t("Declined", "अस्वीकृत"),
  };
  const button = (label: string, click: () => void) => (
    <button key={label} type="button" disabled={busy} onClick={click}>
      {label}
    </button>
  );
  return (
    <section aria-label={t("Disposable QR", "एक बार का क्यूआर")}>
      <h2>{t("Disposable QR", "एक बार का क्यूआर")}</h2>
      {error && (
        <p role="alert">
          {t(
            "Unable to confirm. Check access or connection and retry.",
            "पुष्टि नहीं हुई। अनुमति या कनेक्शन जाँचें और फिर प्रयास करें।",
          )}
        </p>
      )}
      {!item && !camera && (
        <>
          <p>
            {t("Synthetic only. Scanning alone shares nothing.", "केवल डेमो। स्कैन करने से जानकारी साझा नहीं होती।")}
          </p>
          {cards
            .filter((c) => c.status === "verified")
            .map((c) =>
              button(
                t("Show QR", "क्यूआर दिखाएँ") + " · " + c.kind.replaceAll("_", " "),
                () => void act("issue", c.id),
              ),
            )}
          {button(t("Review linked request", "लिंक किया अनुरोध देखें"), () => void act("resume"))}
          {button(t("Consent history", "अनुमति इतिहास"), () =>
            entries ? history(undefined) : void act("history"),
          )}
          {entries && (
            <div>
              <h2>{t("Recent decisions", "हाल के निर्णय")}</h2>
              <p>
                {t(
                  "Last 20 decisions. Each approval covers one request. Withdrawal before completion prevents sharing. It cannot erase a completed disclosure.",
                  "अंतिम 20 निर्णय। अनुमति एक अनुरोध के लिए है। पूरा होने से पहले अनुमति वापस लेने से साझाकरण रुकता है। पहले साझा की गई जानकारी नहीं मिटती।",
                )}
              </p>
              {!entries.length && <p>{t("No decisions yet", "अभी कोई निर्णय नहीं")}</p>}
              {entries.map((e) => (
                <div className="device" key={e.organization + e.decided}>
                  <strong>
                    {e.approved ? t("You approved", "आपने अनुमति दी") : t("You declined", "आपने मना किया")}
                  </strong>{" "}
                  · {states[e.state]}
                  <p style={{ whiteSpace: "pre-line" }}>{details(e, hi)}</p>
                  <time dateTime={e.decided}>
                    {new Date(e.decided).toLocaleString(hi ? "hi-IN" : "en-IN")}
                  </time>
                  {e.withdraw &&
                    button(
                      t("Withdraw approval", "अनुमति वापस लें"),
                      () => void act("withdraw", e.withdraw ?? undefined),
                    )}
                  {e.receipt && (
                    <p>
                      {t("Wallet receipt", "वॉलेट रसीद")} · {e.receipt}
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}
          {canRead &&
            button(t("My verifier receipts", "मेरी सत्यापन रसीदें"), () =>
              records ? list(undefined) : void act("staff_history"),
            )}
          {records && (
            <div>
              <h2>{t("My completed checks", "मेरे पूरे हुए सत्यापन")}</h2>
              <p>
                {t(
                  "Your last 20 completed checks. Results are excluded.",
                  "आपके अंतिम 20 पूरे हुए सत्यापन। परिणाम शामिल नहीं हैं।",
                )}
              </p>
              {!records.length && <p>{t("No completed checks", "कोई सत्यापन पूरा नहीं हुआ")}</p>}
              {records.map((r) => (
                <div className="device" key={r.receipt}>
                  <strong>
                    {r.name} · {claimLabel(r.requested, hi)}
                  </strong>
                  <p>{new Date(r.completed).toLocaleString(hi ? "hi-IN" : "en-IN")}</p>
                  <p>
                    {t("Verifier receipt", "सत्यापन रसीद")} · {r.receipt}
                  </p>
                  <small>
                    {t("Expires", "समाप्ति")} · {new Date(r.deleteAt).toLocaleString(hi ? "hi-IN" : "en-IN")}
                  </small>
                </div>
              ))}
            </div>
          )}
          {scanner && (
            <label>
              {t("Purpose and requested claim", "उद्देश्य और अनुरोधित जानकारी")}
              <select
                style={{ width: "100%", padding: 12, font: "inherit" }}
                value={choice}
                onChange={(e) => pick(e.target.value)}
              >
                {choices.map((key) => (
                  <option key={key} value={key}>
                    {purposes[purposeKeys[key] ?? ""]?.[hi ? 1 : 0]} · {claimLabel(key, hi)}
                  </option>
                ))}
              </select>
            </label>
          )}
          {scanner && button(t("Link mobile scanner", "मोबाइल स्कैनर जोड़ें"), scannerLink)}
          {scanner && button(t("Scan with camera", "कैमरे से स्कैन करें"), () => open(true))}
        </>
      )}
      {camera && (
        <Camera
          hi={hi}
          accept={(code) => void act("scan", undefined, code)}
          stop={(problem) => {
            open(false);
            fail(problem);
          }}
        />
      )}
      {item && (
        <div className="device">
          <strong role="status">{states[item.state]}</strong>
          {live && (
            <p>
              {seconds} {t("seconds remaining", "सेकंड शेष")}
            </p>
          )}
          {item.reference && seconds > 0 && !error && (
            <QRCodeCanvas
              value={item.reference}
              marginSize={4}
              level="M"
              size={300}
              title={t("Single-use demo QR", "एक बार का डेमो क्यूआर")}
              style={{ width: "100%", height: "auto", maxWidth: 300, display: "block", margin: "auto" }}
            />
          )}
          {item.organization && (
            <>
              <p style={{ whiteSpace: "pre-line" }}>{details(item, hi)}</p>
              <small>
                {t("Approved demo organization", "स्वीकृत डेमो संस्था")} · {item.organization}
              </small>
            </>
          )}
          {!remote && item.state === "pending" && (
            <>
              {button(t("Approve with passkey", "पासकी से अनुमति दें"), () => void act("approve"))}
              {button(t("Decline request", "अनुरोध अस्वीकार करें"), () => void act("reject"))}
            </>
          )}
          {!remote &&
            item.state === "generated" &&
            button(t("Replace QR", "नया क्यूआर"), () => void act("refresh"))}
          {!remote &&
            live &&
            button(
              item.state === "approved"
                ? t("Revoke approval", "अनुमति वापस लें")
                : t("Cancel QR", "क्यूआर रद्द करें"),
              () => void act(item.state === "approved" ? "revoke" : "cancel"),
            )}
          {remote &&
            item.state === "approved" &&
            button(t("Complete verification", "सत्यापन पूरा करें"), () => void act("consume"))}
          {item.claim &&
            item.requested &&
            item.requested !== "synthetic_credential_valid" &&
            Object.hasOwn(item.claim, item.requested) && (
              <p>
                {t("Synthetic result", "डेमो परिणाम")} ·{" "}
                {typeof item.claim[item.requested] === "boolean"
                  ? item.claim[item.requested]
                    ? t("Yes", "हाँ")
                    : t("No", "नहीं")
                  : item.claim[item.requested]}
              </p>
            )}
          {item.claim?.synthetic_credential_valid && (
            <p>{t("Synthetic credential was valid at completion", "सत्यापन के समय डेमो प्रमाणपत्र वैध था")}</p>
          )}
          {item.receipt && (
            <p>
              {t("Receipt", "रसीद")} · {item.receipt}
            </p>
          )}
          {!live &&
            button(t("Close transaction", "लेनदेन बंद करें"), () => {
              set(undefined);
              watch(false);
            })}
        </div>
      )}
    </section>
  );
}
