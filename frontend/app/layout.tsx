import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ReelGenius AI — Your content, in motion",
  description: "A thoughtful workspace for discovering, shaping, scheduling and learning from social content.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
