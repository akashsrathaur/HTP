import Link from "next/link";
import "./guide.css";

export const metadata = { title: "Android wallet guide · HTP" };
export default async function Guide({ searchParams }: { searchParams: Promise<{ lang?: string }> }) {
  const hi = (await searchParams).lang === "hi";
  const t = (en: string, hindi: string) => (hi ? hindi : en);
  const steps = [
    [
      t("Start in your browser", "ब्राउज़र से शुरू करें"),
      t(
        "Open your local demo account on the computer. Choose Link Android wallet and confirm with your passkey.",
        "कंप्यूटर पर अपना स्थानीय डेमो खाता खोलें। Android वॉलेट जोड़ें चुनें और पासकी से पुष्टि करें।",
      ),
    ],
    [
      t("Connect within 60 seconds", "60 सेकंड में जोड़ें"),
      t(
        "In the Android app, choose Manage demo credentials. Enter the one-time code and tap Connect. Confirm with a strong biometric if enrolled. Keep the code private.",
        "Android ऐप में डेमो प्रमाणपत्र प्रबंधित करें चुनें। एक बार का कोड दर्ज करें और जोड़ें दबाएँ। बायोमेट्रिक पंजीकृत है तो पुष्टि करें। कोड किसी को न दें।",
      ),
    ],
    [
      t("Review before sharing", "साझा करने से पहले जाँचें"),
      t(
        "Show a disposable QR from a verified demo credential. Check the organization, purpose and requested detail. Decline on Android or choose Review linked request in your browser to approve with a passkey.",
        "सत्यापित डेमो प्रमाणपत्र का एक बार का क्यूआर दिखाएँ। संस्था, उद्देश्य और माँगी गई जानकारी जाँचें। Android पर मना करें या ब्राउज़र में लिंक किया अनुरोध देखें चुनकर पासकी से अनुमति दें।",
      ),
    ],
  ];
  return (
    <main className="androidGuide" lang={hi ? "hi" : "en"}>
      <div className="guideBar">
        <Link href="/">← HTP</Link>
        <Link lang={hi ? "en" : "hi"} href={hi ? "/android" : "/android?lang=hi"}>
          {hi ? "English" : "हिन्दी"}
        </Link>
      </div>
      <small>{t("ANDROID  /  LOCAL DEMO", "ANDROID  /  स्थानीय डेमो")}</small>
      <h1>{t("Link your wallet", "अपना वॉलेट जोड़ें")}</h1>
      <p>
        {t(
          "Use the HTP development app on a connected test emulator. Use fictional data only.",
          "जुड़े हुए परीक्षण एमुलेटर पर HTP विकास ऐप खोलें। केवल काल्पनिक डेटा इस्तेमाल करें।",
        )}
      </p>
      <ol>
        {steps.map(([title, copy], i) => (
          <li key={title}>
            <span aria-hidden="true">0{i + 1}</span>
            <div>
              <h2>{title}</h2>
              <p>{copy}</p>
            </div>
          </li>
        ))}
      </ol>
      <a className="guideAction" href="http://localhost:8123/account">
        {t("Open local account", "स्थानीय खाता खोलें")} →
      </a>
      <h2>{t("Need help?", "मदद चाहिए?")}</h2>
      {[
        [
          t("The code expired", "कोड की समय सीमा समाप्त हो गई"),
          t(
            "Request a fresh code in your browser. The link lasts up to ten minutes. Leaving the app closes the wallet.",
            "ब्राउज़र में नया कोड लें। लिंक अधिकतम दस मिनट चलता है। ऐप छोड़ने पर वॉलेट बंद हो जाता है।",
          ),
        ],
        [
          t("The wallet is offline", "वॉलेट ऑफ़लाइन है"),
          t(
            "Restore the local connection and choose Retry refresh. If the wallet is locked, link again.",
            "स्थानीय कनेक्शन ठीक करें और फिर से लोड करें चुनें। वॉलेट बंद है तो फिर जोड़ें।",
          ),
        ],
        [
          t("I lost my phone", "मेरा फ़ोन खो गया"),
          t(
            "On another trusted device, open your account and choose Disconnect all mobile links. Confirm with your passkey and remove the lost device’s passkey. Use your recovery kit if locked out.",
            "दूसरे भरोसेमंद डिवाइस पर खाते में सभी मोबाइल लिंक हटाएँ चुनें। पासकी से पुष्टि करें और खोए डिवाइस की पासकी हटाएँ। ज़रूरत हो तो रिकवरी किट इस्तेमाल करें।",
          ),
        ],
      ].map(([title, copy]) => (
        <details key={title}>
          <summary>{title}</summary>
          <p>{copy}</p>
        </details>
      ))}
    </main>
  );
}
