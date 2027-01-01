export const palette = {
  light: {
    paper: "#f4f7f6",
    panel: "#ffffff",
    ink: "#10283c",
    muted: "#486071",
    accent: "#006852",
    line: "#d6e1de",
  },
  dark: {
    paper: "#0a1825",
    panel: "#132838",
    ink: "#f3faf9",
    muted: "#b0c7cd",
    accent: "#78e5c3",
    line: "#385461",
  },
};
export const sizes = { gap: 16, radius: 20, title: 30, body: 16, touch: 48 };
export const navigation = ["home", "wallet", "qr", "history", "profile"] as const;
export const labels = {
  en: ["Home", "Wallet", "My QR", "Activity", "Profile"],
  hi: ["होम", "वॉलेट", "मेरा क्यूआर", "गतिविधि", "प्रोफ़ाइल"],
} as const;
export const notice = "Development preview. Identity verification is unavailable.";
export const pages = {
  home: [
    "Your identity",
    "Choose what to share. A business needs your permission before it can see a claim.",
    [
      ["Show my QR", "qr"],
      ["Review a request", "consent"],
      ["Explore onboarding", "splash"],
    ],
  ],
  splash: [
    "HTP Wallet",
    "One wallet for your identity. Try the journey with fictional details.",
    [["Get started", "intro"]],
  ],
  intro: [
    "Share less",
    "Prove you meet an age requirement without handing over your date of birth.",
    [
      ["Create a demo account", "register"],
      ["Sign in", "login"],
    ],
  ],
  register: [
    "Create an account",
    "Use the sample address mira@example.invalid. No message will be sent.",
    [["Use sample address", "otp"]],
  ],
  login: [
    "Welcome back",
    "Explore sign-in with a fictional passkey. No device prompt will appear.",
    [
      ["Simulate sign-in", "home"],
      ["Recover access", "recovery"],
    ],
  ],
  otp: [
    "Check your inbox",
    "In the live flow you would enter a one-time code here. Never share a code with another person.",
    [["Simulate code check", "passkey"]],
  ],
  passkey: [
    "Add a passkey",
    "A passkey would let you sign in with your device lock. This tour creates no keys.",
    [["Finish the tour", "home"]],
  ],
  wallet: [
    "Identity wallet",
    "One sample credential. Only you can see these details in the demo.",
    [
      ["View credential", "details"],
      ["Show my QR", "qr"],
    ],
  ],
  details: [
    "Age credential",
    "Demo issuer · Example Registry. Sample claim · Age 18 or over. No birth date or ID number is stored.",
    [["Back to wallet", "wallet"]],
  ],
  qr: [
    "My QR",
    "A live reference would expire after 60 seconds. This illustration cannot be scanned.",
    [
      ["Simulate a scan", "scan"],
      ["Cancel", "home"],
    ],
  ],
  scan: [
    "Scan a code",
    "Example verifier view. The camera stays off. A scan alone discloses nothing.",
    [
      ["Preview the request", "consent"],
      ["Cancel", "home"],
    ],
  ],
  consent: [
    "Share your age status?",
    "Cedar Hall · Fictional venue. For event admission, staff want to know only whether you are 18 or over. They would use the answer at the door and discard it after entry. The example request expires in 60 seconds. You may decline.",
    [
      ["Simulate approval", "approved"],
      ["Decline", "denied"],
    ],
  ],
  approved: [
    "Approval preview",
    "Cedar Hall would receive only the age threshold result after a security check. No information was sent.",
    [["View activity", "history"]],
  ],
  denied: [
    "Request declined",
    "No information was shared with Cedar Hall. You can close this example now.",
    [["Return home", "home"]],
  ],
  history: [
    "Activity",
    "Sample history · Cedar Hall requested an age check. Your demo choices are never saved.",
    [["Review example", "consent"]],
  ],
  profile: [
    "Profile",
    "Mira · Fictional account",
    [
      ["Manage devices", "devices"],
      ["Notifications", "notifications"],
      ["Security", "security"],
      ["Privacy", "privacy"],
      ["Help and support", "help"],
      ["Try sign-in", "login"],
    ],
  ],
  devices: [
    "Your devices",
    "Sample phone · This session. Removing a device would end its access.",
    [["Review security", "security"]],
  ],
  notifications: [
    "Notifications",
    "One sample request awaits review. Open the wallet to see the details.",
    [["Review request", "consent"]],
  ],
  security: [
    "Security centre",
    "Use a passkey and review trusted devices regularly.",
    [
      ["Learn about passkeys", "passkey"],
      ["Review devices", "devices"],
      ["Recover access", "recovery"],
    ],
  ],
  privacy: [
    "Privacy controls",
    "Check who is requesting data and how long they will keep it. Revoking future access cannot erase earlier disclosures.",
    [["Review activity", "history"]],
  ],
  recovery: [
    "Recover access",
    "Use a trusted device or an independent identity check. A phone number alone cannot restore access.",
    [
      ["Explore support", "help"],
      ["Back to sign-in", "login"],
    ],
  ],
  help: [
    "Help and support",
    "Lost your phone? Review devices from a trusted session. Never send a passkey or code to support.",
    [
      ["Review devices", "devices"],
      ["Back to profile", "profile"],
    ],
  ],
} as const;
export type Screen = keyof typeof pages;

