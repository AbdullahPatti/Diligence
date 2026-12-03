import type { Metadata } from "next";
import { Instrument_Serif } from "next/font/google";
import Shell from "@/components/Shell";
import "./globals.css";

// Headlines in a serif. Body text uses the device's system font: SF Pro on Apple devices.
// (SF Pro's licence doesn't allow serving it as a web font, so we ask the device for it.)
const serif = Instrument_Serif({ weight: "400", style: ["normal", "italic"], subsets: ["latin"], variable: "--font-serif", display: "swap" });

export const metadata: Metadata = {
  title: "Diligence · PSX research, explained",
  description: "Ask about any Pakistan Stock Exchange company. Real numbers, checked, in plain English.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={serif.variable}>
      <body><Shell>{children}</Shell></body>
    </html>
  );
}
