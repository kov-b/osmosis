import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "Osmosis — Circadian Routine & Lifestyle Compiler",
  description:
    "Dual-axis circadian routine compiler governed by cognitive load budgets and forgiving automaticity EMA.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: ReactNode;
}>) {
  return (
    <html lang="en" data-theme="dark">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
