type Copy = Record<string, [string, string]>;
const claims: Copy = {
  synthetic_credential_valid: ["Credential validity", "प्रमाणपत्र की वैधता"],
  age_over_18: ["Age 18 or older · yes or no", "आयु 18 वर्ष या अधिक · हाँ या नहीं"],
  identity_verified: ["Identity verified · yes or no", "पहचान सत्यापित · हाँ या नहीं"],
  verified_name: ["Verified name", "सत्यापित नाम"],
  verified_address: ["Verified delivery address", "सत्यापित डिलीवरी पता"],
  regulated_clearance: ["Simulated clearance · yes or no", "डेमो मंज़ूरी · हाँ या नहीं"],
};
export const purposes: Copy = {
  demo_entry: ["Check admission at the door", "प्रवेश द्वार पर पात्रता जाँच"],
  adult_entry: ["Check age eligibility for entry", "प्रवेश के लिए आयु जाँच"],
  identity_check: ["Confirm the parcel recipient", "पार्सल प्राप्तकर्ता की पुष्टि"],
  badge_print: ["Print a visitor badge", "आगंतुक बैज प्रिंट करना"],
  sample_delivery: ["Route a sample parcel", "डेमो पार्सल की डिलीवरी"],
  sandbox_review: ["Run a fictional compliance check", "काल्पनिक अनुपालन जाँच"],
};
const categories: Copy = {
  venue: ["Event venue", "कार्यक्रम स्थल"],
  delivery: ["Delivery service", "डिलीवरी सेवा"],
  compliance: ["Sandbox reviewer", "डेमो समीक्षक"],
};
export type Scope = { requested: string; purpose: string; name: string; category: string; deleteAt: string };
export function claimLabel(key: string, hi: boolean) {
  return claims[key]?.[hi ? 1 : 0] ?? "—";
}
export function details(scope: Partial<Scope>, hi: boolean) {
  const i = hi ? 1 : 0;
  const until = scope.deleteAt ? new Date(scope.deleteAt).toLocaleString(hi ? "hi-IN" : "en-IN") : "—";
  return [
    [scope.name, categories[scope.category ?? ""]?.[i]].join(" · "),
    claimLabel(scope.requested ?? "", hi),
    purposes[scope.purpose ?? ""]?.[i],
    hi
      ? "पूरा होने पर परिणाम 5 मिनट तक। रिकॉर्ड की समय सीमा " + until
      : "If completed, result available for up to 5 minutes. Records expire by " + until,
  ].join("\n");
}
