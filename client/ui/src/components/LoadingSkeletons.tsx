import { Skeleton } from "@/components/ui/skeleton";
interface StatCardsSkeletonProps {
  count?: number;
}
export function StatCardsSkeleton({ count = 4 }: StatCardsSkeletonProps) {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      {Array.from({ length: count }).map((_, i) => (
        <div
          key={i}
          className="bg-card border border-border rounded-xl p-4 space-y-3"
        >
          <div className="flex items-center justify-between">
            <Skeleton className="h-3.5 w-24" />
            <Skeleton className="h-7 w-7 rounded-lg" />
          </div>
          <Skeleton className="h-7 w-16" />
          <Skeleton className="h-3 w-32" />
        </div>
      ))}
    </div>
  );
}
interface TableRowsSkeletonProps {
  rows?: number;
  cols?: number;
}
export function TableRowsSkeleton({
  rows = 5,
  cols = 5,
}: TableRowsSkeletonProps) {
  return (
    <>
      {Array.from({ length: rows }).map((_, r) => (
        <tr key={r} className="border-b border-border/60">
          {Array.from({ length: cols }).map((_, c) => (
            <td key={c} className="px-4 py-3">
              <Skeleton className={c === 0 ? "h-4 w-32" : "h-4 w-20"} />
            </td>
          ))}
        </tr>
      ))}
    </>
  );
}
interface ListItemsSkeletonProps {
  rows?: number;
  showAvatar?: boolean;
  compact?: boolean;
}
export function ListItemsSkeleton({
  rows = 5,
  showAvatar = false,
  compact = false,
}: ListItemsSkeletonProps) {
  return (
    <div className={compact ? "space-y-2 p-2" : "space-y-3 p-3"}>
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="flex items-center gap-3">
          {showAvatar && (
            <Skeleton
              className={
                compact ? "h-7 w-7 rounded-full shrink-0" : "h-9 w-9 rounded-full shrink-0"
              }
            />
          )}
          <div className="flex-1 space-y-1.5">
            <Skeleton className={compact ? "h-3 w-2/3" : "h-3.5 w-3/5"} />
            <Skeleton className={compact ? "h-2.5 w-1/2" : "h-3 w-2/5"} />
          </div>
        </div>
      ))}
    </div>
  );
}