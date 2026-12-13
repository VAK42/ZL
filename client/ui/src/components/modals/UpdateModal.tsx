"use client";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { DownloadCloud, Loader, RefreshCw } from "lucide-react";
import React, { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { UpdateInfo } from "@/types/zalo";
import { APIClient } from "@/API/axios";
import { toast } from "sonner";
interface UpdateModalProps {
  updateInfo: UpdateInfo | null;
  onClose: () => void;
}
export function UpdateModal({ updateInfo, onClose }: UpdateModalProps) {
  const [updating, setUpdating] = useState(false);
  const [percent, setPercent] = useState(0);
  const [statusText, setStatusText] = useState("Đang Tải Gói Cập Nhật...");
  const [failed, setFailed] = useState(false);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  useEffect(() => {
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, []);
  useEffect(() => {
    if (!updateInfo) {
      if (pollRef.current) {
        clearInterval(pollRef.current);
        pollRef.current = null;
      }
      return;
    }
    const t = setTimeout(() => {
      setUpdating(false);
      setPercent(0);
      setStatusText("Đang Tải Gói Cập Nhật...");
      setFailed(false);
    }, 0);
    return () => clearTimeout(t);
  }, [updateInfo]);
  if (!updateInfo) return null;
  const handleApply = async () => {
    if (!updateInfo.downloadURL) {
      toast.warning("Chưa Có Link Tải Bản Cập Nhật Trên Server!");
      return;
    }
    setUpdating(true);
    setFailed(false);
    setPercent(5);
    setStatusText("Đang Kết Nối Tới Máy Chủ Cập Nhật...");
    try {
      const { data } = await APIClient.post<{ status?: string; message?: string }>(
        "/api/updater/apply",
        {
          downloadURL: updateInfo.downloadURL,
          SHA256: updateInfo.SHA256 || "",
        }
      );
      if (data.status === "error") {
        throw new Error(data.message || "Ko Thể Khởi Chạy Cập Nhật");
      }
      if (pollRef.current) {
        clearInterval(pollRef.current);
        pollRef.current = null;
      }
      let consecutiveErrors = 0;
      let inFlight = false;
      pollRef.current = setInterval(async () => {
        if (inFlight) return;
        inFlight = true;
        try {
          const { data: pData } = await APIClient.get<{
            error?: string;
            progressPercent?: number;
            statusMessage?: string;
          }>("/api/updater/progress");
          consecutiveErrors = 0;
          if (pData.error) {
            if (pollRef.current) {
              clearInterval(pollRef.current);
              pollRef.current = null;
            }
            setUpdating(false);
            setFailed(true);
            setStatusText("Lỗi: " + pData.error);
            toast.error("Lỗi Khi Tải Bản Cập Nhật: " + pData.error);
            return;
          }
          const pct = Math.max(5, pData.progressPercent || 0);
          setPercent(pct);
          if (pData.statusMessage) setStatusText(pData.statusMessage);
          if (pct >= 100) {
            if (pollRef.current) {
              clearInterval(pollRef.current);
              pollRef.current = null;
            }
            setStatusText(
              "Tải Hoàn Tất! Đang Cài Đặt Bản Cập Nhật & Tự Khởi Động Lại..."
            );
          }
        } catch {
          consecutiveErrors += 1;
          if (consecutiveErrors >= 3) {
            if (pollRef.current) {
              clearInterval(pollRef.current);
              pollRef.current = null;
            }
            setPercent(100);
            setStatusText("Đang Khởi Động Lại Ứng Dụng ADA Zalo Automator...");
          }
        } finally {
          inFlight = false;
        }
      }, 300);
    } catch (err) {
      setUpdating(false);
      setFailed(true);
      toast.error("Lỗi Cập Nhật: " + (err instanceof Error ? err.message : String(err)));
    }
  };
  return (
    <Dialog
      open={Boolean(updateInfo)}
      onOpenChange={(nextOpen) => {
        if (!nextOpen && !updateInfo.isMandatory && !updating) onClose();
      }}
    >
      <DialogContent
        showCloseButton={!updateInfo.isMandatory && !updating}
        className="glassPanel sm:max-w-lg p-6 rounded-2xl border border-primary shadow-2xl max-h-[90vh] flex flex-col overflow-hidden"
      >
        <DialogHeader className="space-y-1 mb-2 text-left">
          <div className="flex items-center space-x-2">
            <DialogTitle className="text-base font-semibold text-foreground">Đã Có Phiên Bản Mới!</DialogTitle>
            <span className="px-2 py-0.5 rounded-full text-xs font-semibold bg-primary-soft text-primary-soft-foreground border border-primary font-mono">
              v{updateInfo.latestVersion}
            </span>
          </div>
          <DialogDescription className="text-xs text-muted-foreground">
            Cập Nhật Nhanh 1-Click, Giữ Nguyên 100% Tài Khoản Zalo & Dữ Liệu
          </DialogDescription>
        </DialogHeader>
        <div className="mb-4 p-3.5 rounded-xl bg-card border border-border space-y-1.5">
          <span className="text-xs font-semibold text-muted-foreground uppercase tracking-wider block">
            Nội Dung Nâng Cấp:
          </span>
          <div className="text-xs text-foreground whitespace-pre-line leading-relaxed max-h-40 overflow-y-auto">
            {updateInfo.changelog || "Bản Cập Nhật Tối Ưu Hóa Hiệu Năng & Sửa Lỗi"}
          </div>
        </div>
        {(updating || failed) && (
          <div className="mb-4 space-y-1.5">
            <div className="flex justify-between text-xs text-muted-foreground">
              <span>{statusText}</span>
              <span className="font-mono text-primary">{percent}%</span>
            </div>
            <div className="w-full bg-muted h-2 rounded-full overflow-hidden">
              <div
                className="bg-gradient-to-r bg-primary  h-full transition-all duration-300"
                style={{ width: `${percent}%` }}
              />
            </div>
          </div>
        )}
        <div className="flex items-center space-x-3">
          <Button variant="default"
            type="button"
            disabled={updating}
            onClick={handleApply}
            className="capitalize h-auto flex-1 py-3 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold text-xs transition shadow-sm flex items-center justify-center space-x-2"
          >
            {updating ? (
              <Loader className="w-4 h-4 animate-spin" />
            ) : failed ? (
              <RefreshCw className="w-4 h-4" />
            ) : (
              <DownloadCloud className="w-4 h-4" />
            )}
            <span>
              {updating
                ? "Đang Nâng Cấp Tự Động..."
                : failed
                ? "Thử Lại"
                : "Cập Nhật Ngay"}
            </span>
          </Button>
          {!updateInfo.isMandatory && !updating && (
            <Button variant="ghost"
              type="button"
              onClick={onClose}
              className="h-auto px-4 py-3 !rounded-sm bg-muted hover:bg-muted-hover text-muted-foreground text-xs font-semibold transition"
            >
              Để Sau
            </Button>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}