"use client";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Activity, AlertTriangle, ExternalLink, Loader2, MessageSquare, Pencil, Plus, QrCode, Search, Trash2, Users } from "lucide-react";
import { DataTable } from "@/components/DataTable";
import { TabBanner } from "@/components/TabBanner";
import React, { useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { ZaloAccount } from "@/types/zalo";
function normalizeVnPhone(phone?: string): string {
  const raw = (phone || "").replace(/[^\d+]/g, "");
  if (!raw) return "";
  if (raw.startsWith("+84")) return "0" + raw.slice(3);
  if (raw.startsWith("84") && raw.length >= 10) return "0" + raw.slice(2);
  return raw.startsWith("+") ? raw.slice(1) : raw;
}
interface AccountsTabProps {
  accounts: ZaloAccount[];
  onOpenAddAccount: () => void;
  onOpenEditAccount: (id: string) => void;
  onOpenContactsModal: (id: string, tab: "friends" | "groups") => void;
  onOpenBrowser: (id: string) => void;
  onCheckStatus: (id: string) => void;
  checkingAccountIDs?: Record<string, boolean>;
  onDeleteAccount: (id: string) => void;
  loading?: boolean;
}
export function AccountsTab({
  accounts,
  onOpenAddAccount,
  onOpenEditAccount,
  onOpenContactsModal,
  onOpenBrowser,
  onCheckStatus,
  checkingAccountIDs = {},
  onDeleteAccount,
  loading = false,
}: AccountsTabProps) {
  const [keyword, setKeyword] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [proxyFilter, setProxyFilter] = useState("all");
  const duplicateAccountIDs = useMemo(() => {
    const phoneMap = new Map<string, string[]>();
    const uidMap = new Map<string, string[]>();
    for (const a of accounts) {
      const p = normalizeVnPhone(a.phone);
      if (p) {
        const list = phoneMap.get(p) || [];
        list.push(a.id);
        phoneMap.set(p, list);
      }
      const u = (a.zaloUID || "").trim();
      if (u) {
        const list = uidMap.get(u) || [];
        list.push(a.id);
        uidMap.set(u, list);
      }
    }
    const dups = new Set<string>();
    for (const ids of phoneMap.values()) {
      if (ids.length > 1) ids.forEach((id) => dups.add(id));
    }
    for (const ids of uidMap.values()) {
      if (ids.length > 1) ids.forEach((id) => dups.add(id));
    }
    return dups;
  }, [accounts]);
  const filtered = useMemo(() => {
    const kw = keyword.trim().toLowerCase();
    return accounts.filter((a) => {
      const matchKeyword =
        !kw ||
        (a.name || "").toLowerCase().includes(kw) ||
        (a.phone || "").toLowerCase().includes(kw) ||
        (a.proxyHost || "").toLowerCase().includes(kw) ||
        (a.proxyName || "").toLowerCase().includes(kw);
      const matchStatus =
        statusFilter === "all" ||
        (statusFilter === "loggedIn" && a.status === "loggedIn") ||
        (statusFilter === "notLoggedIn" && a.status !== "loggedIn");
      const matchProxy =
        proxyFilter === "all" ||
        (proxyFilter === "hasProxy" && Boolean(a.proxyHost)) ||
        (proxyFilter === "direct" && !a.proxyHost);
      return matchKeyword && matchStatus && matchProxy;
    });
  }, [accounts, keyword, statusFilter, proxyFilter]);
  return (
    <section className="space-y-5">
      <TabBanner
        accent="primary"
        icon={<Users className="w-5 h-5" />}
        title="Danh Sách Tài Khoản Zalo"
        description="Mỗi Tài Khoản Lưu Session Vĩnh Viễn Trong 1 Profile Chromium Riêng"
        actions={
          <Button
            variant="default"
            type="button"
            onClick={onOpenAddAccount}
            className="capitalize h-auto px-4 py-2.5 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold text-xs flex items-center gap-2 transition shadow-sm shrink-0"
          >
            <Plus className="w-4 h-4" />
            <span>Thêm Tài Khoản Zalo Mới</span>
          </Button>
        }
      />
      <div className="glassPanel p-4 rounded-2xl flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-muted-foreground absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
            placeholder="Tìm Kiếm Theo Tên Tài Khoản, Số Điện Thoại Hoặc IP Proxy..."
            className="w-full pl-10 pr-4 py-2 rounded-xl bg-card border border-border text-foreground text-xs focus:outline-none focus:border-primary"
          />
        </div>
        <div className="flex items-center gap-2.5">
          <Select value={statusFilter} onValueChange={(v) => setStatusFilter(v ?? "all")}>
            <SelectTrigger className="h-9 min-w-[165px] rounded-xl bg-card border-border text-xs">
              <SelectValue placeholder="Tất Cả Trạng Thái" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">Tất Cả Trạng Thái</SelectItem>
              <SelectItem value="loggedIn">Đã Đăng Nhập</SelectItem>
              <SelectItem value="notLoggedIn">Chưa Đăng Nhập</SelectItem>
            </SelectContent>
          </Select>
          <Select value={proxyFilter} onValueChange={(v) => setProxyFilter(v ?? "all")}>
            <SelectTrigger className="h-9 min-w-[185px] rounded-xl bg-card border-border text-xs">
              <SelectValue placeholder="Tất Cả Kết Nối Mạng" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">Tất Cả Kết Nối Mạng</SelectItem>
              <SelectItem value="hasProxy">Đang Dùng Proxy Riêng</SelectItem>
              <SelectItem value="direct">Mạng Trực Tiếp</SelectItem>
            </SelectContent>
          </Select>
        </div>
      </div>
      {duplicateAccountIDs.size > 0 && (
        <div className="flex items-start gap-2.5 p-3.5 rounded-2xl bg-amber-50 dark:bg-amber-950/40 border border-amber-300/70 dark:border-amber-700/60 text-amber-900 dark:text-amber-200 text-xs leading-relaxed">
          <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
          <span>
            Phát Hiện <strong>{duplicateAccountIDs.size} Tài Khoản</strong> Bị Trùng Số Điện Thoại / Zalo ID. Vui Lòng Xóa Bớt Tài Khoản Trùng Để Tránh Xung Đột Phiên Đăng Nhập!
          </span>
        </div>
      )}
      <DataTable
        data={filtered}
        loading={loading}
        skeletonRows={5}
        batchSize={10}
        resetKey={`${keyword}|${statusFilter}|${proxyFilter}`}
        totalLabel="Tài Khoản"
        tableClassName="w-full min-w-[960px] text-left text-sm text-foreground"
        emptyMessage={
          accounts.length === 0
            ? 'Chưa Có Tài Khoản Zalo Nào. Bấm Nút "+ Thêm Tài Khoản Zalo Mới" Để Bắt Đầu!'
            : "Ko Tìm Thấy Tài Khoản Nào Khớp Với Bộ Lọc Hiện Tại"
        }
        columns={[
          { header: "Tài Khoản Zalo", className: "w-[21%] px-3.5 py-2.5" },
          { header: "Số Điện Thoại", className: "w-[12%] px-3.5 py-2.5" },
          { header: "Bạn Bè & Nhóm", className: "w-[19%] px-3.5 py-2.5" },
          { header: "Kết Nối Proxy", className: "w-[18%] px-3.5 py-2.5" },
          { header: "Trạng Thái", className: "w-[14%] px-3.5 py-2.5" },
          { header: "Thao Tác", className: "w-[16%] px-3.5 py-2.5 text-center" },
        ]}
        renderRow={(a) => {
          const isChecking = Boolean(checkingAccountIDs[a.id]);
          const isDuplicate = duplicateAccountIDs.has(a.id);
          return (
            <tr key={a.id} className="hover:bg-background transition">
              <td className="px-3.5 py-2.5">
                <div className="flex items-center space-x-3">
                  {a.avatarURL ? (
                    <img
                      src={a.avatarURL}
                      alt={a.name || "Zalo"}
                      onError={(e) => {
                        e.currentTarget.onerror = null;
                        e.currentTarget.src = "/icon.png";
                      }}
                      className="w-8 h-8 rounded-full object-cover border border-border shrink-0"
                    />
                  ) : (
                    <div className="w-8 h-8 rounded-full bg-gradient-to-tr bg-primary  flex items-center justify-center text-primary-foreground font-semibold text-xs shrink-0">
                      {(a.name || "Z").charAt(0).toUpperCase()}
                    </div>
                  )}
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <span className="font-semibold text-foreground truncate">
                        {a.name || "Chưa Cập Nhật"}
                      </span>
                      {isDuplicate && (
                        <span
                          title="Tài Khoản Này Bị Trùng Số Điện Thoại Hoặc Zalo ID Với Tài Khoản Khác"
                          className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-sm text-[10px] font-semibold bg-amber-100 text-amber-900 dark:bg-amber-950/80 dark:text-amber-200 shrink-0"
                        >
                          <AlertTriangle className="w-2.5 h-2.5" />
                          <span>Trùng</span>
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-muted-foreground font-mono">
                      ID: {a.id.slice(0, 8)}...
                    </div>
                  </div>
                </div>
              </td>
              <td className="px-3.5 py-2.5 font-mono text-xs text-foreground font-medium truncate">
                {a.phone || <span className="text-muted-foreground italic">Chưa Có</span>}
              </td>
              <td className="px-3.5 py-2.5 text-xs text-foreground">
                <div className="flex items-center gap-1.5">
                  <Button variant="ghost"
                    type="button"
                    onClick={() => onOpenContactsModal(a.id, "friends")}
                    title="Xem Danh Sách Bạn Bè"
                    className="h-auto inline-flex items-center gap-1 px-2 py-0.5 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold cursor-pointer transition"
                  >
                    <Users className="w-3 h-3" />
                    <span>{a.friendsCount || 0} Bạn</span>
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    onClick={() => onOpenContactsModal(a.id, "groups")}
                    title="Xem Danh Sách Nhóm"
                    className="h-auto inline-flex items-center gap-1 px-2 py-0.5 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold cursor-pointer transition"
                  >
                    <MessageSquare className="w-3 h-3" />
                    <span>{a.groupsCount || 0} Nhóm</span>
                  </Button>
                </div>
              </td>
              <td className="px-3.5 py-2.5 text-xs text-muted-foreground whitespace-nowrap truncate" title={a.proxyHost ? `${a.proxyHost}:${a.proxyPort} · ${(a.proxyType || "http").toUpperCase()}` : "Mạng Trực Tiếp"}>
                {a.proxyHost ? (
                  <>
                    <span className="text-primary font-mono font-medium">
                      {a.proxyHost}:{a.proxyPort}
                    </span>{" "}
                    <span className="text-xs text-muted-foreground uppercase">
                      · {a.proxyType || "http"}
                    </span>
                  </>
                ) : (
                  <span className="text-muted-foreground">Mạng Trực Tiếp</span>
                )}
              </td>
              <td className="px-3.5 py-2.5">
                {isChecking ? (
                  <span className="inline-flex items-center gap-1.5 whitespace-nowrap px-2.5 py-1 rounded-sm text-xs font-semibold bg-primary-soft text-primary-soft-foreground  ">
                    <Loader2 className="w-3 h-3 animate-spin" />
                    <span>Kiểm Tra...</span>
                  </span>
                ) : (
                  <span
                    className={`inline-flex items-center whitespace-nowrap px-2.5 py-1 rounded-sm text-xs font-semibold ${
                      a.status === "loggedIn"
                        ? "bg-success-soft text-success-soft-foreground  "
                        : "bg-warning-soft text-warning-soft-foreground  "
                    }`}
                  >
                    {a.status === "loggedIn" ? "Đã Đăng Nhập" : "Chưa Đăng Nhập"}
                  </span>
                )}
              </td>
              <td className="px-3.5 py-2.5 text-center whitespace-nowrap">
                <div className="inline-flex items-center justify-center gap-1.5">
                  <Button variant="ghost"
                    type="button"
                    onClick={() => onOpenBrowser(a.id)}
                    title={a.status === "loggedIn" ? "Mở Trình Duyệt Zalo" : "Mở / Quét Mã QR"}
                    aria-label="Mở / Quét QR"
                    className="w-8 h-8 p-0 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 cursor-pointer"
                  >
                    {a.status === "loggedIn" ? (
                      <ExternalLink className="w-4 h-4" />
                    ) : (
                      <QrCode className="w-4 h-4" />
                    )}
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    disabled={isChecking}
                    title={isChecking ? "Đang Kiểm Tra..." : "Kiểm Tra Trạng Thái"}
                    aria-label="Kiểm Tra Trạng Thái"
                    onClick={() => onCheckStatus(a.id)}
                    className="w-8 h-8 p-0 !rounded-sm bg-muted hover:bg-muted/80 text-foreground cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed"
                  >
                    {isChecking ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <Activity className="w-4 h-4" />
                    )}
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    onClick={() => onOpenEditAccount(a.id)}
                    title="Sửa Tài Khoản"
                    aria-label="Sửa Tài Khoản"
                    className="w-8 h-8 p-0 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 cursor-pointer"
                  >
                    <Pencil className="w-4 h-4" />
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    onClick={() => onDeleteAccount(a.id)}
                    title="Xóa Tài Khoản"
                    aria-label="Xóa Tài Khoản"
                    className="w-8 h-8 p-0 !rounded-sm !bg-destructive-soft hover:!bg-destructive-soft-hover !text-destructive-soft-foreground    !border-0 cursor-pointer"
                  >
                    <Trash2 className="w-4 h-4" />
                  </Button>
                </div>
              </td>
            </tr>
          );
        }}
      />
    </section>
  );
}