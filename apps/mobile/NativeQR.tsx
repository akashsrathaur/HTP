import qr from "qrcode-generator";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Pressable, Text, useWindowDimensions, View } from "react-native";
import { details, type Scope } from "../../packages/journey/consent";
import { notify } from "./Security";

export function SymbolView({ value }: { value: string }) {
  const { width } = useWindowDimensions();
  return useMemo(() => {
    const code = qr(0, "M");
    code.addData(value, "Byte");
    code.make();
    const n = code.getModuleCount();
    const unit = Math.max(1, Math.floor(Math.min(300, width - 52) / (n + 8)));
    const size = (n + 8) * unit;
    const stripes = [];
    for (let y = 0; y < n; y++) {
      let x = 0;
      while (x < n) {
        if (!code.isDark(y, x)) {
          x++;
          continue;
        }
        const start = x;
        while (x < n && code.isDark(y, x)) x++;
        stripes.push(
          <View
            key={y * n + start}
            style={{
              position: "absolute",
              top: (y + 4) * unit,
              left: (start + 4) * unit,
              height: unit,
              width: (x - start) * unit,
              backgroundColor: "black",
            }}
          />,
        );
      }
    }
    return (
      <View style={{ alignSelf: "center", width: size, height: size, backgroundColor: "white" }}>
        {stripes}
      </View>
    );
  }, [value, width]);
}
type State = Partial<Scope> & {
  state: string;
  id: string;
  reference?: string;
  remaining: number;
  receipt?: string;
  organization?: string;
};
export function NativeQR({
  token,
  credential,
  hi,
  color,
  exit,
}: {
  token: string;
  credential: string;
  hi: boolean;
  color: string;
  exit: () => void;
}) {
  const [result, set] = useState<State>();
  const [error, fail] = useState(false);
  const [seconds, count] = useState(0);
  const pending = useRef<{ action: string; ctrl: AbortController } | null>(null);
  const t = (a: string, b: string) => (hi ? b : a);
  const run = useCallback(
    async (action: string, target: string) => {
      if (pending.current) {
        if (action === "qr_status" || pending.current.action !== "qr_status") return;
        pending.current.ctrl.abort();
      }
      const ctrl = new AbortController();
      pending.current = { action, ctrl };
      const timer = setTimeout(() => ctrl.abort(), 4500);
      try {
        const res = await fetch("http://127.0.0.1:8124/api/v1/mobile", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "omit",
          redirect: "error",
          signal: ctrl.signal,
          body: JSON.stringify({ action, target, key: token }),
        });
        if (!res.ok) throw Error();
        const data: State = await res.json();
        if (pending.current?.ctrl !== ctrl) return;
        set((old) => ({
          ...data,
          reference: data.state === "generated" ? (data.reference ?? old?.reference) : undefined,
        }));
        count(Math.ceil(data.remaining / 1000));
        fail(false);
      } catch {
        if (pending.current?.ctrl === ctrl) fail(true);
      } finally {
        clearTimeout(timer);
        if (pending.current?.ctrl === ctrl) pending.current = null;
      }
    },
    [token],
  );
  useEffect(() => {
    void run("qr_issue", credential);
  }, [run, credential]);
  const id = result?.id;
  const notified = useRef("");
  useEffect(() => {
    if (result?.state === "pending" && result.id !== notified.current) {
      notified.current = result.id;
      void notify().catch(() => undefined);
    }
  }, [result]);
  const active = result && ["generated", "pending", "approved"].includes(result.state);
  useEffect(() => {
    if (!id || !active) return;
    const timer = setInterval(() => void run("qr_status", id), 1500);
    const clock = setInterval(() => count((s) => Math.max(0, s - 1)), 1000);
    return () => {
      clearInterval(timer);
      clearInterval(clock);
    };
  }, [id, active, run]);
  const states: Record<string, string> = {
    generated: t("Ready to scan", "स्कैन के लिए तैयार"),
    pending: t("Awaiting consent", "अनुमति की प्रतीक्षा"),
    approved: t("Approved", "स्वीकृत"),
    consumed: t("Completed", "पूर्ण"),
    rejected: t("Declined", "अस्वीकृत"),
    expired: t("Expired", "समय समाप्त"),
    cancelled: t("Cancelled", "रद्द किया गया"),
    revoked: t("Revoked", "रद्द"),
  };
  const button = (label: string, click: () => void) => (
    <Pressable
      accessibilityRole="button"
      onPress={click}
      style={{ padding: 15, borderWidth: 1, borderColor: color, borderRadius: 12 }}
    >
      <Text style={{ color, fontWeight: "700" }}>{label}</Text>
    </Pressable>
  );
  return (
    <>
      {error && (
        <Text accessibilityRole="alert" style={{ color }}>
          {t("Connection lost. Check the request in your browser.", "कनेक्शन टूटा। ब्राउज़र में अनुरोध जाँचें।")}
        </Text>
      )}
      {result && (
        <>
          <Text accessibilityLiveRegion="polite" style={{ color, fontSize: 18 }}>
            {states[result.state]}
          </Text>
          {active && (
            <Text style={{ color }}>
              {seconds} {t("seconds remaining", "सेकंड शेष")}
            </Text>
          )}
          {result.reference && !error && seconds > 0 && <SymbolView value={result.reference} />}
          {result.organization && (
            <Text style={{ color }}>
              {details(result, hi)}
              {"\n"}
              {result.organization}
            </Text>
          )}
          {result.state === "pending" && (
            <>
              <Text style={{ color }}>
                {t(
                  "Choose Review linked request in your browser to confirm with a passkey.",
                  "पासकी से पुष्टि के लिए ब्राउज़र में लिंक किया अनुरोध देखें।",
                )}
              </Text>
              {button(t("Decline request", "अस्वीकार करें"), () => void run("qr_reject", result.id))}
            </>
          )}
          {result.state === "generated" &&
            button(t("Replace QR", "नया क्यूआर"), () => void run("qr_refresh", result.id))}
          {active &&
            button(
              t("Cancel QR", "क्यूआर रद्द करें"),
              () => void run(result.state === "approved" ? "qr_revoke" : "qr_cancel", result.id),
            )}
          {result.receipt && (
            <Text style={{ color }}>
              {t("Receipt", "रसीद")} · {result.receipt}
            </Text>
          )}
        </>
      )}
      {((!!result && !active) || error) && button(t("Back to wallet", "वॉलेट पर लौटें"), exit)}
    </>
  );
}
