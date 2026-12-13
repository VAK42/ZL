"use client";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { APIClient, getAPIErrorMessage } from "@/API/axios";
import { AlertTriangle, ExternalLink, QrCode, Zap } from "lucide-react";
import { ProxyItem, ZaloAccount } from "@/types/zalo";
import { parseProxyString } from "@/lib/proxyValidation";
import React, { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
function getInlineSocksAuthWarning(customProxy: string, customProxyType: string): string | null {
  if (!customProxy.trim()) return null;
  const parsed = parseProxyString(customProxy, customProxyType);
  if (
    parsed.ok &&
    (parsed.data.proxyType === "socks5" || parsed.data.proxyType === "socks4") &&
    (parsed.data.username || parsed.data.password)
  ) {
    return "Lưu Ý: Chromium / Playwright Ko Hỗ Trợ Native SOCKS4/SOCKS5 Có Username/Password. Nếu Gán Cho Tài Khoản Zalo Sẽ Ko Kết Nối Được Mạng (Khuyên Dùng HTTP).";
  }
  return null;
}
interface AddAccountModalProps {
  open: boolean;
  proxies: ProxyItem[];
  onClose: () => void;
  onSuccess: (createdAccountID: string) => Promise<void>;
}
export function AddAccountModal({
  open,
  proxies,
  onClose,
  onSuccess,
}: AddAccountModalProps) {
  const [proxyVal, setProxyVal] = useState("");
  const [customProxy, setCustomProxy] = useState("");
  const [customProxyType, setCustomProxyType] = useState("http");
  const [customProxyError, setCustomProxyError] = useState("");
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [submitting, setSubmitting] = useState(false);
  useEffect(() => {
    if (!open) return;
    const t = setTimeout(() => {
      setProxyVal("");
      setCustomProxy("");
      setCustomProxyType("http");
      setCustomProxyError("");
      setName("");
      setPhone("");
      setSubmitting(false);
    }, 0);
    return () => clearTimeout(t);
  }, [open]);
  if (!open) return null;
  const socksAuthWarning = proxyVal === "newProxy" ? getInlineSocksAuthWarning(customProxy, customProxyType) : null;
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    if (proxyVal === "newProxy") {
      if (!customProxy.trim()) {
        const msg = "Vui Lòng Nhập Địa Chỉ Proxy Theo Định Dạng IP:Port Hoặc IP:Port:User:Pass";
        setCustomProxyError(msg);
        toast.warning(msg);
        return;
      }
      const parsed = parseProxyString(customProxy, customProxyType);
      if (!parsed.ok) {
        setCustomProxyError(parsed.error);
        toast.warning(parsed.error);
        return;
      }
      setCustomProxyError("");
    }
    setSubmitting(true);
    try {
      const { data } = await APIClient.post<{ accountID: string }>("/api/accounts", {
        name: name.trim(),
        phone: phone.trim(),
        proxyID: proxyVal === "newProxy" ? "" : proxyVal,
        customProxy: proxyVal === "newProxy" ? customProxy : "",
        customProxyType: customProxyType,
      });
      onClose();
      await onSuccess(data.accountID);
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Có Lỗi Xảy Ra"));
    } finally {
      setSubmitting(false);
    }
  };
  return (
    <Dialog open={open} onOpenChange={(nextOpen) => { if (!nextOpen) onClose(); }}>
      <DialogContent className="glassPanel sm:max-w-md p-0 rounded-2xl border border-border shadow-2xl overflow-hidden">
        <div className="max-h-[90vh] overflow-y-auto p-6">
        <DialogHeader className="flex flex-row items-center space-x-3 space-y-0 mb-1 text-left">
          <div className="w-10 h-10 rounded-xl bg-primary-soft border border-primary flex items-center justify-center text-primary-soft-foreground shrink-0">
            <QrCode className="w-5 h-5" />
          </div>
          <div>
            <DialogTitle className="text-base font-semibold text-foreground">Thêm Tài Khoản Zalo Mới</DialogTitle>
            <DialogDescription className="text-xs text-muted-foreground">
              Tự Động Nhận Diện Tên, SĐT, Avatar Sau Khi Quét Mã
            </DialogDescription>
          </div>
        </DialogHeader>
        <div className="my-4 p-3 rounded-xl bg-primary-soft  text-xs text-primary-soft-foreground  leading-relaxed">
          <span className="font-semibold">Cách Hoạt Động Tiện Lợi:</span> Bạn Chỉ Cần Chọn Proxy Hoặc Để Mặc Định. Bấm Nút Bên Dưới Thì Chrome Sẽ Mở Sẵn Trang Mã QR Zalo, Bạn Chỉ Việc Quét Điện Thoại Là{" "}
          <span className="font-semibold">Tên Zalo, SĐT, Avatar</span> Sẽ Tự Động Cập Nhật Vào Danh Sách!
        </div>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="block text-xs font-semibold text-foreground">
                Gán Proxy Cho Tài Khoản
              </label>
              <Button variant="ghost"
                type="button"
                onClick={() => setProxyVal("newProxy")}
                className="text-xs font-semibold text-primary hover:text-primary"
              >
                + Nhập Proxy Mới
              </Button>
            </div>
            <Select
              value={proxyVal || "__direct__"}
              onValueChange={(v) => {
                setProxyVal(!v || v === "__direct__" ? "" : v);
                if (customProxyError) setCustomProxyError("");
              }}
            >
              <SelectTrigger className="w-full h-10 px-4 rounded-xl bg-muted border border-border text-foreground text-sm">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="__direct__">-- Dùng Mạng Trực Tiếp --</SelectItem>
                <SelectItem value="newProxy">+ Nhập Proxy Mới Trực Tiếp</SelectItem>
                {proxies.map((p) => {
                  const usedCount = p.assignedAccounts?.length || 0;
                  return (
                    <SelectItem key={p.id} value={p.id || "__none__"}>
                      {p.name} ({p.host}:{p.port} - {p.proxyType || "http"}
                      {usedCount > 0 ? ` • Đang Dùng: ${usedCount} Acc` : ""})
                    </SelectItem>
                  );
                })}
              </SelectContent>
            </Select>
            {(() => {
              if (!proxyVal || proxyVal === "newProxy") return null;
              const selected = proxies.find((p) => p.id === proxyVal);
              const projected = (selected?.assignedAccounts?.length || 0) + 1;
              if (projected < 3) return null;
              return (
                <div className="mt-2 flex items-start gap-2 p-2.5 rounded-xl bg-warning-soft  border border-warning/60  text-warning-soft-foreground  text-[11px] leading-relaxed">
                  <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>
                    Lưu Ý: Proxy Này Sẽ Có <strong>{projected} Tài Khoản</strong> Dùng Chung 1 IP. Dùng Quá Nhiều Tài Khoản Trên 1 IP Có Thể Tăng Rủi Ro Hạn Chế Từ Zalo.
                  </span>
                </div>
              );
            })()}
          </div>
          {proxyVal === "newProxy" && (
            <div className="p-3.5 rounded-xl bg-card border border-primary space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-primary">
                  <Zap className="w-3.5 h-3.5" />
                  <span>Nhập Nhanh Proxy Mới</span>
                </span>
                <Select
                  value={customProxyType}
                  onValueChange={(v) => {
                    setCustomProxyType(v ?? "http");
                    if (customProxyError) setCustomProxyError("");
                  }}
                >
                  <SelectTrigger size="sm" className="px-2.5 rounded-lg bg-muted border border-border text-xs text-foreground">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="http">HTTP / HTTPS</SelectItem>
                    <SelectItem value="socks5">SOCKS5</SelectItem>
                    <SelectItem value="socks4">SOCKS4</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <input
                type="text"
                value={customProxy}
                onChange={(e) => {
                  setCustomProxy(e.target.value);
                  if (customProxyError) setCustomProxyError("");
                }}
                placeholder="Dán IP:Port Hoặc IP:Port:User:Pass"
                className={`w-full px-3.5 py-2 rounded-xl bg-muted border text-foreground text-xs font-mono focus:outline-none ${
                  customProxyError ? "border-destructive focus:border-destructive" : "border-border focus:border-primary"
                }`}
              />
              {customProxyError && (
                <p className="text-[11px] text-destructive font-medium">{customProxyError}</p>
              )}
              {socksAuthWarning && (
                <div className="flex items-start gap-2 p-2.5 rounded-lg bg-warning-soft  border border-warning/60  text-warning-soft-foreground  text-[11px] leading-relaxed">
                  <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>{socksAuthWarning}</span>
                </div>
              )}
              <p className="text-xs text-muted-foreground">
                Hệ Thống Sẽ Tự Động Lưu Vào Danh Sách Proxy &amp; Gán Cho Tài Khoản Này
              </p>
            </div>
          )}
          <div className="pt-1">
            <details className="text-xs text-muted-foreground group">
              <summary className="cursor-pointer hover:text-foreground select-none flex items-center space-x-1.5">
                <span className="text-xs text-muted-foreground font-medium">
                  Tùy Chọn Nâng Cao: Đặt Tên Gợi Nhớ Hoặc SĐT Trước
                </span>
              </summary>
              <div className="mt-2.5 space-y-2 p-3 rounded-xl bg-background border border-border">
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Tên Gợi Nhớ Tùy Chọn"
                  className="w-full px-3 py-2 rounded-lg bg-muted border border-border text-foreground text-xs"
                />
                <input
                  type="text"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="Số Điện Thoại Tùy Chọn"
                  className="w-full px-3 py-2 rounded-lg bg-muted border border-border text-foreground text-xs"
                />
              </div>
            </details>
          </div>
          <Button variant="default"
            type="submit"
            disabled={submitting}
            className="capitalize h-auto w-full py-3 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold text-sm transition flex items-center justify-center space-x-2 shadow-sm disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <ExternalLink className="w-4 h-4" />
            <span>Khởi Tạo Chrome & Quét QR Đăng Nhập</span>
          </Button>
        </form>
        </div>
      </DialogContent>
    </Dialog>
  );
}
interface EditAccountModalProps {
  account: ZaloAccount | null;
  proxies: ProxyItem[];
  onClose: () => void;
  onSuccess: () => Promise<void>;
}
export function EditAccountModal({
  account,
  proxies,
  onClose,
  onSuccess,
}: EditAccountModalProps) {
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [proxyVal, setProxyVal] = useState("");
  const [customProxy, setCustomProxy] = useState("");
  const [customProxyType, setCustomProxyType] = useState("http");
  const [customProxyError, setCustomProxyError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  useEffect(() => {
    if (!account) return;
    const t = setTimeout(() => {
      setName(account.name || "");
      setPhone(account.phone || "");
      setProxyVal(account.proxyID || "");
      setCustomProxy("");
      setCustomProxyType("http");
      setCustomProxyError("");
      setSubmitting(false);
    }, 0);
    return () => clearTimeout(t);
  }, [account]);
  if (!account) return null;
  const socksAuthWarning = proxyVal === "newProxy" ? getInlineSocksAuthWarning(customProxy, customProxyType) : null;
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    if (proxyVal === "newProxy") {
      if (!customProxy.trim()) {
        const msg = "Vui Lòng Nhập Địa Chỉ Proxy Theo Định Dạng IP:Port Hoặc IP:Port:User:Pass";
        setCustomProxyError(msg);
        toast.warning(msg);
        return;
      }
      const parsed = parseProxyString(customProxy, customProxyType);
      if (!parsed.ok) {
        setCustomProxyError(parsed.error);
        toast.warning(parsed.error);
        return;
      }
      setCustomProxyError("");
    }
    setSubmitting(true);
    try {
      await APIClient.put(`/api/accounts/${account.id}`, {
        name,
        proxyID: proxyVal === "newProxy" ? "" : proxyVal,
        customProxy: proxyVal === "newProxy" ? customProxy : "",
        customProxyType: customProxyType,
      });
      onClose();
      await onSuccess();
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Thể Cập Nhật Thông Tin Tài Khoản"));
    } finally {
      setSubmitting(false);
    }
  };
  return (
    <Dialog open={Boolean(account)} onOpenChange={(nextOpen) => { if (!nextOpen) onClose(); }}>
      <DialogContent className="glassPanel sm:max-w-md p-0 rounded-2xl border border-border shadow-2xl overflow-hidden">
        <div className="max-h-[90vh] overflow-y-auto p-6">
        <DialogHeader className="text-left mb-2">
          <DialogTitle className="text-base font-semibold">Sửa Thông Tin Tài Khoản Zalo</DialogTitle>
          <DialogDescription className="text-xs text-muted-foreground">
            Cập Nhật Tên Gợi Nhớ Hoặc Đổi Proxy Cho Tài Khoản
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-foreground mb-1">Tên Gợi Nhớ</label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Tài Khoản Zalo Bán Hàng"
              className="w-full px-4 py-2.5 rounded-xl bg-muted border border-border text-foreground text-sm focus:outline-none focus:border-primary"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-foreground mb-1">
              Số Điện Thoại Đăng Nhập
            </label>
            <input
              type="text"
              value={phone}
              readOnly
              disabled
              title="Số Điện Thoại Không Thể Thay Đổi"
              placeholder="Chưa Có Số Điện Thoại"
              className="w-full px-4 py-2.5 rounded-xl bg-muted/60 border border-border text-muted-foreground text-sm cursor-not-allowed select-none opacity-75"
            />
          </div>
          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="block text-xs font-semibold text-foreground">Cấu Hình Proxy</label>
              <Button variant="ghost"
                type="button"
                onClick={() => setProxyVal("newProxy")}
                className="text-xs font-semibold text-primary hover:text-primary"
              >
                + Nhập Proxy Mới
              </Button>
            </div>
            <Select
              value={proxyVal || "__direct__"}
              onValueChange={(v) => {
                setProxyVal(!v || v === "__direct__" ? "" : v);
                if (customProxyError) setCustomProxyError("");
              }}
            >
              <SelectTrigger className="w-full h-10 px-4 rounded-xl bg-muted border border-border text-foreground text-sm">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="__direct__">-- Dùng Mạng Trực Tiếp --</SelectItem>
                <SelectItem value="newProxy">+ Nhập Proxy Mới Trực Tiếp</SelectItem>
                {proxies.map((p) => {
                  const usedCount = p.assignedAccounts?.length || 0;
                  return (
                    <SelectItem key={p.id} value={p.id || "__none__"}>
                      {p.name} ({p.host}:{p.port} - {p.proxyType || "http"}
                      {usedCount > 0 ? ` • Đang Dùng: ${usedCount} Acc` : ""})
                    </SelectItem>
                  );
                })}
              </SelectContent>
            </Select>
            {(() => {
              if (!proxyVal || proxyVal === "newProxy") return null;
              const selected = proxies.find((p) => p.id === proxyVal);
              const alreadyUsing = Boolean(
                selected?.assignedAccounts?.some((a) => a.id === account.id) || account.proxyID === proxyVal
              );
              const projected = (selected?.assignedAccounts?.length || 0) + (alreadyUsing ? 0 : 1);
              if (projected < 3) return null;
              return (
                <div className="mt-2 flex items-start gap-2 p-2.5 rounded-xl bg-warning-soft  border border-warning/60  text-warning-soft-foreground  text-[11px] leading-relaxed">
                  <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>
                    Lưu Ý: Proxy Này Sẽ Có <strong>{projected} Tài Khoản</strong> Dùng Chung 1 IP. Dùng Quá Nhiều Tài Khoản Trên 1 IP Có Thể Tăng Rủi Ro Hạn Chế Từ Zalo.
                  </span>
                </div>
              );
            })()}
          </div>
          {proxyVal === "newProxy" && (
            <div className="p-3.5 rounded-xl bg-card border border-primary space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-primary">Nhập Nhanh Proxy Mới</span>
                <Select
                  value={customProxyType}
                  onValueChange={(v) => {
                    setCustomProxyType(v ?? "http");
                    if (customProxyError) setCustomProxyError("");
                  }}
                >
                  <SelectTrigger size="sm" className="px-2.5 rounded-lg bg-muted border border-border text-xs text-foreground">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="http">HTTP</SelectItem>
                    <SelectItem value="socks5">SOCKS5</SelectItem>
                    <SelectItem value="socks4">SOCKS4</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <input
                type="text"
                value={customProxy}
                onChange={(e) => {
                  setCustomProxy(e.target.value);
                  if (customProxyError) setCustomProxyError("");
                }}
                placeholder="IP:Port Hoặc IP:Port:User:Pass"
                className={`w-full px-3.5 py-2 rounded-xl bg-muted border text-foreground text-xs font-mono focus:outline-none ${
                  customProxyError ? "border-destructive focus:border-destructive" : "border-border focus:border-primary"
                }`}
              />
              {customProxyError && (
                <p className="text-[11px] text-destructive font-medium">{customProxyError}</p>
              )}
              {socksAuthWarning && (
                <div className="flex items-start gap-2 p-2.5 rounded-lg bg-warning-soft  border border-warning/60  text-warning-soft-foreground  text-[11px] leading-relaxed">
                  <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>{socksAuthWarning}</span>
                </div>
              )}
            </div>
          )}
          <Button variant="default"
            type="submit"
            disabled={submitting}
            className="capitalize h-auto w-full py-3 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold text-sm transition shadow-sm disabled:opacity-50 disabled:cursor-not-allowed"
          >
            Lưu Thay Đổi
          </Button>
        </form>
        </div>
      </DialogContent>
    </Dialog>
  );
}