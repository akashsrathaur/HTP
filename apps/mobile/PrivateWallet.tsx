import * as SecureStore from "expo-secure-store";
import { useCallback, useEffect, useRef, useState } from "react";
import { AppState, Image, Keyboard, Pressable, ScrollView, Text, View } from "react-native";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import { details, type Scope } from "../../packages/journey/consent";
import { palette } from "../../packages/journey/model";

import { CodeReader } from "./CodeReader";
import { SymbolView } from "./NativeQR";

type Ticket = { id: string; code: string; expires: number };
type Card = { kind: string; status: string };
type Decision = Scope & {
  state: string;
  withdraw: string | null;
  decided: string;
};
const origin = "https://localhost:8443";
export function PrivateWallet({ hi, dark, close }: { hi: boolean; dark: boolean; close: () => void }) {
  const c = palette[dark ? "dark" : "light"];
  const t = (en: string, hn: string) => (hi ? hn : en);
  const [ticket, display] = useState<Ticket>();
  const [reading, read] = useState(false);
  const [pending, mark] = useState<{ name: string; request: string }>();
  const [watch, track] = useState("");
  const [result, report] = useState("");
  const vault = {
    requireAuthentication: true,
    keychainService: "htp.android.consent",
    authenticationPrompt: t("Verify your fingerprint for wallet consent", "सहमति के लिए फ़िंगरप्रिंट सत्यापित करें"),
  };
  const canSign = useRef(false);
  const [seconds, count] = useState(0);
  const scroll = useRef<React.ComponentRef<typeof ScrollView>>(null);
  const [cards, setCards] = useState<Card[]>();
  const [history, setHistory] = useState<Decision[]>([]);
  const [confirm, setConfirm] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const token = useRef("");
  const active = useRef(true);
  const expires = useRef(0);
  const [extended, setExtended] = useState(false);
  const job = useRef<AbortController | null>(null);
  const [retry, setRetry] = useState(false);

  const request = useCallback(async (action: string, data: object, signal: AbortSignal) => {
    const res = await fetch(origin + "/api/v1/identity/" + action, {
      method: "POST",
      credentials: "omit",
      redirect: "error",
      headers: {
        "Content-Type": "application/json",
        Origin: origin,
        ...(token.current ? { Authorization: "Bearer " + token.current } : {}),
      },
      body: JSON.stringify(data),
      signal,
    });
    if (!res.ok) throw Error(String(res.status));
    return res.json();
  }, []);
  useEffect(() => {
    if (!watch) return;
    const controller = new AbortController();
    let running = false;
    let failures = 0;
    const timer = setInterval(async () => {
      if (running) return;
      running = true;
      try {
        const data = await request("result", { id: watch }, controller.signal);
        if (controller.signal.aborted) return;
        failures = 0;
        report(data.state);
        if (!["pending", "approved"].includes(data.state)) track("");
      } catch (error) {
        if (!controller.signal.aborted) {
          const stop = (error instanceof Error && error.message === "403") || ++failures >= 4;
          report(stop ? "offline" : "retry");
          if (stop) track("");
        }
      } finally {
        running = false;
      }
    }, 2000);
    return () => {
      clearInterval(timer);
      controller.abort();
    };
  }, [watch, request]);
  useEffect(() => {
    if (!ticket) return;
    const tick = () => {
      const left = Math.ceil((ticket.expires - Date.now()) / 1000);
      count(left);
      if (left <= 0) {
        display(undefined);
        setMessage(hi ? "कोड समाप्त हुआ।" : "Code expired. Generate a new one.");
      }
    };
    mark(undefined);
    const ctrl = new AbortController();
    let polling = false;
    const poll = setInterval(async () => {
      if (polling || job.current) return;
      polling = true;
      try {
        const result = await request("code-status", { id: ticket.id }, ctrl.signal);
        if (ctrl.signal.aborted || job.current) return;
        if (result.state === "pending") mark(result);
        else if (result.state !== "generated") display(undefined);
      } catch {
        if (!ctrl.signal.aborted) {
          display(undefined);
          setMessage(hi ? "स्थिति नहीं मिली।" : "Connection lost. Your code will expire automatically.");
        }
      } finally {
        polling = false;
      }
    }, 3000);
    tick();
    const timer = setInterval(tick, 3000);
    const expiry = setTimeout(tick, Math.max(0, ticket.expires - Date.now() + 5));
    return () => {
      ctrl.abort();
      clearInterval(timer);
      clearInterval(poll);
      clearTimeout(expiry);
    };
  }, [ticket, hi, request]);

  useEffect(() => {
    active.current = true;
    const leave = () => {
      active.current = false;
      job.current?.abort();
      token.current = "";
      close();
    };
    const listener = AppState.addEventListener("change", (s) => {
      if (s === "background") leave();
    });
    const timer = setInterval(() => {
      if (token.current && Date.now() >= expires.current) leave();
    }, 1000);
    return () => {
      active.current = false;
      job.current?.abort();
      token.current = "";
      clearInterval(timer);
      listener.remove();
    };
  }, [close]);

  async function run(action: string, code = "") {
    if (job.current) return;
    Keyboard.dismiss();
    const controller = new AbortController();
    job.current = controller;
    const timer = setTimeout(() => controller.abort(), 45000);
    setBusy(true);
    setMessage("");
    setConfirm("");
    setRetry(false);
    try {
      if (action === "allow" || action === "deny") {
        if (!pending || !ticket) return;
        const proof = action === "allow" ? await SecureStore.getItemAsync("decision", vault) : undefined;
        if (!active.current || Date.now() >= ticket.expires || (action === "allow" && !proof)) throw Error();
        await request(action, { id: ticket.id, request: pending.request, proof }, controller.signal);
        display(undefined);
        mark(undefined);
        setMessage(action === "allow" ? t("Approved", "स्वीकृत") : t("Declined", "अस्वीकृत"));
      }
      if (action === "generate") {
        const start = Date.now();
        const result = await request("generate", { kind: code }, controller.signal);
        if (active.current) {
          display({ ...result, expires: start + result.seconds * 1000 });
          scroll.current?.scrollTo({ y: 0 });
        }
        return;
      }
      if (action === "cancel-code") {
        await request(action, { id: ticket?.id }, controller.signal);
        display(undefined);
        return;
      }
      if (action === "scan") {
        const scan = await request(action, { code }, controller.signal);
        if (active.current) {
          read(false);
          track(scan.id);
          report("pending");
          scroll.current?.scrollTo({ y: 0 });
        }
        return;
      }
      if (action === "pair") {
        const started = Date.now();
        const result = await request("pair", { code }, controller.signal);
        if (!active.current) return;
        if (!/^[A-Za-z0-9_-]{43}$/.test(result.access)) throw Error("403");
        canSign.current = false;
        if (result.decision && SecureStore.canUseBiometricAuthentication()) {
          try {
            await SecureStore.setItemAsync("decision", result.decision, vault);
            canSign.current = true;
          } catch {
            canSign.current = false;
          }
        }
        if (!active.current) return;
        token.current = result.access;
        const localTest = result.seconds === 28800;
        setExtended(localTest);
        expires.current = started + (localTest ? 28800000 : 300000) - 10000;
      }
      if (action === "disconnect") {
        await request(action, {}, controller.signal);
        token.current = "";
        close();
        return;
      }
      if (action === "withdraw") await request(action, { transaction: confirm }, controller.signal);
      const wallet = await request("wallet", {}, controller.signal);
      const decisions = await request("history", {}, controller.signal);
      if (active.current) {
        setCards(wallet.credentials);
        setHistory(decisions.decisions);
      }
    } catch (error) {
      if (!active.current) return;
      if (action === "allow" || action === "deny") {
        setMessage(
          t(
            "Decision not confirmed. Check the request and try again.",
            "निर्णय की पुष्टि नहीं हुई। फिर प्रयास करें।",
          ),
        );
        return;
      }
      if (["generate", "scan", "cancel-code"].includes(action)) {
        setMessage(
          action === "scan"
            ? t(
                "Check the code and your staff access. You cannot scan your own code.",
                "कोड और कर्मचारी अनुमति जाँचें। अपना कोड उपयोग नहीं कर सकते।",
              )
            : t("Could not update this code. Refresh the wallet.", "कोड अपडेट नहीं हुआ। वॉलेट ताज़ा करें।"),
        );
        return;
      }
      setCards(undefined);
      setHistory([]);
      if (error instanceof Error && error.message === "403") {
        token.current = "";
        setMessage(t("Code or session expired. Link again.", "कोड या सत्र समाप्त। फिर जोड़ें।"));
      } else {
        setRetry(!!token.current);
        setMessage(t("Unable to refresh. Account hidden.", "कनेक्शन नहीं है। खाता छिपा है।"));
      }
    } finally {
      clearTimeout(timer);
      job.current = null;
      if (active.current) setBusy(false);
    }
  }
  function button(label: string, fn: () => void, disabled = false) {
    return (
      <Pressable
        accessibilityRole="button"
        disabled={busy || disabled}
        accessibilityState={{ disabled: busy || disabled }}
        onPress={fn}
        style={({ pressed }) => ({
          backgroundColor: c.panel,
          borderWidth: 1,
          borderColor: c.accent,
          padding: 16,
          minHeight: 52,
          justifyContent: "center",
          borderRadius: 14,
          opacity: pressed || busy || disabled ? 0.6 : 1,
        })}
      >
        <Text style={{ color: c.accent, textAlign: "center", fontWeight: "700", fontSize: 16 }}>{label}</Text>
      </Pressable>
    );
  }
  return (
    <SafeAreaProvider>
      <SafeAreaView style={{ flex: 1, backgroundColor: c.paper }}>
        <ScrollView
          ref={scroll}
          keyboardShouldPersistTaps="handled"
          contentContainerStyle={{ padding: 22, gap: 16 }}
        >
          <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
            <Image source={require("./htp.png")} style={{ width: 44, height: 44, borderRadius: 13 }} />
            <Text style={{ color: c.ink, fontWeight: "800", fontSize: 25 }}>HTP</Text>
            <Text style={{ color: c.muted, marginLeft: "auto" }}>{t("Test account", "परीक्षण खाता")}</Text>
          </View>
          <Text accessibilityRole="header" style={{ color: c.ink, fontSize: 29, fontWeight: "700" }}>
            {reading
              ? t("Verify a credential", "प्रमाणपत्र जाँचें")
              : ticket
                ? t("My QR", "मेरा क्यूआर")
                : cards
                  ? t("My wallet", "मेरा वॉलेट")
                  : t("Private wallet", "निजी वॉलेट")}
          </Text>
          {result && !reading && !ticket && (
            <View style={{ gap: 8, padding: 18, borderRadius: 16, backgroundColor: c.panel }}>
              <Text style={{ color: c.muted }}>{t("Entry check · Consent", "प्रवेश जाँच · सहमति")}</Text>
              <Text
                accessibilityLiveRegion="polite"
                style={{ color: c.ink, fontWeight: "700", fontSize: 22 }}
              >
                {(
                  {
                    retry: t("Reconnecting…", "फिर से जुड़ रहा है…"),
                    pending: t("Waiting for consent", "अनुमति की प्रतीक्षा"),
                    approved: t("Approved", "स्वीकृत"),
                    rejected: t("Declined", "अस्वीकृत"),
                    revoked: t("Withdrawn", "वापस ली गई"),
                    expired: t("Expired", "समय समाप्त"),
                    cancelled: t("Cancelled", "रद्द"),
                  } as Record<string, string>
                )[result] ?? t("Result unavailable", "परिणाम उपलब्ध नहीं")}
              </Text>
              <Text style={{ color: c.muted }}>
                {t("Consent status only. No document shared.", "केवल सहमति की स्थिति। दस्तावेज़ साझा नहीं हुआ।")}
              </Text>
            </View>
          )}
          {message ? (
            <Text accessibilityRole="alert" style={{ color: c.ink }}>
              {message}
            </Text>
          ) : null}
          {busy ? (
            <Text accessibilityLiveRegion="polite" style={{ color: c.ink }}>
              {t("Checking…", "जाँच जारी…")}
            </Text>
          ) : null}
          {ticket ? (
            <>
              {pending ? (
                <View style={{ gap: 14 }}>
                  <Text accessibilityRole="header" style={{ color: c.ink, fontWeight: "700", fontSize: 24 }}>
                    {pending.name}
                  </Text>
                  <Text style={{ color: c.ink, lineHeight: 24, fontSize: 17 }}>
                    {t(
                      "For demo entry, confirm only that this credential is valid. No name or document number. The consent record is kept for 24 hours.",
                      "डेमो प्रवेश के लिए केवल प्रमाणपत्र की वैधता जाँचें। नाम या नंबर नहीं। सहमति 24 घंटे दर्ज रहेगी।",
                    )}
                  </Text>
                  {!canSign.current && (
                    <Text style={{ color: c.ink }}>
                      {t(
                        "Enroll a fingerprint and relink to approve.",
                        "अनुमति देने के लिए फ़िंगरप्रिंट जोड़कर फिर लिंक करें।",
                      )}
                    </Text>
                  )}
                  {button(t("Approve", "अनुमति दें"), () => void run("allow"), !canSign.current)}
                  {button(t("Decline", "अस्वीकार करें"), () => void run("deny"))}
                </View>
              ) : (
                <>
                  <Text style={{ color: c.ink }}>
                    {t(
                      "Show this to the verifier or read out the code. You still control consent.",
                      "सत्यापनकर्ता को दिखाएँ या कोड बताएँ। अनुमति आपके हाथ में है।",
                    )}
                  </Text>
                  <SymbolView value={"htp:verify:" + ticket.code} />
                  <Text
                    selectable={false}
                    style={{
                      color: c.ink,
                      fontSize: 26,
                      fontWeight: "700",
                      textAlign: "center",
                      letterSpacing: 2,
                    }}
                  >
                    {ticket.code.match(/.{4}/g)?.join(" ")}
                  </Text>
                </>
              )}
              <Text style={{ color: c.muted, textAlign: "center" }}>
                {seconds} {t("seconds left", "सेकंड शेष")}
              </Text>
              {!pending && button(t("Cancel code", "कोड रद्द करें"), () => void run("cancel-code"))}
            </>
          ) : reading ? (
            <>
              <Text style={{ color: c.ink }}>
                {t(
                  "Staff only · Request a valid credential for demo entry. No name or document number.",
                  "केवल कर्मचारी · डेमो प्रवेश के लिए वैधता जाँचें। नाम या दस्तावेज़ नंबर नहीं।",
                )}
              </Text>
              <CodeReader
                link={false}
                hi={hi}
                dark={dark}
                busy={busy}
                submit={(value) => void run("scan", value)}
              />
              {button(t("Back to wallet", "वॉलेट में वापस जाएँ"), () => {
                read(false);
                setMessage("");
              })}
            </>
          ) : cards ? (
            <>
              <Text style={{ color: c.ink }}>
                {extended
                  ? t("Local test · Linked for up to 8 hours.", "स्थानीय परीक्षण · अधिकतम 8 घंटे के लिए जुड़ा।")
                  : t("Linked for up to five minutes.", "अधिकतम पाँच मिनट के लिए जुड़ा।")}
              </Text>
              {cards.map((card, i) => (
                <View
                  key={card.kind + String(i)}
                  style={{ backgroundColor: c.panel, padding: 18, borderRadius: 16 }}
                >
                  <Text style={{ fontSize: 19, color: c.ink, fontWeight: "700" }}>
                    {card.kind === "passport" ? t("Passport", "पासपोर्ट") : card.kind} ·{" "}
                    {card.status === "verified" ? t("Verified", "सत्यापित") : card.status}
                  </Text>
                  {card.status === "verified" && (
                    <Pressable
                      accessibilityRole="button"
                      disabled={busy}
                      onPress={() => void run("generate", card.kind)}
                      style={{ backgroundColor: c.accent, padding: 16, marginTop: 16, borderRadius: 12 }}
                    >
                      <Text style={{ color: c.paper, fontSize: 17, fontWeight: "700", textAlign: "center" }}>
                        {t("Generate QR", "क्यूआर बनाएँ")}
                      </Text>
                    </Pressable>
                  )}
                </View>
              ))}
              {!cards.length && (
                <Text style={{ color: c.ink }}>{t("No credentials", "कोई प्रमाणपत्र नहीं")}</Text>
              )}
              {button(t("Scan QR or enter code", "स्कैन करें या कोड डालें"), () => {
                read(true);
                setMessage("");
                scroll.current?.scrollTo({ y: 0 });
              })}
              <Text accessibilityRole="header" style={{ color: c.ink, fontSize: 20, fontWeight: "700" }}>
                {t("Consent history", "सहमति इतिहास")}
              </Text>
              {!history.length && (
                <Text style={{ color: c.ink }}>{t("No decisions yet", "अभी कोई निर्णय नहीं")}</Text>
              )}
              {history.map((entry) => (
                <View
                  key={entry.decided}
                  style={{ gap: 10, backgroundColor: c.panel, padding: 14, borderRadius: 14 }}
                >
                  <Text style={{ color: c.ink, fontWeight: "600" }}>
                    {entry.state === "revoked"
                      ? t("Withdrawn", "वापस ली गई")
                      : entry.state === "approved"
                        ? t("Approved", "स्वीकृत")
                        : entry.state === "rejected"
                          ? t("Declined", "अस्वीकृत")
                          : entry.state === "expired"
                            ? t("Expired", "समय समाप्त")
                            : entry.state}
                  </Text>
                  <Text style={{ color: c.ink }}>{details(entry, hi)}</Text>
                  {entry.withdraw &&
                    (confirm === entry.withdraw ? (
                      <>
                        {button(t("Confirm withdrawal", "वापसी की पुष्टि करें"), () => void run("withdraw"))}
                        {button(t("Cancel", "रद्द करें"), () => setConfirm(""))}
                      </>
                    ) : (
                      button(t("Withdraw approval", "अनुमति वापस लें"), () => setConfirm(entry.withdraw ?? ""))
                    ))}
                </View>
              ))}
              {button(t("Refresh", "ताज़ा करें"), () => void run("refresh"))}
              {button(t("Disconnect", "डिस्कनेक्ट करें"), () => void run("disconnect"))}
            </>
          ) : retry ? (
            button(t("Retry refresh", "फिर प्रयास करें"), () => void run("refresh"))
          ) : (
            <>
              <Text style={{ color: c.ink, fontSize: 16, lineHeight: 24 }}>
                {t(
                  "On the website, select Link Android. Scan the QR or type the code within one minute.",
                  "निजी वेबसाइट पर साइन इन करें और Android जोड़ें चुनें। एक मिनट में क्यूआर स्कैन करें या 12 अंक डालें।",
                )}
              </Text>
              <CodeReader link hi={hi} dark={dark} busy={busy} submit={(value) => void run("pair", value)} />
            </>
          )}
          {button(t("Close private wallet", "निजी वॉलेट बंद करें"), close)}
        </ScrollView>
      </SafeAreaView>
    </SafeAreaProvider>
  );
}
