import { CameraView, useCameraPermissions } from "expo-camera";
import { useEffect, useRef, useState } from "react";
import { Pressable, Text, View } from "react-native";
import { claimLabel, purposes } from "../../packages/journey/consent";

export type Access = { choices: string[]; purposes: Record<string, string> };
type Check = {
  id: string;
  state: string;
  receipt?: string;
  claim?: Record<string, boolean | string>;
  resultMs?: number;
};
export function StaffCamera({
  permissionPrompt,
  hi,
  access,
  token,
  close,
  color,
}: {
  permissionPrompt: (ask: () => Promise<{ granted: boolean }>) => Promise<boolean>;
  hi: boolean;
  access: Access;
  token: string;
  close: () => void;
  color: string;
}) {
  const t = (a: string, b: string) => (hi ? b : a);
  const [permission, ask] = useCameraPermissions();
  const [ready, started] = useState(false);
  const [choice, pick] = useState("");
  const [check, set] = useState<Check>();
  const [error, fail] = useState("");
  const [busy, lock] = useState(false);
  const pending = useRef<AbortController | null>(null);
  const captured = useRef(false);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      pending.current?.abort();
    };
  }, []);
  async function run(action: string, target: string, proof = "") {
    if (pending.current || !mounted.current) return;
    const ctrl = new AbortController();
    pending.current = ctrl;
    const timeout = setTimeout(() => ctrl.abort(), 10000);
    lock(true);
    try {
      const r = await fetch("http://127.0.0.1:8124/api/v1/mobile", {
        method: "POST",
        credentials: "omit",
        redirect: "error",
        headers: { "Content-Type": "application/json" },
        signal: ctrl.signal,
        body: JSON.stringify({ action, target, key: token, proof }),
      });
      if (!r.ok) throw Error();
      const data: Check = await r.json();
      if (mounted.current) set(data);
    } catch {
      set(undefined);
      fail(t("Check unavailable. Close and link again.", "जाँच उपलब्ध नहीं है। बंद करके फिर जोड़ें।"));
    } finally {
      clearTimeout(timeout);
      pending.current = null;
      lock(false);
    }
  }
  const watch = check?.state === "pending" ? check.id : "";
  const poll = useRef(run);
  poll.current = run;
  useEffect(() => {
    if (!watch) return;
    const timer = setInterval(() => void poll.current("watch", watch), 1800);
    return () => clearInterval(timer);
  }, [watch]);
  useEffect(() => {
    if (!check?.claim) return;
    const timer = setTimeout(
      () => set({ ...check, claim: undefined }),
      Math.max(0, (check.resultMs ?? 0) - 1000),
    );
    return () => clearTimeout(timer);
  }, [check]);
  const button = (label: string, onPress: () => void) => (
    <Pressable
      key={label}
      accessibilityRole="button"
      onPress={onPress}
      style={{ borderWidth: 1, borderColor: color, borderRadius: 12, padding: 16 }}
    >
      <Text style={{ color, fontWeight: "700" }}>{label}</Text>
    </Pressable>
  );
  async function start(key: string) {
    try {
      const ok = permission?.granted || (await permissionPrompt(ask));
      if (!ok) throw Error();
      if (mounted.current) pick(key);
    } catch {
      fail(t("Allow camera access in Settings to scan.", "स्कैन करने के लिए सेटिंग में कैमरे की अनुमति दें।"));
    }
  }
  const states: Record<string, string> = {
    pending: t("Waiting for consent", "अनुमति की प्रतीक्षा"),
    approved: t("Approved", "स्वीकृत"),
    consumed: t("Completed", "पूरा हुआ"),
    declined: t("Declined", "अस्वीकृत"),
    expired: t("Expired", "समय समाप्त"),
    revoked: t("Withdrawn", "वापस लिया"),
  };
  return (
    <View style={{ gap: 14 }}>
      <Text accessibilityRole="header" style={{ color, fontSize: 21, fontWeight: "700" }}>
        {t("Staff scanner", "कर्मचारी स्कैनर")}
      </Text>
      {error ? (
        <Text style={{ color }} accessibilityRole="alert">
          {error}
        </Text>
      ) : !choice ? (
        <>
          <Text style={{ color }}>
            {t("Choose a purpose to open the camera.", "कैमरा खोलने के लिए उद्देश्य चुनें।")}
          </Text>
          {access.choices.map((k) =>
            button(
              [purposes[access.purposes[k]]?.[hi ? 1 : 0], claimLabel(k, hi)].join(" · "),
              () => void start(k),
            ),
          )}
        </>
      ) : (
        <>
          <Text style={{ color }}>{claimLabel(choice, hi)}</Text>
          {check ? (
            <>
              <Text accessibilityLiveRegion="polite" style={{ color }}>
                {states[check.state] ?? t("Closed", "बंद")}
              </Text>
              {check.state === "approved" &&
                !busy &&
                button(
                  t("Complete verification", "सत्यापन पूरा करें"),
                  () => void run("consume", check.id, check.id),
                )}
              {check.claim && (
                <Text style={{ color }}>
                  {typeof check.claim[choice] === "boolean"
                    ? check.claim[choice]
                      ? t("Yes", "हाँ")
                      : t("No", "नहीं")
                    : check.claim[choice]}
                </Text>
              )}
              {check.receipt && (
                <Text style={{ color }}>
                  {t("Receipt", "रसीद")} · {check.receipt}
                </Text>
              )}
            </>
          ) : busy ? (
            <Text style={{ color }}>{t("Checking…", "जाँच जारी है…")}</Text>
          ) : (
            <>
              <Text accessibilityLiveRegion="polite" style={{ color }}>
                {ready ? t("Camera ready", "कैमरा तैयार है") : t("Opening camera…", "कैमरा खुल रहा है…")}
              </Text>
              <CameraView
                onCameraReady={() => started(true)}
                style={{ height: 300 }}
                facing="back"
                barcodeScannerSettings={{ barcodeTypes: ["qr"] }}
                onMountError={() => fail(t("Camera unavailable", "कैमरा उपलब्ध नहीं है"))}
                onBarcodeScanned={({ data }) => {
                  if (captured.current) return;
                  captured.current = true;
                  if (!/^[A-Za-z0-9_-]{43}$/.test(data)) {
                    fail(t("Invalid code. Close and try again.", "अमान्य कोड। बंद करके फिर प्रयास करें।"));
                    return;
                  }
                  void run("scan", choice, data);
                }}
              />
            </>
          )}
        </>
      )}
      {button(t("Close scanner", "स्कैनर बंद करें"), close)}
    </View>
  );
}
