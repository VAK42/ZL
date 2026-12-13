import { ConfirmProvider } from "@/components/ConfirmProvider";
import { SWRProvider } from "@/components/SWRProvider";
import { ThemeProvider } from "@/components/ThemeProvider";
import { Toaster } from "@/components/ui/sonner";
import type { Metadata, Viewport } from "next";
import { Be_Vietnam_Pro } from "next/font/google";
import { cn } from "@/lib/utils";
import "./globals.css";
const beVietnamPro = Be_Vietnam_Pro({
  subsets: ["latin", "vietnamese"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-be-vietnam-pro",
  display: "swap",
});
export const viewport: Viewport = {
  colorScheme: "light dark",
};
const themeInitScript = `(() => {
  try {
    const t = localStorage.getItem("theme");
    const isDark = t === "dark" || (t === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches);
    const root = document.documentElement;
    root.classList.toggle("dark", isDark);
    root.style.colorScheme = isDark ? "dark" : "light";
  } catch {}
})();`;
export const metadata: Metadata = {
  title: "ADA Zalo Automator",
  description: "ADA Zalo Automator — Nền Tảng Tự Động Hóa Tiếp Thị Đa Kênh Trên Zalo",
  icons: {
    icon: [
      { url: "/favicon.ico" },
      { url: "/favicon.png", type: "image/png" },
      { url: "/icon.png", type: "image/png" },
    ],
    shortcut: "/favicon.ico",
    apple: "/appleTouchIcon.png",
  },
};
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="vi" suppressHydrationWarning className={cn("font-sans overflow-auto", beVietnamPro.variable)}>
      <head>
        <meta httpEquiv="Cache-Control" content="no-store, no-cache, must-revalidate, max-age=0" />
        <meta httpEquiv="Pragma" content="no-cache" />
        <meta httpEquiv="Expires" content="0" />
        <script dangerouslySetInnerHTML={{ __html: themeInitScript }} />
      </head>
      <body className="min-w-0 w-full min-h-dvh antialiased bg-background text-foreground">
        <ThemeProvider
          attribute="class"
          defaultTheme="light"
          enableSystem
          disableTransitionOnChange
        >
          <SWRProvider>
            <ConfirmProvider>
              {children}
              <Toaster richColors position="bottom-right" duration={3500} visibleToasts={4} />
            </ConfirmProvider>
          </SWRProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}