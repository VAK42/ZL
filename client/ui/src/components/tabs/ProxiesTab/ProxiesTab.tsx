"use client";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { ConfirmDialog } from "@/components/modals/ConfirmDialog";
import { DataTable } from "@/components/DataTable";
import { Activity, Globe, Loader2, Pencil, Plus, Trash2 } from "lucide-react";
import { ProxyCheckStatus, ProxyItem } from "@/types/zalo";
import { formatProxyErrorDisplay } from "@/lib/proxyValidation";
import { TabBanner } from "@/components/TabBanner";
import { Button } from "@/components/ui/button";
import React, { useState } from "react";
interface ProxiesTabProps {
  proxies: ProxyItem[];
  checkMap: Record<string, ProxyCheckStatus>;
  loading?: boolean;
  onOpenAddProxy: () => void;
  onOpenEditProxy: (proxy: ProxyItem) => void;
  onCheckProxyLive: (id: string) => void;
  onCheckAllProxiesLive: () => void;
  onDeleteProxy: (id: string) => Promise<void> | void;
}
export function ProxiesTab({
  proxies,
  checkMap,
  loading = false,
  onOpenAddProxy,
  onOpenEditProxy,
  onCheckProxyLive,
  onCheckAllProxiesLive,
  onDeleteProxy,
}: ProxiesTabProps) {
  const [deletingProxy, setDeletingProxy] = useState<ProxyItem | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);
  const [viewingAccountsProxy, setViewingAccountsProxy] = useState<ProxyItem | null>(null);
  const isAnyChecking = proxies.some((p) => checkMap[p.id]?.status === "checking");
  const handleConfirmDelete = async () => {
    if (!deletingProxy || isDeleting) return;
    setIsDeleting(true);
    try {
      await onDeleteProxy(deletingProxy.id);
      setDeletingProxy(null);
    } finally {
      setIsDeleting(false);
    }
  };
  return (
    <section className="space-y-6">
      <TabBanner
        accent="primary"
        icon={<Globe className="w-5 h-5" />}
        title="Quản Lý Danh Sách Proxy"
        description="Gán Proxy Riêng HTTP / SOCKS5 Cho Từng Tài Khoản Zalo Để Tách Biệt IP Từng Cửa Sổ Chrome"
        actions={
          <div className="flex items-center space-x-2.5">
            <Button
              variant="ghost"
              type="button"
              disabled={proxies.length === 0 || isAnyChecking}
              onClick={onCheckAllProxiesLive}
              className="h-auto px-3.5 py-2.5 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold text-xs flex items-center gap-2 transition cursor-pointer disabled:pointer-events-auto disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <Activity className="w-4 h-4" />
              <span>Kiểm Tra Tất Cả Proxy</span>
            </Button>
            <Button
              variant="default"
              type="button"
              onClick={onOpenAddProxy}
              className="capitalize h-auto px-4 py-2.5 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold text-xs flex items-center gap-2 transition shadow-sm cursor-pointer"
            >
              <Plus className="w-4 h-4" />
              <span>Thêm Proxy Mới</span>
            </Button>
          </div>
        }
      />
      <DataTable
        data={proxies}
        loading={loading}
        skeletonRows={4}
        batchSize={10}
        totalLabel="Proxy"
        tableClassName="w-full min-w-[1040px] table-fixed text-left text-sm text-foreground"
        theadClassName="sticky top-0 z-10 text-[11px] font-semibold tracking-wider uppercase bg-muted/95 backdrop-blur-sm text-muted-foreground border-b border-border"
        emptyMessage='Chưa Có Proxy Nào. Bấm "+ Thêm Proxy Mới" Để Thêm!'
        columns={[
          { header: "Tên Gợi Nhớ", className: "w-[19%] pl-5 pr-3.5 py-2.5 whitespace-nowrap" },
          { header: "Địa Chỉ IP:Port", className: "w-[14%] px-3.5 py-2.5 whitespace-nowrap" },
          { header: "Loại / Xác Thực", className: "w-[15%] px-3.5 py-2.5 whitespace-nowrap" },
          { header: "Tài Khoản Zalo Đang Dùng", className: "w-[18%] px-3.5 py-2.5 whitespace-nowrap" },
          { header: "Trạng Thái Kết Nối", className: "w-[21%] px-3.5 py-2.5 whitespace-nowrap" },
          { header: "Thao Tác", className: "w-[13%] pl-3.5 pr-5 py-2.5 whitespace-nowrap text-center" },
        ]}
        renderRow={(p) => {
          const accList = p.assignedAccounts || [];
          const st = checkMap[p.id];
          return (
            <tr key={p.id} className="hover:bg-muted/30 transition-colors">
              <td className="pl-5 pr-3.5 py-2.5 align-middle font-semibold text-foreground whitespace-nowrap truncate" title={p.name}>
                {p.name}
              </td>
              <td className="px-3.5 py-2.5 align-middle font-mono text-xs text-primary whitespace-nowrap truncate" title={`${p.host}:${p.port}`}>
                {p.host}:{p.port}
              </td>
              <td className="px-3.5 py-2.5 align-middle">
                <div className="flex items-center gap-2 whitespace-nowrap">
                  <span className="px-2 py-0.5 rounded-md bg-muted border border-border text-foreground font-mono text-[11px] font-semibold uppercase shrink-0">
                    {p.proxyType || "http"}
                  </span>
                  <span
                    className="text-xs text-muted-foreground max-w-[150px] truncate"
                    title={p.username || "Ko Mật Khẩu"}
                  >
                    {p.username ? `${p.username} / ••••` : "Ko Mật Khẩu"}
                  </span>
                </div>
              </td>
              <td className="px-3.5 py-2.5 align-middle">
                {accList.length > 0 ? (
                  <div className="flex items-center gap-1.5 min-w-0">
                    <span
                      className="inline-block px-2 py-0.5 rounded-md bg-primary-soft text-primary-soft-foreground border border-primary/30 text-xs font-semibold truncate"
                      title={accList[0].name}
                    >
                      {accList[0].name}
                    </span>
                    {accList.length > 1 && (
                      <button
                        type="button"
                        onClick={() => setViewingAccountsProxy(p)}
                        title={accList.map((a) => a.name).join(", ")}
                        className="shrink-0 px-1.5 py-0.5 rounded-md bg-muted hover:bg-muted/80 border border-border text-foreground text-[11px] font-semibold cursor-pointer transition"
                      >
                        +{accList.length - 1}
                      </button>
                    )}
                  </div>
                ) : (
                  <span className="text-xs text-muted-foreground italic whitespace-nowrap">
                    Chưa Gán Tài Khoản
                  </span>
                )}
              </td>
              <td className="px-3.5 py-2.5 align-middle">
                <div className="min-h-[38px] flex flex-col justify-center">
                  {!st ? (
                    <span className="text-xs text-muted-foreground whitespace-nowrap">Chưa Kiểm Tra</span>
                  ) : st.status === "checking" ? (
                    <span className="inline-flex items-center gap-1.5 text-xs text-warning font-semibold whitespace-nowrap">
                      <Loader2 className="w-3 h-3 animate-spin" />
                      <span>Đang Kiểm Tra...</span>
                    </span>
                  ) : st.status === "live" ? (
                    <div className="text-xs">
                      <span className="inline-flex items-center whitespace-nowrap px-2 py-0.5 rounded-full bg-success-soft text-success-soft-foreground border border-success/30 font-semibold text-[11px]">
                        LIVE{st.latencyMS ? ` • ${st.latencyMS}ms` : ""}
                      </span>
                      {st.ip && (
                        <div
                          className="text-[11px] text-muted-foreground font-mono mt-0.5 truncate"
                          title={`IP: ${st.ip}${st.location ? ` (${st.location})` : ""}`}
                        >
                          IP: {st.ip}
                          {st.location ? ` (${st.location})` : ""}
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="text-xs">
                      <span
                        className="inline-flex items-center whitespace-nowrap px-2.5 py-0.5 rounded-full bg-destructive-soft text-destructive-soft-foreground border border-destructive/30 font-semibold text-[11px]"
                        title={formatProxyErrorDisplay(st.error)}
                      >
                        DIE / LỖI KẾT NỐI
                      </span>
                      {st.error && (
                        <div
                          className="text-[11px] text-destructive/90 mt-0.5 truncate"
                          title={formatProxyErrorDisplay(st.error)}
                        >
                          {formatProxyErrorDisplay(st.error)}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </td>
              <td className="pl-3.5 pr-5 py-2.5 align-middle text-center whitespace-nowrap">
                <div className="inline-flex items-center justify-center gap-1.5">
                  <Button variant="ghost"
                    type="button"
                    disabled={st?.status === "checking"}
                    onClick={() => onCheckProxyLive(p.id)}
                    title={st?.status === "checking" ? "Đang Kiểm Tra..." : "Kiểm Tra Kết Nối"}
                    aria-label="Kiểm Tra Proxy"
                    className="w-8 h-8 p-0 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 cursor-pointer disabled:pointer-events-auto disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    {st?.status === "checking" ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <Activity className="w-4 h-4" />
                    )}
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    disabled={st?.status === "checking"}
                    onClick={() => onOpenEditProxy(p)}
                    title="Chỉnh Sửa Proxy"
                    aria-label="Sửa Proxy"
                    className="w-8 h-8 p-0 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 cursor-pointer disabled:pointer-events-auto disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    <Pencil className="w-4 h-4" />
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    disabled={st?.status === "checking"}
                    onClick={() => setDeletingProxy(p)}
                    title="Xóa Proxy"
                    aria-label="Xóa Proxy"
                    className="w-8 h-8 p-0 !rounded-sm !bg-destructive-soft hover:!bg-destructive-soft-hover !text-destructive-soft-foreground    !border-0 cursor-pointer disabled:pointer-events-auto disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    <Trash2 className="w-4 h-4" />
                  </Button>
                </div>
              </td>
            </tr>
          );
        }}
      />
      <ConfirmDialog
        open={Boolean(deletingProxy)}
        title="Xác Nhận Xóa Proxy"
        description={
          deletingProxy ? (
            <>
              Bạn Có Chắc Chắn Muốn Xóa Proxy{" "}
              <span className="font-semibold text-foreground">{deletingProxy.name}</span>{" "}
              <span className="font-mono text-primary">
                {deletingProxy.host}:{deletingProxy.port}
              </span>
              ?
              {(deletingProxy.assignedAccounts?.length || 0) > 0
                ? ` ${deletingProxy.assignedAccounts!.length} Tài Khoản Đang Dùng Proxy Này Sẽ Chuyển Về Mạng Trực Tiếp`
                : " Các Tài Khoản Đang Dùng Proxy Này Sẽ Chuyển Về Mạng Trực Tiếp"}
            </>
          ) : (
            ""
          )
        }
        confirmLabel="Xóa Proxy"
        cancelLabel="Hủy"
        variant="destructive"
        loading={isDeleting}
        onConfirm={handleConfirmDelete}
        onCancel={() => {
          if (!isDeleting) setDeletingProxy(null);
        }}
      />
      <Dialog
        open={Boolean(viewingAccountsProxy)}
        onOpenChange={(nextOpen) => {
          if (!nextOpen) setViewingAccountsProxy(null);
        }}
      >
        <DialogContent className="glassPanel sm:max-w-md p-6 rounded-2xl border border-border shadow-2xl">
          <DialogHeader className="text-left mb-2">
            <DialogTitle className="text-base font-semibold">
              Tài Khoản Đang Dùng Proxy
            </DialogTitle>
            <DialogDescription className="text-xs text-muted-foreground">
              {viewingAccountsProxy
                ? `${viewingAccountsProxy.name} (${viewingAccountsProxy.host}:${viewingAccountsProxy.port}) • ${viewingAccountsProxy.assignedAccounts?.length || 0} Tài Khoản`
                : ""}
            </DialogDescription>
          </DialogHeader>
          <div className="max-h-64 overflow-y-auto divide-y divide-border rounded-xl border border-border bg-muted/30">
            {(viewingAccountsProxy?.assignedAccounts || []).map((acc) => (
              <div key={acc.id} className="px-3.5 py-2.5 flex items-center justify-between gap-2 text-xs">
                <span className="font-semibold text-foreground truncate">{acc.name}</span>
              </div>
            ))}
          </div>
        </DialogContent>
      </Dialog>
    </section>
  );
}