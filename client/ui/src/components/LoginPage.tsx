"use client";
import { Bot, Check, Cpu, Download, Eye, EyeOff, Flame, Loader2, Lock, Mail, MessagesSquare, ShieldCheck, Users } from "lucide-react";
import { APIClient, APIURL, getAPIErrorMessage } from "@/API/axios";
import React, { useEffect, useRef, useState } from "react";
import { LicenseInfo, UpdateInfo } from "@/types/zalo";
import { ThemeToggle } from "@/components/ThemeToggle";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
interface LoginPageProps {
  license: LicenseInfo | null;
  installedVersion: string;
  availableUpdate: UpdateInfo | null;
  onOpenUpdateModal: () => void;
  onSuccess: () => Promise<void>;
}
const bannerFeatures = [
  {
    icon: Users,
    title: "Đa Tài Khoản & Proxy Riêng",
    desc: "Profile Chromium Độc Lập Cho Từng Tài Khoản, An Toàn Tuyệt Đối",
  },
  {
    icon: MessagesSquare,
    title: "Live Inbox Tập Trung",
    desc: "Quản Lý Toàn Bộ Hội Thoại Khách Hàng Trên 1 Màn Hình Duy Nhất",
  },
  {
    icon: Bot,
    title: "AI Tự Động Trả Lời 24/7",
    desc: "Đọc Hiểu Ngữ Cảnh Hội Thoại & Phản Hồi Khách Hàng Tự Nhiên",
  },
  {
    icon: Flame,
    title: "Nuôi Nick Tương Tác Chéo",
    desc: "Kịch Bản Hội Thoại Tự Nhiên Giúp Tài Khoản Hoạt Động Ổn Định",
  },
];
export function LoginPage({
  license,
  installedVersion,
  availableUpdate,
  onOpenUpdateModal,
  onSuccess,
}: LoginPageProps) {
  const [email, setEmail] = useState(license?.session?.email || "");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const prefilledRef = useRef(Boolean(license?.session?.email));
  const shownRevokedReasonRef = useRef<string | null>(null);
  useEffect(() => {
    if (!prefilledRef.current && license?.session?.email) {
      prefilledRef.current = true;
      setEmail(license.session.email);
    }
  }, [license?.session?.email]);
  useEffect(() => {
    const reason = license?.revokedReason?.trim();
    if (reason && shownRevokedReasonRef.current !== reason) {
      shownRevokedReasonRef.current = reason;
      toast.error(reason, { id: "license-revoked" });
    }
  }, [license?.revokedReason]);
  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setSubmitting(true);
    try {
      await APIClient.post("/api/license/login", { email, password });
      toast.success("Kích Hoạt Bản Quyền Thành Công!");
      await onSuccess();
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Đăng Nhập Thất Bại"));
    } finally {
      setSubmitting(false);
    }
  };
  const hasUpdate = Boolean(availableUpdate?.hasUpdate);
  return (
    <div className="h-dvh w-full grid grid-cols-1 lg:grid-cols-12 bg-background text-foreground overflow-hidden">
      <div className="lg:col-span-5 flex flex-col justify-between p-6 sm:p-10 bg-card border-r border-border overflow-y-auto">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <img
              src={APIURL("/icon.png")}
              alt="ADA Zalo Automator"
              className="w-9 h-9 object-contain shrink-0"
            />
            <div>
              <span className="block text-sm font-semibold tracking-tight leading-tight text-foreground">
                ADA Zalo <span className="text-primary">Automator</span>
              </span>
              <div className="flex items-center gap-1.5 mt-0.5">
                <span className="text-[11px] leading-tight text-muted-foreground font-mono">
                  v{installedVersion}
                </span>
                {hasUpdate ? (
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={onOpenUpdateModal}
                    title={`Cập Nhật Lên v${availableUpdate?.latestVersion || ""}`}
                    className="h-auto px-2 py-0.5 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-[10px] font-semibold inline-flex items-center gap-1 cursor-pointer transition shadow-sm"
                  >
                    <Download className="w-2.5 h-2.5" />
                    <span>Cập Nhật</span>
                  </Button>
                ) : (
                  <span
                    title="Phiên Bản Mới Nhất"
                    className="inline-flex items-center text-success"
                  >
                    <Check className="w-3.5 h-3.5" />
                  </span>
                )}
              </div>
            </div>
          </div>
          <ThemeToggle />
        </div>
        <div className="w-full max-w-sm mx-auto my-auto py-8 space-y-6">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-primary-soft border border-primary/30 text-primary-soft-foreground text-xs font-medium">
              <ShieldCheck className="w-3.5 h-3.5" />
              <span>Xác Thực Bản Quyền</span>
            </div>
            <h1 className="text-2xl font-semibold tracking-tight text-foreground">
              Đăng Nhập Tài Khoản
            </h1>
            <p className="text-xs text-muted-foreground leading-relaxed">
              Đăng Nhập Để Xác Thực HWID &amp; Sử Dụng Phần Mềm Trên Thiết Bị Này
            </p>
          </div>
          <form onSubmit={handleLogin} className="space-y-4">
            <div className="space-y-1.5">
              <label className="block text-xs font-semibold text-foreground">
                Email Tài Khoản
              </label>
              <div className="relative">
                <Mail className="w-4 h-4 text-muted-foreground absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  type="email"
                  required
                  autoFocus
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@example.com"
                  className="w-full pl-10 pr-3.5 py-2.5 rounded bg-muted/60 border border-border text-foreground text-xs focus:outline-none focus:border-primary focus:ring-2 focus:ring-primary/15 transition"
                />
              </div>
            </div>
            <div className="space-y-1.5">
              <label className="block text-xs font-semibold text-foreground">
                Mật Khẩu
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 text-muted-foreground absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  type={showPassword ? "text" : "password"}
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full pl-10 pr-10 py-2.5 rounded bg-muted/60 border border-border text-foreground text-xs focus:outline-none focus:border-primary focus:ring-2 focus:ring-primary/15 transition"
                />
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-xs"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? "Ẩn Mật Khẩu" : "Hiện Mật Khẩu"}
                  title={showPassword ? "Ẩn Mật Khẩu" : "Hiện Mật Khẩu"}
                  className="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground cursor-pointer"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </Button>
              </div>
            </div>
            <Button
              variant="default"
              type="submit"
              disabled={submitting}
              className="h-auto w-full py-2.5 !rounded !bg-primary hover:!bg-primary-hover dark:!bg-primary dark:hover:!bg-primary-hover !text-primary-foreground font-semibold text-xs transition shadow-sm cursor-pointer disabled:pointer-events-auto disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {submitting && <Loader2 className="w-3.5 h-3.5 animate-spin mr-1.5 inline" />}
              {submitting ? "Đang Xác Thực..." : "Đăng Nhập"}
            </Button>
          </form>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2 pt-4 border-t border-border text-[11px] text-muted-foreground">
          <div className="inline-flex items-center gap-1.5 font-mono">
            <Cpu className="w-3.5 h-3.5 text-primary" />
            <span>HWID:</span>
            <span className="text-foreground">{license?.HWID || "..."}</span>
          </div>
          <span>ADA Zalo Automator</span>
        </div>
      </div>
      <div className="hidden lg:flex lg:col-span-7 relative flex-col justify-between p-12 xl:p-16 bg-foreground text-background border-l border-border overflow-hidden">
        <div
          className="absolute inset-0 opacity-15 pointer-events-none"
          style={{
            backgroundImage:
              "radial-gradient(circle at 20% 20%, color-mix(in srgb, var(--primary) 18%, transparent) 0%, transparent 45%), radial-gradient(circle at 80% 80%, color-mix(in srgb, var(--muted-foreground) 16%, transparent) 0%, transparent 45%)",
          }}
        />
        <div className="relative z-10 flex items-center justify-between">
          <span className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-background/10 border border-background/20 text-xs font-medium backdrop-blur-sm">
            <span className="w-2 h-2 rounded-full bg-background" />
            <span>ADA Group · Zalo Automation Suite</span>
          </span>
        </div>
        <div className="relative z-10 my-auto space-y-8 max-w-2xl">
          <div className="space-y-3">
            <h2 className="text-3xl xl:text-4xl font-semibold leading-tight tracking-tight text-background">
              Tự Động Hóa Tiếp Thị &amp; Chăm Sóc Khách Hàng Zalo Toàn Diện
            </h2>
            <p className="text-sm text-background/70 leading-relaxed max-w-xl">
              Vận Hành Nhiều Tài Khoản Zalo Độc Lập, Quản Lý Tin Nhắn Tập Trung &amp; Phản Hồi Khách Hàng Tự Động Bằng AI Ngay Trên Máy Tính Của Bạn
            </p>
          </div>
          <div className="grid grid-cols-2 gap-4">
            {bannerFeatures.map((item) => {
              const IconComp = item.icon;
              return (
                <div
                  key={item.title}
                  className="p-4 rounded-2xl bg-background/[0.06] border border-background/15 backdrop-blur-sm space-y-2"
                >
                  <div className="w-9 h-9 rounded-xl bg-background text-foreground flex items-center justify-center">
                    <IconComp className="w-4.5 h-4.5" />
                  </div>
                  <div className="text-sm font-semibold text-background">{item.title}</div>
                  <p className="text-xs text-background/70 leading-relaxed">{item.desc}</p>
                </div>
              );
            })}
          </div>
        </div>
        <div className="relative z-10 flex items-center gap-2 text-xs text-background/70">
          <ShieldCheck className="w-4 h-4 text-background shrink-0" />
          <span>Xác Thực Phần Cứng HWID An Toàn — Dữ Liệu Tài Khoản Lưu Trữ Cục Bộ</span>
        </div>
      </div>
    </div>
  );
}