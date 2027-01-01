import * as biometrics from "expo-local-authentication";
import { type ComponentRef, useCallback, useLayoutEffect, useRef, useState } from "react";
import {
  AccessibilityInfo,
  Image,
  Platform,
  Pressable,
  ScrollView,
  Text,
  useColorScheme,
  View,
} from "react-native";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import { labels, navigation, palette, sizes } from "../../packages/journey/model";
import { useJourney } from "../../packages/journey/useJourney";
import { NativeWallet } from "./NativeWallet";
import { PrivateWallet } from "./PrivateWallet";

function Action({
  label,
  onPress,
  ink,
  fill,
  compact = false,
  disabled = false,
  selected,
  expanded,
}: {
  label: string;
  onPress: () => void;
  ink: string;
  fill: string;
  compact?: boolean;
  disabled?: boolean;
  selected?: boolean;
  expanded?: boolean;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      disabled={disabled}
      accessibilityState={{ disabled, selected, expanded }}
      onPress={onPress}
      style={({ pressed }) => ({
        minHeight: sizes.touch,
        backgroundColor: fill,
        opacity: pressed ? 0.75 : 1,
        borderRadius: 14,
        justifyContent: "center",
        alignItems: "center",
        paddingHorizontal: compact ? 5 : 16,
        flexGrow: compact ? 1 : 0,
      })}
    >
      <Text
        style={{
          color: ink,
          fontWeight: "600",
          textDecorationLine: disabled ? "line-through" : "none",
          fontSize: compact ? 13 : sizes.body,
        }}
      >
        {label}
      </Text>
    </Pressable>
  );
}

