"use client";
import React, { useEffect, useMemo, useRef } from "react";
import { ZaloAccount } from "@/types/zalo";
import { APIURL } from "@/API/axios";
export interface AccountSelectorTableProps {
  accounts: ZaloAccount[];
  selectedIDs: string[];
  highlightedIDs?: string[];
  disableLoggedOut?: boolean;
  onToggleSingle: (id: string) => void;
  onSelectAll: () => void;
  onDeselectAll: () => void;
  onRowClick?: (e: React.MouseEvent, id: string, idx: number) => void;
  onKeyDown?: (e: React.KeyboardEvent) => void;
  showHint?: boolean;
  emptyText?: string;
  className?: string;
}
export function AccountSelectorTable({
  accounts,
  selectedIDs,
  highlightedIDs = [],
  disableLoggedOut = true,
  onToggleSingle,
  onSelectAll,
  onDeselectAll,
  onRowClick,
  onKeyDown,
  showHint = true,
  emptyText = "Ko Tìm Thấy Tài Khoản Nào Khớp Bộ Lọc",
  className = "",
}: AccountSelectorTableProps) {
  const masterCbRef = useRef<HTMLInputElement | null>(null);
  const selectedSet = useMemo(() => new Set(selectedIDs), [selectedIDs]);
  const highlightedSet = useMemo(() => new Set(highlightedIDs), [highlightedIDs]);
  const selectableAccounts = useMemo(
    () => (disableLoggedOut ? accounts.filter((a) => a.status === "loggedIn") : accounts),
    [accounts, disableLoggedOut]
  );
  const checkedVisibleCount = useMemo(
    () => selectableAccounts.filter((a) => selectedSet.has(a.id)).length,
    [selectableAccounts, selectedSet]
  );
  const allVisibleChecked =
    selectableAccounts.length > 0 && checkedVisibleCount === selectableAccounts.length;
  useEffect(() => {
    if (masterCbRef.current) {
      masterCbRef.current.indeterminate =
        checkedVisibleCount > 0 && checkedVisibleCount < selectableAccounts.length;
    }
  }, [checkedVisibleCount, selectableAccounts.length]);
  return (
    <div className={`min-w-0 space-y-2 ${className}`.trim()}>
      {showHint && (
        <div className="text-xs text-muted-foreground flex items-center justify-between px-1">
          <span className="italic">
            Click Dòng Để Bôi Đen • Giữ <span className="font-semibold">Shift</span> Hoặc{" "}
            <span className="font-semibold">Ctrl</span> Để Bôi Đen Nhiều Tài Khoản • Ấn Phím{" "}
            <span className="font-semibold">Space</span> Để Chọn Nhanh
          </span>
        </div>
      )}
      <div
        className="rounded-xl border border-border bg-muted overflow-hidden select-none outline-none"
        tabIndex={0}
        onKeyDown={onKeyDown}
      >
        <div role="region" aria-label="Danh Sách Tài Khoản, Cuộn Ngang Để Xem Thêm" tabIndex={0} className="overflow-x-auto custom-scrollbar">
          <div className="w-full min-w-[680px]">
            <div className="bg-card border-b border-border pr-[5px]">
              <table className="w-full table-fixed text-left text-xs border-collapse">
                <colgroup>
                  <col className="w-[36px]" />
                  <col className="w-[36px]" />
                  <col className="w-[26%]" />
                  <col className="w-[16%]" />
                  <col className="w-[22%]" />
                  <col className="w-[22%]" />
                </colgroup>
                <thead className="text-muted-foreground text-xs font-semibold uppercase tracking-wider">
                  <tr>
                    <th className="py-2 px-2.5 text-center whitespace-nowrap">
                      <input
                        ref={masterCbRef}
                        type="checkbox"
                        checked={allVisibleChecked}
                        disabled={selectableAccounts.length === 0}
                        onChange={(e) => (e.target.checked ? onSelectAll() : onDeselectAll())}
                        className="rounded bg-muted accent-primary focus:ring-0 cursor-pointer disabled:cursor-not-allowed disabled:opacity-50"
                      />
                    </th>
                    <th className="py-2 px-2 text-muted-foreground text-center whitespace-nowrap">#</th>
                    <th className="py-2 px-2.5 whitespace-nowrap">Tài Khoản Zalo</th>
                    <th className="py-2 px-2.5 whitespace-nowrap">Số Điện Thoại</th>
                    <th className="py-2 px-2.5 whitespace-nowrap">Trạng Thái</th>
                    <th className="py-2 px-2.5 whitespace-nowrap">Proxy / Mạng</th>
                  </tr>
                </thead>
              </table>
            </div>
            <div className="max-h-56 overflow-y-auto custom-scrollbar">
              <table className="w-full table-fixed text-left text-xs border-collapse">
                <colgroup>
                  <col className="w-[36px]" />
                  <col className="w-[36px]" />
                  <col className="w-[26%]" />
                  <col className="w-[16%]" />
                  <col className="w-[22%]" />
                  <col className="w-[22%]" />
                </colgroup>
                <tbody className="divide-y divide-border">
                  {accounts.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="py-6 text-center text-muted-foreground text-xs">
                        {emptyText}
                      </td>
                    </tr>
                  ) : (
                    accounts.map((a, idx) => {
                      const isLogged = a.status === "loggedIn";
                      const isHigh = highlightedSet.has(a.id);
                      const isChecked = selectedSet.has(a.id);
                      const isDisabled = Boolean(disableLoggedOut && !isLogged);
                      return (
                        <tr
                          key={a.id}
                          onClick={(e) => {
                            if (!isDisabled) onRowClick?.(e, a.id, idx);
                          }}
                          onDoubleClick={() => {
                            if (!isDisabled) onToggleSingle(a.id);
                          }}
                          title={isDisabled ? "Tài Khoản Chưa Đăng Nhập — Ko Thể Chọn" : undefined}
                          className={`accTableRow transition-colors group border-l-2 border-transparent ${
                            isDisabled
                              ? "opacity-55 cursor-not-allowed"
                              : "cursor-pointer hover:bg-muted-hover"
                          } ${isHigh ? "isHighlighted" : ""}`}
                        >
                          <td className="py-2 px-2.5 text-center" onClick={(e) => e.stopPropagation()}>
                            <input
                              type="checkbox"
                              checked={isChecked}
                              disabled={isDisabled && !isChecked}
                              onChange={() => {
                                if (!isDisabled || isChecked) onToggleSingle(a.id);
                              }}
                              className="rounded bg-muted accent-primary focus:ring-0 cursor-pointer disabled:cursor-not-allowed disabled:opacity-50"
                            />
                          </td>
                          <td className="py-2 px-2 text-muted-foreground text-center font-mono text-xs">
                            {idx + 1}
                          </td>
                          <td className="py-2 px-2.5">
                            <div className="flex items-center space-x-2">
                              {a.avatarURL ? (
                                <img
                                  src={a.avatarURL}
                                  alt={a.name || "Zalo"}
                                  onError={(e) => {
                                    e.currentTarget.onerror = null;
                                    e.currentTarget.src = APIURL("/icon.png");
                                  }}
                                  className="w-6 h-6 rounded-full object-cover border border-border shrink-0"
                                />
                              ) : (
                                <div className="w-6 h-6 rounded-full bg-primary flex items-center justify-center text-xs font-semibold text-primary-foreground uppercase shrink-0">
                                  {(a.name || "Z").charAt(0)}
                                </div>
                              )}
                              <span
                                className="font-medium text-foreground group-hover:text-foreground truncate max-w-[140px]"
                                title={a.name || ""}
                              >
                                {a.name || "Chưa Đặt Tên"}
                              </span>
                            </div>
                          </td>
                          <td className="py-2 px-2.5 font-mono text-foreground text-xs truncate">
                            {a.phone || (
                              <span className="text-muted-foreground text-xs">Chưa Có SĐT</span>
                            )}
                          </td>
                          <td className="py-2 px-2.5 whitespace-nowrap">
                            <span
                              className={`inline-flex items-center whitespace-nowrap px-1.5 py-0.5 rounded text-xs font-medium ${isLogged
                                ? "bg-success-soft text-success-soft-foreground border border-success"
                                : "bg-warning-soft text-warning-soft-foreground border border-warning"
                                }`}
                            >
                              <span
                                className={`w-1.5 h-1.5 rounded-full mr-1.5 shrink-0 ${isLogged ? "bg-success" : "bg-warning"
                                  }`}
                              />
                              {isLogged ? "Đã Đăng Nhập" : "Chưa Đăng Nhập"}
                            </span>
                          </td>
                          <td className="py-2 px-2.5 text-muted-foreground font-mono text-xs whitespace-nowrap truncate">
                            {a.proxyHost ? (
                              <span className="text-primary font-medium">
                                {a.proxyHost}:{a.proxyPort}
                              </span>
                            ) : (
                              <span className="text-muted-foreground">Trực Tiếp</span>
                            )}
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}