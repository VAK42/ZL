"use client";
import { GroupFriendJobResponse, GroupMessageJobResponse } from "../GroupsTab/types/groupTab.types";
import { GroupJobProgressCard } from "./GroupJobProgressCard";
import React, { useEffect, useMemo, useRef } from "react";
import { LogItem, ZaloAccount } from "@/types/zalo";
import { TabBanner } from "@/components/TabBanner";
import { Button } from "@/components/ui/button";
import { Terminal } from "lucide-react";
export interface GroupProgressEntry<T> {
  job: T;
  onStop: () => void;
}
interface TerminalTabProps {
  logs: LogItem[];
  accounts?: ZaloAccount[];
  isActive?: boolean;
  onClear: () => void;
  groupFriendProgress?: GroupProgressEntry<GroupFriendJobResponse> | null;
  groupMessageProgress?: GroupProgressEntry<GroupMessageJobResponse> | null;
  onDismissFriendProgress?: () => void;
  onDismissMessageProgress?: () => void;
}
export function TerminalTab({
  logs,
  accounts = [],
  isActive = true,
  onClear,
  groupFriendProgress,
  groupMessageProgress,
  onDismissFriendProgress,
  onDismissMessageProgress,
}: TerminalTabProps) {
  const screenRef = useRef<HTMLDivElement | null>(null);
  const accountLabelMap = useMemo(() => {
    const map: Record<string, string> = {};
    for (const acc of accounts) {
      const name = (acc.name || "").trim();
      const phone = (acc.phone || "").trim();
      if (name && phone) {
        map[acc.id] = `${name} - ${phone}`;
      } else {
        map[acc.id] = name || phone || acc.id.slice(0, 8);
      }
    }
    return map;
  }, [accounts]);
  useEffect(() => {
    if (isActive && screenRef.current) {
      screenRef.current.scrollTop = screenRef.current.scrollHeight;
    }
  }, [logs, isActive]);
  const colorClass = (level: string) => {
    if (level === "info") return "text-primary";
    if (level === "success") return "text-success font-semibold";
    if (level === "warning") return "text-warning";
    if (level === "error") return "text-destructive font-semibold";
    return "text-foreground";
  };
  return (
    <section className="space-y-4">
      <TabBanner
        accent="primary"
        icon={<Terminal className="w-5 h-5" />}
        title="Nhật Ký Tác Vụ Realtime"
        description="Bắn Log Trực Tiếp Từ Playwright Automation Engine Qua WebSocket"
        actions={
          <Button
            variant="ghost"
            type="button"
            onClick={onClear}
            className="h-auto px-3 py-1.5 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold transition"
          >
            Xóa Nhật Ký
          </Button>
        }
      />
      {(groupFriendProgress || groupMessageProgress) && (
        <div
          className={`grid grid-cols-1 gap-4 ${groupFriendProgress && groupMessageProgress ? "xl:grid-cols-2" : ""}`}
        >
          {groupFriendProgress && (
            <GroupJobProgressCard
              title="Quét & Kết Bạn Thành Viên Nhóm"
              status={groupFriendProgress.job.status}
              processed={groupFriendProgress.job.processed}
              total={groupFriendProgress.job.total}
              unitLabel="Đã Xử Lý"
              message={groupFriendProgress.job.message}
              failedLabel="Ko Gửi Thành Công"
              counters={[
                { label: "Đã Gửi", value: groupFriendProgress.job.sent || 0, colorClass: "text-success" },
                { label: "Bỏ Qua", value: groupFriendProgress.job.skipped || 0, colorClass: "text-muted-foreground" },
                { label: "Lỗi", value: groupFriendProgress.job.failed || 0, colorClass: "text-destructive" },
                { label: "Chưa Xác Nhận", value: groupFriendProgress.job.unconfirmed || 0, colorClass: "text-warning" },
              ]}
              onStop={groupFriendProgress.onStop}
              onDismiss={onDismissFriendProgress}
            />
          )}
          {groupMessageProgress && (
            <GroupJobProgressCard
              title="Gửi Tin & Ảnh Vào Nhóm"
              status={groupMessageProgress.job.status}
              processed={groupMessageProgress.job.processed}
              total={groupMessageProgress.job.total}
              unitLabel="Nhóm Đã Xử Lý"
              message={groupMessageProgress.job.message}
              counters={[
                { label: "Gửi Đủ", value: groupMessageProgress.job.sent || 0, colorClass: "text-success" },
                { label: "1 Phần", value: groupMessageProgress.job.partial || 0, colorClass: "text-warning" },
                { label: "Lỗi", value: groupMessageProgress.job.failed || 0, colorClass: "text-destructive" },
                { label: "Chưa Xác Nhận", value: groupMessageProgress.job.unconfirmed || 0, colorClass: "text-warning" },
              ]}
              onStop={groupMessageProgress.onStop}
              onDismiss={onDismissMessageProgress}
            />
          )}
        </div>
      )}
      <div className="w-full rounded-xl overflow-hidden border border-border bg-card shadow-xl">
        <div className="h-9 px-3.5 bg-muted border-b border-border flex items-center select-none">
          <div className="flex items-center gap-2 shrink-0">
            <span className="w-3 h-3 rounded-full bg-destructive border border-destructive/70" />
            <span className="w-3 h-3 rounded-full bg-warning border border-warning/70" />
            <span className="w-3 h-3 rounded-full bg-success border border-success/70" />
          </div>
        </div>
        <div
          ref={screenRef}
          className="w-full h-[520px] bg-card p-4 font-mono text-xs overflow-y-auto terminalScroll space-y-1.5 text-foreground"
        >
          {logs.length === 0 ? (
            <div className="leading-relaxed text-muted-foreground">
              Kết Nối WebSocket Realtime Sẵn Sàng...
            </div>
          ) : (
            logs.map((item, idx) => {
              const accLabel = item.accountID
                ? accountLabelMap[item.accountID] || item.accountID.slice(0, 8)
                : "";
              const cleanMsg = String(item.message || "");
              return (
                <div key={idx} className="leading-relaxed break-words">
                  <span className="text-muted-foreground">{item.timestamp}</span>{" "}
                  {accLabel && (
                    <span className="text-muted-foreground dark:text-muted-foreground font-semibold">{accLabel} · </span>
                  )}
                  <span className={colorClass(item.level)}>{cleanMsg}</span>
                </div>
              );
            })
          )}
        </div>
      </div>
    </section>
  );
}