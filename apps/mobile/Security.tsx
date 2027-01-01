import { isRunningInExpoGo } from "expo";
import * as store from "expo-secure-store";
import { useEffect, useRef, useState } from "react";
import { Platform, Pressable, Text, View } from "react-native";

export type SecurityInfo = { devices: string[]; backup: boolean; push: boolean };
const options = { keychainAccessible: store.WHEN_UNLOCKED_THIS_DEVICE_ONLY };
const key = "htp.generic-alerts.v1";
export async function notify() {
  if ((await store.getItemAsync(key, options)) !== "enabled") return;
  const n = await import("expo-notifications");
  n.setNotificationHandler({
    handleNotification: async () => ({
      shouldPlaySound: false,
      shouldSetBadge: false,
      shouldShowBanner: true,
      shouldShowList: true,
    }),
  });
  await n.scheduleNotificationAsync({
    content: { title: "HTP", body: "Open the app to review an update." },
    trigger: Platform.OS === "android" ? { channelId: "updates" } : null,
  });
}

export function Security({
  permissionPrompt,
  hi,
  info,
  color,
  back,
  token,
}: {
  permissionPrompt: (ask: () => Promise<{ granted: boolean }>) => Promise<boolean>;
  hi: boolean;
  info: SecurityInfo;
  color: string;
  back: () => void;
  token: string;
}) {
  const t = (a: string, b: string) => (hi ? b : a);
  const [message, say] = useState("");
  const [busy, lock] = useState(false);
  const working = useRef(false);
  const live = useRef(true);
  useEffect(() => {
    live.current = true;
    return () => {
      live.current = false;
    };
  }, []);
  async function action(kind: string) {
    if (working.current) return;
    working.current = true;
    lock(true);
    try {
      if (!(await store.isAvailableAsync())) throw Error();
      if (kind === "test") {
        const probe = "htp.probe." + Date.now();
        try {
          await store.setItemAsync(probe, "synthetic", options);
          if ((await store.getItemAsync(probe, options)) !== "synthetic") throw Error();
        } finally {
          await store.deleteItemAsync(probe, options);
        }
        if ((await store.getItemAsync(probe, options)) !== null) throw Error();
        say(
          t("Secure storage verified. Test item removed.", "सुरक्षित संग्रह जाँचा गया। परीक्षण डेटा हटा दिया गया।"),
        );
        return;
      }
      if (kind === "off") {
        await store.deleteItemAsync(key, options);
        if (info.push) await register("push_off", "");
        say(t("Alerts disabled", "सूचनाएँ बंद हैं"));
        return;
      }
      const n = await import("expo-notifications");
      if (Platform.OS === "android")
        await n.setNotificationChannelAsync("updates", {
          name: "HTP",
          importance: n.AndroidImportance.DEFAULT,
          lockscreenVisibility: n.AndroidNotificationVisibility.PRIVATE,
        });
      if (!(await permissionPrompt(() => n.requestPermissionsAsync())) || !live.current) {
        say(t("Notifications not permitted", "सूचनाओं की अनुमति नहीं है"));
        return;
      }
      if (kind === "push") {
        if (!info.push || isRunningInExpoGo()) throw Error();
        const device = await n.getDevicePushTokenAsync();
        if (typeof device.data !== "string" || !live.current) throw Error();
        await register("push_on", device.data);
        say(t("Push enabled for this session", "इस सत्र के लिए पुश चालू है"));
        return;
      }
      await store.setItemAsync(key, "enabled", options);
      await notify();
      say(t("Local alerts enabled. Test sent.", "स्थानीय सूचनाएँ चालू हैं। परीक्षण भेजा गया।"));
    } catch {
      say(t("Unable to confirm. Check permissions and retry.", "पुष्टि नहीं हुई। अनुमति जाँचकर फिर प्रयास करें।"));
    } finally {
      working.current = false;
      lock(false);
    }
  }
  async function register(action: string, proof: string) {
    const res = await fetch("http://127.0.0.1:8124/api/v1/mobile", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "omit",
      redirect: "error",
      body: JSON.stringify({ action, key: token, target: Platform.OS, proof }),
    });
    if (!res.ok) throw Error();
  }
  const button = (name: string, fn: () => void) => (
    <Pressable
      accessibilityRole="button"
      disabled={busy}
      onPress={fn}
      style={{ padding: 14, borderWidth: 1, borderRadius: 12, borderColor: color }}
    >
      <Text style={{ color, fontWeight: "700" }}>{name}</Text>
    </Pressable>
  );
  return (
    <View style={{ gap: 12 }}>
      <Text accessibilityRole="header" style={{ color, fontSize: 21, fontWeight: "700" }}>
        {t("Security and privacy", "सुरक्षा और गोपनीयता")}
      </Text>
      <Text style={{ color }}>
        {t("Registered passkeys", "पंजीकृत पासकी")} · {info.devices.length}
      </Text>
      {info.devices.map((d, i) => (
        <Text key={d} style={{ color }}>
          {i + 1} · {new Date(d).toLocaleDateString(hi ? "hi-IN" : "en-IN")}
        </Text>
      ))}
      <Text style={{ color }}>
        {info.backup
          ? t("Recovery kit active", "रिकवरी किट सक्रिय")
          : t("Set up recovery in your account", "खाते में रिकवरी सेट करें")}
      </Text>
      <Text style={{ color }}>
        {t(
          "Lost phone? On another device, open your account, disconnect all mobile links and remove the lost passkey. Use your recovery kit if locked out.",
          "फ़ोन खो गया? दूसरे डिवाइस पर खाता खोलें, सभी मोबाइल लिंक हटाएँ और खोई हुई पासकी हटाएँ। ज़रूरत हो तो रिकवरी किट इस्तेमाल करें।",
        )}
      </Text>
      <Text style={{ color }}>
        {t(
          "Alerts only say to open HTP. Local alerts apply to this installation.",
          "सूचना में केवल HTP खोलने का संदेश है। स्थानीय सूचनाएँ इस ऐप के लिए हैं।",
        )}
      </Text>
      {!info.push && (
        <Text style={{ color }}>
          {t("Remote push unavailable in this preview.", "इस डेमो में रिमोट पुश उपलब्ध नहीं है।")}
        </Text>
      )}
      {message !== "" && (
        <Text accessibilityLiveRegion="polite" style={{ color }}>
          {message}
        </Text>
      )}
      {button(t("Check secure storage", "सुरक्षित संग्रह जाँचें"), () => void action("test"))}
      {button(t("Enable and test local alerts", "स्थानीय सूचनाएँ चालू करके जाँचें"), () => void action("local"))}
      {info.push &&
        !isRunningInExpoGo() &&
        button(t("Enable session push", "सत्र के लिए पुश चालू करें"), () => void action("push"))}
      {button(t("Disable alerts", "सूचनाएँ बंद करें"), () => void action("off"))}
      {button(t("Back to credentials", "प्रमाणपत्र पर लौटें"), back)}
    </View>
  );
}
