"use client";
import { Button } from "@/components/ui/button";
import { Loader2 } from "lucide-react";
import React from "react";
export interface ActionButtonProps
  extends Omit<React.ButtonHTMLAttributes<HTMLButtonElement>, "children"> {
  loading?: boolean;
  label: React.ReactNode;
  loadingLabel?: React.ReactNode;
  icon?: React.ReactNode;
  bgClassName?: string;
}
export function ActionButton({
  loading = false,
  label,
  loadingLabel = "Đang Khởi Chạy...",
  icon,
  bgClassName = "!bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0",
  className = "",
  disabled,
  type = "button",
  ...rest
}: ActionButtonProps) {
  return (
    <Button
      type={type}
      disabled={Boolean(disabled || loading)}
      className={`h-auto w-full py-3.5 !rounded-sm ${bgClassName} disabled:opacity-60 disabled:pointer-events-auto disabled:cursor-not-allowed font-semibold text-xs capitalize tracking-wider transition shadow-sm flex items-center justify-center space-x-2 cursor-pointer ${className}`.trim()}
      {...rest}
    >
      {loading ? <Loader2 className="w-4 h-4 animate-spin shrink-0" /> : icon}
      <span>{loading ? loadingLabel : label}</span>
    </Button>
  );
}