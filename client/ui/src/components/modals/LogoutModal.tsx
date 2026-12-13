"use client";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { APIClient, getAPIErrorMessage } from "@/API/axios";
import { Button } from "@/components/ui/button";
import { Loader2, LogOut } from "lucide-react";
import React, { useState } from "react";
import { toast } from "sonner";
interface LogoutModalProps {
  open: boolean;
  email?: string;
  onClose: () => void;
  onSuccess: () => Promise<void>;
}
export function LogoutModal({
  open,
  email,
  onClose,
  onSuccess,
}: LogoutModalProps) {
  const [submitting, setSubmitting] = useState(false);
  const handleLogout = async () => {
    if (submitting) return;
    setSubmitting(true);
    try {
      await APIClient.post("/api/license/logout");
      toast.success("Đã Đăng Xuất Bản Quyền Trên Máy Tính Này");
      await onSuccess();
      onClose();
    } catch (err) {
      toast.error("Lỗi Khi Đăng Xuất: " + getAPIErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };
  return (
    <Dialog
      open={open}
      onOpenChange={(nextOpen) => {
        if (!nextOpen && !submitting) onClose();
      }}
    >
      <DialogContent
        showCloseButton={!submitting}
        className="glassPanel sm:max-w-md p-6 rounded-2xl border border-border shadow-2xl gap-5"
      >
        <DialogHeader className="flex flex-row items-center gap-3.5 space-y-0 text-left">
          <div className="w-10 h-10 rounded-xl bg-destructive-soft text-destructive-soft-foreground flex items-center justify-center shrink-0">
            <LogOut className="w-5 h-5" />
          </div>
          <div className="min-w-0 space-y-1">
            <DialogTitle className="text-base font-semibold">
              Xác Nhận Đăng Xuất
            </DialogTitle>
            <DialogDescription className="text-xs text-muted-foreground leading-relaxed">
              {email
                ? `Bạn Có Chắc Chắn Muốn Đăng Xuất Tài Khoản ${email} Khỏi Thiết Bị Này Ko?`
                : "Bạn Có Chắc Chắn Muốn Đăng Xuất Bản Quyền Khỏi Thiết Bị Này Ko?"}
            </DialogDescription>
          </div>
        </DialogHeader>
        <DialogFooter className="!mx-0 !mb-0 !p-0 !bg-transparent !border-0 flex flex-row justify-end gap-2">
          <Button
            type="button"
            variant="outline"
            disabled={submitting}
            onClick={onClose}
            className="h-9 px-4 !rounded-lg text-xs font-semibold cursor-pointer"
          >
            Hủy
          </Button>
          <Button
            type="button"
            variant="destructive"
            disabled={submitting}
            onClick={handleLogout}
            className="h-9 px-4 !rounded-lg !bg-destructive-hover hover:!bg-destructive-hover   !text-destructive-foreground text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5"
          >
            {submitting && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            <span>{submitting ? "Đang Đăng Xuất..." : "Đăng Xuất"}</span>
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}