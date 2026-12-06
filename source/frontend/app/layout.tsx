import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Tariff Tutor — Utility Bill Decoder",
  description: "Upload a K-Electric, LESCO or IESCO bill, see its details and ask questions about it.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full bg-muted/30 font-sans text-foreground">{children}</body>
    </html>
  );
}
