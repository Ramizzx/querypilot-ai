import type { Metadata } from "next";
import { GeistSans } from "geist/font/sans";
import { GeistMono } from "geist/font/mono";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "QueryPilot AI — Verified analytics", template: "%s | QueryPilot AI" },
  description: "Investigate business questions with read-only SQL, evidence-linked reports and an observable workflow.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className={GeistSans.variable + " " + GeistMono.variable}>
      <body>{children}</body>
    </html>
  );
}
