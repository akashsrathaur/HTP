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
      <h1>HTP verifier</h1>
      <p>
        Sign in with an approved demo verifier account. Choose Scan with camera and point it at the wallet’s
        disposable QR.
      </p>
      <p>Scanning starts a request. Wait for the wallet owner’s permission before completing verification.</p>
      <a
        style={{
          display: "inline-block",
          padding: "12px 20px",
          background: "#006852",
          color: "white",
          borderRadius: 12,
        }}
        href="http://localhost:8123/account"
      >
        Open verifier account
      </a>
    </main>
  );
}
