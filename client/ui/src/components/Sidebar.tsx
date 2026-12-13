"use client";
import { Cake, Check, ChevronDown, Cloud, Download, Flame, Globe, HeartHandshake, Layers, LayoutDashboard, Link, LogOut, MessagesSquare, PlusCircle, RefreshCw, Scan, Send, Sparkles, Terminal, UserCheck, UserPlus, UserX, Users, X } from "lucide-react";
import { CampaignSubTab, FriendSubTab, GroupSubTab, LicenseInfo, TabID, UpdateInfo } from "@/types/zalo";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";
import { APIURL } from "@/API/axios";
import React from "react";
interface SidebarProps {
  activeTab: TabID;
  campaignSub: CampaignSubTab;
  groupSub: GroupSubTab;
  friendSub: FriendSubTab;
  openDropdowns: Record<string, boolean>;
  installedVersion: string;
  availableUpdate: UpdateInfo | null;
  inboxUnreadTotal: number;
  license: LicenseInfo | null;
  accountCount: number;
  maxAllowedAccounts: number;
  loading?: boolean;
  onSwitchTab: (tab: TabID) => void;
  onToggleDropdown: (group: "campaigns" | "groups" | "friends") => void;
  onSwitchCampaignSub: (sub: CampaignSubTab) => void;
  onSwitchGroupSub: (sub: GroupSubTab) => void;
  onSwitchFriendSub: (sub: FriendSubTab) => void;
  onCheckUpdateManual: () => void;
  onOpenUpdateModal: () => void;
  onOpenBackupModal: () => void;
  onOpenLogoutModal: () => void;
}
export function Sidebar({
  activeTab,
  campaignSub,
  groupSub,
  friendSub,
  openDropdowns,
  installedVersion,
  availableUpdate,
  inboxUnreadTotal,
  license,
  accountCount,
  maxAllowedAccounts,
  loading = false,
  onSwitchTab,
  onToggleDropdown,
  onSwitchCampaignSub,
  onSwitchGroupSub,
  onSwitchFriendSub,
  onCheckUpdateManual,
  onOpenUpdateModal,
  onOpenBackupModal,
  onOpenLogoutModal,
}: SidebarProps) {
  const navBtnClass = (tab: TabID) =>
    activeTab === tab
      ? "w-full min-w-0 overflow-hidden h-auto justify-start !gap-3 px-3.5 py-2.5 !rounded-sm !border-0 text-xs font-semibold !text-primary-soft-foreground hover:!text-primary-soft-foreground   !bg-primary-soft hover:!bg-primary-soft-hover   shadow-sm [&>span]:truncate [&>span]:min-w-0"
      : "w-full min-w-0 overflow-hidden h-auto justify-start !gap-3 px-3.5 py-2.5 !rounded-sm !border-0 text-xs font-semibold text-muted-foreground hover:text-foreground hover:bg-muted-hover [&>span]:truncate [&>span]:min-w-0";
  const ddBtnClass = (tab: TabID) =>
    activeTab === tab
      ? "w-full min-w-0 overflow-hidden h-auto justify-between !gap-2 px-3.5 py-2.5 !rounded-sm !border-0 text-xs font-semibold !text-primary-soft-foreground hover:!text-primary-soft-foreground   !bg-primary-soft hover:!bg-primary-soft-hover   shadow-sm [&>div]:min-w-0 [&>div]:flex-1 [&>div>span]:truncate [&>svg]:shrink-0"
      : "w-full min-w-0 overflow-hidden h-auto justify-between !gap-2 px-3.5 py-2.5 !rounded-sm !border-0 text-xs font-semibold text-muted-foreground hover:text-foreground hover:bg-muted-hover [&>div]:min-w-0 [&>div]:flex-1 [&>div>span]:truncate [&>svg]:shrink-0";
  const subBtnClass = (isActive: boolean) =>
    isActive
      ? "w-full min-w-0 overflow-hidden h-auto justify-start text-left !gap-2.5 px-3 py-2 !rounded-sm !border-0 text-xs font-semibold !text-primary-soft-foreground hover:!text-primary-soft-foreground   !bg-primary-soft hover:!bg-primary-soft-hover   shadow-sm [&>span]:truncate [&>span]:min-w-0"
      : "w-full min-w-0 overflow-hidden h-auto justify-start text-left !gap-2.5 px-3 py-2 !rounded-sm !border-0 text-xs font-medium text-muted-foreground hover:text-foreground hover:bg-muted-hover [&>span]:truncate [&>span]:min-w-0";
  const isLicenseValid = Boolean(license?.isValid);
  return (
    <aside className="w-64 xl:w-72 2xl:w-80 glassPanel border-r border-border flex flex-col justify-between z-20 shrink-0">
      <div className="flex-1 min-h-0 flex flex-col">
        <div className="h-16 flex items-center justify-between gap-3 px-4 xl:px-5 border-b border-border shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <img
              src={APIURL("/icon.png")}
              className="w-9 h-9 object-contain shrink-0"
              alt="ADA Zalo Automator"
            />
            <div className="min-w-0">
              <span className="block text-sm font-semibold tracking-tight leading-tight text-foreground">
                ADA Zalo <span className="text-primary">Automator</span>
              </span>
              <div className="flex items-center gap-1.5 mt-0.5">
                <span className="text-[11px] leading-tight text-muted-foreground font-mono truncate">
                  v{installedVersion}
                </span>
                {availableUpdate?.hasUpdate ? (
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={onOpenUpdateModal}
                    title={`Cập Nhật Lên v${availableUpdate.latestVersion || ""}`}
                    className="h-auto px-2 py-0.5 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-[10px] font-semibold inline-flex items-center gap-1 cursor-pointer transition shadow-sm"
                  >
                    <Download className="w-2.5 h-2.5" />
                    <span>Cập Nhật</span>
                  </Button>
                ) : (
                  <span title="Phiên Bản Mới Nhất" className="inline-flex items-center text-success">
                    <Check className="w-3.5 h-3.5" />
                  </span>
                )}
              </div>
            </div>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="icon-xs"
            onClick={onCheckUpdateManual}
            title="Kiểm Tra Bản Cập Nhật Mới"
            aria-label="Kiểm Tra Bản Cập Nhật Mới"
            className="h-7 w-7 p-0 rounded-lg text-muted-foreground hover:text-primary hover:bg-muted-hover shrink-0 transition"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </Button>
        </div>
        <nav className="flex-1 p-3.5 space-y-1 overflow-y-auto terminalScroll">
          <Button type="button" variant="ghost" onClick={() => onSwitchTab("dashboard")} className={navBtnClass("dashboard")}>
            <LayoutDashboard className="w-4 h-4 shrink-0" />
            <span>Tổng Quan</span>
          </Button>
          <Button type="button" variant="ghost" onClick={() => onSwitchTab("accounts")} className={navBtnClass("accounts")}>
            <Users className="w-4 h-4 shrink-0" />
            <span>Quản Lý Tài Khoản Zalo</span>
          </Button>
          <Button type="button" variant="ghost" onClick={() => onSwitchTab("inbox")} className={navBtnClass("inbox")}>
            <MessagesSquare className="w-4 h-4 shrink-0" />
            <span>Quản Lý Tin Nhắn</span>
          </Button>
          <Button type="button" variant="ghost" onClick={() => onSwitchTab("proxies")} className={navBtnClass("proxies")}>
            <Globe className="w-4 h-4 shrink-0" />
            <span>Quản Lý Proxy</span>
          </Button>
          <div className="space-y-1">
            <Button type="button" variant="ghost" onClick={() => onToggleDropdown("campaigns")} className={ddBtnClass("campaigns")}>
              <div className="flex items-center gap-3">
                <Send className="w-4 h-4 shrink-0" />
                <span>Chiến Dịch Gửi Tin</span>
              </div>
              <ChevronDown
                className={`w-3.5 h-3.5 transition-transform duration-200 ${openDropdowns.campaigns ? "rotate-180" : ""}`}
              />
            </Button>
            {openDropdowns.campaigns && (
              <div className="pl-5 pr-1 py-1 space-y-1 border-l border-border ml-5">
                <Button type="button" variant="ghost"
                  onClick={() => onSwitchCampaignSub("create")}
                  className={subBtnClass(activeTab === "campaigns" && campaignSub === "create")}
                >
                  <PlusCircle className="w-3.5 h-3.5 shrink-0" />
                  <span>Tạo Chiến Dịch SĐT Mới</span>
                </Button>
                <Button type="button" variant="ghost"
                  onClick={() => onSwitchCampaignSub("list")}
                  className={subBtnClass(activeTab === "campaigns" && campaignSub === "list")}
                >
                  <Layers className="w-3.5 h-3.5 shrink-0" />
                  <span>Danh Sách Chiến Dịch</span>
                </Button>
              </div>
            )}
          </div>
          <div className="space-y-1">
            <Button type="button" variant="ghost" onClick={() => onToggleDropdown("groups")} className={ddBtnClass("groups")}>
              <div className="flex items-center gap-3">
                <MessagesSquare className="w-4 h-4 shrink-0" />
                <span>Quản Trị Group Zalo</span>
              </div>
              <ChevronDown
                className={`w-3.5 h-3.5 transition-transform duration-200 ${openDropdowns.groups ? "rotate-180" : ""}`}
              />
            </Button>
            {openDropdowns.groups && (
              <div className="pl-5 pr-1 py-1 space-y-1 border-l border-border ml-5">
                <Button type="button" variant="ghost"
                  onClick={() => onSwitchGroupSub("scrape")}
                  className={subBtnClass(activeTab === "groups" && groupSub === "scrape")}
                >
                  <Scan className="w-3.5 h-3.5 shrink-0" />
                  <span>Quét & Kết Bạn Thành Viên Nhóm</span>
                </Button>
                <Button type="button" variant="ghost"
                  onClick={() => onSwitchGroupSub("send")}
                  className={subBtnClass(activeTab === "groups" && groupSub === "send")}
                >
                  <Send className="w-3.5 h-3.5 shrink-0" />
                  <span>Gửi Tin & Ảnh Vào Nhóm</span>
                </Button>
                <Button type="button" variant="ghost"
                  onClick={() => onSwitchGroupSub("invite")}
                  className={subBtnClass(activeTab === "groups" && groupSub === "invite")}
                >
                  <UserPlus className="w-3.5 h-3.5 shrink-0" />
                  <span>Kéo / Mời Bạn Bè Vào Nhóm</span>
                </Button>
                <Button type="button" variant="ghost"
                  onClick={() => onSwitchGroupSub("join")}
                  className={subBtnClass(activeTab === "groups" && groupSub === "join")}
                >
                  <Link className="w-3.5 h-3.5 shrink-0" />
                  <span>Tham Gia Nhóm Qua Link</span>
                </Button>
              </div>
            )}
          </div>
          <div className="space-y-1">
            <Button type="button" variant="ghost" onClick={() => onToggleDropdown("friends")} className={ddBtnClass("friends")}>
              <div className="flex items-center gap-3">
                <UserCheck className="w-4 h-4 shrink-0" />
                <span>Kết Bạn & Chăm Sóc</span>
              </div>
              <ChevronDown
                className={`w-3.5 h-3.5 transition-transform duration-200 ${openDropdowns.friends ? "rotate-180" : ""}`}
              />
            </Button>
            {openDropdowns.friends && (
              <div className="pl-5 pr-1 py-1 space-y-1 border-l border-border ml-5">
                <Button type="button" variant="ghost"
                  onClick={() => onSwitchFriendSub("care")}
                  className={subBtnClass(activeTab === "friends" && friendSub === "care")}
                >
                  <HeartHandshake className="w-3.5 h-3.5 shrink-0" />
                  <span>Nhắn Tin Chăm Sóc Bạn Bè</span>
                </Button>
                <Button type="button" variant="ghost"
                  onClick={() => onSwitchFriendSub("accept")}
                  className={subBtnClass(activeTab === "friends" && friendSub === "accept")}
                >
                  <UserCheck className="w-3.5 h-3.5 shrink-0" />
                  <span>Duyệt Lời Mời Kết Bạn</span>
                </Button>
                <Button type="button" variant="ghost"
                  onClick={() => onSwitchFriendSub("suggest")}
                  className={subBtnClass(activeTab === "friends" && friendSub === "suggest")}
                >
                  <Sparkles className="w-3.5 h-3.5 shrink-0" />
                  <span>Kết Bạn Gợi Ý Từ Zalo</span>
                </Button>
                <Button type="button" variant="ghost"
                  onClick={() => onSwitchFriendSub("cancel")}
                  className={subBtnClass(activeTab === "friends" && friendSub === "cancel")}
                >
                  <UserX className="w-3.5 h-3.5 shrink-0" />
                  <span>Thu Hồi Lời Mời Đã Gửi</span>
                </Button>
                <Button type="button" variant="ghost"
                  onClick={() => onSwitchFriendSub("bday")}
                  className={subBtnClass(activeTab === "friends" && friendSub === "bday")}
                >
                  <Cake className="w-3.5 h-3.5 shrink-0" />
                  <span>Chúc Mừng Sinh Nhật</span>
                </Button>
              </div>
            )}
          </div>
          <Button type="button" variant="ghost" onClick={() => onSwitchTab("warmup")} className={navBtnClass("warmup")}>
            <Flame className="w-4 h-4 shrink-0" />
            <span>Nuôi Tài Khoản</span>
          </Button>
          <Button type="button" variant="ghost" onClick={() => onSwitchTab("terminal")} className={navBtnClass("terminal")}>
            <Terminal className="w-4 h-4 shrink-0" />
            <span>Nhật Ký Realtime</span>
          </Button>
        </nav>
      </div>
      <div className="p-4 border-t border-border">
        <div className="glassPanel p-3.5 rounded-xl text-xs space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-muted-foreground font-semibold uppercase tracking-wider text-xs">
              Bản Quyền
            </span>
            {loading ? (
              <Skeleton className="h-4 w-4 rounded" />
            ) : (
              <span
                title={isLicenseValid ? "Hợp Lệ" : "Chưa Kích Hoạt"}
                aria-label={isLicenseValid ? "Hợp Lệ" : "Chưa Kích Hoạt"}
                className={
                  isLicenseValid
                    ? "inline-flex items-center justify-center text-success"
                    : "inline-flex items-center justify-center text-destructive"
                }
              >
                {isLicenseValid ? (
                  <Check className="w-4 h-4 shrink-0" />
                ) : (
                  <X className="w-4 h-4 shrink-0" />
                )}
              </span>
            )}
          </div>
          {loading ? (
            <Skeleton className="h-4 w-36" />
          ) : (
            <div className="text-foreground font-medium truncate">
              {license?.session?.email || "Chưa Kích Hoạt"}
            </div>
          )}
          <div className="flex items-center justify-between text-muted-foreground text-xs">
            <span>Tài Khoản Zalo:</span>
            {loading ? (
              <Skeleton className="h-3.5 w-10" />
            ) : (
              <span className="text-primary font-semibold">
                {accountCount} / {maxAllowedAccounts}
              </span>
            )}
          </div>
          <Button type="button" variant="ghost"
            onClick={onOpenBackupModal}
            className="w-full min-w-0 overflow-hidden mt-1 h-auto py-1.5 px-2 !rounded-lg bg-muted hover:!bg-primary-soft text-foreground hover:!text-primary-soft-foreground font-medium text-xs transition flex items-center justify-center !gap-1.5 cursor-pointer"
          >
            <Cloud className="w-3.5 h-3.5 shrink-0" />
            <span className="truncate">Sao Lưu / Khôi Phục</span>
          </Button>
          <Button type="button" variant="ghost"
            onClick={onOpenLogoutModal}
            className="w-full min-w-0 overflow-hidden mt-1 h-auto py-1.5 px-2 !rounded-lg bg-muted hover:!bg-destructive-soft text-foreground hover:!text-destructive-soft-foreground font-medium text-xs transition flex items-center justify-center !gap-1.5 cursor-pointer"
          >
            <LogOut className="w-3.5 h-3.5 shrink-0" />
            <span className="truncate">Đăng Xuất</span>
          </Button>
        </div>
      </div>
    </aside>
  );
}