import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "MOVE, PLEASE! | Festival operations",
  description: "Live festival crowd operations and sponsor insights",
  appleWebApp: { capable: true, statusBarStyle: "black-translucent", title: "MOVE, PLEASE!" },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
