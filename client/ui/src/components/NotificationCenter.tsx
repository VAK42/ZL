"use client";
import React, { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  AlertTriangle,
  Bell,
  BellOff,
  BellRing,
  CheckCheck,
  MessageSquare,
  Send,
  Settings2,
  ShieldAlert,
  Sparkles,
  Trash2,
  Volume2,
  VolumeX,
} from "lucide-react";
import {
  PushCategory,
  PushNotificationItem,
  PushNotificationPrefs,
} from "@/lib/pushNotifications";
interface NotificationCenterProps {
  items: PushNotificationItem[];
  prefs: PushNotificationPrefs;
  permission: NotificationPermission | "unsupported";
  onUpdatePrefs: (next: PushNotificationPrefs) => void;
  onRequestPermission: () => Promise<void>;
  onTestPush: () => void;
  onSelectItem: (item: PushNotificationItem) => void;
  onMarkAllRead: () => void;
  onClearAll: () => void;
}
const categoryMeta: Record<
  PushCategory,
  { label: string; desc: string; icon: React.ReactNode }
> = {
  inbox: {
    label: "Tin Nhắn Zalo Mới Đến",
    desc: "Báo Ngay Khi Khách Nhắn Tin Trong Live Chat / Inbox",
    icon: <MessageSquare className="w-3.5 h-3.5 text-primary" />,
  },
  accountStatus: {
    label: "Tài Khoản Đăng Xuất / Hết Phiên",
    desc: "Cảnh Báo Ngay Khi Nick Zalo Bị Đăng Xuất Khỏi Zalo Web",
    icon: <AlertTriangle className="w-3.5 h-3.5 text-warning" />,
  },
  campaignsAndTasks: {
    label: "Chiến Dịch & Tác Vụ Tự Động",
    desc: "Thông Báo Khi Hoàn Tất Hoặc Gặp Lỗi Chiến Dịch, Kết Bạn, Chăm Sóc",
    icon: <Send className="w-3.5 h-3.5 text-success" />,
  },
  systemAndLicense: {
    label: "Cập Nhật & Bản Quyền Hệ Thống",
    desc: "Thông Báo Phiên Bản Mới Và Tin Nhắn Từ Quản Trị Viên",
    icon: <ShieldAlert className="w-3.5 h-3.5 text-primary" />,
  },
};
export function NotificationCenter({
  items,
  prefs,
  permission,
  onUpdatePrefs,
  onRequestPermission,
  onTestPush,
  onSelectItem,
  onMarkAllRead,
  onClearAll,
}: NotificationCenterProps) {
  const [open, setOpen] = useState(false);
  const [view, setView] = useState<"list" | "settings">("list");
  const [popoverPos, setPopoverPos] = useState<{ top: number; right: number }>({
    top: 68,
    right: 24,
  });
  const buttonRef = useRef<HTMLButtonElement | null>(null);
  const popoverRef = useRef<HTMLDivElement | null>(null);
  const unreadCount = items.filter((i) => !i.read).length;
  useEffect(() => {
    if (!open) return;
    const updatePosition = () => {
      const rect = buttonRef.current?.getBoundingClientRect();
      if (!rect) return;
      setPopoverPos({
        top: Math.round(rect.bottom + 8),
        right: Math.max(12, Math.round(window.innerWidth - rect.right)),
      });
    };
    updatePosition();
    const onMouseDown = (e: MouseEvent) => {
      const target = e.target as Node;
      if (
        buttonRef.current?.contains(target) ||
        popoverRef.current?.contains(target)
      ) {
        return;
      }
      setOpen(false);
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("resize", updatePosition);
    document.addEventListener("mousedown", onMouseDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("resize", updatePosition);
      document.removeEventListener("mousedown", onMouseDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);
  const toggleCategory = (key: PushCategory) => {
    onUpdatePrefs({
      ...prefs,
      events: {
        ...prefs.events,
        [key]: !prefs.events[key],
      },
    });
  };
  const renderItemIcon = (item: PushNotificationItem) => {
    if (item.category === "inbox") {
      return (
        <span className="w-7 h-7 rounded-lg bg-primary/15 text-primary flex items-center justify-center shrink-0">
          <MessageSquare className="w-3.5 h-3.5" />
        </span>
      );
    }
    if (item.category === "accountStatus" || item.tone === "warning") {
      return (
        <span className="w-7 h-7 rounded-lg bg-warning-soft text-warning-soft-foreground flex items-center justify-center shrink-0">
          <AlertTriangle className="w-3.5 h-3.5" />
        </span>
      );
    }
    if (item.category === "campaignsAndTasks") {
      return (
        <span className="w-7 h-7 rounded-lg bg-success-soft text-success-soft-foreground flex items-center justify-center shrink-0">
          <Send className="w-3.5 h-3.5" />
        </span>
      );
    }
    return (
      <span className="w-7 h-7 rounded-lg bg-primary/15 text-primary flex items-center justify-center shrink-0">
        <Sparkles className="w-3.5 h-3.5" />
      </span>
    );
  };
  const isDisabled = !prefs.enabled || permission === "denied";
  return (
    <div className="relative">
      <button
        ref={buttonRef}
        type="button"
        onClick={() => setOpen((v) => !v)}
        title={
          permission === "denied"
            ? "Thông Báo Đẩy Đang Bị Chặn Bởi Trình Duyệt"
            : prefs.enabled
              ? "Thông Báo Đẩy"
              : "Thông Báo Đẩy Đang Tắt"
        }
        className={`relative h-9 w-9 rounded-lg border flex items-center justify-center transition-colors cursor-pointer ${
          open
            ? "bg-primary/15 border-primary/50 text-primary"
            : "bg-muted border-border text-muted-foreground hover:text-foreground hover:bg-muted-hover"
        }`}
      >
        {isDisabled ? (
          <BellOff className="w-4 h-4" />
        ) : unreadCount > 0 ? (
          <BellRing className="w-4 h-4 text-primary" />
        ) : (
          <Bell className="w-4 h-4" />
        )}
        {unreadCount > 0 && (
          <span className="absolute -top-1 -right-1 min-w-[18px] h-[18px] px-1 rounded-full bg-destructive-hover text-destructive-foreground text-[10px] font-bold flex items-center justify-center shadow">
            {unreadCount > 99 ? "99+" : unreadCount}
          </span>
        )}
        {unreadCount === 0 && permission === "default" && prefs.enabled && (
          <span
            className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-warning"
            title="Chưa Cấp Quyền Thông Báo Desktop"
          />
        )}
      </button>
      {open &&
        typeof document !== "undefined" &&
        createPortal(
          <div
            ref={popoverRef}
            style={{ top: popoverPos.top, right: popoverPos.right }}
            className="fixed w-[360px] max-w-[92vw] rounded-2xl border border-border bg-card shadow-2xl z-[9999] overflow-hidden"
          >
            <div className="px-4 py-3 border-b border-border flex items-center justify-between gap-2 bg-muted/40">
              <div className="flex items-center gap-2 min-w-0">
                <BellRing className="w-4 h-4 text-primary shrink-0" />
                <span className="text-xs font-semibold text-foreground truncate">
                  Thông Báo Đẩy
                </span>
                {permission === "granted" && prefs.enabled && (
                  <span className="px-1.5 py-0.5 rounded text-[10px] font-medium bg-success-soft text-success-soft-foreground border border-success/40">
                    Đang Bật
                  </span>
                )}
              </div>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => setView("list")}
                  className={`px-2 py-1 rounded-md text-[11px] font-medium transition-colors cursor-pointer ${
                    view === "list"
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:text-foreground hover:bg-muted"
                  }`}
                >
                  Lịch Sử
                </button>
                <button
                  type="button"
                  onClick={() => setView("settings")}
                  className={`px-2 py-1 rounded-md text-[11px] font-medium flex items-center gap-1 transition-colors cursor-pointer ${
                    view === "settings"
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:text-foreground hover:bg-muted"
                  }`}
                >
                  <Settings2 className="w-3 h-3" />
                  Cài Đặt
                </button>
              </div>
            </div>
            {permission === "default" && (
              <div className="px-4 py-2.5 bg-primary/10 border-b border-primary/20 flex items-center justify-between gap-2">
                <span className="text-[11px] text-foreground leading-snug">
                  Cấp Quyền Trình Duyệt Để Nhận Thông Báo Đẩy Ngay Cả Khi Ẩn Cửa Sổ.
                </span>
                <button
                  type="button"
                  onClick={() => void onRequestPermission()}
                  className="px-2.5 py-1.5 rounded-lg bg-primary text-primary-foreground text-[11px] font-semibold hover:opacity-90 shrink-0 cursor-pointer"
                >
                  Bật Ngay
                </button>
              </div>
            )}
            {permission === "denied" && (
              <div className="px-4 py-2.5 bg-warning-soft border-b border-warning/30 text-[11px] text-warning-soft-foreground leading-snug">
                Trình Duyệt Đang Chặn Thông Báo. Hãy Bấm Vào Biểu Tượng Ổ Khóa Trên Thanh Địa Chỉ →
                Cho Phép <strong>Thông Báo (Notifications)</strong> Rồi Tải Lại Trang.
              </div>
            )}
            {view === "list" ? (
              <div>
                <div className="px-4 py-2 border-b border-border flex items-center justify-between gap-2 text-[11px]">
                  <button
                    type="button"
                    onClick={onTestPush}
                    className="text-primary hover:underline font-medium cursor-pointer"
                  >
                    Gửi Thông Báo Thử
                  </button>
                  <div className="flex items-center gap-3">
                    {unreadCount > 0 && (
                      <button
                        type="button"
                        onClick={onMarkAllRead}
                        className="flex items-center gap-1 text-muted-foreground hover:text-foreground cursor-pointer"
                      >
                        <CheckCheck className="w-3.5 h-3.5" />
                        Đã Đọc
                      </button>
                    )}
                    {items.length > 0 && (
                      <button
                        type="button"
                        onClick={onClearAll}
                        className="flex items-center gap-1 text-muted-foreground hover:text-destructive cursor-pointer"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                        Xóa
                      </button>
                    )}
                  </div>
                </div>
                <div className="max-h-80 overflow-y-auto custom-scrollbar divide-y divide-border">
                  {items.length === 0 ? (
                    <div className="py-10 px-4 text-center text-xs text-muted-foreground">
                      Chưa Có Thông Báo Đẩy Nào.
                    </div>
                  ) : (
                    items.map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => {
                          onSelectItem(item);
                          setOpen(false);
                        }}
                        className={`w-full text-left px-4 py-3 flex items-start gap-2.5 hover:bg-muted/60 transition-colors cursor-pointer ${
                          item.read ? "opacity-75" : "bg-primary/5"
                        }`}
                      >
                        {renderItemIcon(item)}
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs font-semibold text-foreground truncate">
                              {item.title}
                            </span>
                            <span className="text-[10px] font-mono text-muted-foreground shrink-0">
                              {item.timestamp}
                            </span>
                          </div>
                          <p className="text-[11px] text-muted-foreground line-clamp-2 mt-0.5 leading-relaxed">
                            {item.body}
                          </p>
                        </div>
                        {!item.read && (
                          <span className="w-2 h-2 rounded-full bg-primary mt-1.5 shrink-0" />
                        )}
                      </button>
                    ))
                  )}
                </div>
              </div>
            ) : (
              <div className="p-4 space-y-3 text-xs">
                <label className="flex items-center justify-between gap-3 cursor-pointer">
                  <div>
                    <div className="font-semibold text-foreground">Bật Thông Báo Đẩy</div>
                    <div className="text-[11px] text-muted-foreground">
                      Hiện Popup Windows/Trình Duyệt Khi Có Sự Kiện Mới
                    </div>
                  </div>
                  <input
                    type="checkbox"
                    checked={prefs.enabled}
                    onChange={(e) =>
                      onUpdatePrefs({ ...prefs, enabled: e.target.checked })
                    }
                    className="h-4 w-4 accent-primary cursor-pointer"
                  />
                </label>
                <label className="flex items-center justify-between gap-3 cursor-pointer">
                  <div className="flex items-center gap-2">
                    {prefs.sound ? (
                      <Volume2 className="w-4 h-4 text-primary shrink-0" />
                    ) : (
                      <VolumeX className="w-4 h-4 text-muted-foreground shrink-0" />
                    )}
                    <div>
                      <div className="font-medium text-foreground">Âm Thanh Thông Báo</div>
                      <div className="text-[11px] text-muted-foreground">
                        Phát Tiếng Chuông Nhẹ Khi Có Thông Báo Mới
                      </div>
                    </div>
                  </div>
                  <input
                    type="checkbox"
                    checked={prefs.sound}
                    onChange={(e) =>
                      onUpdatePrefs({ ...prefs, sound: e.target.checked })
                    }
                    className="h-4 w-4 accent-primary cursor-pointer"
                  />
                </label>
                <div className="pt-2 border-t border-border space-y-2.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                    Loại Sự Kiện Nhận Thông Báo
                  </div>
                  {(Object.keys(categoryMeta) as PushCategory[]).map((key) => {
                    const meta = categoryMeta[key];
                    return (
                      <label
                        key={key}
                        className="flex items-start justify-between gap-3 cursor-pointer"
                      >
                        <div className="flex items-start gap-2 min-w-0">
                          <span className="mt-0.5 shrink-0">{meta.icon}</span>
                          <div className="min-w-0">
                            <div className="font-medium text-foreground">{meta.label}</div>
                            <div className="text-[11px] text-muted-foreground leading-snug">
                              {meta.desc}
                            </div>
                          </div>
                        </div>
                        <input
                          type="checkbox"
                          checked={prefs.events[key]}
                          onChange={() => toggleCategory(key)}
                          className="h-4 w-4 mt-0.5 accent-primary cursor-pointer shrink-0"
                        />
                      </label>
                    );
                  })}
                </div>
              </div>
            )}
          </div>,
          document.body
        )}
    </div>
  );
}