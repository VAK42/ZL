"use client";
import React from "react";
export interface SectionHeaderProps {
  step: number;
  title: string;
  right?: React.ReactNode;
  className?: string;
}
export function SectionHeader({
  step,
  title,
  right,
  className = "",
}: SectionHeaderProps) {
  return (
    <div
      className={`flex items-center justify-between pb-3 border-b border-border ${className}`.trim()}
    >
      <div className="flex items-center space-x-2">
        <span className="w-6 h-6 rounded-full bg-primary-soft text-primary-soft-foreground   text-xs font-semibold flex items-center justify-center shrink-0">
          {step}
        </span>
        <h4 className="text-xs font-semibold text-primary uppercase tracking-wider">{title}</h4>
      </div>
      {right}
    </div>
  );
}