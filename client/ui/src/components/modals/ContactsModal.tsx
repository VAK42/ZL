"use client";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import React, { useCallback, useEffect, useMemo, useState } from "react";
import { FriendContact, GroupContact, ZaloAccount } from "@/types/zalo";
import { ListItemsSkeleton } from "@/components/LoadingSkeletons";
import { APIClient, getAPIErrorMessage } from "@/API/axios";
import { invalidateJoinedGroups } from "@/API/SWR";
import { Button } from "@/components/ui/button";
import { RefreshCw } from "lucide-react";
import { toast } from "sonner";
interface ContactsModalProps {
  account: ZaloAccount | null;
  initialTab: "friends" | "groups";
  onClose: () => void;
  onRefreshAccounts: () => Promise<void>;
}
export function ContactsModal({
  account,
  initialTab,
  onClose,
  onRefreshAccounts,
}: ContactsModalProps) {
  const [tab, setTab] = useState<"friends" | "groups">(initialTab);
  const [friends, setFriends] = useState<FriendContact[]>([]);
  const [groups, setGroups] = useState<GroupContact[]>([]);
  const [updatedAt, setUpdatedAt] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const loadContacts = useCallback(async (accID: string) => {
    setLoading(true);
    try {
      const { data } = await APIClient.get<{
        friends?: FriendContact[];
        groups?: GroupContact[];
        updatedAt?: string | null;
      }>(`/api/accounts/${accID}/contacts`);
      const fl: FriendContact[] = data.friends || [];
      const gl: GroupContact[] = data.groups || [];
      setFriends(fl);
      setGroups(gl);
      setUpdatedAt(data.updatedAt || null);
      return { friendsLen: fl.length, groupsLen: gl.length };
    } catch {
      setFriends([]);
      setGroups([]);
      setUpdatedAt(null);
      return { friendsLen: 0, groupsLen: 0 };
    } finally {
      setLoading(false);
    }
  }, []);
  const syncNow = useCallback(
    async (accID: string) => {
      setSyncing(true);
      try {
        await APIClient.post(`/api/accounts/${accID}/syncContacts`);
      } catch (err) {
        toast.error("Lỗi Đồng Bộ: " + getAPIErrorMessage(err, "Ko Thể Đồng Bộ Danh Sách"));
      } finally {
        setSyncing(false);
      }
      await loadContacts(accID);
      await onRefreshAccounts();
      void invalidateJoinedGroups(accID);
    },
    [loadContacts, onRefreshAccounts]
  );
  useEffect(() => {
    if (!account) return;
    const t = setTimeout(() => {
      setTab(initialTab);
      setSearch("");
      loadContacts(account.id).then((res) => {
        if (res.friendsLen === 0 && res.groupsLen === 0) {
          syncNow(account.id);
        }
      });
    }, 0);
    return () => clearTimeout(t);
  }, [account, initialTab, loadContacts, syncNow]);
  const filteredItems = useMemo(() => {
    const kw = search.trim().toLowerCase();
    if (tab === "friends") {
      return friends.filter((f) => !kw || (f.name || "").toLowerCase().includes(kw));
    }
    return groups.filter((g) => !kw || (g.name || "").toLowerCase().includes(kw));
  }, [tab, friends, groups, search]);
  if (!account) return null;
  const exportCsv = () => {
    const isFriends = tab === "friends";
    const rows = isFriends
      ? [
          ["STT", "Tên", "UID", "Avatar"],
          ...friends.map((f, i) => [i + 1, f.name, f.userID, f.avatar || ""]),
        ]
      : [
          ["STT", "Tên Nhóm", "Group ID", "Số Thành Viên"],
          ...groups.map((g, i) => [i + 1, g.name, g.groupID, g.totalMember || 0]),
        ];
    const csv =
      "\ufeff" +
      rows
        .map((r) => r.map((v) => `"${String(v ?? "").replace(/"/g, '""')}"`).join(","))
        .join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${isFriends ? "banBe" : "nhom"}_${(account.name || "taiKhoan").replace(/\s+/g, "_")}.csv`;
    a.click();
  };
  return (
    <Dialog open={Boolean(account)} onOpenChange={(nextOpen) => { if (!nextOpen) onClose(); }}>
      <DialogContent
        className="bg-card border border-border rounded-2xl sm:max-w-3xl p-0 shadow-2xl flex flex-col gap-0 max-h-[86vh] overflow-hidden"
      >
        <DialogHeader className="flex flex-row items-start justify-between space-y-0 px-6 pr-12 pt-5 pb-3 border-b border-border text-left">
          <div>
            <DialogTitle className="text-base font-semibold text-foreground">
              Danh Bạ Tài Khoản: <span className="text-primary">{account.name || ""}</span>
            </DialogTitle>
            <DialogDescription className="text-xs text-muted-foreground mt-0.5">
              {updatedAt
                ? `Cập Nhật Lần Cuối: ${new Date(updatedAt).toLocaleString("vi-VN")}`
                : "Chưa Đồng Bộ Danh Sách"}
            </DialogDescription>
          </div>
          <div className="flex items-center space-x-2">
            <Button variant="ghost"
              type="button"
              disabled={syncing}
              onClick={() => syncNow(account.id)}
              className="px-3 py-1.5 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold flex items-center space-x-1 shadow-sm"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${syncing ? "animate-spin" : ""}`} />
              <span>{syncing ? "Đang Đồng Bộ..." : "Đồng Bộ Lại"}</span>
            </Button>
            <Button variant="ghost"
              type="button"
              onClick={exportCsv}
              className="h-auto px-3 py-1.5 !rounded-sm bg-muted hover:bg-muted/80 text-foreground text-xs font-semibold"
            >
              Xuất CSV
            </Button>
          </div>
        </DialogHeader>
        <div className="px-6 pt-3 flex items-center justify-between gap-3">
          <div className="flex bg-muted rounded-md p-1 text-xs font-semibold">
            <Button variant="ghost"
              type="button"
              onClick={() => setTab("friends")}
              className={
                tab === "friends"
                  ? "px-3 py-1.5 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0"
                  : "px-3 py-1.5 !rounded-sm text-muted-foreground hover:text-foreground"
              }
            >
              Bạn Bè · {friends.length}
            </Button>
            <Button variant="ghost"
              type="button"
              onClick={() => setTab("groups")}
              className={
                tab === "groups"
                  ? "px-3 py-1.5 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0"
                  : "px-3 py-1.5 !rounded-sm text-muted-foreground hover:text-foreground"
              }
            >
              Nhóm · {groups.length}
            </Button>
          </div>
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Tìm Theo Tên..."
            className="flex-1 max-w-xs bg-muted border border-border rounded-lg px-3 py-1.5 text-xs text-foreground focus:outline-none focus:border-primary"
          />
        </div>
        <div
          className="px-6 py-3 overflow-y-auto flex-1 grid grid-cols-1 sm:grid-cols-2 gap-2 content-start"
          style={{ minHeight: "300px" }}
        >
          {syncing || loading ? (
            <div className="col-span-2">
              <ListItemsSkeleton rows={6} showAvatar />
            </div>
          ) : filteredItems.length === 0 ? (
            <div className="col-span-2 text-center text-muted-foreground text-xs py-10">
              {search.trim()
                ? "Ko Tìm Thấy Kết Quả Phù Hợp"
                : 'Chưa Có Dữ Liệu. Bấm "Đồng Bộ Lại" Để Lấy Danh Sách'}
            </div>
          ) : tab === "friends" ? (
            (filteredItems as FriendContact[]).map((f) => {
              const displayName = f.name || `Chưa Có Tên · ${f.userID}`;
              const initial = (f.name || "?").trim().charAt(0).toUpperCase();
              return (
                <div
                  key={f.userID}
                  className="flex items-center space-x-3 bg-muted border border-border rounded-xl px-3 py-2"
                >
                  {f.avatar && f.avatar.startsWith("http") ? (
                    <img
                      src={f.avatar}
                      alt={displayName}
                      className="w-9 h-9 rounded-full object-cover flex-shrink-0 bg-muted"
                    />
                  ) : (
                    <div className="w-9 h-9 rounded-full bg-primary-soft text-primary-soft-foreground flex items-center justify-center text-xs font-semibold flex-shrink-0">
                      {initial}
                    </div>
                  )}
                  <div className="min-w-0">
                    <div className="text-sm text-foreground font-medium truncate" title={displayName}>
                      {displayName}
                    </div>
                    <div className="text-xs text-muted-foreground truncate font-mono">
                      UID: {f.userID}
                    </div>
                  </div>
                </div>
              );
            })
          ) : (
            (filteredItems as GroupContact[]).map((g) => {
              const displayName = g.name || `Nhóm · ${g.groupID}`;
              const initial = (g.name || "?").trim().charAt(0).toUpperCase();
              return (
                <div
                  key={g.groupID}
                  className="flex items-center space-x-3 bg-muted border border-border rounded-xl px-3 py-2"
                >
                  {g.avatar && g.avatar.startsWith("http") ? (
                    <img
                      src={g.avatar}
                      alt={displayName}
                      className="w-9 h-9 rounded-full object-cover flex-shrink-0 bg-muted"
                    />
                  ) : (
                    <div className="w-9 h-9 rounded-full bg-primary-soft text-primary-soft-foreground flex items-center justify-center text-xs font-semibold flex-shrink-0">
                      {initial}
                    </div>
                  )}
                  <div className="min-w-0">
                    <div className="text-sm text-foreground font-medium truncate" title={displayName}>
                      {displayName}
                    </div>
                    <div className="text-xs text-muted-foreground truncate">
                      {g.totalMember || 0} Thành Viên
                    </div>
                  </div>
                </div>
              );
            })
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}