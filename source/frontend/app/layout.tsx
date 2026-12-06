import type { Metadata } from "next";
import { themeInitScript } from "@/components/ThemeToggle";
import "./globals.css";

export const metadata: Metadata = {
  title: "Tariff Tutor — Utility Bill Decoder",
  description: "Upload a K-Electric, LESCO or IESCO bill, see its details and ask questions about it.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // the theme class is set on <html> before hydration by the inline script, so React must not warn about it
    <html lang="en" className="h-full antialiased" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeInitScript }} />
      </head>
      <body className="min-h-full bg-muted/30 font-sans text-foreground">{children}</body>
    </html>
  );
}
