import type { Metadata } from "next";
import { AuthProvider } from "@/lib/auth";
import "./globals.css";

export const metadata: Metadata = {
  title: "ORBIT — Industrial Intelligence Platform",
  description:
    "ORBIT helps manufacturers monitor equipment, detect visual defects, identify abnormal machine behaviour and coordinate maintenance — with traceable evidence for every AI output.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-graphite text-warm antialiased">
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
