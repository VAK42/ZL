"use client";
import { Activity, Calendar, HeartHandshake, Layers, MessageSquare, PlusCircle, Send, ShieldCheck, Terminal, UserPlus, Users } from "lucide-react";
import { CampaignItem, LicenseInfo, LogItem, TabID, ZaloAccount } from "@/types/zalo";
import { ListItemsSkeleton, StatCardsSkeleton } from "@/components/LoadingSkeletons";
import { StatCard } from "@/components/StatCard";
import { Button } from "@/components/ui/button";
import { useEffect, useRef, useState } from "react";
function AccountAvatar({ account }: { account: ZaloAccount }) {
  const [failed, setFailed] = useState(false);
  const initial = (account.name || account.phone || "?").trim().charAt(0).toUpperCase() || "?";
  return (
    <div className="relative shrink-0">
      {account.avatarURL && !failed ? (
        <img src={account.avatarURL} alt="" onError={() => setFailed(true)} className="h-9 w-9 rounded-full object-cover bg-muted" />
      ) : (
        <span aria-hidden="true" className="flex h-9 w-9 items-center justify-center rounded-full bg-primary-soft text-primary-soft-foreground text-xs font-semibold">{initial}</span>
      )}
      <span className={`absolute -bottom-0.5 -right-0.5 h-2.5 w-2.5 rounded-full border-2 border-card ${account.status === "loggedIn" ? "bg-success" : "bg-warning"}`} />
    </div>
  );
}
interface DashboardTabProps {
  accounts: ZaloAccount[];
  campaigns: CampaignItem[];
  license: LicenseInfo | null;
  logs: LogItem[];
  isActive?: boolean;
  onSwitchTab: (tab: TabID) => void;
  onOpenAddAccount: () => void;
  onOpenCreateCampaign?: () => void;
  onOpenCampaignsList: () => void;
  onOpenAccountBrowser: (id: string) => void;
  loading?: boolean;
}
export function DashboardTab({
  accounts,
  campaigns,
  license,
  logs,
  isActive = true,
  onSwitchTab,
  onOpenAddAccount,
  onOpenCreateCampaign,
  onOpenCampaignsList,
  onOpenAccountBrowser,
  loading = false,
}: DashboardTabProps) {
  const logBoxRef = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    if (isActive && logBoxRef.current) {
      logBoxRef.current.scrollTop = logBoxRef.current.scrollHeight;
    }
  }, [logs, isActive]);
  const loggedInCount = accounts.filter((a) => a.status === "loggedIn").length;
  const proxyCount = accounts.filter((a) => Boolean(a.proxyHost)).length;
  const runningCamps = campaigns.filter((c) => c.status === "running").length;
  const completedCamps = campaigns.filter((c) => c.status === "completed").length;
  const totalSent = campaigns.reduce((acc, c) => acc + (c.sentCount || 0), 0);
  const totalTargetsAll = campaigns.reduce((acc, c) => acc + (c.totalTargets || 0), 0);
  const todaySentTotal = accounts.reduce((acc, a) => acc + (a.sentToday || 0), 0);
  const successRate = totalTargetsAll > 0 ? Math.round((totalSent / totalTargetsAll) * 100) : 0;
  let expireText = "Chưa Có Gói";
  let daysLeft = 0;
  if (license?.expireDate) {
    const exp = new Date(license.expireDate);
    if (!Number.isNaN(exp.getTime())) {
      expireText = exp.toLocaleDateString("vi-VN");
      daysLeft = Math.max(0, Math.ceil((exp.getTime() - Date.now()) / (1000 * 60 * 60 * 24)));
    }
  }
  const logColorClass = (level: string) => {
    if (level === "info") return "text-primary";
    if (level === "success") return "text-success font-semibold";
    if (level === "warning") return "text-warning";
    if (level === "error") return "text-destructive font-semibold";
    return "text-foreground";
  };
  return (
    <section className="space-y-4">
      {loading ? (
        <StatCardsSkeleton count={4} />
      ) : (
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 xl:gap-5">
        <StatCard
          title="Tài Khoản Zalo"
          value={accounts.length}
          delay={0}
          icon={<Users className="text-primary" size={20} />}
          subtitle={
            <>
              <span className="font-semibold text-foreground">{loggedInCount} Đã Đăng Nhập</span> /{" "}
              {proxyCount} Dùng Proxy
            </>
          }
        />
        <StatCard
          title="Chiến Dịch"
          value={campaigns.length}
          delay={0.05}
          icon={<Layers className="text-primary" size={20} />}
          subtitle={
            <>
              <span className="font-semibold text-foreground">{runningCamps} Đang Chạy</span> /{" "}
              {completedCamps} Hoàn Thành
            </>
          }
        />
        <StatCard
          title="Tin Đã Gửi"
          value={totalSent}
          delay={0.1}
          icon={<Send className="text-success" size={20} />}
          subtitle={
            <>
              <span className="font-semibold text-foreground">Hôm Nay: {todaySentTotal} Tin</span> /{" "}
              {successRate}%
            </>
          }
        />
        <StatCard
          title="Hạn Gói Cước"
          value={expireText}
          delay={0.15}
          valueClassName="text-xl xl:text-2xl font-semibold leading-tight text-foreground"
          icon={<Calendar className="text-warning" size={20} />}
          subtitle={
            license?.expireDate ? (
              <>
                <span className="font-semibold text-foreground">Còn {daysLeft} Ngày</span> / Tối Đa{" "}
                {license.maxZaloAccounts || 0} Tài Khoản
              </>
            ) : (
              "Đăng Nhập Cloud Server"
            )
          }
        />
      </div>
      )}
      <div className="glassPanel p-5 rounded-2xl flex flex-col gap-4">
        <div>
          <h3 className="text-xl font-semibold uppercase">Thao Tác Nhanh</h3>
          <p className="text-xs text-muted-foreground">
            Khởi Tạo Nhanh Tài Khoản, Chiến Dịch Gửi Tin SĐT, Quét Nhóm Hoặc Chăm Sóc Bạn Bè
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <Button variant="ghost"
            type="button"
            onClick={() => {
              onSwitchTab("accounts");
              onOpenAddAccount();
            }}
            className="h-auto px-3.5 py-2 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold text-xs flex items-center gap-1.5 transition shadow-sm"
          >
            <UserPlus size={16} />
            <span>Thêm Tài Khoản Zalo</span>
          </Button>
          <Button variant="ghost"
            type="button"
            onClick={() => (onOpenCreateCampaign ? onOpenCreateCampaign() : onSwitchTab("campaigns"))}
            className="h-auto px-3.5 py-2 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold text-xs flex items-center gap-1.5 transition"
          >
            <PlusCircle size={16} />
            <span>Tạo Chiến Dịch SĐT</span>
          </Button>
          <Button variant="ghost"
            type="button"
            onClick={() => onSwitchTab("groups")}
            className="h-auto px-3.5 py-2 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold text-xs flex items-center gap-1.5 transition"
          >
            <MessageSquare size={16} />
            <span>Quét &amp; Gửi Tin Nhóm</span>
          </Button>
          <Button variant="ghost"
            type="button"
            onClick={() => onSwitchTab("friends")}
            className="h-auto px-3.5 py-2 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold text-xs flex items-center gap-1.5 transition"
          >
            <HeartHandshake size={16} />
            <span>Duyệt &amp; Chăm Sóc Bạn Bè</span>
          </Button>
        </div>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
        <div className="glassPanel p-5 rounded-2xl space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-2">
              <ShieldCheck className=" text-success" />
              <h4 className="text-sm font-semibold">Sức Khỏe Tài Khoản & Sản Lượng Hôm Nay</h4>
            </div>
            <Button variant="ghost"
              type="button"
              onClick={() => onSwitchTab("accounts")}
              className="text-xs text-primary hover:underline"
            >
              Quản Lý Tất Cả →
            </Button>
          </div>
          <div className="divide-y divide-border max-h-80 overflow-y-auto pr-1">
            {loading ? (
              <ListItemsSkeleton rows={3} compact />
            ) : accounts.length === 0 ? (
              <div className="py-6 text-center text-xs text-muted-foreground">
                Chưa Có Tài Khoản Zalo Nào. Bấm &quot;+ Thêm Tài Khoản Zalo&quot; Để Bắt Đầu!
              </div>
            ) : (
              accounts.map((a) => (
                <div key={a.id} className="py-2.5 flex items-center justify-between gap-2">
                  <AccountAvatar key={`${a.id}:${a.avatarURL || ""}`} account={a} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center space-x-2">
                      <span className="text-xs font-semibold text-foreground truncate">{a.name}</span>
                      <span className="text-xs font-mono text-muted-foreground">{a.phone || ""}</span>
                    </div>
                    <div className="text-xs text-muted-foreground mt-0.5">
                      {a.proxyHost ? (
                        <span className="text-primary font-mono">
                          {a.proxyHost}:{a.proxyPort}
                        </span>
                      ) : (
                        "Mạng Trực Tiếp"
                      )}{" "}
                      • Hôm Nay:{" "}
                      <span className="text-success font-semibold">{a.sentToday || 0} Tin</span>
                    </div>
                  </div>
                  <Button variant="ghost"
                    type="button"
                    onClick={() => onOpenAccountBrowser(a.id)}
                    className="h-auto px-2.5 py-1 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold shrink-0"
                  >
                    Mở Zalo
                  </Button>
                </div>
              ))
            )}
          </div>
        </div>
        <div className="space-y-5">
          <div className="glassPanel p-5 rounded-2xl space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center space-x-2">
                <Activity className=" text-primary" />
                <h4 className="text-sm font-semibold">Tiến Độ Chiến Dịch Gần Đây</h4>
              </div>
              <Button variant="ghost"
                type="button"
                onClick={onOpenCampaignsList}
                className="h-auto text-xs text-primary hover:underline"
              >
                Xem Chi Tiết →
              </Button>
            </div>
            <div className="space-y-2.5 max-h-44 overflow-y-auto pr-1">
              {loading ? (
                <ListItemsSkeleton rows={3} compact />
              ) : campaigns.length === 0 ? (
                <div className="py-4 text-center text-xs text-muted-foreground">
                  Chưa Có Chiến Dịch Nào Được Tạo
                </div>
              ) : (
                campaigns.slice(0, 4).map((c) => {
                  const doneCount =
                    (c.sentCount || 0) +
                    (c.strangerBlockedCount || 0) +
                    (c.noZaloCount || 0) +
                    (c.failedCount || 0);
                  const pct = c.totalTargets
                    ? Math.min(100, Math.round((doneCount / c.totalTargets) * 100))
                    : 0;
                  return (
                    <div
                      key={c.id}
                      className="p-2.5 rounded-xl bg-background border border-border space-y-1.5"
                    >
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-semibold text-foreground truncate pr-2">{c.name}</span>
                        <span className="font-mono text-xs text-success shrink-0">
                          {c.sentCount}/{c.totalTargets} SĐT · {pct}%
                        </span>
                      </div>
                      <div className="w-full bg-muted rounded-full h-1.5 overflow-hidden">
                        <div
                          className="bg-primary h-1.5 rounded-full transition-all duration-300"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>
          <div className="glassPanel p-5 rounded-2xl space-y-2.5">
            <div className="flex items-center justify-between">
              <div className="flex items-center space-x-2">
                <Terminal className=" text-primary" />
                <h4 className="text-sm font-semibold">Nhật Ký Hoạt Động Trực Tiếp</h4>
              </div>
              <Button variant="ghost"
                type="button"
                onClick={() => onSwitchTab("terminal")}
                className="text-xs text-primary hover:underline "
              >
                Mở Console Đầy Đủ →
              </Button>
            </div>
            <div
              ref={logBoxRef}
              className="h-60 overflow-y-auto rounded-xl bg-muted border border-border p-3 font-mono text-xs space-y-1 text-foreground"
            >
              {loading && logs.length === 0 ? (
                <ListItemsSkeleton rows={4} compact />
              ) : logs.length === 0 ? (
                <div className="text-muted-foreground">
                  Sẵn Sàng Theo Dõi Tác Vụ Tự Động Hóa...
                </div>
              ) : (
                logs.slice(-25).map((item, i) => (
                  <div key={i} className="leading-relaxed">
                    <span className="text-muted-foreground">{item.timestamp}</span>{" "}
                    <span className={logColorClass(item.level)}>
                      {String(item.message || "")}
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}