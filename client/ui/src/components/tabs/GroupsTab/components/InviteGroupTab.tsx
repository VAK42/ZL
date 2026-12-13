"use client";
import { GroupBatchJobState, InviteGroupTabProps, JoinedGroupItem } from "../types/groupTab.types";
import { groupTabAPI, useInviteFriendsToGroup, useMultiJoinedGroups } from "../API/groupTab.API";
import { Loader2, RefreshCw, Square, UserPlus } from "lucide-react";
import { ThreadCountSelect } from "@/components/ThreadCountSelect";
import { AccountSelector } from "@/components/AccountSelector";
import { AccountSelectorFilter } from "@/components/AccountSelectorFilter";
import { SectionHeader } from "@/components/SectionHeader";
import { ActionButton } from "@/components/ActionButton";
import { TabBanner } from "@/components/TabBanner";
import { getAPIErrorMessage } from "@/API/axios";
import { APIEndpoints } from "@/API/endpoints";
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { toast } from "sonner";
import { mutate } from "swr";
import useSWR from "swr";
function GroupAvatar({ item }: { item: JoinedGroupItem }) {
  const [imgFailed, setImgFailed] = useState(false);
  const firstChar = (item.name.trim().charAt(0) || "#").toUpperCase();
  if (item.avatar && !imgFailed) {
    return (
      <div className="w-8 h-8 rounded-full shrink-0 overflow-hidden border border-border bg-muted">
        <img
          src={item.avatar}
          alt={firstChar}
          onError={() => setImgFailed(true)}
          className="w-full h-full object-cover"
        />
      </div>
    );
  }
  return (
    <div className="w-8 h-8 rounded-full shrink-0 flex items-center justify-center border border-border bg-primary text-primary-foreground font-semibold text-xs">
      {firstChar}
    </div>
  );
}
interface MergedGroupItem extends JoinedGroupItem {
  accountIDs: string[];
  accountNames: string[];
}
function useRowHighlight(accountID: string, visible: string[], selected: string[], setSelected: (values: string[]) => void) {
  const [byAccount, setByAccount] = useState<Record<string, string[]>>({});
  const last = useRef<{ account: string; index: number } | null>(null);
  const highlighted = (byAccount[accountID] ?? []).filter((id) => visible.includes(id));
  const update = (ids: string[], mode: "add" | "remove" | "invert") => {
    const next = new Set(selected);
    ids.forEach((id) => { if (mode === "remove" || (mode === "invert" && next.has(id))) next.delete(id); else next.add(id); });
    setSelected([...next]);
  };
  const click = (event: React.MouseEvent, id: string, index: number) => {
    let next: string[];
    if (event.shiftKey && last.current?.account === accountID) {
      const range = visible.slice(Math.min(index, last.current.index), Math.max(index, last.current.index) + 1);
      next = event.ctrlKey || event.metaKey ? [...new Set([...highlighted, ...range])] : range;
    } else if (event.ctrlKey || event.metaKey) {
      next = highlighted.includes(id) ? highlighted.filter((value) => value !== id) : [...highlighted, id];
    } else next = [id];
    last.current = { account: accountID, index };
    setByAccount((prev) => ({ ...prev, [accountID]: next }));
  };
  const apply = (mode: "add" | "remove") => {
    if (!highlighted.length) { toast.warning("Hãy Bôi Đen Ít Nhất Một Dòng Trước."); return; }
    update(highlighted, mode);
  };
  return { highlighted, update, click, apply };
}
export function InviteGroupTab({
  accounts,
  onSwitchToTerminal,
}: InviteGroupTabProps) {
  const [selectedAccs, setSelectedAccs] = useState<string[] | null>(null);
  const firstLoggedIn = accounts.find((a) => a.status === "loggedIn");
  const inviteAccs = useMemo(
    () => selectedAccs ?? (firstLoggedIn ? [firstLoggedIn.id] : []),
    [selectedAccs, firstLoggedIn]
  );
  const [editingAccIDRaw, setEditingAccIDRaw] = useState<string>("");
  const editingAccID = useMemo(
    () => (inviteAccs.includes(editingAccIDRaw) ? editingAccIDRaw : inviteAccs[0] || ""),
    [inviteAccs, editingAccIDRaw]
  );
  const accountMap = useMemo(() => {
    const map = new Map<string, (typeof accounts)[number]>();
    accounts.forEach((a) => map.set(a.id, a));
    return map;
  }, [accounts]);
  const getAccountLabel = useCallback(
    (accID: string) => {
      const acc = accountMap.get(accID);
      return acc?.name || acc?.phone || accID.slice(0, 8);
    },
    [accountMap]
  );
  const [groupNamesByAcc, setGroupNamesByAcc] = useState<Record<string, string[]>>({});
  const selectedGroups = useMemo(() => groupNamesByAcc[editingAccID] ?? [], [groupNamesByAcc, editingAccID]);
  const toggleGroup = (name: string) => {
    if (!editingAccID) return;
    setGroupNamesByAcc((prev) => {
      const selected = prev[editingAccID] ?? [];
      return { ...prev, [editingAccID]: selected.includes(name) ? selected.filter((g) => g !== name) : [...selected, name] };
    });
  };
  const handleApplyGroupToAll = () => {
    if (!editingAccID) return;
    const chosen = groupNamesByAcc[editingAccID] ?? [];
    const assignments = Object.fromEntries(inviteAccs.map((id) => {
      const available = new Set((multiGroupsMap?.[id] ?? []).map((group) => group.name.trim()));
      return [id, chosen.filter((name) => available.has(name))];
    }));
    setGroupNamesByAcc((prev) => {
      return { ...prev, ...assignments };
    });
    toast.info("Đã Áp Dụng Các Nhóm Có Sẵn Cho Từng Tài Khoản");
  };
  const [groupSearch, setGroupSearch] = useState("");
  const [friendsByAcc, setFriendsByAcc] = useState<Record<string, { uid: string; name: string }[]>>({});
  const [friendPickerOpen, setFriendPickerOpen] = useState(false);
  const [friendSearch, setFriendSearch] = useState("");
  const [friendAccIDRaw, setFriendAccIDRaw] = useState("");
  const friendAccID = inviteAccs.includes(friendAccIDRaw) ? friendAccIDRaw : inviteAccs[0] || "";
  const { data: contacts, isLoading: loadingContacts, error: contactsError, mutate: refreshContacts } = useSWR(
    friendPickerOpen && friendAccID ? ["invite-contacts", friendAccID] : null,
    ([, accountID]: [string, string]) => groupTabAPI.getAccountContacts(accountID)
  );
  const selectedFriends = (friendsByAcc[friendAccID] ?? []).map((friend) => friend.uid);
  const friends = (contacts?.friends ?? []).filter((friend) => !["zalo", "my documents", "cloud của tôi", "tài liệu của tôi", "truyền file", "file transfer"].includes((friend.name || "").trim().toLocaleLowerCase("vi")));
  const filteredFriends = friends.filter((friend) => `${friend.name || ""} ${friend.userID || ""}`.toLowerCase().includes(friendSearch.trim().toLowerCase()));
  const [inviteMax, setInviteMax] = useState(20);
  const [refreshingLive, setRefreshingLive] = useState(false);
  const [inviteThreads, setInviteThreads] = useState("3");
  const [inviteHeadless, setInviteHeadless] = useState(false);
  const [batchJob, setBatchJob] = useState<GroupBatchJobState | null>(null);
  const [stoppingBatch, setStoppingBatch] = useState(false);
  const fetchBatchStatus = useCallback(async () => {
    try {
      const data = await groupTabAPI.getGroupBatchStatus();
      if (data.jobs?.invite) setBatchJob(data.jobs.invite);
    } catch {
      return;
    }
  }, [setBatchJob]);
  useEffect(() => {
    const t = setTimeout(() => void fetchBatchStatus(), 0);
    return () => clearTimeout(t);
  }, [fetchBatchStatus]);
  useEffect(() => {
    if (!batchJob?.running) return;
    const timer = setInterval(() => void fetchBatchStatus(), 1200);
    return () => clearInterval(timer);
  }, [batchJob?.running, fetchBatchStatus]);
  const handleStopBatch = async () => {
    if (stoppingBatch || !batchJob?.running || batchJob.stopping) return;
    setStoppingBatch(true);
    try {
      const data = await groupTabAPI.stopGroupBatch("invite");
      if (data.jobs?.invite) setBatchJob(data.jobs.invite);
      if (data.message) toast.info(data.message);
    } catch (err) {
      toast.error(getAPIErrorMessage(err));
    } finally {
      setStoppingBatch(false);
    }
  };
  const {
    data: multiGroupsMap,
    isLoading: loadingGroups,
    isValidating: refreshingGroups,
    error: groupsError,
    mutate: refetchGroups,
  } = useMultiJoinedGroups(inviteAccs);
  const { trigger: inviteFriendsToGroup, isMutating: inviting } =
    useInviteFriendsToGroup();
  const accountNameByID = useMemo(() => {
    const map = new Map<string, string>();
    for (const acc of accounts) {
      map.set(acc.id, acc.name || acc.phone || acc.id);
    }
    return map;
  }, [accounts]);
  const groupItems: MergedGroupItem[] = (() => {
    if (!multiGroupsMap) return [];
    const merged = new Map<string, MergedGroupItem>();
    for (const accID of inviteAccs) {
      const accName = accountNameByID.get(accID) || accID;
      const list = multiGroupsMap[accID] || [];
      for (const item of list) {
        const cleanName = item.name.trim();
        if (!cleanName) continue;
        const key = cleanName.toLowerCase();
        const existing = merged.get(key);
        if (existing) {
          if (!existing.accountIDs.includes(accID)) {
            existing.accountIDs.push(accID);
            existing.accountNames.push(accName);
          }
          if (!existing.avatar && item.avatar) existing.avatar = item.avatar;
          if (!existing.members && item.members) existing.members = item.members;
        } else {
          merged.set(key, {
            name: cleanName,
            avatar: item.avatar || "",
            members: item.members || "",
            accountIDs: [accID],
            accountNames: [accName],
          });
        }
      }
    }
    return Array.from(merged.values()).sort((a, b) => {
      if (b.accountIDs.length !== a.accountIDs.length) {
        return b.accountIDs.length - a.accountIDs.length;
      }
      return a.name.localeCompare(b.name, "vi");
    });
  })();
  const filteredGroups = useMemo(() => {
    const kw = groupSearch.trim().toLowerCase();
    return groupItems.filter((g) => g.accountIDs.includes(editingAccID) && (!kw || g.name.toLowerCase().includes(kw)));
  }, [groupItems, groupSearch, editingAccID]);
  const groupRows = useRowHighlight(editingAccID, filteredGroups.map((g) => g.name), selectedGroups, (values) => setGroupNamesByAcc((prev) => ({ ...prev, [editingAccID]: values })));
  const selectableFriends = filteredFriends.filter((friend) => friend.userID && friend.name?.trim()).map((friend) => friend.userID);
  const setFriendSelection = (values: string[]) => setFriendsByAcc((prev) => {
    const lookup = new Map([...(prev[friendAccID] ?? []), ...friends.map((friend) => ({ uid: friend.userID, name: friend.name }))].map((friend) => [friend.uid, friend]));
    return { ...prev, [friendAccID]: values.flatMap((uid) => { const friend = lookup.get(uid); return friend ? [friend] : []; }) };
  });
  const friendRows = useRowHighlight(friendAccID, selectableFriends, selectedFriends, setFriendSelection);
  const isFetching = loadingGroups || refreshingGroups || refreshingLive;
  const handleRefreshGroups = async () => {
    if (inviteAccs.length === 0) {
      toast.warning("Vui Lòng Chọn Tài Khoản Zalo Trước");
      return;
    }
    setRefreshingLive(true);
    try {
      const results = await Promise.allSettled(
        inviteAccs.map(async (accID) => ({
          accID,
          items: await groupTabAPI.fetchJoinedGroupItems(accID),
        }))
      );
      const freshMap: Record<string, JoinedGroupItem[]> = { ...(multiGroupsMap || {}) };
      let successCount = 0;
      for (const r of results) {
        if (r.status === "fulfilled") {
          freshMap[r.value.accID] = r.value.items;
          successCount += 1;
        }
      }
      if (successCount === 0) {
        const firstErr = results.find((r) => r.status === "rejected");
        throw firstErr && firstErr.status === "rejected"
          ? firstErr.reason
          : new Error("Ko Thể Lấy Danh Sách Nhóm");
      }
      await refetchGroups(freshMap, { revalidate: false });
      await Promise.all(
        inviteAccs.map((accID) =>
          mutate(
            [APIEndpoints.groups.list, "multi", accID],
            { [accID]: freshMap[accID] || [] },
            { revalidate: false }
          )
        )
      );
      const uniqueNames = new Set<string>();
      for (const accID of inviteAccs) {
        for (const g of freshMap[accID] || []) {
          if (g.name.trim()) uniqueNames.add(g.name.trim().toLowerCase());
        }
      }
      toast.success(`Đã Quét Mới ${uniqueNames.size} Nhóm Từ ${successCount}/${inviteAccs.length} Tài Khoản Zalo`);
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Thể Lấy Danh Sách Nhóm"));
    } finally {
      setRefreshingLive(false);
    }
  };
  const handleInviteFriendsToGroup = async () => {
    if (inviteAccs.length === 0) {
      toast.warning("Vui Lòng Chọn Ít Nhất 1 Tài Khoản Zalo");
      return;
    }
    if (!Number.isInteger(inviteMax) || inviteMax < 1 || inviteMax > 100) {
      toast.warning("Số Bạn Bè Tối Đa Phải Là Số Nguyên Từ 1 Đến 100.");
      return;
    }
    const accountGroupsPayload: Record<string, string[]> = {};
    inviteAccs.forEach((accID) => {
      accountGroupsPayload[accID] = groupNamesByAcc[accID] ?? [];
    });
    try {
      const res = await inviteFriendsToGroup({
        accountID: inviteAccs[0],
        accountIDs: inviteAccs,
        groupName: accountGroupsPayload[inviteAccs[0]]?.[0] || "",
        accountGroups: accountGroupsPayload,
        friendsData: "",
        accountFriends: Object.fromEntries(inviteAccs.map((id) => [id, friendsByAcc[id] ?? []])),
        maxCount: inviteMax,
        threads: inviteThreads,
        isHeadless: inviteHeadless,
      });
      if (res?.jobs?.invite) setBatchJob(res.jobs.invite);
      if (res?.message) toast.success(res.message);
      onSwitchToTerminal();
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Lỗi Khi Mời Bạn Bè Vào Nhóm"));
    }
  };
  return (
    <div className="space-y-6">
      <TabBanner
        accent="primary"
        icon={<UserPlus className="w-5 h-5" />}
        title="Mời Bạn Bè Vào Nhóm Zalo"
        description="Chọn Tài Khoản, Nhóm Và Bạn Bè Cần Mời; Theo Dõi Kết Quả Trong Nhật Ký Tác Vụ."
      />
      <div className="flex flex-col gap-6 items-stretch">
        <div className="min-w-0 glassPanel p-6 rounded-2xl space-y-4">
          <SectionHeader step={1} title="Chọn Tài Khoản Zalo Dùng Để Mời" />
          <label className="block text-xs font-semibold text-foreground mb-1.5">
            Chọn Tài Khoản Zalo Thực Hiện
          </label>
          <AccountSelector
            accounts={accounts}
            selectedIDs={inviteAccs}
            onChange={setSelectedAccs}
          />
        </div>
        <div className="min-w-0 glassPanel p-6 rounded-2xl space-y-4">
          <SectionHeader step={2} title="Chọn Nhóm Và Bạn Bè Cần Mời" />
          {inviteAccs.length > 1 && (
            <div className="p-3 rounded-xl bg-background border border-border space-y-2">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <span className="text-[11px] font-semibold text-muted-foreground">
                  Chọn nhóm riêng cho từng tài khoản ({inviteAccs.length} tài khoản):
                </span>
                <button
                  type="button"
                  onClick={handleApplyGroupToAll}
                  className="text-[11px] font-semibold text-primary hover:underline cursor-pointer"
                >
                  Áp Dụng Các Nhóm Có Sẵn Cho Tất Cả Tài Khoản
                </button>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {inviteAccs.map((accID) => {
                  const active = accID === editingAccID;
                  const assignedGroup = groupNamesByAcc[accID] ?? [];
                  return (
                    <button
                      key={accID}
                      type="button"
                      onClick={() => {
                        setEditingAccIDRaw(accID);
                        setGroupSearch("");
                      }}
                      className={`px-2.5 py-1.5 rounded-lg text-[11px] font-semibold border transition cursor-pointer flex items-center gap-1.5 max-w-55 ${active
                        ? "bg-primary text-primary-foreground border-primary"
                        : "bg-card text-foreground border-border hover:border-primary/60"
                        }`}
                    >
                      <span className="truncate">{getAccountLabel(accID)}</span>
                      <span
                        className={`text-[10px] px-1.5 py-0.5 rounded truncate max-w-[90px] ${active
                          ? "bg-card/20 text-primary-foreground"
                          : assignedGroup.length > 0
                            ? "bg-success-soft text-success-soft-foreground"
                            : "bg-muted text-muted-foreground"
                          }`}
                        title={assignedGroup.join(", ") || "Nhóm Đang Mở Sẵn"}
                      >
                        {assignedGroup.length ? `${assignedGroup.length} nhóm` : "Mở sẵn"}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}
          <div className="relative">
            <div className="flex items-center justify-between mb-1.5">
              <label className="block text-xs font-semibold text-foreground">
                Chọn Nhóm Cần Mời Bạn Bè
                {inviteAccs.length > 1 && editingAccID ? ` (${getAccountLabel(editingAccID)})` : ""}
              </label>
              <Button variant="ghost"
                type="button"
                disabled={isFetching}
                onClick={handleRefreshGroups}
                size="icon-sm"
                aria-label="Tải Lại Danh Sách Nhóm"
                title="Tải Lại Danh Sách Nhóm"
                className="text-primary"
              >
                {isFetching ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <RefreshCw className="w-3.5 h-3.5" />
                )}
              </Button>
            </div>
            <AccountSelectorFilter className="mb-2" itemLabel="Nhóm" query={groupSearch} onQueryChange={setGroupSearch} searchPlaceholder="Tìm nhóm..." selectedCount={selectedGroups.length} totalCount={groupItems.filter((g) => g.accountIDs.includes(editingAccID)).length} onSelectAll={() => groupRows.update(filteredGroups.map((g) => g.name), "add")} onDeselectAll={() => setGroupNamesByAcc((prev) => ({ ...prev, [editingAccID]: [] }))} onInvert={() => groupRows.update(filteredGroups.map((g) => g.name), "invert")} onSelectHighlighted={() => groupRows.apply("add")} onDeselectHighlighted={() => groupRows.apply("remove")} />
            <p className="mb-2 text-xs text-muted-foreground">Bấm dòng để bôi đen · Giữ Ctrl hoặc Shift để chọn nhiều dòng.</p>
            <div role="region" aria-label="Danh Sách Nhóm" tabIndex={0} className="max-h-80 overflow-auto rounded-xl border border-border">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 bg-muted text-muted-foreground"><tr>
                  <th scope="col" className="p-3">Chọn</th><th scope="col" className="p-3">Nhóm</th><th scope="col" className="p-3">Thành Viên</th>
                </tr></thead>
                <tbody>
                  {filteredGroups.map((item, index) => <tr key={item.name} onClick={(event) => groupRows.click(event, item.name, index)} className={`border-t border-border cursor-pointer ${groupRows.highlighted.includes(item.name) ? "bg-primary-soft" : "hover:bg-muted"}`}>
                    <td className="p-3"><input type="checkbox" aria-label={`Chọn nhóm ${item.name}`} checked={selectedGroups.includes(item.name)} onClick={(event) => event.stopPropagation()} onChange={() => toggleGroup(item.name)} /></td>
                    <th scope="row" className="p-3 font-medium"><div className="flex items-center gap-2"><GroupAvatar item={item} />{item.name}</div></th>
                    <td className="p-3 text-muted-foreground">{item.members || "—"}</td>
                  </tr>)}
                  {filteredGroups.length === 0 && <tr><td colSpan={3} className="p-4 text-center text-muted-foreground">{isFetching ? "Đang Tải Nhóm..." : groupsError ? "Ko Tải Được Danh Sách Nhóm" : "Ko Có Nhóm Phù Hợp. Hãy Tải Lại Danh Sách."}</td></tr>}
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-xs text-muted-foreground">Nếu Ko Chọn Nhóm, Ứng Dụng Sẽ Dùng Hội Thoại Đang Mở Trên Zalo Web Của Tài Khoản Đó.</p>
          </div>
          <div>
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <div className="text-xs text-muted-foreground">
                <span className="font-semibold text-foreground">Chọn Bạn Bè Cụ Thể</span>
                <span className="block mt-1">{inviteAccs.reduce((count, id) => count + (friendsByAcc[id]?.length ?? 0), 0)} bạn đã chọn · Tài khoản chưa chọn sẽ tự động lấy theo số lượng tối đa.</span>
              </div>
              <button type="button" aria-expanded={friendPickerOpen} aria-controls="inviteFriendPicker" onClick={() => setFriendPickerOpen((open) => !open)} className="px-3 py-2 rounded-lg bg-primary-soft text-primary-soft-foreground text-xs font-semibold">{friendPickerOpen ? "Ẩn Danh Sách" : "Chọn Bạn Bè Cụ Thể"}</button>
            </div>
            {friendPickerOpen && (
              <div id="inviteFriendPicker">
                {inviteAccs.length > 1 && <div className="flex flex-wrap items-center gap-2 mb-3" aria-label="Chọn Tài Khoản Để Chọn Bạn Bè">
                  {inviteAccs.map((id) => <button key={id} type="button" aria-pressed={id === friendAccID} onClick={() => { setFriendAccIDRaw(id); setFriendSearch(""); }} className={`px-3 py-1.5 rounded-lg border text-xs font-semibold ${id === friendAccID ? "bg-primary text-primary-foreground border-primary" : "bg-card text-foreground border-border"}`}>
                    {getAccountLabel(id)} · {(friendsByAcc[id] ?? []).length} bạn
                  </button>)}
                </div>}
                <div className="flex flex-wrap items-center gap-2 mb-2">
                  <span className="text-xs font-semibold text-foreground">Chọn Bạn Bè {friendAccID ? `(${getAccountLabel(friendAccID)})` : ""}</span>
                  <Button type="button" variant="ghost" size="icon-sm" onClick={() => void refreshContacts()} disabled={!friendAccID || loadingContacts} aria-label="Tải Lại Danh Sách Bạn Bè" title="Tải Lại Danh Sách Bạn Bè" className="text-primary"><RefreshCw aria-hidden="true" className={`size-4 ${loadingContacts ? "animate-spin" : ""}`} /></Button>
                </div>
                <AccountSelectorFilter className="mb-2" itemLabel="Bạn Bè" query={friendSearch} onQueryChange={setFriendSearch} searchPlaceholder="Tìm Bạn Bè..." selectedCount={selectedFriends.length} totalCount={friends.length} onSelectAll={() => friendRows.update(selectableFriends, "add")} onDeselectAll={() => setFriendsByAcc((prev) => ({ ...prev, [friendAccID]: [] }))} onInvert={() => friendRows.update(selectableFriends, "invert")} onSelectHighlighted={() => friendRows.apply("add")} onDeselectHighlighted={() => friendRows.apply("remove")} />
                <p className="mb-2 text-xs text-muted-foreground">Bấm dòng để bôi đen · Giữ Ctrl hoặc Shift để chọn nhiều dòng.</p>
                <div role="region" aria-label="Danh Sách Bạn Bè" tabIndex={0} className="max-h-80 overflow-auto rounded-xl border border-border">
                  <table className="w-full text-left text-xs"><thead className="sticky top-0 bg-muted text-muted-foreground"><tr><th scope="col" className="p-3">Chọn</th><th scope="col" className="p-3">UID</th><th scope="col" className="p-3">Bạn Bè</th></tr></thead><tbody>
                    {filteredFriends.map((friend) => {
                      return <tr key={friend.userID} onClick={(event) => { if (friend.userID && friend.name?.trim()) friendRows.click(event, friend.userID, selectableFriends.indexOf(friend.userID)); }} className={`border-t border-border ${friendRows.highlighted.includes(friend.userID) ? "bg-primary-soft" : "hover:bg-muted"}`}><td className="p-3"><input type="checkbox" aria-label={`Chọn ${friend.name} UID ${friend.userID}`} disabled={!friend.userID || !friend.name?.trim()} checked={selectedFriends.includes(friend.userID)} onClick={(event) => event.stopPropagation()} onChange={() => friendRows.update([friend.userID], "invert")} /></td><td className="p-3 font-mono text-muted-foreground whitespace-nowrap">{friend.userID || "—"}</td><th scope="row" className="p-3 font-medium"><div className="flex items-center gap-2"><GroupAvatar key={`${friendAccID}:${friend.userID}:${friend.avatar || ""}`} item={{ name: friend.name || "?", avatar: friend.avatar || "", members: "" }} /><span>{friend.name}</span></div></th></tr>;
                    })}
                    {filteredFriends.length === 0 && <tr><td colSpan={3} className="p-4 text-center text-muted-foreground">{loadingContacts ? "Đang Tải Bạn Bè..." : contactsError ? "Ko Tải Được Danh Bạ." : "Ko Có Bạn Bè Phù Hợp. Hãy Đồng Bộ Danh Bạ Tài Khoản."}</td></tr>}
                  </tbody></table>
                </div>
                <p className="mt-2 text-xs text-muted-foreground">Không chọn bạn bè: tự động chọn theo số lượng tối đa. Với bạn bè được chọn, ứng dụng chỉ mời khi xác minh được UID trên Zalo.</p>
              </div>
            )}
          </div>
        </div>
        <div className="min-w-0 glassPanel p-6 rounded-2xl space-y-5">
          <SectionHeader step={3} title="Cấu Hình Số Lượng Mời" />
          <div>
            <label htmlFor="inviteMaxCount" className="block text-xs font-semibold text-foreground mb-1.5">
              Số Bạn Bè Tối Đa Mời Vào Mỗi Nhóm
            </label>
            <input
              id="inviteMaxCount"
              type="number"
              min={1}
              max={100}
              value={inviteMax}
              onChange={(e) => setInviteMax(Number(e.target.value))}
              className="w-full px-4 py-2.5 rounded-xl bg-card border border-border text-foreground text-xs"
            />
            <p className="mt-1 text-xs text-muted-foreground">Giới Hạn Này Áp Dụng Riêng Cho Từng Nhóm Và Từng Tài Khoản, Kể Cả Khi Đã Chọn Bạn Bè Cụ Thể.</p>
          </div>
          <div className="flex flex-col gap-3.5">
            <div>
              <label className="block text-xs font-semibold text-muted-foreground mb-1">
                Số Tài Khoản Chạy Đồng Thời
              </label>
              <ThreadCountSelect
                value={inviteThreads}
                onChange={setInviteThreads}
                maxThreads={inviteAccs.length}
                allLabel="Theo Số Tài Khoản Đã Chọn"
              />
            </div>
            <label className="inline-flex items-center gap-2.5 cursor-pointer">
              <Checkbox
                checked={inviteHeadless}
                onCheckedChange={setInviteHeadless}
              />
              <span className="text-xs font-medium text-foreground">Chạy Ẩn Cửa Sổ Zalo Web</span>
            </label>
          </div>
          {batchJob?.running ? (
            <div className="space-y-2.5">
              <div className="flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-primary-soft  text-xs">
                <div className="flex items-center space-x-2 text-primary-soft-foreground font-semibold">
                  <span className="w-2 h-2 rounded-full bg-primary animate-pulse" />
                  <span>
                    {batchJob.stopping
                      ? "Đang Dừng Mềm Mời Nhóm..."
                      : `Đang Mời Nhóm · ${batchJob.completed + batchJob.failed}/${batchJob.total} Tài Khoản (${batchJob.active} Luồng)`}
                  </span>
                </div>
              </div>
              <Button
                variant="ghost"
                type="button"
                onClick={() => void handleStopBatch()}
                disabled={batchJob.stopping || stoppingBatch}
                className="w-full h-auto py-3 !rounded-md !bg-destructive-hover hover:!bg-destructive-hover !text-destructive-foreground !border-0 font-semibold text-xs uppercase tracking-wider flex items-center justify-center gap-2 cursor-pointer"
              >
                {batchJob.stopping || stoppingBatch ? (
                  <Loader2 className="w-4 h-4 animate-spin" />
                ) : (
                  <Square className="w-4 h-4" />
                )}
                <span>{batchJob.stopping ? "Đang Dừng..." : "Dừng Hàng Đợi"}</span>
              </Button>
            </div>
          ) : (
            <ActionButton
              loading={inviting}
              onClick={handleInviteFriendsToGroup}
              icon={<UserPlus className="w-4 h-4" />}
              label="Bắt Đầu Mời Bạn Bè Vào Nhóm"
              loadingLabel="Đang Gửi Yêu Cầu..."
            />
          )}
        </div>
      </div>
    </div>
  );
}