import type { Metadata } from "next";
import { Outfit, Work_Sans } from "next/font/google";
import { themeInitScript } from "@/components/ThemeToggle";
import "./globals.css";

// Self-hosted at build time by next/font (no request to Google from the visitor's browser).
const display = Outfit({ subsets: ["latin"], variable: "--font-display", display: "swap" });
const body = Work_Sans({ subsets: ["latin"], variable: "--font-body", display: "swap" });

export const metadata: Metadata = {
  title: "Tariff Tutor — Utility Bill Decoder",
  description: "Upload a K-Electric, LESCO or IESCO bill, see its details and ask questions about it.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // the theme class is set on <html> before hydration by the inline script, so React must not warn about it
    <html lang="en" className={`${display.variable} ${body.variable} h-full antialiased`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeInitScript }} />
      </head>
      <body className="min-h-full font-sans text-foreground">{children}</body>
    </html>
  );
}
