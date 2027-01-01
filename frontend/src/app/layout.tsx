import type { Metadata } from "next";
import { Inter, Manrope } from "next/font/google";
import { AppProviders } from "@/components/providers/QueryProvider";
import "./globals.css";

const manrope = Manrope({
  subsets: ["latin"],
  weight: ["500", "600", "700", "800"],
  variable: "--font-manrope",
});

const inter = Inter({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-inter",
});

export const metadata: Metadata = {
  title: "Reroute AI — Your plans change. Your trip adapts.",
  description:
    "An intelligent travel companion that plans your journey, responds to disruptions, and keeps your trip on track.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${manrope.variable} ${inter.variable}`}>
      <body className="min-h-screen bg-[#F8FAF9] text-[#102A43] antialiased">
        <AppProviders>{children}</AppProviders>
      </body>
    </html>
  );
}
