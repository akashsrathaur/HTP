import type { ReactNode } from "react";

export const metadata = {
  title: "HTP · verifier",
  robots: { index: false, follow: false },
};

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
