"use client";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Cloud, CloudDownload, CloudUpload, Loader2, RefreshCw } from "lucide-react";
import { APIClient, getAPIErrorMessage } from "@/API/axios";
import { useConfirm } from "@/components/ConfirmProvider";
import React, { useCallback, useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
interface CloudBackupInfo {
  exists: boolean;
  sizeBytes: number;
  SHA256: string;
  updatedAt: string;
  localSizeBytes?: number;
}
interface CloudBackupModalProps {
  open: boolean;
  onClose: () => void;
  onRestored: () => Promise<void>;
}
function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return "0 B";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}
function formatVnDateTime(iso: string): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString("vi-VN", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}
export function CloudBackupModal({ open, onClose, onRestored }: CloudBackupModalProps) {
  const confirm = useConfirm();
  const [info, setInfo] = useState<CloudBackupInfo | null>(null);
  const [loadingInfo, setLoadingInfo] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [restoring, setRestoring] = useState(false);
  const busy = uploading || restoring;
  const loadInfo = useCallback(async () => {
    setLoadingInfo(true);
    try {
      const { data } = await APIClient.get<CloudBackupInfo>("/api/backup/cloud/info");
      setInfo(data);
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Lấy Được Thông Tin Sao Lưu Cloud"));
    } finally {
      setLoadingInfo(false);
    }
  }, []);
  useEffect(() => {
    if (open) void loadInfo();
  }, [open, loadInfo]);
  const handleUpload = async () => {
    if (busy) return;
    setUploading(true);
    try {
      const { data } = await APIClient.post<{
        message?: string;
        sizeBytes?: number;
        SHA256?: string;
        updatedAt?: string;
        localSizeBytes?: number;
      }>("/api/backup/cloud/upload");
      setInfo({
        exists: true,
        sizeBytes: data.sizeBytes ?? 0,
        SHA256: data.SHA256 ?? "",
        updatedAt: data.updatedAt ?? "",
        localSizeBytes: data.localSizeBytes ?? info?.localSizeBytes,
      });
      toast.success(data.message || "Đã Sao Lưu Cơ Sở Dữ Liệu Lên Cloud Thành Công!");
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Lỗi Khi Sao Lưu Lên Cloud"));
    } finally {
      setUploading(false);
    }
  };
  const handleRestore = async () => {
    if (busy || !info?.exists) return;
    const ok = await confirm({
      title: "Khôi Phục Cơ Sở Dữ Liệu Từ Cloud",
      description:
        "Dữ Liệu Cục Bộ Hiện Tại (Tài Khoản, Proxy, Chiến Dịch, Nhật Ký, Danh Bạ Đã Lưu) Sẽ Được Thay Thế Bằng Bản Sao Lưu Trên Cloud. Các Trình Duyệt Đang Mở Sẽ Đóng Lại. Bạn Có Chắc Chắn Tiếp Tục?",
      confirmLabel: "Khôi Phục Ngay",
      cancelLabel: "Hủy",
      variant: "destructive",
    });
    if (!ok) return;
    setRestoring(true);
    try {
      const { data } = await APIClient.post<{
        message?: string;
        localSizeBytes?: number;
      }>("/api/backup/cloud/restore");
      setInfo((prev) =>
        prev ? { ...prev, localSizeBytes: data.localSizeBytes ?? prev.localSizeBytes } : prev
      );
      await onRestored();
      toast.success(data.message || "Đã Khôi Phục Cơ Sở Dữ Liệu Từ Cloud Thành Công!");
      onClose();
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Lỗi Khi Khôi Phục Từ Cloud"));
    } finally {
      setRestoring(false);
    }
  };
  return (
    <Dialog
      open={open}
      onOpenChange={(nextOpen) => {
        if (!nextOpen && !busy) onClose();
      }}
    >
      <DialogContent
        showCloseButton={!busy}
        className="glassPanel sm:max-w-md p-6 rounded-2xl border border-border shadow-2xl gap-5"
      >
        <DialogHeader className="flex flex-row items-center justify-between gap-3 space-y-0 text-left pr-6">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-10 h-10 rounded-xl bg-primary-soft text-primary-soft-foreground flex items-center justify-center shrink-0">
              <Cloud className="w-5 h-5" />
            </div>
            <div className="min-w-0 space-y-1">
              <DialogTitle className="text-base font-semibold">
                Sao Lưu &amp; Khôi Phục Cloud
              </DialogTitle>
              <DialogDescription className="text-xs text-muted-foreground">
                Đồng Bộ Thủ Công Cơ Sở Dữ Liệu Cục Bộ Lên Máy Chủ
              </DialogDescription>
            </div>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="icon-xs"
            disabled={loadingInfo || busy}
            onClick={() => void loadInfo()}
            title="Làm Mới Thông Tin"
            aria-label="Làm Mới Thông Tin"
            className="shrink-0"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loadingInfo ? "animate-spin" : ""}`} />
          </Button>
        </DialogHeader>
        <div className="p-3.5 rounded-xl bg-card border border-border space-y-2 text-xs">
          <div className="flex items-center justify-between gap-2">
            <span className="text-muted-foreground">Cơ Sở Dữ Liệu Cục Bộ:</span>
            <span className="font-mono font-semibold text-foreground">
              {info?.localSizeBytes !== undefined ? formatBytes(info.localSizeBytes) : "—"}
            </span>
          </div>
          <div className="flex items-center justify-between gap-2">
            <span className="text-muted-foreground">Bản Sao Lưu Cloud:</span>
            <span className="font-semibold text-foreground">
              {loadingInfo
                ? "Đang Kiểm Tra..."
                : info?.exists
                ? `${formatBytes(info.sizeBytes)} (Nén)`
                : "Chưa Có"}
            </span>
          </div>
          <div className="flex items-center justify-between gap-2">
            <span className="text-muted-foreground">Cập Nhật Lúc:</span>
            <span className="font-mono text-foreground">
              {info?.exists ? formatVnDateTime(info.updatedAt) : "—"}
            </span>
          </div>
        </div>
        <div className="flex flex-col sm:flex-row gap-2.5">
          <Button
            type="button"
            variant="ghost"
            disabled={busy}
            onClick={() => void handleUpload()}
            className="flex-1 h-10 px-4 !rounded-lg !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground !border-0 text-xs font-semibold cursor-pointer inline-flex items-center justify-center gap-2"
          >
            {uploading ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <CloudUpload className="w-4 h-4" />
            )}
            <span>{uploading ? "Đang Sao Lưu..." : "Sao Lưu Lên Cloud"}</span>
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={busy || !info?.exists}
            onClick={() => void handleRestore()}
            className="flex-1 h-10 px-4 !rounded-lg text-xs font-semibold cursor-pointer inline-flex items-center justify-center gap-2"
          >
            {restoring ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <CloudDownload className="w-4 h-4" />
            )}
            <span>{restoring ? "Đang Khôi Phục..." : "Khôi Phục Từ Cloud"}</span>
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}