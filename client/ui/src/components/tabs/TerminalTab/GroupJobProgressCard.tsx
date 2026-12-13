"use client";
import { Button } from "@/components/ui/button";
import { Square, X } from "lucide-react";
import React from "react";
const statusLabels: Record<string, string> = {
  queued: "Chờ Xử Lý",
  sending: "Đang Gửi",
  sent: "Đã Gửi",
  partial: "Đã Gửi 1 Phần",
  failed: "Lỗi",
  unconfirmed: "Chưa Xác Nhận",
  notProcessed: "Chưa Xử Lý",
  rateLimited: "Zalo Giới Hạn",
  running: "Đang Chạy",
  stopping: "Đang Dừng",
  stopped: "Đã Dừng",
  completed: "Hoàn Tất",
  completedWithErrors: "Đã Xử Lý, Cần Kiểm Tra Lỗi",
  limitReached: "Đã Đạt Giới Hạn",
};
const activeJobStatuses = new Set(["running", "stopping"]);
export interface GroupProgressCounter {
  label: string;
  value: number;
  colorClass: string;
}
export interface GroupJobProgressCardProps {
  title: string;
  status: string;
  processed: number;
  total: number;
  unitLabel: string;
  message: string;
  counters: GroupProgressCounter[];
  failedLabel?: string;
  onStop?: () => void;
  onDismiss?: () => void;
}
export function GroupJobProgressCard({
  title,
  status,
  processed,
  total,
  unitLabel,
  message,
  counters,
  failedLabel,
  onStop,
  onDismiss,
}: GroupJobProgressCardProps) {
  const statusNorm = String(status || "").trim().toLowerCase();
  const isActive = activeJobStatuses.has(statusNorm);
  const statusLabel =
    statusNorm === "failed" && failedLabel
      ? failedLabel
      : statusLabels[statusNorm] || status;
  const percent = Math.min(100, Math.max(0, Math.round((processed / Math.max(1, total)) * 100)));
  const barColor =
    statusNorm === "failed"
      ? "bg-destructive"
      : statusNorm === "completedWithErrors"
        ? "bg-warning"
        : "bg-primary";
  return (
    <div className="glassPanel p-4 rounded-2xl space-y-3" aria-live="polite">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-2">
          <span className="font-bold text-foreground">{title}</span>
          <span className="text-muted-foreground">·</span>
          <span className="font-bold text-primary">{statusLabel}</span>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-muted-foreground">
            {processed}/{total} {unitLabel} · {percent}%
          </span>
          {isActive && onStop && (
            <Button
              variant="outline"
              type="button"
              disabled={statusNorm === "stopping"}
              onClick={onStop}
              className="h-7 px-2.5 !rounded-sm !bg-destructive-soft hover:!bg-destructive-soft-hover !text-destructive-soft-foreground    !border-0 text-[11px] font-bold disabled:opacity-40"
            >
              <Square className="w-3 h-3 mr-1" />
              Dừng
            </Button>
          )}
          {!isActive && onDismiss && (
            <button
              type="button"
              onClick={onDismiss}
              aria-label={`Đóng ${title}`}
              className="p-1 !rounded-sm text-muted-foreground hover:text-foreground hover:bg-muted-hover transition"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>
      <div className="w-full h-2 rounded-full bg-muted overflow-hidden">
        <div
          className={`h-full transition-all duration-300 ${barColor}`}
          style={{ width: `${percent}%` }}
        />
      </div>
      <p className="text-xs text-foreground">{message}</p>
      <div className="flex flex-wrap gap-5 text-xs">
        {counters.map((counter) => (
          <span key={counter.label} className={`${counter.colorClass} font-medium`}>
            {counter.label}: <span className="font-bold">{counter.value}</span>
          </span>
        ))}
      </div>
    </div>
  );
}