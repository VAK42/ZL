"use client";
import { groupTabAPI, useGroupMessageQuota } from "../API/groupTab.API";
import { Check, Download, FileUp, ImagePlus, Layers, Loader2, RefreshCw, Search, Send, Square } from "lucide-react";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { GroupBatchJobState, GroupMessageJobResponse, GroupMessageTargetResult, JoinedGroupItem, SendGroupTabProps } from "../types/groupTab.types";
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ThreadCountSelect } from "@/components/ThreadCountSelect";
import { DataTable } from "@/components/DataTable";
import { ListItemsSkeleton } from "@/components/LoadingSkeletons";
import { AccountSelector } from "@/components/AccountSelector";
import { SectionHeader } from "@/components/SectionHeader";
import { ActionButton } from "@/components/ActionButton";
import { TabBanner } from "@/components/TabBanner";
import { getAPIErrorMessage } from "@/API/axios";
import { Button } from "@/components/ui/button";
import { Base64ImageItem } from "@/types/zalo";
import { GroupPicker } from "./GroupPicker";
import { toast } from "sonner";
import axios from "axios";
const jobStorageKey = "zalo-group-message-job";
interface StoredJobEntry {
  accountID: string;
  jobID: string;
}
interface GroupMessageResultRow extends GroupMessageTargetResult {
  accountID: string;
  accountName: string;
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
const maxImages = 10;
const maxImageBytes = 10 * 1024 * 1024;
const maxTotalImageBytes = 25 * 1024 * 1024;
const allowedImageTypes = new Set([
  "image/png",
  "image/jpeg",
  "image/webp",
  "image/gif",
  "image/bmp",
]);
const statusLabels: Record<string, string> = {
  queued: "Chờ Xử Lý",
  sending: "Đang Gửi",
  sent: "Đã Gửi",
  partial: "Đã Gửi 1 Phần",
  failed: "Lỗi",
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
interface SelectedGroupImage extends Base64ImageItem {
  size: number;
}
function normStatus(value?: string): string {
  return String(value || "").trim().toLowerCase();
}
function getStatusLabel(status?: string): string {
  const key = normStatus(status);
  return statusLabels[key] || status || "";
}
function isJobActive(job: GroupMessageJobResponse | null): boolean {
  return Boolean(job && activeJobStatuses.has(normStatus(job.status)));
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
function generateRequestUuid(): string {
  if (typeof window !== "undefined" && window.crypto?.randomUUID) {
    return window.crypto.randomUUID();
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (char) => {
    const random = Math.floor(Math.random() * 16);
    return (char === "x" ? random : (random & 3) | 8).toString(16);
  });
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
function buildMessagePreview(template: string, firstGroupName: string, imageCount: number): {
  text: string;
  charCount: number;
} {
  const charCount = Array.from(template).length;
  const sampleName = firstGroupName || "Nhóm Của Bạn";
  let preview = template
    .replaceAll("{name}", sampleName)
    .replaceAll("{zaloName}", sampleName)
    .replaceAll("{phone}", "");
  for (let i = 0; i < 100 && /\{[^{}]+\}/.test(preview); i += 1) {
    preview = preview.replace(/\{([^{}]+)\}/g, (_, choices: string) => choices.split("|")[0]);
  }
  const display =
    preview ||
    (imageCount > 0
      ? `Chỉ Gửi ${imageCount} Ảnh Đã Chọn.`
      : "Nội Dung Mẫu Theo Nhóm Đầu Tiên Sẽ Hiển Thị Tại Đây.");
  return { text: display, charCount };
}
function escapeCsvCell(value: unknown): string {
  let s = String(value ?? "");
  if (/^[=+@\-\t\r]/.test(s)) {
    s = `'${s}`;
  }
  return `"${s.replace(/"/g, '""')}"`;
}
export function SendGroupTab({
  accounts,
  onSwitchToTerminal,
  onAddLog,
  onJobChange,
}: SendGroupTabProps) {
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
  const [fetchingGroupsAccs, setFetchingGroupsAccs] = useState<Record<string, boolean>>({});
  const [threadCount, setThreadCount] = useState<string>("1");
  const [sendGroupMsg, setSendGroupMsg] = useState("");
  const [sendGroupMode, setSendGroupMode] = useState<"direct" | "shareForward">("direct");
  const [maxCount, setMaxCount] = useState(20);
  const [hourlyLimit, setHourlyLimit] = useState(30);
  const [dailyLimit, setDailyLimit] = useState(100);
  const [sendDelayMin, setSendDelayMin] = useState(15);
  const [sendDelayMax, setSendDelayMax] = useState(35);
  const [headless, setHeadless] = useState(true);
  const [groupImages, setGroupImages] = useState<SelectedGroupImage[]>([]);
  const [restoring, setRestoring] = useState(true);
  const [loadingImages, setLoadingImages] = useState(false);
  const [startingDirect, setStartingDirect] = useState(false);
  const [stoppingDirect, setStoppingDirect] = useState(false);
  const [startingForward, setStartingForward] = useState(false);
  const [forwardBatch, setForwardBatch] = useState<GroupBatchJobState | null>(null);
  const [stoppingForward, setStoppingForward] = useState(false);
  const [jobsByAcc, setJobsByAcc] = useState<Record<string, GroupMessageJobResponse>>({});
  const [queuedAccIDs, setQueuedAccIDs] = useState<string[]>([]);
  const [resultSearch, setResultSearch] = useState("");
  const [notice, setNotice] = useState<{ text: string; isError: boolean } | null>(null);
  const { data: quotaData, mutate: refreshQuota } = useGroupMessageQuota(editingAccID || undefined);
  const jobsByAccRef = useRef<Record<string, GroupMessageJobResponse>>({});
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
    groupTabAPI
      .getGroupBatchStatus()
      .then((res) => {
        if (mountedRef.current && res.jobs?.forward) {
          setForwardBatch(res.jobs.forward);
        }
      })
      .catch(() => {});
    return () => {
      mountedRef.current = false;
      Object.values(timers).forEach((t) => clearTimeout(t));
    };
  }, []);
  useEffect(() => {
    if (!forwardBatch?.running) return;
    const timer = setInterval(() => {
      groupTabAPI
        .getGroupBatchStatus()
        .then((res) => {
          if (mountedRef.current && res.jobs?.forward) {
            setForwardBatch(res.jobs.forward);
          }
        })
        .catch(() => {});
    }, 2500);
    return () => clearInterval(timer);
  }, [forwardBatch?.running]);
  const fetchingGroups = useMemo(
    () => Object.values(fetchingGroupsAccs).some(Boolean),
    [fetchingGroupsAccs]
  );
  const jobActive = useMemo(
    () => queuedAccIDs.length > 0 || Object.values(jobsByAcc).some((j) => isJobActive(j)),
    [jobsByAcc, queuedAccIDs]
  );
  const busy =
    fetchingGroups ||
    loadingImages ||
    restoring ||
    startingDirect ||
    startingForward ||
    jobActive;
  const resolvedConcurrency = useMemo(() => {
    if (threadCount === "all") return Math.max(1, effectiveAccs.length);
    const parsed = parseInt(threadCount, 10);
    return Number.isNaN(parsed) || parsed < 1 ? 1 : Math.min(parsed, Math.max(1, effectiveAccs.length));
  }, [effectiveAccs.length, threadCount]);
  const sendGroupNames = groupNamesByAcc[editingAccID] || "";
  const availableGroups = availableGroupsByAcc[editingAccID] || [];
  const targetGroups = useMemo(() => parseGroupNames(sendGroupNames), [sendGroupNames]);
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
  const saveActiveJobsToStorage = useCallback((nextJobs: Record<string, GroupMessageJobResponse>) => {
    if (typeof window === "undefined") return;
    const activeEntries: StoredJobEntry[] = Object.values(nextJobs)
      .filter((j) => isJobActive(j))
      .map((j) => ({ accountID: j.accountID, jobID: j.id }));
    try {
      if (activeEntries.length > 0) {
        window.localStorage.setItem(jobStorageKey, JSON.stringify(activeEntries));
      } else {
        window.localStorage.removeItem(jobStorageKey);
      }
    } catch {
    }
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
        text: "Tiến Trình Ko Còn Tồn Tại Sau Khi Khởi Động Lại Ứng Dụng. Kiểm Tra Tin Đã Gửi Trên Zalo Trước Khi Tạo Lượt Mới.",
        isError: true,
      });
      refreshQuota();
    },
    [refreshQuota, resolveJobWaiters, saveActiveJobsToStorage]
  );
  const applyAccountJobState = useCallback(
    (nextJob: GroupMessageJobResponse) => {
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
          const totalPartial = allJobs.reduce((sum, j) => sum + (j.partial || 0), 0);
          const totalFailed = allJobs.reduce((sum, j) => sum + (j.failed || 0), 0);
          const totalUnconfirmed = allJobs.reduce((sum, j) => sum + (j.unconfirmed || 0), 0);
          setNotice({
            text: `Hoàn Tất ${allJobs.length} Tài Khoản: Thành Công ${totalSent}; 1 Phần ${totalPartial}; Lỗi ${totalFailed}; Chưa Xác Nhận ${totalUnconfirmed}.`,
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
        const fresh = await groupTabAPI.getGroupMessageJob(jobID);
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
        setNotice({
          text: `Ko Đọc Được Tiến Trình: ${parsed.message}. Đang Kết Nối Lại…`,
          isError: true,
        });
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
    if (restoredOnceRef.current) return;
    restoredOnceRef.current = true;
    let cancelled = false;
    (async () => {
      let raw: string | null = null;
      try {
        raw = typeof window !== "undefined" ? window.localStorage.getItem(jobStorageKey) : null;
      } catch {
        raw = null;
      }
      if (!raw) {
        if (!cancelled && mountedRef.current) setRestoring(false);
        return;
      }
      let entries: StoredJobEntry[] = [];
      try {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed)) {
          entries = parsed.filter((x) => x && typeof x.jobID === "string");
        }
      } catch {
        entries = [{ accountID: "", jobID: raw }];
      }
      if (entries.length === 0) {
        if (!cancelled && mountedRef.current) setRestoring(false);
        return;
      }
      try {
        const restoredJobs: GroupMessageJobResponse[] = [];
        for (const entry of entries) {
          try {
            const restored = await groupTabAPI.getGroupMessageJob(entry.jobID);
            if (cancelled || !mountedRef.current) return;
            restoredJobs.push(restored);
          } catch (err) {
            const parsed = extractDetailedError(err, "");
            if (parsed.status === 404 && entries.length === 1) {
              try {
                window.localStorage.removeItem(jobStorageKey);
              } catch {
              }
            }
          }
        }
        if (cancelled || !mountedRef.current || restoredJobs.length === 0) return;
        const accIDs = Array.from(new Set(restoredJobs.map((j) => j.accountID).filter(Boolean)));
        if (accIDs.length > 0) {
          setSelectedAccs(accIDs);
          setEditingAccIDRaw(accIDs[0]);
        }
        const nextNames: Record<string, string> = {};
        const nextJobsMap: Record<string, GroupMessageJobResponse> = {};
        restoredJobs.forEach((rj) => {
          nextJobsMap[rj.accountID] = rj;
          if (rj.results?.length) {
            nextNames[rj.accountID] = rj.results.map((r) => r.groupName).join("\n");
          }
        });
        setGroupNamesByAcc((prev) => ({ ...prev, ...nextNames }));
        jobsByAccRef.current = nextJobsMap;
        setJobsByAcc(nextJobsMap);
        saveActiveJobsToStorage(nextJobsMap);
        restoredJobs.forEach((rj) => {
          if (isJobActive(rj)) {
            void pollJob(rj.accountID, rj.id);
          }
        });
      } finally {
        if (!cancelled && mountedRef.current) {
          setRestoring(false);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [pollJob, saveActiveJobsToStorage]);
  const handleAccountChange = (ids: string[]) => {
    setSelectedAccs(ids);
    if (!ids.includes(editingAccIDRaw)) {
      setEditingAccIDRaw(ids[0] || "");
    }
  };
  const fetchJoinedGroupsForAccount = async (accID: string, showToast = true) => {
    setFetchingGroupsAccs((prev) => ({ ...prev, [accID]: true }));
    try {
      const deduped = await groupTabAPI.fetchJoinedGroupItems(accID);
      setAvailableGroupsByAcc((prev) => ({ ...prev, [accID]: deduped }));
      if (showToast) {
        setNotice({
          text: deduped.length
            ? `[${getAccountLabel(accID)}] Tìm Thấy ${deduped.length} Nhóm. Tích Chọn Các Nhóm Cần Gửi Bên Dưới.`
            : `[${getAccountLabel(accID)}] Chưa Có Dữ Liệu Nhóm. Bạn Có Thể Nhập Tên Chính Xác, Mỗi Dòng 1 Nhóm.`,
          isError: false,
        });
      }
      return { ok: true, count: deduped.length };
    } catch (err) {
      const parsed = extractDetailedError(err, "Ko Thể Lấy Danh Sách Nhóm");
      if (showToast) {
        setNotice({ text: `[${getAccountLabel(accID)}] ${parsed.message}`, isError: true });
        toast.error(`[${getAccountLabel(accID)}] ${parsed.message}`);
      }
      return { ok: false, error: parsed.message };
    } finally {
      setFetchingGroupsAccs((prev) => ({ ...prev, [accID]: false }));
    }
  };
  const handleFetchJoinedGroups = async () => {
    if (busy) return;
    if (!editingAccID) {
      toast.warning("Vui Lòng Chọn Tài Khoản Zalo Trước");
      setNotice({ text: "Vui Lòng Chọn Tài Khoản Zalo.", isError: true });
      return;
    }
    setNotice({
      text: `Đang Lấy Danh Sách Nhóm Đã Tham Gia Cho ${getAccountLabel(editingAccID)}…`,
      isError: false,
    });
    onAddLog({
      timestamp: new Date().toLocaleTimeString(),
      level: "info",
      message: `Đang Lấy Danh Sách Nhóm Đã Tham Gia (${getAccountLabel(editingAccID)})...`,
    });
    await fetchJoinedGroupsForAccount(editingAccID, true);
  };
  const handleFetchJoinedGroupsAll = async () => {
    if (busy) return;
    if (effectiveAccs.length === 0) {
      toast.warning("Vui Lòng Chọn Ít Nhất 1 Tài Khoản Zalo.");
      return;
    }
    setNotice({
      text: `Đang Lấy Danh Sách Nhóm Cho ${effectiveAccs.length} Tài Khoản…`,
      isError: false,
    });
    let totalFound = 0;
    const failedAccs: string[] = [];
    await runWithConcurrency(effectiveAccs, Math.min(3, effectiveAccs.length), async (accID) => {
      const res = await fetchJoinedGroupsForAccount(accID, false);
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
  };
  const setAccountGroupNamesText = (accID: string, nextText: string) => {
    setGroupNamesByAcc((prev) => ({ ...prev, [accID]: nextText }));
  };
  const handleToggleGroup = (name: string, checked: boolean) => {
    if (busy || !editingAccID) return;
    const next = new Set(targetGroups);
    if (checked) next.add(name);
    else next.delete(name);
    setAccountGroupNamesText(editingAccID, Array.from(next).join("\n"));
  };
  const handleSelectFilteredGroups = (filteredNames: string[], checked: boolean) => {
    if (busy || !editingAccID) return;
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
    if (!file || busy || !editingAccID) return;
    if (file.size > 1024 * 1024) {
      const msg = "File Tên Nhóm Tối Đa 1 MB.";
      setNotice({ text: msg, isError: true });
      toast.warning(msg);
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
        text: `[${getAccountLabel(editingAccID)}] Đã Nhập ${merged.length} Tên Nhóm. Mỗi Lượt Gửi Tối Đa 100 Nhóm.`,
        isError: false,
      });
    } catch (err) {
      const parsed = extractDetailedError(err, "Ko Đọc Được File");
      setNotice({ text: parsed.message, isError: true });
    }
  };
  const handleGroupImages = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    e.target.value = "";
    if (!files.length || busy) return;
    const currentTotal = groupImages.reduce((sum, img) => sum + img.size, 0);
    const addedTotal = files.reduce((sum, file) => sum + file.size, 0);
    if (
      files.length + groupImages.length > maxImages ||
      currentTotal + addedTotal > maxTotalImageBytes ||
      files.some(
        (file) =>
          file.size <= 0 ||
          file.size > maxImageBytes ||
          !allowedImageTypes.has(file.type)
      )
    ) {
      const msg =
        "Chọn Tối Đa 10 Ảnh PNG, JPG, GIF, WebP Hoặc BMP; Mỗi Ảnh Tối Đa 10 MB, Tổng Tối Đa 25 MB.";
      setNotice({ text: msg, isError: true });
      toast.warning(msg);
      return;
    }
    setLoadingImages(true);
    try {
      const loaded = await Promise.all(
        files.map(
          (file) =>
            new Promise<SelectedGroupImage>((resolve, reject) => {
              const reader = new FileReader();
              reader.onload = () =>
                resolve({
                  filename: file.name,
                  base64: String(reader.result || ""),
                  size: file.size,
                });
              reader.onerror = () => reject(new Error(`Ko Đọc Được Ảnh ${file.name}`));
              reader.readAsDataURL(file);
            })
        )
      );
      setGroupImages((prev) => [...prev, ...loaded]);
      setNotice({
        text: `Đã Chọn ${groupImages.length + loaded.length} Ảnh. Bạn Có Thể Xóa Từng Ảnh Trước Khi Gửi.`,
        isError: false,
      });
    } catch (err) {
      const parsed = extractDetailedError(err, "Ko Đọc Được Ảnh");
      setNotice({ text: parsed.message, isError: true });
      toast.error(parsed.message);
    } finally {
      setLoadingImages(false);
    }
  };
  const previewInfo = useMemo(
    () => buildMessagePreview(sendGroupMsg, targetGroups[0] || "", groupImages.length),
    [sendGroupMsg, targetGroups, groupImages.length]
  );
  const handleSendGroup = async () => {
    if (busy) return;
    if (effectiveAccs.length === 0 || (!sendGroupMsg.trim() && groupImages.length === 0)) {
      const msg = "Chọn Tài Khoản, Nhóm Mục Tiêu & Nhập Tin Nhắn Hoặc Đính Kèm Ảnh.";
      setNotice({ text: msg, isError: true });
      toast.warning(msg);
      return;
    }
    const accountsToRun = effectiveAccs.map((accID) => ({
      accID,
      accName: getAccountLabel(accID),
      groups: parseGroupNames(groupNamesByAcc[accID] || ""),
    }));
    const missingGroups = accountsToRun.filter((item) => item.groups.length === 0);
    if (missingGroups.length > 0) {
      const names = missingGroups.map((m) => m.accName).join(", ");
      const msg = `Các Tài Khoản Sau Chưa Có Nhóm Mục Tiêu: ${names}. Hãy Chọn Nhóm Riêng Cho Từng Tài Khoản Hoặc Bỏ Chọn Tài Khoản Chưa Dùng.`;
      setNotice({ text: msg, isError: true });
      toast.warning(msg);
      setEditingAccIDRaw(missingGroups[0].accID);
      return;
    }
    const overLimit = accountsToRun.find(
      (item) => item.groups.length > 100 || item.groups.some((name) => name.length > 250)
    );
    if (overLimit) {
      const msg = `[${overLimit.accName}] Mỗi Lượt Tối Đa 100 Nhóm, Tên Nhóm Tối Đa 250 Ký Tự.`;
      setNotice({ text: msg, isError: true });
      toast.warning(msg);
      return;
    }
    const nums = [maxCount, hourlyLimit, dailyLimit, sendDelayMin, sendDelayMax];
    if (
      nums.some((n) => !Number.isInteger(n) || n < 1) ||
      maxCount > 100 ||
      hourlyLimit > 1000 ||
      dailyLimit > 5000 ||
      sendDelayMin < 3 ||
      sendDelayMax < sendDelayMin ||
      sendDelayMax > 86400
    ) {
      const msg =
        "Kiểm Tra Giới Hạn Gửi. Thời Gian Nghỉ Phải Là Số Nguyên Từ 3 Đến 86.400 Giây; Tối Đa Phải ≥ Tối Thiểu.";
      setNotice({ text: msg, isError: true });
      toast.warning(msg);
      return;
    }
    const cleanImages = groupImages.map(({ filename, base64 }) => ({ filename, base64 }));
    const modeLabel =
      resolvedConcurrency === 1
        ? "Tuần Tự"
        : `Song Song (${Math.min(resolvedConcurrency, accountsToRun.length)} Luồng)`;
    if (sendGroupMode === "shareForward") {
      setStartingForward(true);
      onAddLog({
        timestamp: new Date().toLocaleTimeString(),
        level: "info",
        message: `Bắt Đầu Chuyển Tiếp Tin Nhắn Cho ${accountsToRun.length} Tài Khoản (${modeLabel}, Chạy Nền: ${headless}, Tổng ${totalConfiguredGroups} Nhóm)...`,
      });
      onSwitchToTerminal();
      try {
        const res = await groupTabAPI.sendGroupMessage({
          accountGroups: accountsToRun.map(({ accID, groups }) => ({
            accountID: accID,
            groupNames: groups,
          })),
          message: sendGroupMsg,
          sendMode: "shareForward",
          delayMin: sendDelayMin,
          delayMax: sendDelayMax,
          threads: threadCount,
          isHeadless: headless,
          images: cleanImages,
        });
        if (res.jobs?.forward && mountedRef.current) {
          setForwardBatch(res.jobs.forward);
        }
        if (res.message) {
          toast.success(res.message);
        }
      } catch (err) {
        const parsed = extractDetailedError(err, "Lỗi Khi Chuyển Tiếp Tin Nhắn Vào Nhóm");
        if (mountedRef.current) {
          setNotice({ text: parsed.message, isError: true });
          toast.error(parsed.message);
        }
      } finally {
        if (mountedRef.current) setStartingForward(false);
      }
      return;
    }
    batchStopRef.current = false;
    setStartingDirect(true);
    jobsByAccRef.current = {};
    setJobsByAcc({});
    const queueIDs = accountsToRun.map((a) => a.accID);
    queuedAccIDsRef.current = queueIDs;
    setQueuedAccIDs(queueIDs);
    setNotice({
      text: `Đã Bắt Đầu Gửi Tin & Ảnh Cho ${accountsToRun.length} Tài Khoản (${modeLabel}). Tiến Độ Đang Hiển Thị Ở Nhật Ký Realtime.`,
      isError: false,
    });
    onSwitchToTerminal();
    const startErrors: string[] = [];
    try {
      await runWithConcurrency(accountsToRun, resolvedConcurrency, async ({ accID, accName, groups }) => {
        if (batchStopRef.current || !mountedRef.current) {
          queuedAccIDsRef.current = queuedAccIDsRef.current.filter((id) => id !== accID);
          setQueuedAccIDs(queuedAccIDsRef.current);
          return;
        }
        const requestID = generateRequestUuid();
        try {
          const started = await groupTabAPI.startGroupMessages({
            requestID: requestID,
            accountID: accID,
            groupNames: groups,
            message: sendGroupMsg,
            images: cleanImages,
            maxCount: maxCount,
            hourlyLimit: hourlyLimit,
            dailyLimit: dailyLimit,
            delayMin: sendDelayMin,
            delayMax: sendDelayMax,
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
          const parsed = extractDetailedError(err, "Lỗi Khi Gửi Tin Nhắn Vào Nhóm");
          if (!parsed.status || parsed.status >= 500) {
            const fallbackJob: GroupMessageJobResponse = {
              id: requestID,
              accountID: accID,
              status: "running",
              total: groups.length,
              processed: 0,
              sent: 0,
              partial: 0,
              failed: 0,
              unconfirmed: 0,
              results: groups.map((groupName) => ({
                groupName,
                status: "queued",
                detail: "Đang Đối Chiếu Yêu Cầu",
              })),
              message: "Đang Kiểm Tra Tiến Trình Sau Khi Mất Phản Hồi…",
            };
            applyAccountJobState(fallbackJob);
            void pollJob(accID, requestID);
            await waitForJobFinish(requestID);
          } else {
            startErrors.push(`[${accName}] ${parsed.message}`);
          }
        }
      });
      if (startErrors.length > 0 && mountedRef.current) {
        setNotice({ text: startErrors.join("\n"), isError: true });
        toast.error(startErrors[0]);
      }
    } finally {
      queuedAccIDsRef.current = [];
      setQueuedAccIDs([]);
      if (mountedRef.current) setStartingDirect(false);
    }
  };
  const handleStopJob = useCallback(async () => {
    batchStopRef.current = true;
    queuedAccIDsRef.current = [];
    setQueuedAccIDs([]);
    const activeJobs = Object.values(jobsByAccRef.current).filter((j) => isJobActive(j));
    if (activeJobs.length === 0) return;
    setStoppingDirect(true);
    try {
      await Promise.allSettled(
        activeJobs.map(async (activeJob) => {
          try {
            const updated = await groupTabAPI.stopGroupMessageJob(activeJob.id);
            applyAccountJobState(updated);
          } catch (err) {
            const parsed = extractDetailedError(err, "Ko Thể Dừng Tiến Trình");
            if (parsed.status === 404) {
              clearMissingJob(activeJob.accountID, activeJob.id);
            } else {
              setNotice({
                text: `[${getAccountLabel(activeJob.accountID)}] ${parsed.message}`,
                isError: true,
              });
              toast.error(parsed.message);
            }
          }
        })
      );
    } finally {
      setStoppingDirect(false);
    }
  }, [applyAccountJobState, clearMissingJob, getAccountLabel]);
  useEffect(() => {
    stopJobRef.current = () => {
      void handleStopJob();
    };
  }, [handleStopJob]);
  const aggregatedJob = useMemo<GroupMessageJobResponse | null>(() => {
    const allJobs = Object.values(jobsByAcc);
    if (allJobs.length === 0 && queuedAccIDs.length === 0) return null;
    const total = allJobs.reduce((s, j) => s + (j.total || 0), 0);
    const processed = allJobs.reduce((s, j) => s + (j.processed || 0), 0);
    const sent = allJobs.reduce((s, j) => s + (j.sent || 0), 0);
    const partial = allJobs.reduce((s, j) => s + (j.partial || 0), 0);
    const failed = allJobs.reduce((s, j) => s + (j.failed || 0), 0);
    const unconfirmed = allJobs.reduce((s, j) => s + (j.unconfirmed || 0), 0);
    const activeJobs = allJobs.filter((j) => isJobActive(j));
    const hasRunning =
      queuedAccIDs.length > 0 || activeJobs.some((j) => normStatus(j.status) === "running");
    const hasStopping = activeJobs.some((j) => normStatus(j.status) === "stopping");
    let status = "completed";
    if (hasRunning) status = "running";
    else if (hasStopping) status = "stopping";
    else if (allJobs.length > 0 && allJobs.every((j) => normStatus(j.status) === "failed"))
      status = "failed";
    else if (allJobs.some((j) => ["failed", "completedWithErrors"].includes(normStatus(j.status))))
      status = "completedWithErrors";
    else if (allJobs.some((j) => normStatus(j.status) === "stopped")) status = "stopped";
    else if (allJobs.some((j) => normStatus(j.status) === "limitReached")) status = "limitReached";
    const totalAccs = allJobs.length + queuedAccIDs.length;
    const message =
      hasRunning || hasStopping
        ? allJobs.length === 1 && queuedAccIDs.length === 0
          ? allJobs[0].message
          : `Đang Chạy ${activeJobs.length}/${totalAccs} Tài Khoản · Đã Xử Lý ${processed}/${total} Nhóm`
        : allJobs.length === 1
          ? allJobs[0].message
          : `Hoàn Tất ${allJobs.length} Tài Khoản: Thành Công ${sent}; 1 Phần ${partial}; Lỗi ${failed}; Chưa Xác Nhận ${unconfirmed}.`;
    return {
      id: allJobs[0]?.id || "batch-msg",
      accountID: allJobs[0]?.accountID || "",
      status,
      total,
      processed,
      sent,
      partial,
      failed,
      unconfirmed,
      message,
      results: allJobs.flatMap((j) => j.results || []),
    };
  }, [jobsByAcc, queuedAccIDs]);
  useEffect(() => {
    onJobChange?.(aggregatedJob, () => stopJobRef.current());
  }, [aggregatedJob, onJobChange]);
  const allResultRows = useMemo<GroupMessageResultRow[]>(() => {
    const rows: GroupMessageResultRow[] = [];
    Object.values(jobsByAcc).forEach((j) => {
      const accName = getAccountLabel(j.accountID);
      (j.results || []).forEach((r) => {
        rows.push({
          ...r,
          accountID: j.accountID,
          accountName: accName,
        });
      });
    });
    return rows;
  }, [getAccountLabel, jobsByAcc]);
  const visibleResults = useMemo(() => {
    const q = resultSearch.trim().toLocaleLowerCase("vi");
    if (!q) return allResultRows;
    return allResultRows.filter((row) =>
      `${row.groupName} ${row.accountName}`.toLocaleLowerCase("vi").includes(q)
    );
  }, [allResultRows, resultSearch]);
  const handleExportResultsCsv = () => {
    if (!allResultRows.length) return;
    const csvRows = [
      ["Tài Khoản Zalo", "Nhóm", "Trạng Thái", "Chi Tiết"],
      ...allResultRows.map((row) => [
        row.accountName,
        row.groupName,
        getStatusLabel(row.status),
        row.detail,
      ]),
    ];
    const csv = `\uFEFF${csvRows.map((row) => row.map(escapeCsvCell).join(",")).join("\r\n")}`;
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8;" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `ketQuaGuiNhom${Date.now()}.csv`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  const jobStatusNorm = normStatus(aggregatedJob?.status);
  return (
    <div className="space-y-6">
      <TabBanner
        accent="primary"
        icon={<Send className="w-5 h-5" />}
        title="Gửi Tin Nhắn & Hình Ảnh Hàng Loạt Vào Các Nhóm Zalo"
        description="Chọn Nhóm → Soạn Tin & Chọn Ảnh → Bắt Đầu Gửi · Theo Dõi Kết Quả Từng Nhóm, Kiểm Soát Hạn Mức Giờ/Ngày & Dừng Ngay Tại Đây"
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
          <SectionHeader step={1} title="Chọn Nick & Nhóm Nhận Tin" />
          <fieldset disabled={busy} className="min-w-0 w-full space-y-4 disabled:opacity-70">
            <div>
              <label className="block text-xs font-semibold text-foreground mb-1.5">
                Chọn Tài Khoản Zalo Thực Hiện · Chọn 1 Hoặc Nhiều Tài Khoản ({effectiveAccs.length} Đã Chọn)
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
                variant="ghost"
                type="button"
                disabled={busy || !editingAccID}
                onClick={handleFetchJoinedGroups}
                className="h-9 px-3 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold inline-flex items-center gap-1.5 transition disabled:opacity-60"
              >
                {fetchingGroupsAccs[editingAccID] ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <RefreshCw className="w-3.5 h-3.5" />
                )}
                <span>
                  {fetchingGroupsAccs[editingAccID]
                    ? "Đang Tải Nhóm..."
                    : effectiveAccs.length > 1
                      ? `Lấy Nhóm (${getAccountLabel(editingAccID)})`
                      : "Lấy Nhóm Đã Tham Gia"}
                </span>
              </Button>
              {effectiveAccs.length > 1 && (
                <Button
                  variant="ghost"
                  type="button"
                  disabled={busy}
                  onClick={handleFetchJoinedGroupsAll}
                  className="h-9 px-3 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold inline-flex items-center gap-1.5 transition disabled:opacity-60"
                >
                  {fetchingGroups ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <Layers className="w-3.5 h-3.5" />
                  )}
                  <span>Lấy Nhóm Tất Cả Nick</span>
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
              <div className="rounded-xl bg-muted/50 border border-border">
                <ListItemsSkeleton rows={4} compact />
              </div>
            ) : (
              <GroupPicker
                groups={availableGroups}
                selectedNames={selectedGroupSet}
                disabled={busy}
                onToggle={handleToggleGroup}
                onSelectFiltered={handleSelectFilteredGroups}
              />
            )}
            <div>
              <label className="block text-xs font-semibold text-foreground mb-1.5">
                Nhóm Mục Tiêu{" "}
                {effectiveAccs.length > 1 && editingAccID ? `(${getAccountLabel(editingAccID)}) ` : ""}
                <span className="font-normal text-muted-foreground">
                  · Mỗi Dòng 1 Tên Nhóm Chính Xác
                </span>
              </label>
              <textarea
                rows={5}
                value={sendGroupNames}
                disabled={busy || !editingAccID}
                onChange={(e) => {
                  if (editingAccID) {
                    setAccountGroupNamesText(editingAccID, e.target.value);
                  }
                }}
                placeholder={"Nhóm Bán Hàng Sỉ\nHội Cư Dân Vinhomes\nCộng Đồng Kinh Doanh"}
                className="w-full px-4 py-2.5 rounded-xl bg-card border border-border text-foreground text-xs font-mono focus:outline-none focus:border-primary"
              />
              <p className="text-[11px] text-muted-foreground mt-1.5">
                Đã Chọn <span className="font-semibold text-foreground">{targetGroups.length}</span> Nhóm · Tên Trùng Được Gộp Trong Lượt Gửi · Tối Đa 100 Nhóm Mỗi Lượt
              </p>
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
          </fieldset>
        </div>
        <div className="min-w-0 glassPanel p-6 rounded-2xl space-y-4">
          <SectionHeader step={2} title="Soạn Nội Dung & Cấu Hình Gửi" />
          <fieldset disabled={busy} className="min-w-0 w-full space-y-4 disabled:opacity-70">
            <div>
              <label className="block text-xs font-semibold text-foreground mb-1.5">
                Phương Thức Gửi Tin Nhóm
              </label>
              <Select
                value={sendGroupMode}
                onValueChange={(v) =>
                  setSendGroupMode((v as "direct" | "shareForward") || "direct")
                }
              >
                <SelectTrigger className="w-full h-10 px-4 rounded-xl bg-card border border-border text-foreground text-xs">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="direct">
                    Gửi Trực Tiếp Từng Nhóm · Theo Dõi Tiến Trình, Hạn Mức &amp; Dừng Ngay
                  </SelectItem>
                  <SelectItem value="shareForward">
                    Chia Sẻ / Chuyển Tiếp Siêu Tốc Từ Cloud Của Tôi · 45 Nhóm/Lần
                  </SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="text-xs font-semibold text-foreground">
                  Nội Dung Tin Nhắn · Hỗ Trợ Spintax &amp; {"{name}"} = Tên Nhóm
                </label>
                <span className="text-[11px] text-muted-foreground">
                  {previewInfo.charCount}/5.000 Ký Tự
                </span>
              </div>
              <textarea
                rows={4}
                maxLength={5000}
                value={sendGroupMsg}
                onChange={(e) => setSendGroupMsg(e.target.value)}
                placeholder="{Chào Mọi Người|Hello Cả Nhà} Trong Nhóm {name}, Bên Em Xin Phép Cập Nhật Bảng Giá Ưu Đãi..."
                className="w-full px-4 py-2.5 rounded-xl bg-card border border-border text-foreground text-xs focus:outline-none focus:border-primary"
              />
              <div className="mt-1.5 p-2.5 rounded-xl bg-muted border border-border">
                <p className="text-[10px] text-muted-foreground mb-1">
                  Xem Trước · 1 Phương Án Theo Nhóm Đầu Tiên
                </p>
                <p className="text-xs text-foreground whitespace-pre-wrap break-words">
                  {previewInfo.text}
                </p>
              </div>
            </div>
            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="block text-xs font-semibold text-foreground">
                  Ảnh Đính Kèm · Tối Đa {maxImages} Ảnh, 10 MB/Ảnh, Tổng 25 MB
                </label>
                {groupImages.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setGroupImages([])}
                    className="text-xs text-destructive hover:underline font-semibold"
                  >
                    Xóa Tất Cả
                  </button>
                )}
              </div>
              <div className="p-3.5 rounded-xl bg-card border border-dashed border-border space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label
                    htmlFor="groupImageFile"
                    className="inline-flex items-center space-x-1.5 px-3.5 py-2 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold cursor-pointer transition"
                  >
                    <ImagePlus className="w-4 h-4" />
                    <span>+ Chọn Hình Ảnh Đính Kèm</span>
                  </label>
                  <input
                    type="file"
                    id="groupImageFile"
                    accept="image/png,image/jpeg,image/webp,image/gif,image/bmp"
                    multiple
                    disabled={busy}
                    onChange={handleGroupImages}
                    className="hidden"
                  />
                  <span className="text-xs text-muted-foreground">
                    {groupImages.length > 0 ? (
                      <span className="inline-flex items-center gap-1 text-success font-semibold">
                        <Check className="w-3.5 h-3.5" />
                        <span>
                          Đã Chọn {groupImages.length}/{maxImages} Ảnh
                        </span>
                      </span>
                    ) : (
                      "Chưa Chọn Ảnh Nào"
                    )}
                  </span>
                </div>
                {groupImages.length > 0 && (
                  <div className="flex flex-wrap gap-3 pt-1">
                    {groupImages.map((img, idx) => (
                      <div key={`${img.filename}-${idx}`} className="relative w-16 space-y-1">
                        <img
                          src={img.base64}
                          alt={img.filename}
                          title={img.filename}
                          className="w-16 h-16 object-cover rounded-lg border border-border bg-card shadow-sm"
                        />
                        <button
                          type="button"
                          onClick={() =>
                            setGroupImages((prev) => prev.filter((_, i) => i !== idx))
                          }
                          aria-label={`Xóa ${img.filename}`}
                          className="absolute -top-1.5 -right-1.5 w-5 h-5 rounded-full bg-destructive-hover hover:bg-destructive-hover   transition-colors duration-150 text-destructive-foreground text-xs font-bold flex items-center justify-center shadow"
                        >
                          ×
                        </button>
                        <p
                          className="truncate text-[10px] text-muted-foreground"
                          title={img.filename}
                        >
                          {img.filename}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
              <p className="text-[11px] text-muted-foreground mt-1">
                Hỗ Trợ PNG, JPG, GIF, WebP, BMP · Văn Bản Được Gửi Trước Ảnh
              </p>
            </div>
            {sendGroupMode === "direct" && (
              <div className="flex flex-col gap-3">
                <div>
                  <label className="block text-[11px] font-semibold text-muted-foreground mb-1">
                    Tối Đa / Lượt
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={100}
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
            )}
            <div className="flex flex-col gap-3.5">
              <div>
                <label className="block text-[11px] font-semibold text-muted-foreground mb-1">
                  Nghỉ Tối Thiểu · Giây
                </label>
                <input
                  type="number"
                  min={3}
                  max={86400}
                  value={sendDelayMin}
                  onChange={(e) => setSendDelayMin(Number(e.target.value))}
                  className="w-full px-3.5 py-2 rounded-xl bg-card border border-border text-foreground text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-muted-foreground mb-1">
                  Nghỉ Tối Đa · Giây
                </label>
                <input
                  type="number"
                  min={3}
                  max={86400}
                  value={sendDelayMax}
                  onChange={(e) => setSendDelayMax(Number(e.target.value))}
                  className="w-full px-3.5 py-2 rounded-xl bg-card border border-border text-foreground text-xs"
                />
              </div>
            </div>
            {sendGroupMode === "direct" && (
              <p className="text-[11px] text-muted-foreground p-2.5 rounded-xl bg-background border border-border">
                {quotaData && editingAccID
                  ? `Hạn Mức (${getAccountLabel(editingAccID)}): Đã Gửi / Cần Kiểm Tra ${quotaData.hour} Nhóm Trong 60 Phút · ${quotaData.day} Nhóm Hôm Nay · Giờ Việt Nam`
                  : "Hạn Mức Tính Riêng Từng Tài Khoản · Theo 60 Phút Gần Nhất & Ngày Việt Nam"}
              </p>
            )}
          </fieldset>
          <div className="flex gap-3 items-stretch">
            <div className="flex-1">
              <ActionButton
                loading={startingDirect || startingForward || restoring}
                disabled={busy || Boolean(forwardBatch?.running)}
                onClick={handleSendGroup}
                icon={<Send className="w-4 h-4" />}
                label={
                  forwardBatch?.running
                    ? `Đang Chuyển Tiếp (${forwardBatch.completed + forwardBatch.failed}/${forwardBatch.total} Tài Khoản)...`
                    : "Bắt Đầu Gửi Tin & Ảnh Vào Nhóm"
                }
                loadingLabel={restoring ? "Đang Khôi Phục..." : "Đang Khởi Chạy..."}
              />
            </div>
            {sendGroupMode === "direct" ? (
              <Button
                variant="ghost"
                type="button"
                disabled={!jobActive || jobStatusNorm === "stopping" || stoppingDirect}
                onClick={handleStopJob}
                className="h-auto px-5 !rounded-sm !bg-destructive-soft hover:!bg-destructive-soft-hover !text-destructive-soft-foreground    !border-0 text-xs font-bold disabled:opacity-40"
              >
                <Square className="w-3.5 h-3.5 mr-1.5" />
                Dừng
              </Button>
            ) : (
              forwardBatch?.running && (
                <Button
                  variant="ghost"
                  type="button"
                  disabled={forwardBatch.stopping || stoppingForward}
                  onClick={async () => {
                    setStoppingForward(true);
                    try {
                      const res = await groupTabAPI.stopGroupBatch("forward");
                      if (res.jobs?.forward) setForwardBatch(res.jobs.forward);
                      toast.warning(res.message || "Đã Gửi Yêu Cầu Dừng Mềm Chuyển Tiếp...");
                    } catch (err) {
                      toast.error(extractDetailedError(err, "Ko Thể Dừng Chuyển Tiếp").message);
                    } finally {
                      setStoppingForward(false);
                    }
                  }}
                  className="h-auto px-5 !rounded-sm !bg-destructive-soft hover:!bg-destructive-soft-hover !text-destructive-soft-foreground    !border-0 text-xs font-bold disabled:opacity-40"
                >
                  <Square className="w-3.5 h-3.5 mr-1.5" />
                  {forwardBatch.stopping ? "Đang Dừng..." : "Dừng"}
                </Button>
              )
            )}
          </div>
        </div>
      </div>
      {(jobActive || Object.keys(jobsByAcc).length > 0) && (
        <div className="rounded-xl border border-primary/30 bg-primary-soft px-4 py-3 text-xs space-y-2">
          <div className="flex items-center justify-between gap-3">
            <span className="text-foreground font-medium">
              {jobActive
                ? `Tiến Trình Gửi Tin & Ảnh Đang Chạy · ${aggregatedJob?.processed ?? 0}/${aggregatedJob?.total ?? 0} Nhóm`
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
      {allResultRows.length > 0 && (
        <div className="glassPanel p-5 rounded-2xl space-y-3">
          <div className="flex items-center justify-between gap-3">
            <h4 className="text-sm font-bold text-foreground">Kết Quả Lượt Gửi</h4>
            <button
              type="button"
              onClick={handleExportResultsCsv}
              className="inline-flex items-center gap-1 px-2.5 py-1 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold"
            >
              <Download className="w-3.5 h-3.5" />
              Xuất CSV
            </button>
          </div>
          <div className="relative w-full md:w-80">
            <Search className="w-3.5 h-3.5 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="search"
              value={resultSearch}
              onChange={(e) => setResultSearch(e.target.value)}
              placeholder="Tìm Theo Tên Nhóm Hoặc Tài Khoản..."
              aria-label="Tìm Kết Quả Theo Tên Nhóm"
              className="w-full pl-9 pr-3 py-2 rounded-xl bg-card border border-border text-xs text-foreground focus:outline-none focus:border-primary"
            />
          </div>
          <DataTable
            data={visibleResults}
            batchSize={10}
            resetKey={resultSearch}
            totalLabel="Nhóm"
            containerClassName="rounded-xl border border-border overflow-hidden"
            maxHeightClassName="max-h-96 custom-scrollbar"
            tableClassName="w-full text-xs text-left"
            theadClassName="sticky top-0 z-10 bg-muted/95 backdrop-blur-sm text-muted-foreground border-b border-border"
            emptyMessage="Chưa Có Kết Quả Phù Hợp"
            columns={[
              { header: "Nhóm Nhận / Tài Khoản", className: "w-[34%] p-3" },
              { header: "Trạng Thái", className: "w-[22%] p-3" },
              { header: "Chi Tiết", className: "w-[44%] p-3" },
            ]}
            renderRow={(row, idx) => {
              const st = normStatus(row.status);
              const statusColor =
                st === "sent"
                  ? "text-success"
                  : st === "partial" || st === "unconfirmed"
                    ? "text-warning"
                    : st === "failed" || st === "rateLimited"
                      ? "text-destructive"
                      : "text-muted-foreground";
              return (
                <tr key={`${row.accountID}-${row.groupName}-${idx}`} className="hover:bg-muted-hover/70 transition-colors duration-150">
                  <td className="p-3">
                    <div className="font-semibold text-foreground">{row.groupName}</div>
                    {row.accountName && (
                      <div className="text-[10px] text-muted-foreground">Nick: {row.accountName}</div>
                    )}
                  </td>
                  <td className={`p-3 font-medium ${statusColor}`}>
                    {getStatusLabel(row.status)}
                  </td>
                  <td className="p-3 text-muted-foreground">{row.detail}</td>
                </tr>
              );
            }}
          />
        </div>
      )}
    </div>
  );
}