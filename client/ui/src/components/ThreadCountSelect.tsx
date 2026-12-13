"use client";
import React, { useEffect, useState } from "react";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
const PRESETS = ["1", "2", "3", "5", "all"];
export interface ThreadCountSelectProps {
  value: string;
  onChange: (value: string) => void;
  maxThreads?: number;
  allLabel?: string;
  triggerClassName?: string;
  inputClassName?: string;
}
export function ThreadCountSelect({
  value,
  onChange,
  maxThreads,
  allLabel = "Tối Đa Theo Tài Khoản",
  triggerClassName = "h-9 px-3.5",
  inputClassName = "h-9 px-3",
}: ThreadCountSelectProps) {
  const isPreset = PRESETS.includes(value);
  const [customMode, setCustomMode] = useState(!isPreset);
  const [customInput, setCustomInput] = useState(!isPreset ? value : "10");
  useEffect(() => {
    if (!PRESETS.includes(value)) {
      setCustomMode(true);
      setCustomInput(value);
    } else if (!customMode) {
      setCustomInput(value === "all" ? "10" : value);
    }
  }, [value, customMode]);
  useEffect(() => {
    if (typeof maxThreads !== "number" || maxThreads <= 0 || value === "all") return;
    const parsed = parseInt(value, 10);
    if (!Number.isNaN(parsed) && parsed > maxThreads) {
      const clamped = String(maxThreads);
      if (customMode) {
        setCustomInput(clamped);
      }
      onChange(clamped);
    }
  }, [customMode, maxThreads, value, onChange]);
  const clampValue = (n: number) =>
    maxThreads && maxThreads > 0 ? Math.min(n, maxThreads) : n;
  const handleSelectChange = (next: string | null) => {
    if (!next) return;
    if (next === "custom") {
      const defaultCustom =
        maxThreads && maxThreads > 0 ? String(Math.min(10, maxThreads)) : "10";
      const initial =
        /^\d+$/.test(value) && parseInt(value, 10) >= 1
          ? String(clampValue(parseInt(value, 10)))
          : defaultCustom;
      setCustomMode(true);
      setCustomInput(initial);
      if (value !== initial) {
        onChange(initial);
      }
      return;
    }
    setCustomMode(false);
    onChange(next);
  };
  const handleInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const raw = e.target.value;
    if (raw === "") {
      setCustomInput("");
      return;
    }
    const parsed = parseInt(raw, 10);
    if (!Number.isNaN(parsed) && parsed >= 1) {
      const clamped = String(clampValue(parsed));
      setCustomInput(clamped);
      onChange(clamped);
    } else {
      setCustomInput(raw);
    }
  };
  const handleInputBlur = () => {
    const parsed = parseInt(customInput, 10);
    if (Number.isNaN(parsed) || parsed < 1) {
      setCustomInput("1");
      onChange("1");
    } else {
      const normalized = String(clampValue(parsed));
      setCustomInput(normalized);
      if (value !== normalized) {
        onChange(normalized);
      }
    }
  };
  const isDisabledPreset = (n: number) =>
    typeof maxThreads === "number" && n > maxThreads;
  const allText =
    typeof maxThreads === "number" ? `${allLabel} (${maxThreads})` : allLabel;
  return (
    <div className="flex items-center gap-2">
      <Select
        value={customMode ? "custom" : value}
        onValueChange={handleSelectChange}
      >
        <SelectTrigger
          className={`flex-1 min-w-0 rounded-xl bg-card border border-border text-foreground text-xs ${triggerClassName}`}
        >
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="1">1 Luồng Tuần Tự</SelectItem>
          <SelectItem value="2" disabled={isDisabledPreset(2)}>
            2 Luồng Song Song
          </SelectItem>
          <SelectItem value="3" disabled={isDisabledPreset(3)}>
            3 Luồng Song Song
          </SelectItem>
          <SelectItem value="5" disabled={isDisabledPreset(5)}>
            5 Luồng Song Song
          </SelectItem>
          <SelectItem value="all">{allText}</SelectItem>
          <SelectItem value="custom">Tùy Chỉnh...</SelectItem>
        </SelectContent>
      </Select>
      {customMode && (
        <input
          type="number"
          min={1}
          max={maxThreads && maxThreads > 0 ? maxThreads : undefined}
          step={1}
          inputMode="numeric"
          value={customInput}
          onChange={handleInputChange}
          onBlur={handleInputBlur}
          aria-label="Số Luồng Tùy Chỉnh"
          className={`w-20 shrink-0 rounded-xl bg-card border border-border text-foreground text-xs focus:outline-none focus:border-primary ${inputClassName}`}
        />
      )}
    </div>
  );
}