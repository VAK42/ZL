"use client";
import React from "react";
export type TabBannerAccent =
  | "primary"
  | "success"
  | "warning"
  | "destructive";
const accentStyles: Record<
  TabBannerAccent,
  { border: string; iconBox: string }
> = {
  primary: {
    border: "border-l-primary",
    iconBox: "bg-primary-soft border-primary text-primary-soft-foreground",
  },
  success: {
    border: "border-l-success",
    iconBox: "bg-success-soft border-success text-success-soft-foreground",
  },
  warning: {
    border: "border-l-warning",
    iconBox: "bg-warning-soft border-warning text-warning-soft-foreground",
  },
  destructive: {
    border: "border-l-destructive",
    iconBox: "bg-destructive-soft border-destructive text-destructive-soft-foreground",
  },
};
interface TabBannerProps {
  title: React.ReactNode;
  description: React.ReactNode;
  icon: React.ReactNode;
  accent?: TabBannerAccent;
  actions?: React.ReactNode;
  className?: string;
}
export function TabBanner({
  title,
  description,
  icon,
  accent = "primary",
  actions,
  className = "",
}: TabBannerProps) {
  const styles = accentStyles[accent];
  return (
    <div
      className={`glassPanel p-5 rounded-2xl flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-l-4 ${styles.border} ${className}`.trim()}
    >
      <div className="flex items-center space-x-3.5 min-w-0">
        <div
          aria-hidden="true"
          className={`w-11 h-11 rounded-2xl border flex items-center justify-center shrink-0 ${styles.iconBox}`}
        >
          {icon}
        </div>
        <div className="min-w-0 flex-1">
          <h3 className="text-xl font-semibold text-foreground">{title}</h3>
          <p className="text-xs text-muted-foreground mt-0.5">{description}</p>
        </div>
      </div>
      {actions != null && <div className="shrink-0">{actions}</div>}
    </div>
  );
}