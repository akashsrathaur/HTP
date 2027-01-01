export default function Home() {
  return (
    <main
      style={{
        maxWidth: 480,
        margin: "10vh auto",
        padding: "1.5rem",
        font: "1rem/1.6 system-ui",
        color: "#10283c",
      }}
    >
      <strong style={{ color: "#006852" }}>Development preview · Synthetic only</strong>
      <h1>HTP admin</h1>
      <p>
        Sign in with your assigned operator account and choose Open review dashboard. Confirm with your
        passkey to begin a five-minute session.
      </p>
      <p>
        Reviewers check businesses. Risk operators investigate reports and incidents. Support handles wallet
        tickets. Auditors can read recent events. A second operator must approve suspensions, restoration and
        business decisions.
      </p>
      <a
        href="http://localhost:8123/account"
        style={{
          display: "inline-block",
          padding: "12px 20px",
          background: "#006852",
          color: "white",
          borderRadius: 12,
        }}
      >
        Sign in to HTP
      </a>
    </main>
  );
}
