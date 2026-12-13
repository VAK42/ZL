"use client";
import { motion, useReducedMotion } from "motion/react";
import React from "react";
interface StatCardProps {
  title: string;
  value: React.ReactNode;
  icon: React.ReactNode;
  subtitle?: React.ReactNode;
  valueClassName?: string;
  subtitleClassName?: string;
  className?: string;
  delay?: number;
}
export function StatCard({
  title,
  value,
  icon,
  subtitle,
  valueClassName = "text-3xl font-semibold leading-tight text-foreground",
  subtitleClassName = "text-xs text-muted-foreground mt-2",
  className = "",
  delay = 0,
}: StatCardProps) {
  const prefersReducedMotion = useReducedMotion();
  return (
    <motion.div
      initial={prefersReducedMotion ? false : { opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={
        prefersReducedMotion
          ? { duration: 0 }
          : { duration: 0.25, delay, ease: "easeOut" }
      }
      whileHover={
        prefersReducedMotion
          ? undefined
          : { y: -2, transition: { duration: 0.15 } }
      }
      className={`glassPanel p-5 h-full rounded-2xl flex items-center justify-between gap-4 ${className}`.trim()}
    >
      <div className="min-w-0 flex-1 flex flex-col justify-center">
        <span className="block truncate text-sm font-semibold tracking-wider text-muted-foreground uppercase mb-1.5">
          {title}
        </span>
        <div className={`mt-2 ${valueClassName}`}>{value}</div>
        {subtitle != null && (
          <div className={`${subtitleClassName} wrap-break-word`}>{subtitle}</div>
        )}
      </div>
      <div
        aria-hidden="true"
        className=" shrink-0 rounded-xl  flex items-center justify-center"
      >
        {icon}
      </div>
    </motion.div>
  );
}