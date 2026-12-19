import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import { AppShell } from "@/components/AppShell";

export const metadata: Metadata = {
  title: "PROSAIL Inversion Studio",
  description:
    "Physics-based vegetation parameter retrieval from Sentinel-2 reflectance",
  icons: { icon: "/favicon.svg" },
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    

src/app/page.tsx
import { redirect } from "next/navigation";

export default function HomePage() {
  redirect("/synthetic");
}
