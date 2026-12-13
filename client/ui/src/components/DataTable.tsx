"use client";
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { TableRowsSkeleton } from "@/components/LoadingSkeletons";
export interface DataTableColumn {
  header: React.ReactNode;
  className?: string;
  widthClassName?: string;
}
interface DataTableProps<T> {
  data: T[];
  columns: DataTableColumn[];
  renderRow: (item: T, index: number) => React.ReactNode;
  loading?: boolean;
  skeletonRows?: number;
  emptyMessage: React.ReactNode;
  batchSize?: number;
  resetKey?: string | number;
  totalLabel?: string;
  maxHeightClassName?: string;
  containerClassName?: string;
  tableClassName?: string;
  theadClassName?: string;
  tbodyClassName?: string;
}
function extractWidthClass(col: DataTableColumn): string | undefined {
  if (col.widthClassName) return col.widthClassName;
  if (!col.className) return undefined;
  const match = col.className.match(/(?:^|\s)(w-\S+)/);
  return match ? match[1] : undefined;
}
function extractMinWidthClass(tableClassName: string): string {
  const match = tableClassName.match(/(?:^|\s)(min-w-\S+)/);
  return match ? match[1] : "";
}
export function DataTable<T>({
  data,
  columns,
  renderRow,
  loading = false,
  skeletonRows = 4,
  emptyMessage,
  batchSize = 10,
  resetKey,
  totalLabel = "Mục",
  maxHeightClassName = "max-h-[520px]",
  containerClassName = "glassPanel rounded-2xl overflow-hidden",
  tableClassName = "w-full text-left text-sm text-foreground",
  theadClassName = "text-xs uppercase bg-muted/95 text-muted-foreground border-b border-border",
  tbodyClassName = "divide-y divide-border",
}: DataTableProps<T>) {
  const [visibleCount, setVisibleCount] = useState(batchSize);
  const [hasVerticalScroll, setHasVerticalScroll] = useState(false);
  const scrollContainerRef = useRef<HTMLDivElement | null>(null);
  const sentinelRef = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    const t = setTimeout(() => {
      setVisibleCount(batchSize);
      if (scrollContainerRef.current) {
        scrollContainerRef.current.scrollTop = 0;
      }
    }, 0);
    return () => clearTimeout(t);
  }, [batchSize, resetKey]);
  const totalCount = data.length;
  const clampedCount = Math.min(visibleCount, totalCount);
  const hasMore = clampedCount < totalCount;
  const visibleItems = useMemo(
    () => data.slice(0, clampedCount),
    [data, clampedCount]
  );
  const loadMore = useCallback(() => {
    setVisibleCount((prev) => Math.min(prev + batchSize, totalCount));
  }, [batchSize, totalCount]);
  useEffect(() => {
    if (!hasMore || loading) return;
    const sentinel = sentinelRef.current;
    const root = scrollContainerRef.current;
    if (!sentinel || !root || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          loadMore();
        }
      },
      { root, rootMargin: "120px" }
    );
    observer.observe(sentinel);
    return () => observer.disconnect();
  }, [hasMore, loading, loadMore]);
  useEffect(() => {
    const el = scrollContainerRef.current;
    if (!el) return;
    const check = () => {
      setHasVerticalScroll(el.scrollHeight > el.clientHeight + 1);
    };
    check();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(check);
    ro.observe(el);
    return () => ro.disconnect();
  }, [clampedCount, loading]);
  const minWClass = extractMinWidthClass(tableClassName);
  const cleanTableClass = tableClassName.replace(/\btable-fixed\b|\btable-auto\b/g, "").trim();
  const fixedTableClass = `w-full table-fixed ${cleanTableClass}`;
  const renderColGroup = () => (
    <colgroup>
      {columns.map((col, idx) => (
        <col key={idx} className={extractWidthClass(col)} />
      ))}
    </colgroup>
  );
  return (
    <div className={containerClassName}>
      <div role="region" aria-label="Bảng Dữ Liệu, Cuộn Ngang Để Xem Thêm" tabIndex={0} className="overflow-x-auto custom-scrollbar">
        <div className={minWClass ? `w-full ${minWClass}` : "w-full"}>
          <div className={`${hasVerticalScroll ? "pr-[5px]" : ""} bg-muted/95 border-b border-border`}>
            <table className={fixedTableClass}>
              {renderColGroup()}
              <thead className={theadClassName.replace(/\bsticky\b|\btop-0\b|\bz-10\b|\bbackdrop-blur-sm\b|\bborder-b\b|\bborder-border\b/g, "").trim()}>
                <tr>
                  {columns.map((col, idx) => (
                    <th key={idx} className={col.className}>
                      {col.header}
                    </th>
                  ))}
                </tr>
              </thead>
            </table>
          </div>
          <div ref={scrollContainerRef} className={`${maxHeightClassName} overflow-y-auto custom-scrollbar`}>
            <table className={fixedTableClass}>
              {renderColGroup()}
              <tbody className={tbodyClassName}>
                {loading ? (
                  <TableRowsSkeleton rows={skeletonRows} cols={columns.length} />
                ) : data.length === 0 ? (
                  <tr>
                    <td colSpan={columns.length} className="px-6 py-8 text-center text-muted-foreground">
                      {emptyMessage}
                    </td>
                  </tr>
                ) : (
                  visibleItems.map((item, idx) => renderRow(item, idx))
                )}
              </tbody>
            </table>
            {hasMore && !loading && <div ref={sentinelRef} className="h-1" />}
          </div>
        </div>
      </div>
      {!loading && totalCount > 0 && (
        <div className="px-4 py-2 border-t border-border bg-muted/30 text-xs text-muted-foreground">
          Tổng: <strong className="text-foreground">{totalCount}</strong> {totalLabel}
        </div>
      )}
    </div>
  );
}