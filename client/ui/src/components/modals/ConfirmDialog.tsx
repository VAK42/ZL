"use client";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { AlertTriangle, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import React from "react";
export interface ConfirmDialogProps {
  open: boolean;
  title: string;
  description: React.ReactNode;
  confirmLabel?: string;
  cancelLabel?: string;
  variant?: "destructive" | "default";
  loading?: boolean;
  onConfirm: () => void | Promise<void>;
  onCancel: () => void;
}
export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = "Xác Nhận",
  cancelLabel = "Hủy",
  variant = "destructive",
  loading = false,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  return (
    <Dialog
      open={open}
      onOpenChange={(nextOpen) => {
        if (!nextOpen && !loading) onCancel();
      }}
    >
      <DialogContent
        showCloseButton={!loading}
        className="glassPanel sm:max-w-md p-6 rounded-2xl border border-border shadow-2xl"
      >
        <DialogHeader className="flex flex-row items-start gap-3 text-left">
          <div
            className={`w-10 h-10 rounded-xl flex items-center justify-center shrink-0 border ${
              variant === "destructive"
                ? "bg-destructive-soft border-destructive text-destructive-soft-foreground"
                : "bg-primary-soft border-primary text-primary-soft-foreground"
            }`}
          >
            <AlertTriangle className="w-5 h-5" />
          </div>
          <div className="min-w-0 flex-1 space-y-1 pr-6">
            <DialogTitle className="text-base font-semibold text-foreground">{title}</DialogTitle>
            <DialogDescription className="text-xs text-muted-foreground leading-relaxed">
              {description}
            </DialogDescription>
          </div>
        </DialogHeader>
        <DialogFooter className="mt-2 flex flex-row justify-end gap-2 bg-transparent border-0 p-0 mx-0 mb-0">
          <Button
            type="button"
            variant="outline"
            disabled={loading}
            onClick={onCancel}
            className="h-9 px-4 rounded-xl text-xs font-semibold cursor-pointer disabled:pointer-events-auto disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {cancelLabel}
          </Button>
          <Button
            type="button"
            variant="ghost"
            disabled={loading}
            onClick={onConfirm}
            className={`h-9 px-4 !rounded-md text-xs font-semibold cursor-pointer disabled:pointer-events-auto disabled:opacity-50 disabled:cursor-not-allowed ${
              variant === "destructive"
                ? "!bg-destructive-hover hover:!bg-destructive-hover   !text-destructive-foreground !border-0"
                : "!bg-primary hover:!bg-primary-hover dark:!bg-primary dark:hover:!bg-primary !text-primary-foreground !border-0"
            }`}
          >
            {loading && <Loader2 className="w-3.5 h-3.5 animate-spin mr-1.5" />}
            {confirmLabel}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}