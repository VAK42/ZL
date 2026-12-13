"use client";
import { JoinedGroupItem } from "../types/groupTab.types";
import { normalizeZaloMediaURL } from "@/lib/zaloMessage";
import { CheckSquare, Search } from "lucide-react";
import React, { useMemo, useState } from "react";
export function GroupAvatar({ item, size = "sm" }: { item: JoinedGroupItem; size?: "sm" | "md" }) {
  const [failedURL, setFailedURL] = useState<string>("");
  const avatarURL = normalizeZaloMediaURL(item.avatar);
  const firstChar = (item.name.trim().charAt(0) || "#").toUpperCase();
  const dimClass = size === "md" ? "w-8 h-8" : "w-7 h-7";
  if (avatarURL && failedURL !== avatarURL) {
    return (
      <div className={`${dimClass} rounded-full shrink-0 overflow-hidden border border-border bg-muted`}>
        <img
          src={avatarURL}
          alt={firstChar}
          onError={() => setFailedURL(avatarURL)}
          className="w-full h-full object-cover"
        />
      </div>
    );
  }
  return (
    <div
      className={`${dimClass} rounded-full shrink-0 flex items-center justify-center bg-primary-soft text-primary-soft-foreground   font-bold text-xs`}
    >
      {firstChar}
    </div>
  );
}
export interface GroupPickerProps {
  groups: JoinedGroupItem[];
  selectedNames: Set<string>;
  disabled?: boolean;
  onToggle: (name: string, checked: boolean) => void;
  onSelectFiltered: (filteredNames: string[], checked: boolean) => void;
}
export function GroupPicker({
  groups,
  selectedNames,
  disabled = false,
  onToggle,
  onSelectFiltered,
}: GroupPickerProps) {
  const [search, setSearch] = useState("");
  const filteredGroups = useMemo(() => {
    const q = search.trim().toLocaleLowerCase("vi");
    if (!q) return groups;
    return groups.filter((g) => g.name.toLocaleLowerCase("vi").includes(q));
  }, [groups, search]);
  const filteredNames = useMemo(() => filteredGroups.map((g) => g.name), [filteredGroups]);
  if (groups.length === 0) return null;
  return (
    <div className="space-y-2.5 p-3 rounded-xl bg-muted/50 border border-border">
      <div className="relative">
        <Search className="w-3.5 h-3.5 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
        <input
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          disabled={disabled}
          placeholder="Tìm Nhóm Đã Tham Gia..."
          aria-label="Tìm Nhóm Đã Tham Gia"
          className="w-full pl-9 pr-3 py-2 rounded-lg bg-card border border-border text-xs text-foreground focus:outline-none focus:border-primary"
        />
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={disabled || filteredNames.length === 0}
            onClick={() => onSelectFiltered(filteredNames, true)}
            className="inline-flex items-center gap-1 px-2.5 py-1 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold disabled:opacity-50"
          >
            <CheckSquare className="w-3.5 h-3.5" />
            Chọn Tất Cả Đang Lọc
          </button>
          <button
            type="button"
            disabled={disabled || filteredNames.length === 0}
            onClick={() => onSelectFiltered(filteredNames, false)}
            className="px-2.5 py-1 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold disabled:opacity-50"
          >
            Bỏ Chọn Đang Lọc
          </button>
        </div>
        <span className="text-[11px] text-muted-foreground">
          Hiển Thị {filteredGroups.length}/{groups.length} Nhóm
        </span>
      </div>
      <div className="max-h-56 overflow-y-auto custom-scrollbar space-y-1 p-2 rounded-xl bg-card border border-border">
        {filteredGroups.length > 0 ? (
          filteredGroups.map((item) => (
            <label
              key={item.name}
              className="flex items-center gap-2.5 text-xs text-foreground cursor-pointer hover:bg-muted-hover px-2 py-1.5 rounded-lg transition"
            >
              <input
                type="checkbox"
                checked={selectedNames.has(item.name)}
                disabled={disabled}
                onChange={(e) => onToggle(item.name, e.target.checked)}
                className="rounded border-border text-primary shrink-0"
              />
              <GroupAvatar item={item} />
              <div className="min-w-0 flex-1">
                <div className="truncate font-medium text-foreground">{item.name}</div>
                {item.members && (
                  <div className="text-[10px] text-muted-foreground truncate">{item.members}</div>
                )}
              </div>
            </label>
          ))
        ) : (
          <p className="text-xs text-muted-foreground p-3 text-center">
            Ko Tìm Thấy Nhóm Phù Hợp
          </p>
        )}
      </div>
    </div>
  );
}