import { CameraView, useCameraPermissions } from "expo-camera";
import { useRef, useState } from "react";
import { Pressable, Text, TextInput, View } from "react-native";
import { palette } from "../../packages/journey/model";

export function CodeReader({
  hi,
  dark,
  busy,
  link,
  submit,
}: {
  hi: boolean;
  dark: boolean;
  busy: boolean;
  link: boolean;
  submit: (code: string) => void;
}) {
  const c = palette[dark ? "dark" : "light"];
  const t = (en: string, hn: string) => (hi ? hn : en);
  const [permission, ask] = useCameraPermissions();
  const [camera, show] = useState(false);
  const [warning, warn] = useState("");
  const [code, set] = useState("");
  const caught = useRef(false);
  const prefix = link ? "htp:link:" : "htp:verify:";
  const unavailable = () => {
    show(false);
    warn(t("Camera unavailable. Type the code below.", "कैमरा उपलब्ध नहीं है। नीचे कोड डालें।"));
  };
  async function scan() {
    warn("");
    set("");
    caught.current = false;
    try {
      if (permission?.granted || (await ask()).granted) show(true);
      else unavailable();
    } catch {
      unavailable();
    }
  }
  const valid = code.length === 12;
  return (
    <View style={{ gap: 12 }}>
      {camera ? (
        <View style={{ gap: 8 }}>
          <CameraView
            facing="back"
            style={{ height: 224, borderRadius: 18, overflow: "hidden" }}
            barcodeScannerSettings={{ barcodeTypes: ["qr"] }}
            onMountError={unavailable}
            onBarcodeScanned={({ data }) => {
              if (caught.current) return;
              caught.current = true;
              show(false);
              const value = data.slice(prefix.length);
              if (!data.startsWith(prefix) || !/^\d{12}$/.test(value)) {
                warn(t("Wrong QR. Check the type and scan again.", "गलत क्यूआर। फिर से स्कैन करें।"));
                return;
              }
              set(value);
              warn(t("Code scanned. Confirm below.", "कोड स्कैन हुआ। नीचे पुष्टि करें।"));
            }}
          />
          <Pressable accessibilityRole="button" onPress={() => show(false)} style={{ padding: 14 }}>
            <Text style={{ color: c.accent, fontWeight: "700" }}>
              {t("Enter code manually", "कोड खुद डालें")}
            </Text>
          </Pressable>
        </View>
      ) : (
        <Pressable
          accessibilityRole="button"
          disabled={busy}
          onPress={scan}
          style={({ pressed }) => ({
            backgroundColor: c.accent,
            borderRadius: 14,
            padding: 17,
            opacity: pressed ? 0.7 : 1,
          })}
        >
          <Text style={{ textAlign: "center", color: c.paper, fontWeight: "700", fontSize: 17 }}>
            {t("Scan QR", "क्यूआर स्कैन करें")}
          </Text>
        </Pressable>
      )}
      {warning ? (
        <Text accessibilityLiveRegion="polite" style={{ color: c.ink }}>
          {warning}
        </Text>
      ) : null}
      {!camera && (
        <>
          <Text style={{ color: c.ink, fontWeight: "600" }}>
            {t("Or enter the 12-digit code", "या 12 अंकों का कोड डालें")}
          </Text>
          <TextInput
            accessibilityLabel={link ? t("Link code", "लिंक कोड") : t("Verification code", "सत्यापन कोड")}
            value={code}
            editable={!busy}
            secureTextEntry
            keyboardType="number-pad"
            autoComplete="off"
            placeholder="0000   0000   0000"
            placeholderTextColor={c.accent}
            onChangeText={(s) => {
              warn("");
              const digits = s.replace(/[ -]/g, "");
              if (/^[0-9]{0,12}$/.test(digits)) set(digits);
            }}
            style={{
              backgroundColor: c.panel,
              borderWidth: 1,
              borderColor: c.accent,
              borderRadius: 14,
              padding: 14,
              textAlign: "center",
              letterSpacing: 3,
              fontSize: 20,
              color: c.ink,
            }}
          />
          <Pressable
            accessibilityRole="button"
            accessibilityState={{ disabled: busy || !valid }}
            disabled={busy || !valid}
            onPress={() => {
              submit(code);
              set("");
              warn("");
            }}
            style={{
              borderRadius: 14,
              borderColor: c.accent,
              borderWidth: 1,
              padding: 16,
              opacity: valid ? 1 : 0.55,
            }}
          >
            <Text style={{ textAlign: "center", color: c.accent, fontSize: 16, fontWeight: "700" }}>
              {link ? t("Connect privately", "निजी रूप से जोड़ें") : t("Request consent", "अनुमति माँगें")}
            </Text>
          </Pressable>
        </>
      )}
    </View>
  );
}
