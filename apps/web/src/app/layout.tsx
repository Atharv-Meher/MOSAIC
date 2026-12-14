import type { Metadata } from "next";
import "katex/dist/katex.min.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "MOSAIC 2.0 — Multimodal Scientific & Analytical Workbench",
  description:
    "Typed Mathematical IR, bounded tool orchestration, RetrievalOS provenance, and independent verification.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
