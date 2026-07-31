import type { CSSProperties } from "react";
import { cn } from "@/lib/utils";

function Skeleton({
  className,
  style,
}: {
  className?: string;
  style?: CSSProperties;
}) {
  return (
    <div
      className={cn(
        "animate-pulse rounded-md bg-surface-800/50",
        className,
      )}
      style={style}
    />
  );
}

export function StatCardSkeleton() {
  return (
    <div className="stat-card">
      <div className="flex items-center justify-between mb-3">
        <Skeleton className="w-9 h-9 rounded-lg" />
        <Skeleton className="w-16 h-4 rounded" />
      </div>
      <Skeleton className="w-28 h-8 rounded mb-2" />
      <Skeleton className="w-20 h-3 rounded" />
    </div>
  );
}

export function ChartSkeleton({ height = "h-80" }: { height?: string }) {
  return (
    <div className={`glass-panel p-6 ${height} flex items-center justify-center`}>
      <div className="w-full space-y-4">
        <div className="flex items-end gap-2 h-40">
          {Array.from({ length: 8 }).map((_, i) => (
            <Skeleton
              key={i}
              className="flex-1 rounded-t"
              style={{ height: `${30 + Math.random() * 60}%` }}
            />
          ))}
        </div>
        <div className="flex gap-2">
          {Array.from({ length: 8 }).map((_, i) => (
            <Skeleton key={i} className="flex-1 h-3 rounded" />
          ))}
        </div>
      </div>
    </div>
  );
}

export function TableSkeleton({ rows = 5 }: { rows?: number }) {
  return (
    <div className="glass-panel p-6 space-y-3">
      <div className="flex gap-4 pb-3 border-b border-surface-700/50">
        {Array.from({ length: 4 }).map((_, i) => (
          <Skeleton key={i} className="h-4 flex-1 rounded" />
        ))}
      </div>
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="flex gap-4 py-2">
          {Array.from({ length: 4 }).map((_, j) => (
            <Skeleton key={j} className="h-3 flex-1 rounded" />
          ))}
        </div>
      ))}
    </div>
  );
}

export function ListItemSkeleton({ lines = 2 }: { lines?: number }) {
  return (
    <div className="flex items-center gap-3 px-4 py-3">
      <Skeleton className="w-10 h-10 rounded-lg flex-shrink-0" />
      <div className="flex-1 space-y-1.5">
        <Skeleton className="h-4 w-3/4 rounded" />
        {Array.from({ length: lines - 1 }).map((_, i) => (
          <Skeleton key={i} className="h-3 w-1/2 rounded" />
        ))}
      </div>
    </div>
  );
}

export function MapSkeleton() {
  return (
    <div className="flex-1 relative bg-surface-900 rounded-xl overflow-hidden border border-surface-700/50">
      <div className="absolute inset-0 flex items-center justify-center">
        <div className="text-center">
          <Skeleton className="w-16 h-16 mx-auto mb-4 rounded-xl" />
          <Skeleton className="w-48 h-5 mx-auto mb-2 rounded" />
          <Skeleton className="w-64 h-4 mx-auto rounded" />
        </div>
      </div>
    </div>
  );
}

export function PageHeaderSkeleton() {
  return (
    <div className="flex items-center justify-between mb-6">
      <div className="space-y-1.5">
        <Skeleton className="h-7 w-56 rounded" />
        <Skeleton className="h-4 w-80 rounded" />
      </div>
      <Skeleton className="h-9 w-32 rounded-lg" />
    </div>
  );
}

export function StatsGridSkeleton({ count = 4 }: { count?: number }) {
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
      {Array.from({ length: count }).map((_, i) => (
        <StatCardSkeleton key={i} />
      ))}
    </div>
  );
}

export function GlassPanelSkeleton({ children }: { children?: React.ReactNode }) {
  return (
    <div className="glass-panel p-6">
      {children || (
        <div className="space-y-4">
          <Skeleton className="h-5 w-40 rounded" />
          <div className="space-y-3">
            {Array.from({ length: 4 }).map((_, i) => (
              <div key={i} className="flex items-center justify-between py-2 border-b border-surface-700/50 last:border-0">
                <Skeleton className="h-4 w-32 rounded" />
                <Skeleton className="h-4 w-20 rounded" />
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export default Skeleton;
