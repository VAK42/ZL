"use client";
import { GroupFriendJobResponse, GroupFriendMember, GroupFriendMemberRow, GroupFriendScanMode, JoinedGroupItem, ScrapeGroupTabProps } from "../types/groupTab.types";
import { groupTabAPI, useGroupFriendQuota } from "../API/groupTab.API";
import { CheckSquare, Copy, Download, FileUp, Layers, ListChecks, Loader2, Scan, Search, Square, UserPlus, UsersRound } from "lucide-react";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ThreadCountSelect } from "@/components/ThreadCountSelect";
import { DataTable } from "@/components/DataTable";
import { ListItemsSkeleton } from "@/components/LoadingSkeletons";
import { AccountSelector } from "@/components/AccountSelector";
import { SectionHeader } from "@/components/SectionHeader";
import { TabBanner } from "@/components/TabBanner";
import { getAPIErrorMessage } from "@/API/axios";
import { Button } from "@/components/ui/button";
import { GroupPicker } from "./GroupPicker";
import { toast } from "sonner";
import axios from "axios";
const jobStorageKey = "zalo-group-friend-job";
interface StoredJobEntry {
  accountID: string;
  jobID: string;
}
function makeRowKey(accountID: string, memberKey: string, groupName = ""): string {
  return `${accountID}::${groupName}::${memberKey}`;
}
async function runWithConcurrency<T>(
  items: T[],
  concurrency: number,
  worker: (item: T, index: number) => Promise<void>
): Promise<void> {
  if (items.length === 0) return;
  const limit = Math.max(1, Math.min(concurrency, items.length));
  let cursor = 0;
  const runners = Array.from({ length: limit }, async () => {
    while (cursor < items.length) {
      const idx = cursor;
      cursor += 1;
      await worker(items[idx], idx);
    }
  });
  await Promise.all(runners);
}
const statusLabels: Record<string, string> = {
  queued: "Chờ Xử Lý",
  sending: "Đang Gửi",
  sent: "Đã Gửi",
  duplicate: "Đã Xử Lý Trước",
  pending: "Đang Chờ Kết Bạn",
  self: "Chính Bạn",
  alreadyFriend: "Đã Là Bạn Bè",
  unavailable: "Ko Thể Kết Bạn",
  failed: "Lỗi",
  notFound: "Ko Tìm Thấy",
  ambiguous: "Trùng Tên",
  unconfirmed: "Chưa Xác Nhận",
  notProcessed: "Chưa Xử Lý",
  rateLimited: "Zalo Giới Hạn",
  running: "Đang Chạy",
  stopping: "Đang Dừng",
  stopped: "Đã Dừng",
  completed: "Hoàn Tất",
  completedWithErrors: "Đã Xử Lý, Cần Kiểm Tra Lỗi",
  limitReached: "Đã Đạt Giới Hạn",
};
const activeJobStatuses = new Set(["running", "stopping"]);
const blockedFriendStates = new Set(["pending", "alreadyFriend", "unavailable", "self"]);
const directListSources = new Set(["Danh sách TV", "Danh Sách Thành Viên"]);
function normStatus(value?: string): string {
  return String(value || "").trim().toLowerCase();
}
function getStatusLabel(status?: string): string {
  const key = normStatus(status);
  return statusLabels[key] || status || "";
}
function isJobActive(job: GroupFriendJobResponse | null): boolean {
  return Boolean(job && activeJobStatuses.has(normStatus(job.status)));
}
function canSelectGroupMember(member: GroupFriendMember): boolean {
  const resolved =
    directListSources.has(member.source || "") || Boolean(member.profileResolved);
  const friendState = normStatus(member.friendState);
  return (
    resolved &&
    !member.previouslyRequested &&
    !member.isSelf &&
    !blockedFriendStates.has(friendState)
  );
}
function parseGroupNames(raw: string): string[] {
  return Array.from(
    new Set(
      raw
        .split(/\r?\n/)
        .map((s) => s.trim())
        .filter(Boolean)
    )
  );
}
function extractDetailedError(err: unknown, fallback: string): { message: string; status?: number } {
  if (axios.isAxiosError(err)) {
    const status = err.response?.status;
    const data = err.response?.data as { detail?: unknown; message?: string } | undefined;
    if (Array.isArray(data?.detail)) {
      const joined = data.detail
        .map((d) => (typeof d === "object" && d && "msg" in d ? String(d.msg) : String(d)))
        .join("; ");
      if (joined) return { message: joined, status };
    }
    if (typeof data?.detail === "string" && data.detail.trim()) {
      return { message: data.detail, status };
    }
    if (typeof data?.message === "string" && data.message.trim()) {
      return { message: data.message, status };
    }
    return { message: err.message || fallback, status };
  }
  return { message: getAPIErrorMessage(err, fallback) };
}
function buildGreetingPreview(template: string, sampleName: string): {
  text: string;
  charCount: number;
  personalizedCount: number;
} {
  const charCount = Array.from(template).length;
  if (!template) {
    return {
      text: "Để Trống Để Dùng Lời Chào Mặc Định Của Zalo.",
      charCount,
      personalizedCount: 0,
    };
  }
  let preview = template
    .replaceAll("{name}", sampleName)
    .replaceAll("{zaloName}", sampleName)
    .replaceAll("{phone}", "");
  for (let i = 0; i < 100 && /\{[^{}]+\}/.test(preview); i += 1) {
    preview = preview.replace(/\{([^{}]+)\}/g, (_, choices: string) => choices.split("|")[0]);
  }
  return {
    text: preview,
    charCount,
    personalizedCount: Array.from(preview).length,
  };
}
function escapeCsvCell(value: unknown): string {
  let s = String(value ?? "");
  if (/^[=+@\-\t\r]/.test(s)) {
    s = `'${s}`;
  }
  return `"${s.replace(/"/g, '""')}"`;
}
export function ScrapeGroupTab({
  accounts,
  onSwitchToTerminal,
  onAddLog,
  onJobChange,
}: ScrapeGroupTabProps) {
  const [selectedAccs, setSelectedAccs] = useState<string[] | null>(null);
  const effectiveAccs = useMemo(() => {
    if (selectedAccs !== null) return selectedAccs;
    const loggedIn = accounts.find((a) => normStatus(a.status) === "loggedIn");
    return loggedIn ? [loggedIn.id] : [];
  }, [accounts, selectedAccs]);
  const [editingAccIDRaw, setEditingAccIDRaw] = useState<string>("");
  const editingAccID = useMemo(
    () => (effectiveAccs.includes(editingAccIDRaw) ? editingAccIDRaw : effectiveAccs[0] || ""),
    [effectiveAccs, editingAccIDRaw]
  );
  const accountMap = useMemo(() => {
    const map = new Map<string, (typeof accounts)[number]>();
    accounts.forEach((a) => map.set(a.id, a));
    return map;
  }, [accounts]);
  const getAccountLabel = useCallback(
    (accID: string) => {
      const acc = accountMap.get(accID);
      return acc?.name || acc?.phone || accID;
    },
    [accountMap]
  );
  const [groupNamesByAcc, setGroupNamesByAcc] = useState<Record<string, string>>({});
  const [availableGroupsByAcc, setAvailableGroupsByAcc] = useState<Record<string, JoinedGroupItem[]>>({});
  const [groupsPickerOpenByAcc, setGroupsPickerOpenByAcc] = useState<Record<string, boolean>>({});
  const [fetchingGroupsAccs, setFetchingGroupsAccs] = useState<Record<string, boolean>>({});
  const [fetchingSingleAccID, setFetchingSingleAccID] = useState<string | null>(null);
  const [fetchingAllGroups, setFetchingAllGroups] = useState(false);
  const [threadCount, setThreadCount] = useState<string>("1");
  const [scanMode, setScanMode] = useState<GroupFriendScanMode>("sidebarOnly");
  const [headless, setHeadless] = useState(true);
  const [greeting, setGreeting] = useState("");
  const [maxCount, setMaxCount] = useState(15);
  const [hourlyLimit, setHourlyLimit] = useState(20);
  const [dailyLimit, setDailyLimit] = useState(40);
  const [delayMin, setDelayMin] = useState(8);
  const [delayMax, setDelayMax] = useState(15);
  const [scansByAcc, setScansByAcc] = useState<Record<string, string>>({});
  const [members, setMembers] = useState<GroupFriendMemberRow[]>([]);
  const [hasScanResult, setHasScanResult] = useState(false);
  const [selectedRowKeys, setSelectedRowKeys] = useState<Set<string>>(() => new Set());
  const [memberSearch, setMemberSearch] = useState("");
  const [jobsByAcc, setJobsByAcc] = useState<Record<string, GroupFriendJobResponse>>({});
  const [queuedAccIDs, setQueuedAccIDs] = useState<string[]>([]);
  const [scanning, setScanning] = useState(false);
  const [starting, setStarting] = useState(false);
  const [stoppingReq, setStoppingReq] = useState(false);
  const [notice, setNotice] = useState<{ text: string; isError: boolean } | null>(null);
  const { data: quotaData, mutate: refreshQuota } = useGroupFriendQuota(editingAccID || undefined);
  const jobsByAccRef = useRef<Record<string, GroupFriendJobResponse>>({});
  const queuedAccIDsRef = useRef<string[]>([]);
  const pollTimersRef = useRef<Record<string, ReturnType<typeof setTimeout>>>({});
  const pollWaitersRef = useRef<Record<string, Array<() => void>>>({});
  const pollJobRef = useRef<(accID: string, jobID: string) => void>(() => { });
  const batchStopRef = useRef(false);
  const stopJobRef = useRef<() => void>(() => { });
  const mountedRef = useRef(true);
  const restoredOnceRef = useRef(false);
  useEffect(() => {
    mountedRef.current = true;
    const timers = pollTimersRef.current;
    return () => {
      mountedRef.current = false;
      Object.values(timers).forEach((t) => clearTimeout(t));
    };
  }, []);
  const fetchingGroups = useMemo(
    () =>
      fetchingAllGroups ||
      Boolean(fetchingSingleAccID) ||
      Object.values(fetchingGroupsAccs).some(Boolean),
    [fetchingAllGroups, fetchingSingleAccID, fetchingGroupsAccs]
  );
  const jobActive = useMemo(
    () => queuedAccIDs.length > 0 || Object.values(jobsByAcc).some((j) => isJobActive(j)),
    [jobsByAcc, queuedAccIDs]
  );
  const hasAnyScan = Object.keys(scansByAcc).length > 0;
  const busy = scanning || starting || fetchingGroups || jobActive;
  const resolvedConcurrency = useMemo(() => {
    if (threadCount === "all") return Math.max(1, effectiveAccs.length);
    const parsed = parseInt(threadCount, 10);
    return Number.isNaN(parsed) || parsed < 1 ? 1 : Math.min(parsed, Math.max(1, effectiveAccs.length));
  }, [effectiveAccs.length, threadCount]);
  const saveActiveJobsToStorage = useCallback((nextJobs: Record<string, GroupFriendJobResponse>) => {
    if (typeof window === "undefined") return;
    const activeEntries: StoredJobEntry[] = Object.values(nextJobs)
      .filter((j) => isJobActive(j))
      .map((j) => ({ accountID: j.accountID, jobID: j.id }));
    if (activeEntries.length > 0) {
      window.localStorage.setItem(jobStorageKey, JSON.stringify(activeEntries));
    } else {
      window.localStorage.removeItem(jobStorageKey);
    }
  }, []);
  const invalidateScan = useCallback(() => {
    if (
      queuedAccIDsRef.current.length > 0 ||
      Object.values(jobsByAccRef.current).some((j) => isJobActive(j))
    ) {
      return;
    }
    setScansByAcc({});
    setSelectedRowKeys(new Set());
    setMembers([]);
    setHasScanResult(false);
  }, []);
  const invalidateAccountScan = useCallback((accID: string) => {
    if (
      queuedAccIDsRef.current.includes(accID) ||
      isJobActive(jobsByAccRef.current[accID] || null)
    ) {
      return;
    }
    setScansByAcc((prev) => {
      if (!(accID in prev)) return prev;
      const next = { ...prev };
      delete next[accID];
      return next;
    });
    setMembers((prev) => prev.filter((m) => m.accountID !== accID));
    setSelectedRowKeys((prev) => {
      const prefix = `${accID}::`;
      const next = new Set<string>();
      prev.forEach((k) => {
        if (!k.startsWith(prefix)) next.add(k);
      });
      return next;
    });
  }, []);
  const resolveJobWaiters = useCallback((jobID: string) => {
    const waiters = pollWaitersRef.current[jobID];
    if (waiters && waiters.length > 0) {
      delete pollWaitersRef.current[jobID];
      waiters.forEach((resolve) => resolve());
    }
  }, []);
  const clearMissingJob = useCallback(
    (accID: string, jobID: string) => {
      if (pollTimersRef.current[jobID]) {
        clearTimeout(pollTimersRef.current[jobID]);
        delete pollTimersRef.current[jobID];
      }
      const next = { ...jobsByAccRef.current };
      delete next[accID];
      jobsByAccRef.current = next;
      setJobsByAcc(next);
      saveActiveJobsToStorage(next);
      resolveJobWaiters(jobID);
      setNotice({
        text: "Tiến Trình Ko Còn Tồn Tại Sau Khi Ứng Dụng Khởi Động Lại. Vui Lòng Quét Lại Nhóm Để Tiếp Tục.",
        isError: true,
      });
    },
    [resolveJobWaiters, saveActiveJobsToStorage]
  );
  const applyAccountJobState = useCallback(
    (nextJob: GroupFriendJobResponse) => {
      const next = { ...jobsByAccRef.current, [nextJob.accountID]: nextJob };
      jobsByAccRef.current = next;
      setJobsByAcc(next);
      saveActiveJobsToStorage(next);
      const anyStillActive =
        queuedAccIDsRef.current.length > 0 || Object.values(next).some((j) => isJobActive(j));
      if (!isJobActive(nextJob)) {
        refreshQuota();
        resolveJobWaiters(nextJob.id);
      }
      if (!anyStillActive) {
        const allJobs = Object.values(next);
        const hasErr = allJobs.some((j) => {
          const st = normStatus(j.status);
          return st === "failed" || st === "completedWithErrors";
        });
        if (allJobs.length === 1) {
          setNotice({ text: nextJob.message, isError: hasErr });
        } else {
          const totalSent = allJobs.reduce((sum, j) => sum + (j.sent || 0), 0);
          const totalSkipped = allJobs.reduce((sum, j) => sum + (j.skipped || 0), 0);
          const totalFailed = allJobs.reduce((sum, j) => sum + (j.failed || 0), 0);
          const totalUnconfirmed = allJobs.reduce((sum, j) => sum + (j.unconfirmed || 0), 0);
          setNotice({
            text: `Hoàn Tất ${allJobs.length} Tài Khoản: Đã Gửi ${totalSent}; Bỏ Qua ${totalSkipped}; Lỗi ${totalFailed}; Chưa Xác Nhận ${totalUnconfirmed}.`,
            isError: hasErr,
          });
        }
      }
    },
    [refreshQuota, resolveJobWaiters, saveActiveJobsToStorage]
  );
  const pollJob = useCallback(
    async (accID: string, jobID: string) => {
      if (!mountedRef.current) return;
      const current = jobsByAccRef.current[accID];
      if (!current || current.id !== jobID) return;
      if (pollTimersRef.current[jobID]) {
        clearTimeout(pollTimersRef.current[jobID]);
        delete pollTimersRef.current[jobID];
      }
      try {
        const fresh = await groupTabAPI.getGroupFriendJob(jobID);
        if (!mountedRef.current) return;
        applyAccountJobState(fresh);
        if (isJobActive(fresh)) {
          pollTimersRef.current[jobID] = setTimeout(() => {
            pollJobRef.current(accID, jobID);
          }, 1500);
        }
      } catch (err) {
        if (!mountedRef.current) return;
        const parsed = extractDetailedError(err, "Ko Đọc Được Tiến Trình");
        if (parsed.status === 404) {
          clearMissingJob(accID, jobID);
          return;
        }
        setNotice({ text: `Ko Đọc Được Tiến Trình: ${parsed.message}`, isError: true });
        pollTimersRef.current[jobID] = setTimeout(() => {
          pollJobRef.current(accID, jobID);
        }, 3000);
      }
    },
    [applyAccountJobState, clearMissingJob]
  );
  useEffect(() => {
    pollJobRef.current = (accID: string, jobID: string) => {
      void pollJob(accID, jobID);
    };
  }, [pollJob]);
  const waitForJobFinish = useCallback((jobID: string) => {
    return new Promise<void>((resolve) => {
      const existing = Object.values(jobsByAccRef.current).find((j) => j.id === jobID);
      if (!existing || !isJobActive(existing)) {
        resolve();
        return;
      }
      if (!pollWaitersRef.current[jobID]) {
        pollWaitersRef.current[jobID] = [];
      }
      pollWaitersRef.current[jobID].push(resolve);
    });
  }, []);
  useEffect(() => {
    if (typeof window === "undefined" || restoredOnceRef.current) return;
    restoredOnceRef.current = true;
    const raw = window.localStorage.getItem(jobStorageKey);
    if (!raw) return;
    let entries: StoredJobEntry[] = [];
    try {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) {
        entries = parsed.filter((x) => x && typeof x.jobID === "string");
      }
    } catch {
      entries = [{ accountID: "", jobID: raw }];
    }
    if (entries.length === 0) return;
    let cancelled = false;
    (async () => {
      const restoredJobs: GroupFriendJobResponse[] = [];
      for (const entry of entries) {
        try {
          const restored = await groupTabAPI.getGroupFriendJob(entry.jobID);
          if (cancelled || !mountedRef.current) return;
          restoredJobs.push(restored);
        } catch (err) {
          const parsed = extractDetailedError(err, "");
          if (parsed.status === 404 && entries.length === 1) {
            window.localStorage.removeItem(jobStorageKey);
          }
        }
      }
      if (cancelled || !mountedRef.current || restoredJobs.length === 0) return;
      const accIDs = Array.from(new Set(restoredJobs.map((j) => j.accountID)));
      setSelectedAccs(accIDs);
      setEditingAccIDRaw(accIDs[0] || "");
      const combinedRows: GroupFriendMemberRow[] = [];
      const nextJobsMap: Record<string, GroupFriendJobResponse> = {};
      restoredJobs.forEach((rj) => {
        nextJobsMap[rj.accountID] = rj;
        const accName = getAccountLabel(rj.accountID);
        (rj.results || []).forEach((m) => {
          combinedRows.push({
            ...m,
            accountID: rj.accountID,
            accountName: accName,
            rowKey: makeRowKey(rj.accountID, m.key, m.groupName),
          });
        });
      });
      jobsByAccRef.current = nextJobsMap;
      setJobsByAcc(nextJobsMap);
      saveActiveJobsToStorage(nextJobsMap);
      setMembers(combinedRows);
      setHasScanResult(true);
      restoredJobs.forEach((rj) => {
        if (isJobActive(rj)) {
          void pollJob(rj.accountID, rj.id);
        }
      });
    })();
    return () => {
      cancelled = true;
    };
  }, [getAccountLabel, pollJob, saveActiveJobsToStorage]);
  const handleAccountChange = (ids: string[]) => {
    setSelectedAccs(ids);
    if (!ids.includes(editingAccIDRaw)) {
      setEditingAccIDRaw(ids[0] || "");
    }
  };
  const groupNamesText = groupNamesByAcc[editingAccID] || "";
  const availableGroups = availableGroupsByAcc[editingAccID] || [];
  const groupsPickerOpen = Boolean(groupsPickerOpenByAcc[editingAccID]);
  const targetGroups = useMemo(() => parseGroupNames(groupNamesText), [groupNamesText]);
  const selectedGroupSet = useMemo(() => new Set(targetGroups), [targetGroups]);
  const groupCountByAcc = useMemo(() => {
    const map: Record<string, number> = {};
    effectiveAccs.forEach((accID) => {
      map[accID] = parseGroupNames(groupNamesByAcc[accID] || "").length;
    });
    return map;
  }, [effectiveAccs, groupNamesByAcc]);
  const totalConfiguredGroups = useMemo(
    () => Object.values(groupCountByAcc).reduce((sum, n) => sum + n, 0),
    [groupCountByAcc]
  );
  const configuredAccountsCount = useMemo(
    () => effectiveAccs.filter((id) => (groupCountByAcc[id] || 0) > 0).length,
    [effectiveAccs, groupCountByAcc]
  );
  const loadJoinedGroupsForAccount = async (accID: string, showToast = true) => {
    setFetchingGroupsAccs((prev) => ({ ...prev, [accID]: true }));
    try {
      const deduped = await groupTabAPI.fetchJoinedGroupItems(accID);
      setAvailableGroupsByAcc((prev) => ({ ...prev, [accID]: deduped }));
      setGroupsPickerOpenByAcc((prev) => ({ ...prev, [accID]: deduped.length > 0 }));
      if (showToast) {
        setNotice({
          text: deduped.length
            ? `[${getAccountLabel(accID)}] Tìm Thấy ${deduped.length} Nhóm. Tích Chọn Nhóm Cần Quét Hoặc Nhập Tên Bên Dưới.`
            : `[${getAccountLabel(accID)}] Chưa Đọc Được Nhóm. Bạn Có Thể Nhập Tên Nhóm Chính Xác, Mỗi Dòng 1 Tên.`,
          isError: false,
        });
      }
      return { ok: true, count: deduped.length };
    } catch (err) {
      const parsed = extractDetailedError(err, "Ko Thể Lấy Danh Sách Nhóm.");
      if (showToast) {
        setNotice({ text: `[${getAccountLabel(accID)}] ${parsed.message}`, isError: true });
        toast.error(`[${getAccountLabel(accID)}] ${parsed.message}`);
      }
      return { ok: false, error: parsed.message };
    } finally {
      setFetchingGroupsAccs((prev) => ({ ...prev, [accID]: false }));
    }
  };
  const handleLoadJoinedGroups = async () => {
    if (!editingAccID) {
      toast.warning("Vui Lòng Chọn Tài Khoản Zalo.");
      return;
    }
    setNotice({
      text: `Đang Lấy Danh Sách Nhóm Đã Tham Gia Cho ${getAccountLabel(editingAccID)}…`,
      isError: false,
    });
    setFetchingSingleAccID(editingAccID);
    try {
      await loadJoinedGroupsForAccount(editingAccID, true);
    } finally {
      setFetchingSingleAccID(null);
    }
  };
  const handleLoadJoinedGroupsAll = async () => {
    if (effectiveAccs.length === 0) {
      toast.warning("Vui Lòng Chọn Ít Nhất 1 Tài Khoản Zalo.");
      return;
    }
    setNotice({
      text: `Đang Lấy Danh Sách Nhóm Cho ${effectiveAccs.length} Tài Khoản…`,
      isError: false,
    });
    setFetchingAllGroups(true);
    try {
      let totalFound = 0;
      const failedAccs: string[] = [];
      await runWithConcurrency(effectiveAccs, Math.min(3, effectiveAccs.length), async (accID) => {
        const res = await loadJoinedGroupsForAccount(accID, false);
        if (res.ok) totalFound += res.count || 0;
        else failedAccs.push(`${getAccountLabel(accID)}: ${res.error}`);
      });
      setNotice({
        text:
          failedAccs.length > 0
            ? `Đã Lấy Tổng ${totalFound} Nhóm. Một Số Tài Khoản Lỗi:\n${failedAccs.join("\n")}`
            : `Đã Lấy Tổng ${totalFound} Nhóm Cho ${effectiveAccs.length} Tài Khoản. Chọn Từng Nick Ở Trên Để Tích Nhóm Riêng.`,
        isError: failedAccs.length > 0,
      });
    } finally {
      setFetchingAllGroups(false);
    }
  };
  const setAccountGroupNamesText = (accID: string, nextText: string) => {
    setGroupNamesByAcc((prev) => ({ ...prev, [accID]: nextText }));
    invalidateAccountScan(accID);
  };
  const handleToggleAvailableGroup = (name: string, checked: boolean) => {
    if (!editingAccID) return;
    const next = new Set(targetGroups);
    if (checked) next.add(name);
    else next.delete(name);
    setAccountGroupNamesText(editingAccID, Array.from(next).join("\n"));
  };
  const handleSelectFilteredGroups = (filteredNames: string[], checked: boolean) => {
    if (!editingAccID) return;
    const next = new Set(targetGroups);
    filteredNames.forEach((name) => {
      if (checked) next.add(name);
      else next.delete(name);
    });
    setAccountGroupNamesText(editingAccID, Array.from(next).join("\n"));
  };
  const handleImportTxt = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file || !editingAccID) return;
    if (file.size > 1024 * 1024) {
      setNotice({ text: "File Nhóm Tối Đa 1 MB.", isError: true });
      toast.warning("File Nhóm Tối Đa 1 MB.");
      return;
    }
    try {
      const text = (await file.text()).replace(/^\uFEFF/, "");
      const imported = text
        .split(/\r?\n/)
        .map((s) => s.trim())
        .filter(Boolean);
      const merged = Array.from(new Set([...targetGroups, ...imported]));
      setAccountGroupNamesText(editingAccID, merged.join("\n"));
      setNotice({
        text: `[${getAccountLabel(editingAccID)}] Đã Nhập ${merged.length} Tên Nhóm. Mỗi Dòng Được Dùng Như 1 Tên Nhóm Chính Xác.`,
        isError: false,
      });
    } catch (err) {
      const parsed = extractDetailedError(err, "Ko Đọc Được File.");
      setNotice({ text: parsed.message, isError: true });
    }
  };
  const handleScan = async () => {
    if (effectiveAccs.length === 0) {
      const msg = "Vui Lòng Chọn Ít Nhất 1 Tài Khoản Zalo.";
      setNotice({ text: msg, isError: true });
      toast.warning(msg);
      return;
    }
    const selectedWithGroups = effectiveAccs.map((accID) => ({
      accID,
      accName: getAccountLabel(accID),
      groups: parseGroupNames(groupNamesByAcc[accID] || ""),
    }));
    const accountsToScan = selectedWithGroups.filter((item) => item.groups.length > 0);
    if (accountsToScan.length === 0) {
      const msg = "Vui Lòng Chọn Ít Nhất 1 Nhóm Mục Tiêu Cho Tài Khoản Đã Chọn.";
      setNotice({ text: msg, isError: true });
      toast.warning(msg);
      return;
    }
    const skippedAccounts = selectedWithGroups.filter((item) => item.groups.length === 0);
    if (skippedAccounts.length > 0) {
      onAddLog({
        timestamp: new Date().toLocaleTimeString(),
        level: "info",
        message: `Bỏ Qua Tài Khoản Chưa Chọn Nhóm: ${skippedAccounts.map((s) => s.accName).join(", ")}.`,
      });
    }
    const overLimit = accountsToScan.find((item) => item.groups.length > 100);
    if (overLimit) {
      const msg = `[${overLimit.accName}] Mỗi Lần Quét Tối Đa 100 Nhóm.`;
      setNotice({ text: msg, isError: true });
      toast.warning(msg);
      return;
    }
    invalidateScan();
    jobsByAccRef.current = {};
    setJobsByAcc({});
    saveActiveJobsToStorage({});
    setScanning(true);
    const modeLabel =
      resolvedConcurrency === 1
        ? "Tuần Tự"
        : `Song Song (${resolvedConcurrency} Luồng)`;
    setNotice({
      text: `Đang Quét ${totalConfiguredGroups} Nhóm Trên ${accountsToScan.length} Tài Khoản (${modeLabel}). Tiến Trình Chi Tiết Hiển Thị Ở Nhật Ký Hoạt Động.`,
      isError: false,
    });
    onAddLog({
      timestamp: new Date().toLocaleTimeString(),
      level: "info",
      message: `Bắt Đầu Quét Thành Viên Cho ${accountsToScan.length} Tài Khoản (${modeLabel}, Chế Độ: ${scanMode}, Chạy Nền: ${headless})...`,
    });
    const nextScansByAcc: Record<string, string> = {};
    const combinedMembers: GroupFriendMemberRow[] = [];
    const errorLines: string[] = [];
    let totalCount = 0;
    try {
      await runWithConcurrency(accountsToScan, resolvedConcurrency, async ({ accID, accName, groups }) => {
        try {
          const data = await groupTabAPI.scanGroupFriends({
            accountID: accID,
            groupNames: groups,
            scanMode: scanMode,
            headless,
          });
          nextScansByAcc[accID] = data.scanID;
          totalCount += data.count || 0;
          const scanned = data.members || [];
          const newRows: GroupFriendMemberRow[] = scanned.map((m) => ({
            ...m,
            accountID: accID,
            accountName: accName,
            rowKey: makeRowKey(accID, m.key, m.groupName),
          }));
          combinedMembers.push(...newRows);
          setScansByAcc((prev) => ({ ...prev, [accID]: data.scanID }));
          if (newRows.length > 0) {
            setMembers((prev) => [...prev, ...newRows]);
            setSelectedRowKeys((prev) => {
              const next = new Set(prev);
              newRows.filter(canSelectGroupMember).forEach((m) => next.add(m.rowKey));
              return next;
            });
          }
          setHasScanResult(true);
          (data.errors || []).forEach((e) => {
            errorLines.push(`[${accName}] ${e.groupName}: ${e.message}`);
          });
        } catch (err) {
          const parsed = extractDetailedError(err, "Ko Thể Quét Thành Viên Nhóm.");
          errorLines.push(`[${accName}] ${parsed.message}`);
        }
      });
      setScansByAcc(nextScansByAcc);
      setMembers(combinedMembers);
      setHasScanResult(combinedMembers.length > 0 || Object.keys(nextScansByAcc).length > 0);
      setSelectedRowKeys(
        new Set(combinedMembers.filter(canSelectGroupMember).map((m) => m.rowKey))
      );
      setNotice({
        text: `Đã Quét ${totalCount} Lượt Thành Viên Từ ${Object.keys(nextScansByAcc).length}/${accountsToScan.length} Tài Khoản.${errorLines.length ? `\n${errorLines.join("\n")}` : ""}`,
        isError: errorLines.length > 0,
      });
      if (Object.keys(nextScansByAcc).length === 0 && errorLines.length > 0) {
        toast.error(errorLines[0]);
      }
    } finally {
      setScanning(false);
    }
  };
  const visibleMembers = useMemo(() => {
    const q = memberSearch.trim().toLocaleLowerCase("vi");
    if (!q) return members;
    return members.filter((m) =>
      `${m.name || ""} ${m.groupName || ""} ${m.accountName || ""}`
        .toLocaleLowerCase("vi")
        .includes(q)
    );
  }, [members, memberSearch]);
  const resultByRowKey = useMemo(() => {
    const map = new Map<string, GroupFriendMember>();
    Object.values(jobsByAcc).forEach((j) => {
      (j.results || []).forEach((m) => {
        map.set(makeRowKey(j.accountID, m.key, m.groupName), m);
      });
    });
    return map;
  }, [jobsByAcc]);
  const handleSelectVisible = (select: boolean) => {
    if (busy) return;
    setSelectedRowKeys((prev) => {
      const next = new Set(prev);
      visibleMembers.forEach((m) => {
        if (select && canSelectGroupMember(m)) next.add(m.rowKey);
        else if (!select) next.delete(m.rowKey);
      });
      return next;
    });
  };
  const handleToggleMember = (rowKey: string, checked: boolean) => {
    if (busy) return;
    setSelectedRowKeys((prev) => {
      const next = new Set(prev);
      if (checked) next.add(rowKey);
      else next.delete(rowKey);
      return next;
    });
  };
  const sampleMemberName = useMemo(() => {
    const firstSelected = members.find((m) => selectedRowKeys.has(m.rowKey));
    return firstSelected?.name || "Nguyễn Văn An";
  }, [members, selectedRowKeys]);
  const greetingPreview = useMemo(
    () => buildGreetingPreview(greeting, sampleMemberName),
    [greeting, sampleMemberName]
  );
  const handleStartJob = async () => {
    if (busy) return;
    if (!hasAnyScan || selectedRowKeys.size === 0) {
      const msg = "Quét Nhóm & Chọn Ít Nhất 1 Thành Viên Để Gửi Lời Mời.";
      setNotice({ text: msg, isError: true });
      toast.warning(msg);
      return;
    }
    const nums = [maxCount, hourlyLimit, dailyLimit, delayMin, delayMax];
    if (nums.some((n) => !Number.isInteger(n) || n < 1) || delayMin < 3 || delayMax < delayMin) {
      const msg =
        "Giới Hạn Phải Là Số Nguyên Dương. Thời Gian Nghỉ Ít Nhất 3 Giây, Tối Đa Phải ≥ Tối Thiểu.";
      setNotice({ text: msg, isError: true });
      toast.warning(msg);
      return;
    }
    if (greetingPreview.charCount > 150) {
      const msg = "Lời Mời Kết Bạn Ko Được Vượt Quá 150 Ký Tự.";
      setNotice({ text: msg, isError: true });
      toast.warning(msg);
      return;
    }
    const keysByAcc = new Map<string, string[]>();
    members.forEach((m) => {
      if (!selectedRowKeys.has(m.rowKey)) return;
      if (!scansByAcc[m.accountID]) return;
      const list = keysByAcc.get(m.accountID) || [];
      list.push(m.key);
      keysByAcc.set(m.accountID, list);
    });
    const runQueue = effectiveAccs.filter((accID) => (keysByAcc.get(accID)?.length || 0) > 0);
    if (runQueue.length === 0) {
      const msg = "Ko Có Thành Viên Hợp Lệ Nào Thuộc Các Tài Khoản Đang Chọn.";
      setNotice({ text: msg, isError: true });
      toast.warning(msg);
      return;
    }
    batchStopRef.current = false;
    setStarting(true);
    jobsByAccRef.current = {};
    setJobsByAcc({});
    queuedAccIDsRef.current = runQueue;
    setQueuedAccIDs(runQueue);
    const modeLabel =
      resolvedConcurrency === 1
        ? "Tuần Tự"
        : `Song Song (${Math.min(resolvedConcurrency, runQueue.length)} Luồng)`;
    setNotice({
      text: `Đã Bắt Đầu Gửi Lời Mời Cho ${runQueue.length} Tài Khoản (${modeLabel}). Tiến Độ Đang Hiển Thị Ở Nhật Ký Realtime.`,
      isError: false,
    });
    onSwitchToTerminal();
    try {
      const concurrency = resolvedConcurrency;
      const startErrors: string[] = [];
      await runWithConcurrency(runQueue, concurrency, async (accID) => {
        if (batchStopRef.current || !mountedRef.current) {
          queuedAccIDsRef.current = queuedAccIDsRef.current.filter((id) => id !== accID);
          setQueuedAccIDs(queuedAccIDsRef.current);
          return;
        }
        const scanID = scansByAcc[accID];
        const memberKeys = keysByAcc.get(accID) || [];
        try {
          const started = await groupTabAPI.startGroupFriends({
            accountID: accID,
            scanID: scanID,
            memberKeys: memberKeys,
            message: greeting,
            maxCount: maxCount,
            hourlyLimit: hourlyLimit,
            dailyLimit: dailyLimit,
            delayMin: delayMin,
            delayMax: delayMax,
            headless,
          });
          queuedAccIDsRef.current = queuedAccIDsRef.current.filter((id) => id !== accID);
          setQueuedAccIDs(queuedAccIDsRef.current);
          applyAccountJobState(started);
          void pollJob(accID, started.id);
          await waitForJobFinish(started.id);
        } catch (err) {
          queuedAccIDsRef.current = queuedAccIDsRef.current.filter((id) => id !== accID);
          setQueuedAccIDs(queuedAccIDsRef.current);
          const parsed = extractDetailedError(err, "Ko Thể Bắt Đầu Gửi Lời Mời.");
          startErrors.push(`[${getAccountLabel(accID)}] ${parsed.message}`);
        }
      });
      if (startErrors.length > 0 && mountedRef.current) {
        setNotice({ text: startErrors.join("\n"), isError: true });
        toast.error(startErrors[0]);
      }
    } finally {
      queuedAccIDsRef.current = [];
      setQueuedAccIDs([]);
      setStarting(false);
    }
  };
  const handleStopJob = useCallback(async () => {
    batchStopRef.current = true;
    queuedAccIDsRef.current = [];
    setQueuedAccIDs([]);
    const activeJobs = Object.values(jobsByAccRef.current).filter((j) => isJobActive(j));
    if (activeJobs.length === 0) return;
    setStoppingReq(true);
    try {
      await Promise.allSettled(
        activeJobs.map(async (activeJob) => {
          try {
            const updated = await groupTabAPI.stopGroupFriendJob(activeJob.id);
            applyAccountJobState(updated);
          } catch (err) {
            const parsed = extractDetailedError(err, "Ko Thể Dừng Tiến Trình.");
            if (parsed.status === 404) {
              clearMissingJob(activeJob.accountID, activeJob.id);
            } else {
              setNotice({ text: `[${getAccountLabel(activeJob.accountID)}] ${parsed.message}`, isError: true });
              toast.error(parsed.message);
            }
          }
        })
      );
    } finally {
      setStoppingReq(false);
    }
  }, [applyAccountJobState, clearMissingJob, getAccountLabel]);
  useEffect(() => {
    stopJobRef.current = () => {
      void handleStopJob();
    };
  }, [handleStopJob]);
  const aggregatedJob = useMemo<GroupFriendJobResponse | null>(() => {
    const allJobs = Object.values(jobsByAcc);
    if (allJobs.length === 0 && queuedAccIDs.length === 0) return null;
    const total = allJobs.reduce((s, j) => s + (j.total || 0), 0);
    const processed = allJobs.reduce((s, j) => s + (j.processed || 0), 0);
    const sent = allJobs.reduce((s, j) => s + (j.sent || 0), 0);
    const skipped = allJobs.reduce((s, j) => s + (j.skipped || 0), 0);
    const failed = allJobs.reduce((s, j) => s + (j.failed || 0), 0);
    const unconfirmed = allJobs.reduce((s, j) => s + (j.unconfirmed || 0), 0);
    const activeJobs = allJobs.filter((j) => isJobActive(j));
    const hasRunning = queuedAccIDs.length > 0 || activeJobs.some((j) => normStatus(j.status) === "running");
    const hasStopping = activeJobs.some((j) => normStatus(j.status) === "stopping");
    let status = "completed";
    if (hasRunning) status = "running";
    else if (hasStopping) status = "stopping";
    else if (allJobs.length > 0 && allJobs.every((j) => normStatus(j.status) === "failed")) status = "failed";
    else if (allJobs.some((j) => ["failed", "completedWithErrors"].includes(normStatus(j.status))))
      status = "completedWithErrors";
    else if (allJobs.some((j) => normStatus(j.status) === "stopped")) status = "stopped";
    else if (allJobs.some((j) => normStatus(j.status) === "limitReached")) status = "limitReached";
    const totalAccs = allJobs.length + queuedAccIDs.length;
    const message =
      hasRunning || hasStopping
        ? allJobs.length === 1 && queuedAccIDs.length === 0
          ? allJobs[0].message
          : `Đang Chạy ${activeJobs.length}/${totalAccs} Tài Khoản · Đã Xử Lý ${processed}/${total}`
        : allJobs.length === 1
          ? allJobs[0].message
          : `Hoàn Tất ${allJobs.length} Tài Khoản: Đã Gửi ${sent}; Bỏ Qua ${skipped}; Lỗi ${failed}; Chưa Xác Nhận ${unconfirmed}.`;
    return {
      id: allJobs[0]?.id || "batch",
      accountID: allJobs[0]?.accountID || "",
      status,
      total,
      processed,
      sent,
      skipped,
      failed,
      unconfirmed,
      message,
      results: allJobs.flatMap((j) => j.results || []),
    };
  }, [jobsByAcc, queuedAccIDs]);
  useEffect(() => {
    onJobChange?.(aggregatedJob, () => stopJobRef.current());
  }, [aggregatedJob, onJobChange]);
  const handleCopyMembers = async () => {
    if (!members.length) {
      toast.warning("Chưa Có Dữ Liệu Thành Viên Nào");
      return;
    }
    try {
      const text = members
        .map((m) =>
          [
            m.accountName,
            m.name,
            m.groupName || "",
            m.role || "Thành Viên",
            m.source || "",
            resultByRowKey.get(m.rowKey)?.detail || "",
          ].join("\t")
        )
        .join("\n");
      await navigator.clipboard.writeText(text);
      setNotice({ text: `Đã Sao Chép ${members.length} Dòng Thành Viên.`, isError: false });
      toast.success(`Đã Copy ${members.length} Thành Viên Vào Clipboard!`);
    } catch (err) {
      const parsed = extractDetailedError(err, "Ko Sao Chép Được.");
      setNotice({ text: `Ko Sao Chép Được: ${parsed.message}`, isError: true });
    }
  };
  const handleExportCsv = () => {
    if (!members.length) {
      toast.warning("Chưa Có Dữ Liệu Thành Viên Nào Để Xuất File");
      return;
    }
    const rows = [["Tài Khoản Zalo", "Tên Zalo", "ID Zalo", "Nhóm", "Vai Trò", "Nguồn Quét", "Trạng Thái", "Chi Tiết"]];
    members.forEach((m) => {
      const result = resultByRowKey.get(m.rowKey);
      rows.push([
        m.accountName,
        m.name,
        m.userID || "",
        m.groupName || "",
        m.role || "Thành Viên",
        m.source || "Danh Sách TV",
        result ? getStatusLabel(result.status) : "",
        result?.detail || "",
      ]);
    });
    const csv = `\uFEFF${rows.map((row) => row.map(escapeCsvCell).join(",")).join("\r\n")}`;
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8;" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `thanhVienNhom${Date.now()}.csv`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  const jobStatusNorm = normStatus(aggregatedJob?.status);
  return (
    <div className="space-y-6">
      <TabBanner
        accent="primary"
        icon={<UsersRound className="w-5 h-5" />}
        title="Quét & Kết Bạn Thành Viên Nhóm"
        description="Chọn Nhóm → Quét Thành Viên → Chọn Người Nhận → Gửi Lời Mời Có Kiểm Soát Hạn Mức Giờ/Ngày, Chống Gửi Trùng & Theo Dõi Tiến Trình Trực Tiếp"
      />
      {notice && (
        <div
          role="status"
          aria-live="polite"
          className={`rounded-xl border px-4 py-3 text-xs whitespace-pre-line ${notice.isError
            ? "border-destructive/40 bg-destructive-soft text-destructive-soft-foreground"
            : "border-primary/30 bg-primary-soft text-foreground"
            }`}
        >
          {notice.text}
        </div>
      )}
      <div className="flex flex-col gap-6 items-stretch">
        <div className="min-w-0 glassPanel p-6 rounded-2xl space-y-4">
          <SectionHeader step={1} title="Chọn Nick & Dữ Liệu Nhóm" />
          <fieldset disabled={busy} className="min-w-0 w-full space-y-4 disabled:opacity-70">
            <div>
              <label className="block text-xs font-semibold text-foreground mb-1.5">
                Tài Khoản Zalo Thực Hiện · Chọn 1 Hoặc Nhiều Tài Khoản ({effectiveAccs.length} Đã Chọn)
              </label>
              <AccountSelector
                accounts={accounts}
                selectedIDs={effectiveAccs}
                onChange={handleAccountChange}
              />
            </div>
            {effectiveAccs.length > 1 && (
              <div className="space-y-2 p-3 rounded-xl bg-muted/40 border border-border">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="font-semibold text-foreground">
                    Chọn Nhóm Riêng Cho Từng Tài Khoản
                  </span>
                  <span className="text-[11px] text-muted-foreground">
                    {configuredAccountsCount}/{effectiveAccs.length} Nick Có Nhóm · Tổng {totalConfiguredGroups} Nhóm
                  </span>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {effectiveAccs.map((accID) => {
                    const isEditing = accID === editingAccID;
                    const count = groupCountByAcc[accID] || 0;
                    const isLoadingAcc = Boolean(fetchingGroupsAccs[accID]);
                    return (
                      <button
                        key={accID}
                        type="button"
                        onClick={() => setEditingAccIDRaw(accID)}
                        className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium border transition ${isEditing
                          ? "border-primary bg-primary-soft text-foreground shadow-sm"
                          : "border-border bg-card text-muted-foreground hover:text-foreground hover:bg-muted-hover"
                          }`}
                      >
                        {isLoadingAcc && <Loader2 className="w-3 h-3 animate-spin" />}
                        <span className="max-w-[140px] truncate">{getAccountLabel(accID)}</span>
                        <span
                          className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${count > 0
                            ? "bg-primary-soft text-primary-soft-foreground  "
                            : "bg-muted text-muted-foreground"
                            }`}
                        >
                          {count} Nhóm
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}
            <div className="flex flex-wrap items-center gap-2.5 text-xs">
              <Button
                type="button"
                variant="ghost"
                disabled={busy || !editingAccID}
                onClick={handleLoadJoinedGroups}
                className="h-9 px-3 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold"
              >
                {fetchingSingleAccID === editingAccID ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin mr-1.5" />
                ) : (
                  <ListChecks className="w-3.5 h-3.5 mr-1.5" />
                )}
                {effectiveAccs.length > 1
                  ? `Lấy Nhóm (${getAccountLabel(editingAccID)})`
                  : "Lấy Nhóm Đã Tham Gia"}
              </Button>
              {effectiveAccs.length > 1 && (
                <Button
                  type="button"
                  variant="ghost"
                  disabled={busy}
                  onClick={handleLoadJoinedGroupsAll}
                  className="h-9 px-3 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold"
                >
                  {fetchingAllGroups ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin mr-1.5" />
                  ) : (
                    <Layers className="w-3.5 h-3.5 mr-1.5" />
                  )}
                  Lấy Nhóm Tất Cả Nick
                </Button>
              )}
              <label className="inline-flex items-center gap-1.5 h-9 px-3 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold cursor-pointer transition">
                <FileUp className="w-3.5 h-3.5" />
                <span>Nhập File .TXT</span>
                <input
                  type="file"
                  accept=".txt,text/plain"
                  onChange={handleImportTxt}
                  disabled={busy || !editingAccID}
                  className="hidden"
                />
              </label>
            </div>
            {fetchingGroupsAccs[editingAccID] && availableGroups.length === 0 ? (
              <div className="max-h-40 rounded-xl bg-muted border border-border">
                <ListItemsSkeleton rows={4} compact />
              </div>
            ) : (
              groupsPickerOpen &&
              availableGroups.length > 0 && (
                <GroupPicker
                  groups={availableGroups}
                  selectedNames={selectedGroupSet}
                  disabled={busy}
                  onToggle={handleToggleAvailableGroup}
                  onSelectFiltered={handleSelectFilteredGroups}
                />
              )
            )}
            <div>
              <label className="block text-xs font-semibold text-foreground mb-1.5">
                Nhóm Mục Tiêu{" "}
                {effectiveAccs.length > 1 && editingAccID ? `(${getAccountLabel(editingAccID)}) ` : ""}
                <span className="font-normal text-muted-foreground">
                  · Mỗi Dòng 1 Tên Nhóm Chính Xác · {targetGroups.length} Nhóm
                </span>
              </label>
              <textarea
                rows={4}
                value={groupNamesText}
                disabled={busy || !editingAccID}
                onChange={(e) => {
                  if (editingAccID) {
                    setAccountGroupNamesText(editingAccID, e.target.value);
                  }
                }}
                placeholder={"Hội Cư Dân\nCộng Đồng Kinh Doanh"}
                className="w-full px-3.5 py-2.5 rounded-xl bg-card border border-border text-foreground text-xs focus:outline-none focus:border-primary"
              />
            </div>
            {effectiveAccs.length > 1 && (
              <div className="p-3 rounded-xl bg-background border border-border space-y-1.5">
                <label className="block text-xs font-semibold text-foreground">
                  Chế Độ Chạy Nhiều Tài Khoản (Tuần Tự / Song Song)
                </label>
                <ThreadCountSelect
                  value={threadCount}
                  onChange={setThreadCount}
                  maxThreads={effectiveAccs.length}
                  allLabel="Song Song Tất Cả Tài Khoản"
                />
                <p className="text-[11px] text-muted-foreground">
                  {resolvedConcurrency === 1
                    ? "Chạy Tuần Tự Từng Tài Khoản Một, Giảm Tải CPU/RAM."
                    : `Chạy Song Song Tối Đa ${resolvedConcurrency} Tài Khoản Cùng Lúc.`}
                </p>
              </div>
            )}
            <div>
              <label className="block text-xs font-semibold text-foreground mb-1.5">
                Nguồn Quét Thành Viên
              </label>
              <Select
                value={scanMode}
                onValueChange={(v) => {
                  setScanMode((v as GroupFriendScanMode) || "sidebarOnly");
                  invalidateScan();
                }}
              >
                <SelectTrigger className="w-full h-10 px-4 rounded-xl bg-card border border-border text-foreground text-xs">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="sidebarOnly">
                    Danh Sách Thành Viên Được Phép Xem
                  </SelectItem>
                  <SelectItem value="auto">
                    Danh Sách Thành Viên + Lịch Sử Chat Khi Cần
                  </SelectItem>
                  <SelectItem value="hiddenDeep">
                    Lịch Sử Chat &amp; Gợi Ý Nhắc Tên @Tag
                  </SelectItem>
                </SelectContent>
              </Select>
              <p className="text-[11px] text-muted-foreground mt-1.5">
                Tự Chọn Người Đã Đối Chiếu Được Hồ Sơ Từ Danh Sách Nhóm Hoặc Người Gửi Trong Chat · Dữ Liệu Chat Ko Đại Diện Toàn Bộ Nhóm
              </p>
            </div>
            <div className="flex items-center justify-between p-3 rounded-xl bg-background border border-border">
              <label className="flex items-center space-x-2.5 text-xs text-foreground font-medium cursor-pointer select-none">
                <input
                  type="checkbox"
                  checked={headless}
                  onChange={(e) => setHeadless(e.target.checked)}
                  className="rounded bg-muted border-border text-primary focus:ring-0"
                />
                <span>Chạy Nền, Ẩn Cửa Sổ Zalo Web</span>
              </label>
              <span className="text-[11px] text-success-soft-foreground font-bold bg-success-soft px-2 py-0.5 rounded border border-success/30">
                Khuyên Dùng
              </span>
            </div>
            <Button
              variant="ghost"
              type="button"
              disabled={busy}
              onClick={handleScan}
              className="h-auto w-full py-3 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-bold text-xs uppercase tracking-wider transition flex items-center justify-center space-x-2 disabled:opacity-60"
            >
              {scanning ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Scan className="w-4 h-4" />
              )}
              <span>
                {scanning
                  ? "Đang Quét Dữ Liệu..."
                  : effectiveAccs.length > 1
                    ? `Quét Thành Viên (${effectiveAccs.length} Tài Khoản · ${totalConfiguredGroups} Nhóm)`
                    : "Quét Thành Viên Các Nhóm"}
              </span>
            </Button>
          </fieldset>
        </div>
        <div className="min-w-0 glassPanel p-6 rounded-2xl space-y-4">
          <SectionHeader step={2} title="Cấu Hình Lời Mời Kết Bạn" />
          <fieldset disabled={busy} className="min-w-0 w-full space-y-4 disabled:opacity-70">
            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="text-xs font-semibold text-foreground">
                  Lời Mời Kết Bạn · Hỗ Trợ Spintax &amp; {"{name}"}
                </label>
                <span
                  className={`text-[11px] font-medium ${greetingPreview.charCount > 150 ? "text-destructive" : "text-muted-foreground"
                    }`}
                >
                  {greetingPreview.charCount}/150 Ký Tự
                </span>
              </div>
              <textarea
                rows={3}
                value={greeting}
                onChange={(e) => setGreeting(e.target.value)}
                placeholder="{Chào|Hi} {name}, Mình Cùng Sinh Hoạt Trong Nhóm Zalo, Kết Bạn Giao Lưu Nhé!"
                className="w-full px-3.5 py-2.5 rounded-xl bg-card border border-border text-foreground text-xs focus:outline-none focus:border-primary"
              />
              <div className="mt-1.5 p-2.5 rounded-xl bg-muted border border-border text-[11px] text-muted-foreground whitespace-pre-line">
                {greeting
                  ? `${greetingPreview.text}\n${greetingPreview.personalizedCount}/150 Ký Tự Sau Cá Nhân Hóa · 1 Phương Án Xem Trước`
                  : greetingPreview.text}
              </div>
            </div>
            <div className="flex flex-col gap-3">
              <div>
                <label className="block text-[11px] font-semibold text-muted-foreground mb-1">
                  Tối Đa / Lượt
                </label>
                <input
                  type="number"
                  min={1}
                  max={1000}
                  value={maxCount}
                  onChange={(e) => setMaxCount(Number(e.target.value))}
                  className="w-full px-3 py-2 rounded-xl bg-card border border-border text-foreground text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-muted-foreground mb-1">
                  Tối Đa / Giờ
                </label>
                <input
                  type="number"
                  min={1}
                  max={1000}
                  value={hourlyLimit}
                  onChange={(e) => setHourlyLimit(Number(e.target.value))}
                  className="w-full px-3 py-2 rounded-xl bg-card border border-border text-foreground text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-muted-foreground mb-1">
                  Tối Đa / Ngày
                </label>
                <input
                  type="number"
                  min={1}
                  max={5000}
                  value={dailyLimit}
                  onChange={(e) => setDailyLimit(Number(e.target.value))}
                  className="w-full px-3 py-2 rounded-xl bg-card border border-border text-foreground text-xs"
                />
              </div>
            </div>
            <div className="flex flex-col gap-3">
              <div>
                <label className="block text-[11px] font-semibold text-muted-foreground mb-1">
                  Nghỉ Tối Thiểu · Giây
                </label>
                <input
                  type="number"
                  min={3}
                  value={delayMin}
                  onChange={(e) => setDelayMin(Number(e.target.value))}
                  className="w-full px-3 py-2 rounded-xl bg-card border border-border text-foreground text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-muted-foreground mb-1">
                  Nghỉ Tối Đa · Giây
                </label>
                <input
                  type="number"
                  min={3}
                  value={delayMax}
                  onChange={(e) => setDelayMax(Number(e.target.value))}
                  className="w-full px-3 py-2 rounded-xl bg-card border border-border text-foreground text-xs"
                />
              </div>
            </div>
            <div className="p-3 rounded-xl bg-background border border-border space-y-1 text-[11px] text-muted-foreground">
              <p className="font-medium text-foreground">
                {quotaData && editingAccID
                  ? `Hạn Mức (${getAccountLabel(editingAccID)}): Đã Gửi / Chờ Xác Nhận ${quotaData.hour} Trong 60 Phút · ${quotaData.day} Hôm Nay · Giờ Việt Nam`
                  : "Hạn Mức Tính Riêng Từng Tài Khoản · Theo 60 Phút Gần Nhất & Ngày Việt Nam"}
              </p>
              <p>
                Bỏ Qua Chính Bạn &amp; Lời Mời Đang Chờ · Người Đã Xử Lý Được Chọn Lại Khi Kiểm Tra Hồ Sơ Mới Xác Nhận Có Thể Kết Bạn · Lịch Sử &amp; Hạn Mức Giờ/Ngày Vẫn Được Giữ
              </p>
            </div>
          </fieldset>
          <div className="flex gap-3">
            <Button
              variant="ghost"
              type="button"
              disabled={busy || !hasAnyScan || selectedRowKeys.size === 0}
              onClick={handleStartJob}
              className="h-auto flex-1 py-3 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-bold text-xs uppercase tracking-wider transition flex items-center justify-center space-x-2 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <UserPlus className="w-4 h-4" />
              <span>Gửi Lời Mời Cho Thành Viên Đã Chọn · {selectedRowKeys.size}</span>
            </Button>
            <Button
              variant="ghost"
              type="button"
              disabled={!jobActive || jobStatusNorm === "stopping" || stoppingReq}
              onClick={handleStopJob}
              className="h-auto px-5 py-3 !rounded-sm !bg-destructive-soft hover:!bg-destructive-soft-hover !text-destructive-soft-foreground    !border-0 text-xs font-bold disabled:opacity-40"
            >
              <Square className="w-3.5 h-3.5 mr-1.5" />
              Dừng
            </Button>
          </div>
        </div>
      </div>
      {(jobActive || Object.keys(jobsByAcc).length > 0) && (
        <div className="rounded-xl border border-primary/30 bg-primary-soft px-4 py-3 text-xs space-y-2">
          <div className="flex items-center justify-between gap-3">
            <span className="text-foreground font-medium">
              {jobActive
                ? `Tiến Trình Gửi Lời Mời Đang Chạy · ${aggregatedJob?.processed ?? 0}/${aggregatedJob?.total ?? 0}`
                : aggregatedJob?.message || "Đã Hoàn Tất Tiến Trình"}
            </span>
            <button
              type="button"
              onClick={onSwitchToTerminal}
              className="px-2.5 py-1 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-bold shrink-0"
            >
              Xem Tiến Độ Ở Nhật Ký Realtime →
            </button>
          </div>
          {(Object.keys(jobsByAcc).length > 1 || queuedAccIDs.length > 0) && (
            <div className="flex flex-wrap gap-2">
              {Object.values(jobsByAcc).map((j) => (
                <span
                  key={j.id}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-card border border-border text-[11px] text-foreground"
                >
                  <span className="font-semibold">{getAccountLabel(j.accountID)}:</span>
                  <span>
                    {getStatusLabel(j.status)} ({j.processed}/{j.total})
                  </span>
                </span>
              ))}
              {queuedAccIDs.map((accID) => (
                <span
                  key={`queued-${accID}`}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-muted border border-border text-[11px] text-muted-foreground"
                >
                  <span className="font-semibold">{getAccountLabel(accID)}:</span>
                  <span>Đang Chờ Lượt</span>
                </span>
              ))}
            </div>
          )}
        </div>
      )}
      {hasScanResult && (
        <div className="glassPanel p-5 rounded-2xl space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h4 className="text-sm font-bold text-foreground">Danh Sách Thành Viên</h4>
              <p className="text-xs text-muted-foreground mt-0.5">
                {members.length} Lượt Thành Viên · Đã Chọn {selectedRowKeys.size} Người · Đang Hiển Thị{" "}
                {visibleMembers.length}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <button
                type="button"
                disabled={busy}
                onClick={() => handleSelectVisible(true)}
                className="inline-flex items-center gap-1 px-2.5 py-1 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold disabled:opacity-50"
              >
                <CheckSquare className="w-3.5 h-3.5" />
                Chọn Tất Cả Đang Lọc
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => handleSelectVisible(false)}
                className="inline-flex items-center gap-1 px-2.5 py-1 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold disabled:opacity-50"
              >
                Bỏ Chọn Đang Lọc
              </button>
              <button
                type="button"
                onClick={handleExportCsv}
                className="inline-flex items-center gap-1 px-2.5 py-1 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold"
              >
                <Download className="w-3.5 h-3.5" />
                Xuất CSV
              </button>
              <button
                type="button"
                onClick={handleCopyMembers}
                className="inline-flex items-center gap-1 px-2.5 py-1 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold"
              >
                <Copy className="w-3.5 h-3.5" />
                Sao Chép
              </button>
            </div>
          </div>
          <div className="relative w-full md:w-80">
            <Search className="w-3.5 h-3.5 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="search"
              value={memberSearch}
              onChange={(e) => setMemberSearch(e.target.value)}
              placeholder="Tìm Theo Tên, Nhóm Hoặc Tài Khoản..."
              aria-label="Tìm Thành Viên"
              className="w-full pl-9 pr-3 py-2 rounded-xl bg-card border border-border text-xs text-foreground focus:outline-none focus:border-primary"
            />
          </div>
          <DataTable
            data={visibleMembers}
            batchSize={20}
            resetKey={memberSearch}
            totalLabel="Thành Viên"
            containerClassName="rounded-xl border border-border overflow-hidden"
            maxHeightClassName="max-h-96 custom-scrollbar"
            tableClassName="w-full text-xs text-left"
            theadClassName="sticky top-0 z-10 bg-muted/95 backdrop-blur-sm text-muted-foreground border-b border-border"
            emptyMessage="Chưa Có Thành Viên Phù Hợp"
            columns={[
              { header: "Chọn", className: "p-3 w-[52px]" },
              { header: "Thành Viên", className: "w-[26%] p-3" },
              { header: "Nhóm / Tài Khoản", className: "w-[24%] p-3" },
              { header: "Vai Trò / Nguồn", className: "w-[22%] p-3" },
              { header: "Trạng Thái", className: "w-[22%] p-3" },
            ]}
            renderRow={(m) => {
              const result = resultByRowKey.get(m.rowKey);
              const resultStatus = normStatus(result?.status);
              const friendState = normStatus(m.friendState);
              const selectable = canSelectGroupMember(m);
              const statusText = result
                ? getStatusLabel(result.status)
                : m.isSelf
                  ? "Chính Bạn"
                  : friendState === "pending"
                    ? "Chờ Xác Nhận"
                    : friendState === "alreadyFriend"
                      ? "Đã Là Bạn Bè"
                      : friendState === "canAdd"
                        ? "Sẵn Sàng"
                        : m.canRetry
                          ? "Sẵn Sàng"
                          : m.previouslyRequested
                            ? "Đã Xử Lý Trước"
                            : selectable
                              ? "Sẵn Sàng"
                              : friendState === "unavailable"
                                ? "Ko Thể Kết Bạn"
                                : "Chưa Xác Định Hồ Sơ";
              const statusColor =
                resultStatus === "sent"
                  ? "text-success"
                  : resultStatus === "unconfirmed"
                    ? "text-warning"
                    : resultStatus === "failed" ||
                      resultStatus === "notFound" ||
                      resultStatus === "ambiguous" ||
                      resultStatus === "rateLimited"
                      ? "text-destructive"
                      : "text-muted-foreground";
              return (
                <tr key={m.rowKey} className="hover:bg-muted-hover/70 transition-colors duration-150">
                  <td className="p-3">
                    <input
                      type="checkbox"
                      aria-label={`Chọn ${m.name}`}
                      checked={selectedRowKeys.has(m.rowKey)}
                      disabled={busy || !selectable}
                      onChange={(e) => handleToggleMember(m.rowKey, e.target.checked)}
                      className="rounded border-border text-primary disabled:opacity-40"
                    />
                  </td>
                  <td className="p-3">
                    <div className="font-semibold text-foreground">{m.name}</div>
                    {m.userID && (
                      <div className="text-[10px] text-muted-foreground">ID: {m.userID}</div>
                    )}
                  </td>
                  <td className="p-3 text-foreground">
                    <div>{m.groupName}</div>
                    {m.accountName && (
                      <div className="text-[10px] text-muted-foreground">Nick: {m.accountName}</div>
                    )}
                  </td>
                  <td className="p-3 text-muted-foreground">
                    <div>{m.role || "Thành Viên"}</div>
                    <div className="text-[10px]">{m.source || "Danh Sách TV"}</div>
                  </td>
                  <td className={`p-3 ${statusColor}`}>
                    <div className="font-medium">{statusText}</div>
                    {result?.detail && (
                      <div className="text-[10px] mt-0.5 text-muted-foreground">
                        {result.detail}
                      </div>
                    )}
                  </td>
                </tr>
              );
            }}
          />
        </div>
      )}
    </div>
  );
}