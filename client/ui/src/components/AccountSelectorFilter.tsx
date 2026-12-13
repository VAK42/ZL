"use client";
import { CheckCircle, CheckSquare, RefreshCw, Square, XCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import React from "react";
export interface AccountSelectorFilterProps {
  query: string;
  onQueryChange: (value: string) => void;
  selectedCount: number;
  totalCount: number;
  onSelectAll: () => void;
  onDeselectAll: () => void;
  onInvert: () => void;
  onSelectHighlighted: () => void;
  onDeselectHighlighted: () => void;
  searchPlaceholder?: string;
  className?: string;
  itemLabel?: string;
}
export function AccountSelectorFilter({
  query,
  onQueryChange,
  selectedCount,
  totalCount,
  onSelectAll,
  onDeselectAll,
  onInvert,
  onSelectHighlighted,
  onDeselectHighlighted,
  searchPlaceholder = "Tìm Kiếm Tài Khoản...",
  className = "",
  itemLabel = "Tài Khoản",
}: AccountSelectorFilterProps) {
  return (
    <div
      className={`flex flex-wrap items-center justify-between gap-2 p-2 rounded-xl bg-card border border-border text-xs ${className}`.trim()}
    >
      <div className="flex flex-wrap items-center gap-1.5">
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={onSelectAll}
          className="h-auto px-2.5 py-1 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold"
          title={`Chọn Tất Cả ${itemLabel}`}
        >
          <CheckSquare className="w-3.5 h-3.5" />
          <span>Tất Cả</span>
        </Button>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={onDeselectAll}
          className="h-auto px-2.5 py-1 !rounded-sm bg-muted hover:bg-muted/80 text-foreground border-border font-medium"
          title="Bỏ Chọn Tất Cả"
        >
          <Square className="w-3.5 h-3.5" />
          <span>Bỏ Chọn</span>
        </Button>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={onInvert}
          className="h-auto px-2.5 py-1 !rounded-sm bg-muted hover:bg-muted/80 text-foreground border-border font-medium"
          title="Đảo Trạng Thái Chọn"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          <span>Đảo Chọn</span>
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={onSelectHighlighted}
          className="h-auto px-2.5 py-1 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold"
          title={`Tích Chọn ${itemLabel} Đang Được Bôi Đen`}
        >
          <CheckCircle className="w-3.5 h-3.5" />
          <span>Chọn Bôi Đen</span>
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={onDeselectHighlighted}
          className="h-auto px-2.5 py-1 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold"
          title={`Bỏ Tích Chọn ${itemLabel} Đang Được Bôi Đen`}
        >
          <XCircle className="w-3.5 h-3.5" />
          <span>Bỏ Bôi Đen</span>
        </Button>
      </div>
      <div className="flex flex-wrap items-center gap-2 min-w-0">
        <input
          type="text"
          value={query}
          onChange={(e) => onQueryChange(e.target.value)}
          placeholder={searchPlaceholder}
          aria-label={searchPlaceholder}
          className="w-28 sm:focus:w-36 min-w-0 px-2.5 py-1 text-xs rounded-lg bg-muted border border-border text-foreground placeholder:text-muted-foreground focus:outline-none focus:border-primary transition-all"
        />
        <span className="px-2.5 py-1 rounded-sm bg-primary-soft text-primary-soft-foreground   font-semibold text-xs whitespace-nowrap">
          Đã Chọn: {selectedCount} / {totalCount}
        </span>
      </div>
    </div>
  );
}