export default function Wallet() {
  const j = useJourney();
  const { screen, locale, w, go, revision } = j;
  const prompting = useRef(false);
  const [failed, setFailed] = useState(false);
  useLayoutEffect(() => {
    setFailed(false);
    current.current = revision;
    return () => {
      current.current = -1;
    };
  }, [revision]);
  const current = useRef(revision);

  async function approve(done: () => void) {
    if (prompting.current) return;
    prompting.current = true;
    setFailed(false);
    let success = false;
    try {
      if (
        (await biometrics.getEnrolledLevelAsync()) === biometrics.SecurityLevel.BIOMETRIC_STRONG &&
        current.current === revision
      ) {
        success = (
          await biometrics.authenticateAsync({
            promptMessage: locale === "en" ? "Approve demo request" : "डेमो अनुरोध स्वीकार करें",
            disableDeviceFallback: true,
            fallbackLabel: "",
            biometricsSecurityLevel: "strong",
            cancelLabel: w.cancel,
          })
        ).success;
      }
    } catch {
      success = false;
    } finally {
      prompting.current = false;
    }
    if (current.current !== revision) return;
    if (success) done();
    else setFailed(true);
  }
  const heading = useRef<ComponentRef<typeof Text>>(null);
  const system = useColorScheme();
  const [dark, setDark] = useState(system === "dark");
  const c = palette[dark ? "dark" : "light"];
  const scroll = useRef<ComponentRef<typeof ScrollView>>(null);
  useLayoutEffect(() => {
    if (Platform.OS === "web" && typeof document !== "undefined") {
      document.documentElement.lang = locale;
      document.title = j.title + " · " + w.brand;
    }
    if (!revision) return;
    scroll.current?.scrollTo({ y: 0, animated: false });
    if (Platform.OS === "web") {
      if (heading.current instanceof HTMLElement) {
        heading.current.tabIndex = -1;
        heading.current.focus();
      }
      return;
    }
    const frame = requestAnimationFrame(() => {
      if (heading.current) AccessibilityInfo.sendAccessibilityEvent(heading.current, "focus");
    });
    return () => cancelAnimationFrame(frame);
  }, [revision, locale, j.title, w.brand]);
  const [privateOpen, openPrivate] = useState(false);
  const closePrivate = useCallback(() => openPrivate(false), []);
  const [linked, show] = useState(false);
  const close = useCallback(() => show(false), []);
  const [tour, setTour] = useState(false);
  if (privateOpen) return <PrivateWallet hi={locale === "hi"} dark={dark} close={closePrivate} />;
  if (linked) return <NativeWallet hi={locale === "hi"} dark={dark} close={close} />;
  const landing = Platform.OS === "android" && !__DEV__ && screen === "home" && !tour;
  const qr = screen === "qr" || screen === "scan";
  return (
    <SafeAreaProvider>
      <SafeAreaView style={{ flex: 1, backgroundColor: c.paper }}>
        <ScrollView
          ref={scroll}
          contentContainerStyle={{
            padding: 20,
            gap: sizes.gap,
            maxWidth: 580,
            width: "100%",
            alignSelf: "center",
          }}
        >
          <View
            style={{
              flexDirection: "row",
              justifyContent: "space-between",
              paddingRight: Platform.OS === "android" && __DEV__ ? 52 : 0,
              alignItems: "center",
              flexWrap: "wrap",
            }}
          >
            <View style={{ flexDirection: "row", gap: 9, alignItems: "center" }}>
              <Image source={require("./htp.png")} style={{ width: 40, height: 40, borderRadius: 12 }} />
              <Text accessibilityRole="header" style={{ fontWeight: "800", color: c.ink, fontSize: 24 }}>
                {Platform.OS === "android" ? "HTP" : w.brand}
              </Text>
            </View>
            <Action
              compact
              label={dark ? w.light : w.dark}
              onPress={() => setDark(!dark)}
              ink={c.accent}
              fill={c.paper}
            />
            <Action compact label={w.language} ink={c.accent} fill={c.paper} onPress={j.switchLanguage} />
          </View>
          {Platform.OS === "android" && j.normal && ["home", "wallet"].includes(screen) && (
            <View style={{ backgroundColor: "#073b40", padding: 22, borderRadius: 22, gap: 14 }}>
              <Text style={{ color: "#86efcf", fontWeight: "700" }}>
                {locale === "en" ? "HTP Wallet" : "HTP वॉलेट"}
              </Text>
              <Text style={{ color: "white", fontSize: 26, fontWeight: "700" }}>
                {locale === "en" ? "Share with a QR code" : "क्यूआर से साझा करें"}
              </Text>
              <Text style={{ color: "#d7f2eb", fontSize: 16, lineHeight: 23 }}>
                {locale === "en"
                  ? "Link your account to generate a code, scan one or type it in."
                  : "कोड बनाने, स्कैन करने या डालने के लिए खाता जोड़ें।"}
              </Text>
              <Action
                label={locale === "en" ? "Private wallet" : "निजी वॉलेट"}
                onPress={() => openPrivate(true)}
                ink="#073b40"
                fill="#86efcf"
              />
            </View>
          )}
          {landing ? (
            <View style={{ gap: 14, paddingVertical: 14 }}>
              <Text style={{ fontSize: 20, color: c.ink, fontWeight: "700" }}>
                {locale === "en" ? "First time here?" : "पहली बार यहाँ आए हैं?"}
              </Text>
              <Text style={{ color: c.muted, lineHeight: 24, fontSize: 16 }}>
                {locale === "en"
                  ? "Sign in on the HTP website and choose Link Android. Open Private wallet above to scan the QR or enter the 12 digits."
                  : "HTP वेबसाइट पर साइन इन करके Android जोड़ें चुनें। निजी वॉलेट में क्यूआर स्कैन करें या 12 अंक डालें।"}
              </Text>
              <Action
                label={locale === "en" ? "Explore the demo" : "डेमो देखें"}
                onPress={() => setTour(true)}
                ink={c.accent}
                fill={c.panel}
              />
              <Text style={{ color: c.muted }}>{w.demo}</Text>
            </View>
          ) : (
            <>
              <Text
                style={{
                  fontWeight: "700",
                  color: c.accent,
                  letterSpacing: locale === "hi" ? 0 : 1.5,
                  fontSize: 12,
                }}
              >
                {w.demo}
              </Text>
              <Text
                accessibilityRole="header"
                ref={heading}
                accessible={true}
                accessibilityLanguage={locale === "hi" ? "hi-IN" : "en-IN"}
                style={{
                  fontSize: sizes.title,
                  color: c.ink,
                  fontWeight: "700",
                  letterSpacing: locale === "hi" ? 0 : -1,
                }}
              >
                {j.title}
              </Text>
              <Text style={{ fontSize: sizes.body, lineHeight: 24, color: c.muted }}>{j.body}</Text>
              {j.normal &&
                (qr ||
                  screen === "details" ||
                  (Platform.OS !== "android" && ["home", "wallet"].includes(screen))) && (
                  <View
                    style={{
                      padding: 22,
                      borderRadius: sizes.radius,
                      backgroundColor: "#102841",
                      overflow: "hidden",
                    }}
                  >
                    {[0, 1, 2, 3, 4, 5].map((n) => (
                      <View
                        key={n}
                        pointerEvents="none"
                        style={{
                          position: "absolute",
                          top: 16 - n * 11,
                          right: -24 - n * 11,
                          borderRadius: 150,
                          width: 132 + n * 22,
                          height: 132 + n * 22,
                          borderWidth: 1,
                          borderColor: "#38746f",
                        }}
                      />
                    ))}
                    <Text
                      style={{
                        color: "#91f0cf",
                        letterSpacing: locale === "hi" ? 0 : 2,
                        fontSize: 12,
                        fontWeight: "700",
                      }}
                    >
                      {w.sample}
                    </Text>
                    <Text style={{ color: "white", fontSize: 22, fontWeight: "700", marginTop: 42 }}>
                      {qr ? w.illustration : w.claim}
                    </Text>
                    <Text style={{ color: "#cef0e9", marginTop: 4 }}>{qr ? w.inactive : w.issuer}</Text>
                  </View>
                )}
              {__DEV__ &&
                (Platform.OS === "android" || Platform.OS === "ios") &&
                j.normal &&
                ["wallet", "home"].includes(screen) && (
                  <Action
                    label={locale === "en" ? "Manage demo credentials" : "डेमो प्रमाणपत्र प्रबंधित करें"}
                    onPress={() => show(true)}
                    ink={c.accent}
                    fill={c.panel}
                  />
                )}
              {j.normal && screen === "otp" && <Text style={{ color: c.accent }}>{w.demoCode}</Text>}
              {j.problem && (
                <Text accessibilityRole="alert" accessibilityLiveRegion="assertive" style={{ color: c.ink }}>
                  {j.problem}
                </Text>
              )}
              {failed && screen === "consent" && (
                <Text accessibilityRole="alert" accessibilityLiveRegion="assertive" style={{ color: c.ink }}>
                  {locale === "en"
                    ? "No approval. Try again with an enrolled strong biometric or decline."
                    : "अनुमति नहीं मिली। पंजीकृत बायोमेट्रिक से फिर कोशिश करें या मना करें।"}
                </Text>
              )}
              {j.actions.map(({ label, onPress, disabled }, i) => (
                <Action
                  key={label}
                  disabled={disabled}
                  label={label}
                  onPress={
                    Platform.OS !== "web" && j.normal && screen === "consent" && i === 0
                      ? () => void approve(onPress)
                      : onPress
                  }
                  ink={i === 0 && screen !== "consent" ? c.panel : c.ink}
                  fill={i === 0 && screen !== "consent" ? c.accent : c.panel}
                />
              ))}
              <Text style={{ color: c.muted, lineHeight: 20 }}>{w.notice}</Text>
              {j.normal && (
                <Action
                  label={j.expanded ? w.close : w.states}
                  expanded={j.expanded}
                  onPress={j.toggle}
                  fill={c.paper}
                  ink={c.accent}
                />
              )}
              {j.normal &&
                j.expanded &&
                j.previewOptions.map(({ label, onPress }) => (
                  <Action key={label} label={label} onPress={onPress} ink={c.ink} fill={c.panel} />
                ))}
            </>
          )}
        </ScrollView>
        {!landing && (
          <View style={{ flexDirection: "row", flexWrap: "wrap", padding: 6, backgroundColor: c.panel }}>
            {navigation.map((key, i) => (
              <Action
                compact
                key={key}
                label={labels[locale][i]}
                selected={screen === key}
                onPress={() => go(key)}
                ink={screen === key ? c.accent : c.muted}
                fill={screen === key ? c.paper : c.panel}
              />
            ))}
          </View>
        )}
      </SafeAreaView>
    </SafeAreaProvider>
  );
}
