"use client";
import { AccountSelectorFilter } from "@/components/AccountSelectorFilter";
import { AccountSelectorTable } from "@/components/AccountSelectorTable";
import React, { useEffect, useMemo, useRef, useState } from "react";
import { ZaloAccount } from "@/types/zalo";
import { toast } from "sonner";
export { AccountSelectorFilter } from "@/components/AccountSelectorFilter";
export type { AccountSelectorFilterProps } from "@/components/AccountSelectorFilter";
export { AccountSelectorTable } from "@/components/AccountSelectorTable";
export type { AccountSelectorTableProps } from "@/components/AccountSelectorTable";
export interface UseAccountSelectorOptions {
  accounts: ZaloAccount[];
  selectedIDs: string[];
  onChange: (ids: string[]) => void;
  disableLoggedOut?: boolean;
}
export function useAccountSelector({
  accounts,
  selectedIDs,
  onChange,
  disableLoggedOut = true,
}: UseAccountSelectorOptions) {
  const [query, setQuery] = useState("");
  const [highlightedIDsState, setHighlightedIDs] = useState<string[]>([]);
  const lastClickedIdxRef = useRef<number | null>(null);
  const selectedSet = useMemo(() => new Set(selectedIDs), [selectedIDs]);
  const selectableIDSet = useMemo(
    () =>
      new Set(
        accounts
          .filter((a) => !disableLoggedOut || a.status === "loggedIn")
          .map((a) => a.id)
      ),
    [accounts, disableLoggedOut]
  );
  const highlightedIDs = disableLoggedOut && accounts.length > 0
    ? highlightedIDsState.filter((id) => selectableIDSet.has(id))
    : highlightedIDsState;
  const highlightedSet = new Set(highlightedIDs);
  useEffect(() => {
    if (!disableLoggedOut || accounts.length === 0) return;
    if (selectedIDs.some((id) => !selectableIDSet.has(id))) {
      onChange(selectedIDs.filter((id) => selectableIDSet.has(id)));
    }
  }, [disableLoggedOut, accounts.length, selectedIDs, selectableIDSet, onChange]);
  const visibleAccounts = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return accounts;
    return accounts.filter((a) =>
      `${a.name || ""} ${a.phone || ""}`.toLowerCase().includes(q)
    );
  }, [accounts, query]);
  const toggleSingle = (id: string) => {
    const next = new Set(selectedSet);
    if (next.has(id)) {
      next.delete(id);
    } else {
      if (disableLoggedOut && !selectableIDSet.has(id)) return;
      next.add(id);
    }
    onChange(Array.from(next));
  };
  const selectAllVisible = () => {
    const next = new Set(selectedSet);
    visibleAccounts.forEach((a) => {
      if (!disableLoggedOut || selectableIDSet.has(a.id)) next.add(a.id);
    });
    onChange(Array.from(next));
  };
  const deselectAll = () => {
    onChange([]);
  };
  const invertVisible = () => {
    const next = new Set(selectedSet);
    visibleAccounts.forEach((a) => {
      if (next.has(a.id)) next.delete(a.id);
      else if (!disableLoggedOut || selectableIDSet.has(a.id)) next.add(a.id);
    });
    onChange(Array.from(next));
  };
  const applyHighlighted = (checkState: boolean) => {
    if (highlightedIDs.length === 0) {
      toast.warning(
        "Chưa Có Dòng Nào Được Bôi Đen. Hãy Click Vào Các Dòng Tài Khoản Zalo Cần Chọn Hoặc Giữ Shift / Ctrl Để Bôi Đen Nhiều Tài Khoản Rồi Bấm Nút Này!"
      );
      return;
    }
    const next = new Set(selectedSet);
    highlightedIDs.forEach((id) => {
      if (checkState) {
        if (!disableLoggedOut || selectableIDSet.has(id)) next.add(id);
      } else {
        next.delete(id);
      }
    });
    onChange(Array.from(next));
  };
  const handleRowClick = (e: React.MouseEvent, id: string, idx: number) => {
    if (disableLoggedOut && !selectableIDSet.has(id)) return;
    const lastIdx = lastClickedIdxRef.current;
    if (e.shiftKey && lastIdx !== null && lastIdx >= 0) {
      const start = Math.min(lastIdx, idx);
      const end = Math.max(lastIdx, idx);
      const rangeIDs = visibleAccounts
        .slice(start, end + 1)
        .filter((a) => !disableLoggedOut || selectableIDSet.has(a.id))
        .map((a) => a.id);
      if (e.ctrlKey || e.metaKey) {
        const merged = new Set([...highlightedIDs, ...rangeIDs]);
        setHighlightedIDs(Array.from(merged));
      } else {
        setHighlightedIDs(rangeIDs);
      }
    } else if (e.ctrlKey || e.metaKey) {
      const next = new Set(highlightedSet);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      setHighlightedIDs(Array.from(next));
      lastClickedIdxRef.current = idx;
    } else {
      setHighlightedIDs([id]);
      lastClickedIdxRef.current = idx;
    }
  };
  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.code === "Space" && highlightedIDs.length > 0) {
      e.preventDefault();
      if (disableLoggedOut && !highlightedIDs.some((id) => selectableIDSet.has(id))) {
        return;
      }
      const firstChecked = selectedSet.has(highlightedIDs[0]);
      applyHighlighted(!firstChecked);
    }
  };
  return {
    query,
    setQuery,
    highlightedIDs,
    visibleAccounts,
    toggleSingle,
    selectAllVisible,
    deselectAll,
    invertVisible,
    applyHighlighted,
    handleRowClick,
    handleKeyDown,
  };
}
interface AccountSelectorProps {
  accounts: ZaloAccount[];
  selectedIDs: string[];
  onChange: (ids: string[]) => void;
  disableLoggedOut?: boolean;
}
export function AccountSelector({
  accounts,
  selectedIDs,
  onChange,
  disableLoggedOut = true,
}: AccountSelectorProps) {
  const selector = useAccountSelector({ accounts, selectedIDs, onChange, disableLoggedOut });
  if (!accounts || accounts.length === 0) {
    return (
      <div className="p-4 text-center rounded-xl border border-border bg-background text-xs text-muted-foreground">
        Chưa Có Tài Khoản Zalo Nào. Vui Lòng Thêm Tài Khoản Zalo Trước!
      </div>
    );
  }
  return (
    <div className="min-w-0 w-full space-y-2">
      <AccountSelectorFilter
        query={selector.query}
        onQueryChange={selector.setQuery}
        selectedCount={selectedIDs.length}
        totalCount={accounts.length}
        onSelectAll={selector.selectAllVisible}
        onDeselectAll={selector.deselectAll}
        onInvert={selector.invertVisible}
        onSelectHighlighted={() => selector.applyHighlighted(true)}
        onDeselectHighlighted={() => selector.applyHighlighted(false)}
      />
      <AccountSelectorTable
        accounts={selector.visibleAccounts}
        selectedIDs={selectedIDs}
        highlightedIDs={selector.highlightedIDs}
        disableLoggedOut={disableLoggedOut}
        onToggleSingle={selector.toggleSingle}
        onSelectAll={selector.selectAllVisible}
        onDeselectAll={selector.deselectAll}
        onRowClick={selector.handleRowClick}
        onKeyDown={selector.handleKeyDown}
      />
    </div>
  );
}