export type Locale = keyof typeof labels;
type Localized = { [K in Screen]: readonly [string, string, readonly string[]] };
const hindi: Localized = {
  home: [
    "आपकी पहचान",
    "आप तय करें कि क्या साझा करना है। कोई भी संस्था आपकी अनुमति के बाद ही जानकारी देख सकती है।",
    ["मेरा क्यूआर दिखाएँ", "अनुरोध देखें", "शुरुआत कैसे करें"],
  ],
  splash: ["HTP वॉलेट", "आपकी पहचान के लिए एक वॉलेट। काल्पनिक जानकारी के साथ इसे आज़माएँ।", ["शुरू करें"]],
  intro: [
    "कम जानकारी साझा करें",
    "जन्मतिथि बताए बिना साबित करें कि आपकी उम्र तय सीमा से अधिक है।",
    ["डेमो खाता बनाएँ", "साइन इन करें"],
  ],
  register: [
    "खाता बनाएँ",
    "उदाहरण के लिए mira@example.invalid का उपयोग करें। कोई संदेश नहीं भेजा जाएगा।",
    ["उदाहरण का पता चुनें"],
  ],
  login: [
    "फिर से स्वागत है",
    "काल्पनिक पासकी से साइन इन करना आज़माएँ। डिवाइस पर कोई संदेश नहीं आएगा।",
    ["साइन इन का डेमो", "खाता वापस पाएँ"],
  ],
  otp: [
    "इनबॉक्स देखें",
    "असली प्रक्रिया में यहाँ एक बार इस्तेमाल होने वाला कोड डालेंगे। कभी भी अपना कोड किसी को न बताएँ।",
    ["कोड जाँच का डेमो"],
  ],
  passkey: [
    "पासकी जोड़ें",
    "पासकी से आप डिवाइस लॉक का उपयोग करके साइन इन कर सकते हैं। डेमो में कोई पासकी नहीं बनेगी।",
    ["डेमो पूरा करें"],
  ],
  wallet: [
    "पहचान वॉलेट",
    "एक नमूना प्रमाण। इस डेमो में इसका विवरण केवल आपको दिखता है।",
    ["प्रमाण देखें", "मेरा क्यूआर दिखाएँ"],
  ],
  details: [
    "आयु का प्रमाण",
    "जारीकर्ता · उदाहरण रजिस्ट्री। नमूना · आयु 18 वर्ष या अधिक। जन्मतिथि या पहचान संख्या सहेजी नहीं जाती।",
    ["वॉलेट पर लौटें"],
  ],
  qr: [
    "मेरा क्यूआर",
    "असली कोड 60 सेकंड में समाप्त हो जाएगा। इस चित्र को स्कैन नहीं किया जा सकता।",
    ["स्कैन का डेमो", "रद्द करें"],
  ],
  scan: [
    "कोड स्कैन करें",
    "जाँचकर्ता का उदाहरण। कैमरा बंद रहेगा। केवल स्कैन करने से कोई जानकारी साझा नहीं होती।",
    ["अनुरोध का पूर्वावलोकन", "रद्द करें"],
  ],
  consent: [
    "आयु की पुष्टि साझा करें?",
    "सीडर हॉल एक काल्पनिक स्थल है। कार्यक्रम में प्रवेश के लिए कर्मचारी केवल यह जानना चाहते हैं कि आपकी आयु 18 वर्ष या अधिक है या नहीं। उत्तर का उपयोग दरवाज़े पर होगा और प्रवेश के बाद उसे मिटा दिया जाएगा। नमूना अनुरोध 60 सेकंड में समाप्त होगा। आप मना कर सकते हैं।",
    ["अनुमति का डेमो", "मना करें"],
  ],
  approved: [
    "अनुमति का पूर्वावलोकन",
    "सुरक्षा जाँच के बाद सीडर हॉल को केवल आयु सीमा का उत्तर मिलता। कोई जानकारी नहीं भेजी गई।",
    ["गतिविधि देखें"],
  ],
  denied: [
    "अनुरोध अस्वीकार किया",
    "सीडर हॉल के साथ कोई जानकारी साझा नहीं हुई। आप यह उदाहरण बंद कर सकते हैं।",
    ["होम पर लौटें"],
  ],
  history: [
    "गतिविधि",
    "नमूना इतिहास · सीडर हॉल ने आयु की जाँच का अनुरोध किया। आपके डेमो के विकल्प सहेजे नहीं जाते।",
    ["उदाहरण देखें"],
  ],
  profile: [
    "प्रोफ़ाइल",
    "मीरा · काल्पनिक खाता",
    ["डिवाइस प्रबंधित करें", "सूचनाएँ", "सुरक्षा", "गोपनीयता", "सहायता", "साइन इन आज़माएँ"],
  ],
  devices: [
    "आपके डिवाइस",
    "नमूना फ़ोन · वर्तमान सत्र। डिवाइस हटाने पर उस पर खाते का उपयोग बंद हो जाएगा।",
    ["सुरक्षा देखें"],
  ],
  notifications: ["सूचनाएँ", "एक नमूना अनुरोध बाकी है। विवरण के लिए वॉलेट खोलें।", ["अनुरोध देखें"]],
  security: [
    "सुरक्षा केंद्र",
    "पासकी का उपयोग करें और भरोसेमंद डिवाइस की नियमित जाँच करें।",
    ["पासकी के बारे में जानें", "डिवाइस देखें", "खाता वापस पाएँ"],
  ],
  privacy: [
    "गोपनीयता नियंत्रण",
    "देखें कि जानकारी कौन माँग रहा है और कब तक रखेगा। आगे की अनुमति वापस लेने से पहले साझा की गई जानकारी नहीं मिटती।",
    ["गतिविधि की जाँच करें"],
  ],
  recovery: [
    "खाता वापस पाएँ",
    "भरोसेमंद डिवाइस या अलग पहचान जाँच का उपयोग करें। केवल फ़ोन नंबर से खाता वापस नहीं मिलेगा।",
    ["सहायता देखें", "साइन इन पर लौटें"],
  ],
  help: [
    "सहायता",
    "फ़ोन खो गया? भरोसेमंद सत्र से डिवाइस देखें। सहायता टीम को कभी पासकी या कोड न भेजें।",
    ["डिवाइस देखें", "प्रोफ़ाइल पर लौटें"],
  ],
};
export const words = {
  en: {
    brand: "HTP Wallet",
    demo: "SYNTHETIC DEMO",
    sample: "HTP / SAMPLE",
    illustration: "Illustration only",
    claim: "Age 18 or over",
    inactive: "No active reference",
    issuer: "Example Registry",
    quick: "Quick actions",
    next: "Next steps",
    light: "Light mode",
    dark: "Dark mode",
    notice,
    language: "हिन्दी",
    states: "Preview states",
    close: "Close previews",
    reset: "Back to demo",
    retry: "Try again",
    login: "Sign in",
    expired: "Request expired",
    again: "Start a new example",
    timed: "This example has ended. No information was shared.",
    invalid: "Try an invalid sample",
    wrong: "The sample code did not match. Retry with the demo code.",
    demoCode: "Sample code · 482016",
    cancel: "Cancel",
  },
  hi: {
    brand: "HTP वॉलेट",
    demo: "काल्पनिक डेमो",
    sample: "HTP / नमूना",
    illustration: "केवल चित्र",
    claim: "आयु 18 वर्ष या अधिक",
    inactive: "कोई सक्रिय कोड नहीं",
    issuer: "उदाहरण रजिस्ट्री",
    quick: "त्वरित विकल्प",
    next: "अगले चरण",
    light: "लाइट मोड",
    dark: "डार्क मोड",
    notice: "विकास का पूर्वावलोकन। पहचान जाँच उपलब्ध नहीं है।",
    language: "English",
    states: "अलग स्थितियाँ देखें",
    close: "पूर्वावलोकन बंद करें",
    reset: "डेमो पर लौटें",
    retry: "फिर कोशिश करें",
    login: "साइन इन करें",
    expired: "अनुरोध समाप्त",
    again: "नया उदाहरण शुरू करें",
    timed: "यह उदाहरण समाप्त हो गया। कोई जानकारी साझा नहीं हुई।",
    invalid: "गलत नमूना आज़माएँ",
    wrong: "नमूना कोड मेल नहीं खाया। डेमो कोड के साथ फिर कोशिश करें।",
    demoCode: "नमूना कोड · 482016",
    cancel: "रद्द करें",
  },
} as const;
export const situations = {
  loading: [
    ["Loading", "Preparing the example. You can cancel safely."],
    ["लोड हो रहा है", "उदाहरण तैयार हो रहा है। आप इसे रद्द कर सकते हैं।"],
  ],
  empty: [
    ["Nothing here yet", "There are no sample records for this view."],
    ["अभी कोई जानकारी नहीं", "इस स्क्रीन के लिए कोई नमूना रिकॉर्ड नहीं है।"],
  ],
  error: [
    ["Could not load", "The demo could not finish. Nothing was sent. Retry safely."],
    ["लोड नहीं हुआ", "डेमो पूरा नहीं हुआ। कुछ नहीं भेजा गया। फिर कोशिश करें।"],
  ],
  success: [
    ["Demo complete", "The example finished. No real changes were made."],
    ["डेमो पूरा हुआ", "उदाहरण पूरा हुआ। कोई असली बदलाव नहीं हुआ।"],
  ],
  offline: [
    ["Offline", "Reconnect before continuing. No action has been queued."],
    ["ऑफ़लाइन", "आगे बढ़ने के लिए इंटरनेट से जुड़ें। कोई कार्रवाई कतार में नहीं है।"],
  ],
  disabled: [
    ["Unavailable", "This action is paused in the demo. No data will be shared."],
    ["उपलब्ध नहीं", "डेमो में यह कार्रवाई रुकी है। कोई जानकारी साझा नहीं होगी।"],
  ],
  permission: [
    ["Permission denied", "Access is blocked. Review permissions before trying again."],
    ["अनुमति नहीं मिली", "उपयोग रोका गया है। फिर कोशिश करने से पहले अनुमतियाँ देखें।"],
  ],
  session: [
    ["Session expired", "Sign in again to continue. Previous approvals cannot be reused."],
    ["सत्र समाप्त", "आगे बढ़ने के लिए फिर साइन इन करें। पुरानी अनुमति दोबारा उपयोग नहीं हो सकती।"],
  ],
} as const;
export type Situation = keyof typeof situations;
export const scenarios = Object.keys(situations) as Situation[];
export function localPage(screen: Screen, locale: Locale) {
  const [title, body, links] = pages[screen];
  const [hiTitle, hiBody, hiLinks] = hindi[screen];
  return {
    title: locale === "en" ? title : hiTitle,
    body: locale === "en" ? body : hiBody,
    actions: links.map(([text, target], index) => ({
      text: locale === "en" ? text : hiLinks[index],
      target,
    })),
  };
}
export function timed(screen: Screen) {
  return screen === "qr" || screen === "consent";
}
export function isExpired(screen: Screen, start: number, now: number) {
  return timed(screen) && (now - start >= 60000 || now < start);
}
