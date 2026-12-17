import type { Metadata } from "next";
import { IBM_Plex_Mono, Vazirmatn } from "next/font/google";
import type { ReactNode } from "react";
import "./globals.css";

const vazirmatn = Vazirmatn({
  subsets: ["arabic", "latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-vazirmatn",
  display: "swap",
});

const ibmMono = IBM_Plex_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-ibm-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "PROSAIL Inversion Studio | آزمایشگاه علمی بازیابی EWT",
  description:
    "نرم‌افزار علمی تعاملی بازیابی پارامترهای زیوفیزیکی پوشش گیاهی و تخمین ضخامت معادل آب برگ (EWT) از داده‌های Sentinel-2 L2A با مدل فیزیکی PROSPECT-5B + 4SAIL",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    
        {children}
      
  );
}


src/app/page.tsx
import { StudioShell } from "@/components/StudioShell";

export default function HomePage() {
  return <StudioShell />;
}
