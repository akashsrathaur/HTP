import * as biometrics from "expo-local-authentication";
import { useEffect, useRef, useState } from "react";
import { AppState, Keyboard, Platform, Pressable, ScrollView, Text, TextInput, View } from "react-native";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import { details, type Scope } from "../../packages/journey/consent";
import { palette } from "../../packages/journey/model";
import { NativeQR } from "./NativeQR";
import { Security, type SecurityInfo } from "./Security";
import { type Access, StaffCamera } from "./StaffCamera";

type Card = { id: string; kind: string; status: string; issuer: string; assurance: string; expires: string };
export function NativeWallet({ hi, dark, close }: { hi: boolean; dark: boolean; close: () => void }) {
  const c = palette[dark ? "dark" : "light"];
  const t = (en: string, hindi: string) => (hi ? hindi : en);
  const kinds: Record<string, string> = {
    aadhaar: t("Aadhaar", "आधार"),
    pan: t("PAN", "पैन"),
    driving_licence: t("Driving licence", "ड्राइविंग लाइसेंस"),
    passport: t("Passport", "पासपोर्ट"),
    voter_id: t("Voter ID", "मतदाता पहचान पत्र"),
  };
  const states: Record<string, string> = {
    unverified: t("Unverified", "असत्यापित"),
    pending: t("Pending", "लंबित"),
    verified: t("Verified", "सत्यापित"),
    expired: t("Expired", "समय समाप्त"),
    failed: t("Failed", "विफल"),
    revoked: t("Revoked", "रद्द"),
    suspended: t("Suspended", "निलंबित"),
  };
  const [scanner, scan] = useState<Access>();
  const [info, security] = useState<SecurityInfo>();
  const [cards, setCards] = useState<Card[]>([]);
  const [selected, choose] = useState("");
  const [code, enter] = useState("");
  const [busy, lock] = useState(false);
  const [offline, setOffline] = useState(false);
  const [error, fail] = useState(false);
  const [permit, confirm] = useState(false);
  const token = useRef("");
  const sessionEnd = useRef(0);
  const prompting = useRef(false);
  const expired = useRef(false);
  async function permission(ask: () => Promise<{ granted: boolean }>) {
    if (prompting.current || expired.current || AppState.currentState !== "active") return false;
    prompting.current = true;
    const timeout = setTimeout(() => {
      expired.current = true;
      close();
    }, 30000);
    try {
      const response = await ask();
      // Android permission activities can briefly pause the React activity.
      for (let i = 0; i < 10 && String(AppState.currentState) !== "active"; i++) {
        await new Promise((resolve) => setTimeout(resolve, 50));
      }
      return !expired.current && response.granted && AppState.currentState === "active";
    } finally {
      clearTimeout(timeout);
      prompting.current = false;
      if (!expired.current && AppState.currentState !== "active") close();
    }
  }
  const request = useRef<AbortController | null>(null);
  const [now, tick] = useState(Date.now);
  const card = cards.find((x) => x.kind === selected);
  const status = (x: Card) =>
    !["revoked", "suspended"].includes(x.status) && Date.parse(x.expires) <= now ? "expired" : x.status;
  useEffect(() => {
    expired.current = false;
    const timer = setInterval(() => {
      if (token.current && Date.now() >= sessionEnd.current) {
        expired.current = true;
        close();
        return;
      }
      tick(Date.now());
    }, 1000);
    const listener = AppState.addEventListener("change", (s) => {
      if (s === "background" && !(Platform.OS === "android" && prompting.current)) close();
    });
    return () => {
      clearInterval(timer);
      expired.current = true;
      listener.remove();
      request.current?.abort();
      token.current = "";
    };
  }, [close]);
  const [entries, history] =
    useState<
      Array<
        Scope & {
          approved: boolean;
          organization: string;
          state: string;
          decided: string;
          withdraw: string | null;
          receipt: string | null;
        }
      >
    >();
  async function run(action: string, transaction = "") {
    if (request.current) return;
    Keyboard.dismiss();
    const ctrl = new AbortController();
    request.current = ctrl;
    let timeout: ReturnType<typeof setTimeout> | undefined;
    lock(true);
    fail(false);
    let received = false;
    try {
      if (action === "pair") {
        if ((await biometrics.getEnrolledLevelAsync()) === biometrics.SecurityLevel.BIOMETRIC_STRONG) {
          const unlocked = await permission(async () => ({
            granted: (
              await biometrics.authenticateAsync({
                promptMessage: t("Unlock this mobile link", "मोबाइल लिंक खोलें"),
                disableDeviceFallback: true,
                biometricsSecurityLevel: "strong",
                fallbackLabel: "",
                cancelLabel: t("Cancel", "रद्द करें"),
              })
            ).success,
          }));
          if (!unlocked) throw Error();
        }
        if (expired.current || ctrl.signal.aborted) return;
        sessionEnd.current = Date.now() + 600000;
      }
      timeout = setTimeout(() => ctrl.abort(), 10000);
      const res = await fetch("http://127.0.0.1:8124/api/v1/mobile", {
        method: "POST",
        credentials: "omit",
        redirect: "error",
        headers: { "Content-Type": "application/json" },
        signal: ctrl.signal,
        body: JSON.stringify({
          action,
          key: token.current || code,
          target:
            action === "security"
              ? Platform.OS
              : transaction || (action === "issue" ? selected : card?.id || ""),
          proof: action === "retire" ? code : "",
        }),
      });
      received = true;
      if (!res.ok) throw Error();
      const data = await res.json();
      if (action === "pair" && data.scanner) {
        token.current = data.token;
        scan(data);
        return;
      }
      if (action === "security") {
        security(data);
        return;
      }
      if (action === "disconnect") {
        close();
        return;
      }
      if (action === "history" || action === "withdraw") {
        if (!Array.isArray(data.history)) throw Error();
        history(data.history);
        return;
      }
      if (!Array.isArray(data.wallet)) throw Error();
      if (action === "pair") token.current = data.token;
      setOffline(false);
      setCards(data.wallet);
      confirm(false);
      tick(Date.now());
    } catch {
      history(undefined);
      const retry = !received && action === "status" && !!token.current;
      setOffline(retry);
      fail(!retry);
      setCards([]);
      if (!retry) token.current = "";
      choose("");
      confirm(false);
    } finally {
      clearTimeout(timeout);
      request.current = null;
      enter("");
      lock(false);
    }
  }
  const button = (label: string, onPress: () => void, disabled = false) => (
    <Pressable
      key={label}
      accessibilityRole="button"
      disabled={busy || disabled}
      accessibilityState={{ disabled: busy || disabled }}
      onPress={onPress}
      style={({ pressed }) => ({
        padding: 15,
        minHeight: 48,
        borderRadius: 14,
        backgroundColor: c.panel,
        opacity: disabled || pressed || busy ? 0.55 : 1,
        borderWidth: 1,
        borderColor: c.line,
      })}
    >
      <Text style={{ color: c.accent, fontSize: 16, fontWeight: "700" }}>{label}</Text>
    </Pressable>
  );
  const [present, display] = useState(false);
  const body = { color: c.ink, fontSize: 16, lineHeight: 23 };
  return (
    <SafeAreaProvider>
      <SafeAreaView style={{ flex: 1, backgroundColor: c.paper }}>
        <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ padding: 22, gap: 13 }}>
          <Text style={{ color: c.accent, fontWeight: "700" }}>{t("SYNTHETIC WALLET", "डेमो वॉलेट")}</Text>
          <Text accessibilityRole="header" style={{ color: c.ink, fontSize: 28, fontWeight: "700" }}>
            {scanner
              ? t("Verification", "सत्यापन")
              : entries
                ? t("Consent history", "अनुमति इतिहास")
                : kinds[selected] || t("Demo credentials", "डेमो प्रमाणपत्र")}
          </Text>
          {error && (
            <Text style={body} accessibilityRole="alert" accessibilityLiveRegion="assertive">
              {t(
                "Wallet locked. Check the local service and link again.",
                "वॉलेट बंद है। स्थानीय सेवा जाँचें और फिर जोड़ें।",
              )}
            </Text>
          )}
          {busy && (
            <Text style={body} accessibilityLiveRegion="polite">
              {t("Please wait…", "कृपया प्रतीक्षा करें…")}
            </Text>
          )}
          {scanner ? (
            <StaffCamera
              permissionPrompt={permission}
              hi={hi}
              access={scanner}
              color={c.ink}
              token={token.current}
              close={() => {
                scan(undefined);
                void run("disconnect").finally(close);
              }}
            />
          ) : info ? (
            <Security
              permissionPrompt={permission}
              info={info}
              token={token.current}
              color={c.ink}
              hi={hi}
              back={() => security(undefined)}
            />
          ) : offline ? (
            <>
              <Text style={body} accessibilityRole="alert" accessibilityLiveRegion="assertive">
                {t(
                  "Wallet offline. Credentials are hidden until you reconnect.",
                  "वॉलेट ऑफ़लाइन है। फिर जुड़ने तक प्रमाणपत्र छिपे रहेंगे।",
                )}
              </Text>
              {button(t("Retry refresh", "फिर से लोड करें"), () => void run("status"))}
              {button(t("Close wallet", "वॉलेट बंद करें"), close)}
            </>
          ) : entries ? (
            <>
              {button(t("Back to credentials", "प्रमाणपत्र पर लौटें"), () => history(undefined))}
              <Text style={body}>
                {t(
                  "Last 20 decisions · One request per approval. Withdrawal stops future sharing and cannot erase a completed disclosure.",
                  "अंतिम 20 निर्णय · एक बार की अनुमति। अनुमति वापस लेने से पहले साझा की गई जानकारी नहीं मिटती।",
                )}
              </Text>
              {!entries.length && <Text style={body}>{t("No decisions yet", "अभी कोई निर्णय नहीं")}</Text>}
              {entries.map((e) => (
                <View
                  key={e.decided + e.organization}
                  style={{ padding: 14, backgroundColor: c.panel, borderRadius: 14, gap: 8 }}
                >
                  <Text style={{ ...body, fontWeight: "700" }}>
                    {e.approved ? t("You approved", "आपने अनुमति दी") : t("You declined", "आपने मना किया")}
                  </Text>
                  <Text style={body}>
                    {e.state === "consumed"
                      ? t("Completed", "पूर्ण")
                      : e.state === "approved"
                        ? t("Awaiting completion", "पूरा होने की प्रतीक्षा")
                        : e.state === "revoked"
                          ? t("Withdrawn", "अनुमति वापस ली")
                          : e.state === "expired"
                            ? t("Expired", "समय समाप्त")
                            : t("No disclosure", "साझा नहीं किया गया")}
                  </Text>
                  <Text style={body}>{details(e, hi)}</Text>
                  <Text style={body}>{new Date(e.decided).toLocaleString(hi ? "hi-IN" : "en-IN")}</Text>
                  {e.withdraw &&
                    button(
                      t("Withdraw approval", "अनुमति वापस लें"),
                      () => void run("withdraw", e.withdraw || ""),
                    )}
                  {e.receipt && (
                    <Text style={body}>
                      {t("Wallet receipt", "वॉलेट रसीद")} · {e.receipt}
                    </Text>
                  )}
                </View>
              ))}
            </>
          ) : present && card ? (
            <NativeQR
              token={token.current}
              credential={card.id}
              hi={hi}
              color={c.ink}
              exit={() => display(false)}
            />
          ) : !token.current || permit ? (
            <>
              <Text style={body}>
                {permit
                  ? t(
                      "Choose Authorize mobile revocation for this credential in the browser. Enter the code to revoke permanently.",
                      "ब्राउज़र में इसी प्रमाणपत्र को रद्द करने की अनुमति दें। स्थायी रूप से रद्द करने के लिए कोड दर्ज करें।",
                    )
                  : t(
                      "At localhost:8123/account on your computer, choose a wallet or staff scanner link. Enter the code within 60 seconds. Confirm with a strong biometric if enrolled.",
                      "कंप्यूटर पर localhost:8123/account में वॉलेट या स्कैनर लिंक चुनें। 60 सेकंड में कोड दर्ज करें। पंजीकृत होने पर बायोमेट्रिक पुष्टि करें।",
                    )}
              </Text>
              <TextInput
                accessibilityLabel={t("Mobile code", "मोबाइल कोड")}
                secureTextEntry
                keyboardType="number-pad"
                maxLength={12}
                autoComplete="off"
                value={code}
                onChangeText={enter}
                style={{
                  ...body,
                  backgroundColor: c.panel,
                  padding: 16,
                  borderWidth: 1,
                  borderColor: c.accent,
                  borderRadius: 12,
                }}
              />
              {button(
                permit ? t("Confirm revocation", "रद्द करने की पुष्टि करें") : t("Connect", "जोड़ें"),
                () => void run(permit ? "retire" : "pair"),
                !/^\d{12}$/.test(code),
              )}
              {button(t("Cancel", "रद्द करें"), () => {
                enter("");
                if (permit) confirm(false);
                else close();
              })}
            </>
          ) : (
            <>
              {!selected &&
                button(t("Security and privacy", "सुरक्षा और गोपनीयता"), () => void run("security"))}
              {!selected && button(t("Consent history", "अनुमति इतिहास"), () => void run("history"))}
              {!selected ? (
                Object.entries(kinds).map(([kind, name]) => {
                  const item = cards.find((x) => x.kind === kind);
                  return button(
                    name + " · " + (item ? states[status(item)] : t("Not added", "नहीं जोड़ा गया")),
                    () => choose(kind),
                  );
                })
              ) : !card ? (
                button(t("Add demo credential", "डेमो प्रमाणपत्र जोड़ें"), () => void run("issue"))
              ) : (
                <>
                  <Text
                    style={{ ...body, color: c.accent, fontWeight: "700" }}
                    accessibilityLiveRegion="polite"
                  >
                    {states[status(card)]}
                  </Text>
                  <Text style={body}>
                    {t("Issuer", "जारीकर्ता")} · {card.issuer}
                  </Text>
                  <Text style={body}>
                    {t("Assurance", "विश्वास स्तर")} ·{" "}
                    {status(card) === "verified" && card.assurance === "synthetic"
                      ? t("Synthetic only", "केवल डेमो")
                      : t("None", "कोई नहीं")}
                  </Text>
                  <Text style={body}>
                    {t("Deadline", "समय सीमा")} ·{" "}
                    {new Date(card.expires).toLocaleString(hi ? "hi-IN" : "en-IN")}
                  </Text>
                  {["failed", "expired", "unverified"].includes(status(card)) &&
                    button(
                      status(card) === "expired"
                        ? t("Renew", "नवीनीकरण करें")
                        : t("Start verification", "सत्यापन शुरू करें"),
                      () => void run("submit"),
                    )}
                  {status(card) === "verified" &&
                    button(t("Show disposable QR", "एक बार का क्यूआर दिखाएँ"), () => display(true))}
                  {status(card) === "pending" &&
                    button(t("Check result", "परिणाम देखें"), () => void run("check"))}
                  {status(card) !== "revoked" &&
                    button(t("Revoke credential", "प्रमाणपत्र रद्द करें"), () => confirm(true))}
                </>
              )}
              {selected && button(t("All credentials", "सभी प्रमाणपत्र"), () => choose(""))}
              {button(t("Refresh", "फिर देखें"), () => void run("status"))}
              {button(t("Disconnect", "डिस्कनेक्ट करें"), () => void run("disconnect"))}
            </>
          )}
        </ScrollView>
      </SafeAreaView>
    </SafeAreaProvider>
  );
}
