import Link from "next/link";
import "./public.css";

export const pages: Record<string, [string, string, ...[string, string][]]> = {
  "how-it-works": [
    "How it works",
    "Follow one request from your wallet to a receipt.",
    [
      "Choose a credential",
      "Open a verified demo credential. Show its disposable QR only when you’re ready. The code carries a random reference.",
    ],
    [
      "Read the request",
      "Check who is asking, why and exactly what they want. Scanning alone releases nothing. Decline any request you didn’t expect.",
    ],
    [
      "Confirm or decline",
      "Approve with your browser passkey. Withdraw before completion from consent history. Once completed, sharing cannot be undone.",
    ],
  ],
  features: [
    "Features",
    "Tools for sharing one detail at a time.",
    ["Identity wallet", "Add a fictional credential, check its verification state, renew it or revoke it."],
    [
      "Disposable QR",
      "Replace a code to invalidate the previous one. A completed check cannot be used again.",
    ],
    [
      "Decision history",
      "See approvals, declines and receipts. A verifier’s history excludes released values.",
    ],
  ],
  individuals: [
    "For individuals",
    "Check what a business will learn before you decide.",
    [
      "At the door",
      "An age check can return yes or no without showing your date of birth. A badge request shares a name instead. Read the request carefully.",
    ],
    [
      "On Android",
      "Pair from your passkey account. A phone link lasts up to ten minutes. Leaving the app closes the wallet.",
    ],
    [
      "After sharing",
      "Check your history for a receipt. Withdraw an approval while the request is still open.",
    ],
  ],
  businesses: [
    "For businesses",
    "Request only what your approved business purpose allows.",
    [
      "Apply",
      "Choose a fictional profile in Organization portal. A separate reviewer checks the registry and approves or declines the application.",
    ],
    [
      "Invite staff",
      "Use the recipient’s temporary staff code. Grant scanning, access to their own receipts, or both.",
    ],
    [
      "Verify",
      "Select an approved purpose before scanning. Wait for consent and complete the verification once. Suspend access when roles change.",
    ],
  ],
  security: [
    "Security",
    "Keep your passkeys and recovery kit separate.",
    [
      "Secure access",
      "Sign in with a passkey. Important changes require another confirmation. Never share a pairing code or recovery key.",
    ],
    [
      "Lost a device?",
      "From a trusted browser, disconnect mobile links, remove the missing device’s passkey and sign out everywhere.",
    ],
    [
      "Recover access",
      "Use the recovery key and separate recovery passkey created during setup. Register a replacement passkey and prepare a new kit.",
    ],
  ],
  privacy: [
    "Privacy",
    "See the boundary between a request and a disclosure.",
    [
      "Before scanning",
      "The QR reference does not contain a document number. A scan creates a request, not a result.",
    ],
    [
      "Before approval",
      "Read the exact field. A yes or no answer is different from releasing a name or address.",
    ],
    [
      "After approval",
      "In consent history, withdraw a pending approval or review a completed receipt. Use Privacy centre for export or deletion.",
    ],
  ],
  developers: [
    "Developers",
    "Explore the local HTP preview with synthetic fixtures.",
    [
      "Local services",
      "The web account uses localhost port 8123 and the API uses port 8124. GET /api/v1/ready checks the database revision and Redis availability.",
    ],
    [
      "Verification flow",
      "Use separate wallet and staff profiles. Test rejection, expiry and repeated completion before relying on a flow.",
    ],
    [
      "Safe diagnostics",
      "Use docs/API.md and docs/TESTING.md in the repository. Never log tokens, codes, claim values or camera frames. No public API keys are issued.",
    ],
  ],
  faq: [
    "Frequently asked questions",
    "Answers about the local demo.",
    [
      "Is HTP a government document?",
      "No. HTP is a development preview with fictional data. It cannot establish real identity or eligibility.",
    ],
    ["Does a scan share my details?", "No. A business can complete a request only after you approve it."],
    ["Can I undo sharing?", "You can withdraw before completion. A completed disclosure cannot be recalled."],
    [
      "Why did my code stop working?",
      "A code can expire, be replaced or already be used. Generate a new one only for a request you recognize.",
    ],
  ],
  contact: [
    "Contact",
    "Prepare a report for the person running your preview.",
    [
      "What to include",
      "Describe the screen, expected outcome and error message. Include your browser and device type.",
    ],
    ["What to leave out", "Remove personal details, QR images, tokens, recovery keys and pairing codes."],
    [
      "Where to send it",
      "Use the private channel your demo organizer provided. This preview has no external inbox. Nothing typed here is sent.",
    ],
  ],
  terms: [
    "Terms and conditions",
    "Conditions for using the development preview.",
    [
      "Demo use only",
      "Use fictional information and test accounts you control. Do not use HTP for real eligibility, legal identification or regulated decisions.",
    ],
    [
      "Respect consent",
      "Only request approved information for the stated purpose. Do not retain, copy or redistribute results.",
    ],
    [
      "Availability",
      "Local test records disappear when the disposable service stops. Do not depend on this preview for permanent records.",
    ],
  ],
  "privacy-policy": [
    "Privacy policy",
    "How the local development preview handles information.",
    [
      "What is processed",
      "The service uses fictional profiles, passkey public keys, session records, consent decisions and synthetic verification results. Private passkey keys stay with the authenticator.",
    ],
    [
      "Retention",
      "Completed results can be viewed for up to five minutes. Receipt history expires 24 hours after request expiry. Account alerts expire after seven days. Cleanup runs periodically.",
    ],
    [
      "Device services",
      "Camera decoding happens on the device. Optional remote alerts use a delivery address and generic message through Apple or Firebase. Remote delivery is off by default.",
    ],
    [
      "Your controls",
      "Disconnect devices, withdraw pending approvals or use Privacy centre to export or delete. Completed disclosures cannot be recalled.",
    ],
  ],
  support: [
    "Support",
    "Resolve common problems without sharing account secrets.",
    [
      "Account unavailable",
      "Start the local account preview and use localhost port 8123. Retry after the service is ready.",
    ],
    [
      "Camera blocked",
      "Allow camera access for the app or browser in device settings. Select the correct staff purpose and scan a fresh code.",
    ],
    [
      "Connection lost",
      "Restore the connection and refresh the wallet. Check history before repeating any action. Link again if the wallet locked.",
    ],
  ],
};
const links = Object.keys(pages);
export function Site({ slug }: { slug?: string }) {
  const page = slug ? pages[slug] : null;
  const link = (key: string) => (
    <Link key={key} href={"/" + key}>
      {pages[key][0]}
    </Link>
  );
  return (
    <div className="publicSite">
      <a href="#content" className="skip">
        Skip to content
      </a>
      <header>
        <Link href="/" className="brand">
          <span aria-hidden="true">H</span> HTP
        </Link>
        <nav aria-label="Explore">{["how-it-works", "individuals", "businesses", "security"].map(link)}</nav>
        <Link className="cta" href="/account">
          Open account ↗
        </Link>
      </header>
      <main id="content">
        {page ? (
          <article>
            <Link href="/">← Home</Link>
            <h1>{page[0]}</h1>
            <p>{page[1]}</p>
            {page.slice(2).map(([title, text]) => (
              <section key={title}>
                <h2>{title}</h2>
                <p>{text}</p>
              </section>
            ))}
            <div className="actions">
              <Link href="/android">Android guide</Link>
              {link(slug === "support" ? "contact" : "support")}
              <Link href="/wallet">Try the wallet →</Link>
            </div>
          </article>
        ) : (
          <>
            <div className="intro">
              <div>
                <small>PRIVATE BY CHOICE · SYNTHETIC DEMO</small>
                <h1>
                  Prove your age.
                  <br />
                  <em>
                    Keep your
                    <br />
                    birthday private.
                  </em>
                </h1>
                <p>
                  See who’s asking and why. Share a yes or no answer when a business needs to check your age.
                </p>
                <div className="actions">
                  <Link href="/wallet" className="cta">
                    Try the wallet →
                  </Link>
                  {link("how-it-works")}
                </div>
              </div>
              <div className="scene">
                <div className="proof">
                  <small>HTP　 /　 SAMPLE REQUEST</small>
                  <div className="seal" aria-hidden="true">
                    ✓
                  </div>
                  <h2>Age 18 or older?</h2>
                  <p>Cedar Hall · Entry check</p>
                  <hr />
                  <strong>Shared if approved</strong>
                  <p>Yes or no only</p>
                </div>
              </div>
            </div>
            <section className="steps">
              {pages["how-it-works"].slice(2).map(([title, text], i) => (
                <div key={title}>
                  <small>0{i + 1}</small>
                  <h2>{title}</h2>
                  <p>{text}</p>
                </div>
              ))}
            </section>
          </>
        )}
      </main>
      <footer>
        <strong>HTP · Development preview</strong>
        <p>Fictional credentials only. HTP is not a government document.</p>
        <nav aria-label="All pages">
          {links.map(link)}
          <Link href="/android">Android guide</Link>
        </nav>
      </footer>
    </div>
  );
}
