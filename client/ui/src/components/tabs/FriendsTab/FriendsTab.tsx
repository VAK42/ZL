"use client";
import { AlertTriangle, Cake, Check, CheckCircle, ChevronDown, Gift, HeartHandshake, ImagePlus, Loader2, RefreshCw, Search, Send, Sparkles, Square, Terminal, UserCheck, UserPlus, UserX, Users, XCircle } from "lucide-react";
import { AccountSelector, AccountSelectorFilter, AccountSelectorTable, useAccountSelector } from "@/components/AccountSelector";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CarePickerAccount, CareZaloTagItem } from "./types/friendsTab.types";
import { getZaloTagTheme } from "./tagTheme";
import { Base64ImageItem, FriendSubTab, ZaloAccount } from "@/types/zalo";
import { ListItemsSkeleton } from "@/components/LoadingSkeletons";
import { SectionHeader } from "@/components/SectionHeader";
import { ThreadCountSelect } from "@/components/ThreadCountSelect";
import { normalizeZaloMediaURL } from "@/lib/zaloMessage";
import { ActionButton } from "@/components/ActionButton";
import { friendsTabAPI } from "./API/friendsTab.API";
import { TabBanner } from "@/components/TabBanner";
import { getAPIErrorMessage } from "@/API/axios";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
import axios from "axios";
type GrowthToolKey = "suggest" | "cancel";
type GrowthAccountStatus = "queued" | "running" | "done" | "stopped" | "error" | "skipped";
function normalizeViText(str?: string | null): string {
  return String(str || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "D")
    .toLowerCase()
    .trim();
}
function formatAPIErrorDetail(data: Record<string, unknown>, status: number): string {
  const detail = data?.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((item) => {
        if (typeof item === "string") return item;
        if (item && typeof item === "object") {
          const rec = item as Record<string, unknown>;
          const loc = Array.isArray(rec.loc) ? rec.loc.join(".") : "";
          const msg = String(rec.msg || JSON.stringify(rec));
          return loc ? `${loc}: ${msg}` : msg;
        }
        return String(item);
      })
      .join("\n");
  }
  if (typeof data?.message === "string" && data.message.trim()) return data.message;
  return `Lỗi Thực Thi Tác Vụ (HTTP ${status})`;
}
interface GrowthAccountProgress {
  accountID: string;
  status: GrowthAccountStatus;
  processed: number;
  maxCount: number;
  lastMessage: string;
}
interface GrowthProgressSummary {
  accounts: GrowthAccountProgress[];
  totalAccounts: number;
  completedAccounts: number;
  failedAccounts: number;
  totalProcessed: number;
  finishedStatus: string;
}
interface GrowthJobState {
  running: boolean;
  stopping: boolean;
  accountIDs: string[];
  progress: GrowthProgressSummary;
}
const emptyGrowthProgress: GrowthProgressSummary = {
  accounts: [],
  totalAccounts: 0,
  completedAccounts: 0,
  failedAccounts: 0,
  totalProcessed: 0,
  finishedStatus: "",
};
const defaultGrowthJobs: Record<GrowthToolKey, GrowthJobState> = {
  suggest: { running: false, stopping: false, accountIDs: [], progress: emptyGrowthProgress },
  cancel: { running: false, stopping: false, accountIDs: [], progress: emptyGrowthProgress },
};
interface FriendsTabProps {
  subTab: FriendSubTab;
  accounts: ZaloAccount[];
  onSwitchToTerminal: () => void;
  onLicenseInvalid: () => void;
}
export function FriendsTab({
  subTab,
  accounts,
  onSwitchToTerminal,
  onLicenseInvalid,
}: FriendsTabProps) {
  const [careAccs, setCareAccs] = useState<string[]>([]);
  const [careMsg, setCareMsg] = useState("");
  const [careImages, setCareImages] = useState<Base64ImageItem[]>([]);
  const [careMode, setCareMode] = useState("direct");
  const [careLoadedTags, setCareLoadedTags] = useState<CareZaloTagItem[]>([]);
  const [careSelectedTags, setCareSelectedTags] = useState<string[]>([]);
  const [careTagDropdownOpen, setCareTagDropdownOpen] = useState(false);
  const [careTagLoading, setCareTagLoading] = useState(false);
  const [careTagError, setCareTagError] = useState("");
  const [careTagWarn, setCareTagWarn] = useState("");
  const [careTagSearch, setCareTagSearch] = useState("");
  const careTagWrapperRef = useRef<HTMLDivElement | null>(null);
  const careTagSearchRef = useRef<HTMLInputElement | null>(null);
  const [carePickerOpen, setCarePickerOpen] = useState(false);
  const [carePickerLoading, setCarePickerLoading] = useState(false);
  const [carePickerError, setCarePickerError] = useState("");
  const [carePickerAccounts, setCarePickerAccounts] = useState<CarePickerAccount[]>([]);
  const [carePickerActiveAccID, setCarePickerActiveAccID] = useState("all");
  const [carePickerSearch, setCarePickerSearch] = useState("");
  const [carePickerDedupUID, setCarePickerDedupUID] = useState(true);
  const [carePickerSelected, setCarePickerSelected] = useState<
    Record<string, Record<string, { uid: string; name: string }>>
  >({});
  const [careMax, setCareMax] = useState(25);
  const [careDelayMin, setCareDelayMin] = useState(15);
  const [careDelayMax, setCareDelayMax] = useState(35);
  const [careThreads, setCareThreads] = useState("3");
  const [careHeadless, setCareHeadless] = useState(false);
  const [acceptAccs, setAcceptAccs] = useState<string[]>([]);
  const acceptSelector = useAccountSelector({
    accounts,
    selectedIDs: acceptAccs,
    onChange: setAcceptAccs,
  });
  const [acceptMax, setAcceptMax] = useState(20);
  const [acceptDelay, setAcceptDelay] = useState(5);
  const [acceptThreads, setAcceptThreads] = useState("3");
  const [acceptHeadless, setAcceptHeadless] = useState(false);
  const [suggestAccs, setSuggestAccs] = useState<string[]>([]);
  const [suggestGreeting, setSuggestGreeting] = useState("");
  const [suggestMax, setSuggestMax] = useState(15);
  const [suggestDelay, setSuggestDelay] = useState(5);
  const [suggestThreads, setSuggestThreads] = useState("1");
  const [suggestHeadless, setSuggestHeadless] = useState(false);
  const [suggestAutoClose, setSuggestAutoClose] = useState(true);
  const [cancelAccs, setCancelAccs] = useState<string[]>([]);
  const [cancelMax, setCancelMax] = useState(20);
  const [cancelDelay, setCancelDelay] = useState(3);
  const [cancelThreads, setCancelThreads] = useState("1");
  const [cancelHeadless, setCancelHeadless] = useState(false);
  const [cancelAutoClose, setCancelAutoClose] = useState(true);
  const [bdayAccs, setBdayAccs] = useState<string[]>([]);
  const [bdayMsg, setBdayMsg] = useState(
    "{Chúc Mừng Sinh Nhật|Happy Birthday} {name} Nhé! Chúc Bạn Bước Sang Tuổi Mới Thật Nhiều Sức Khỏe, Niềm Vui, Hạnh Phúc Và Gặt Hái Nhiều Thành Công Rực Rỡ!"
  );
  const [bdayMax, setBdayMax] = useState(20);
  const [bdayDelay, setBdayDelay] = useState(8);
  const [bdayThreads, setBdayThreads] = useState("3");
  const [bdayHeadless, setBdayHeadless] = useState(false);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  type CareBatchKey = "accept" | "care" | "bday";
  type CareBatchState = {
    running: boolean;
    stopping: boolean;
    total: number;
    completed: number;
    failed: number;
    skipped: number;
    active: number;
  };
  const emptyCareJob = (): CareBatchState => ({
    running: false,
    stopping: false,
    total: 0,
    completed: 0,
    failed: 0,
    skipped: 0,
    active: 0,
  });
  const [careJobs, setCareJobs] = useState<Record<CareBatchKey, CareBatchState>>({
    accept: emptyCareJob(),
    care: emptyCareJob(),
    bday: emptyCareJob(),
  });
  const [careStopBusy, setCareStopBusy] = useState<Record<CareBatchKey, boolean>>({
    accept: false,
    care: false,
    bday: false,
  });
  const [growthJobs, setGrowthJobs] =
    useState<Record<GrowthToolKey, GrowthJobState>>(defaultGrowthJobs);
  const [growthBusy, setGrowthBusy] = useState<Record<GrowthToolKey, boolean>>({
    suggest: false,
    cancel: false,
  });
  const [growthStopBusy, setGrowthStopBusy] = useState<Record<GrowthToolKey, boolean>>({
    suggest: false,
    cancel: false,
  });
  const growthStartLockRef = useRef<Record<GrowthToolKey, boolean>>({
    suggest: false,
    cancel: false,
  });
  const growthStopLockRef = useRef<Record<GrowthToolKey, boolean>>({
    suggest: false,
    cancel: false,
  });
  const applyGrowthJobsFromData = useCallback(
    (jobs?: Partial<Record<GrowthToolKey, Partial<GrowthJobState>>>) => {
      if (!jobs) return;
      const normalizeProgress = (
        incoming: Partial<GrowthProgressSummary> | undefined,
        fallback: GrowthProgressSummary
      ): GrowthProgressSummary => {
        if (!incoming) return fallback;
        return {
          accounts: Array.isArray(incoming.accounts) ? incoming.accounts : fallback.accounts,
          totalAccounts: Number(incoming.totalAccounts ?? fallback.totalAccounts ?? 0),
          completedAccounts: Number(incoming.completedAccounts ?? fallback.completedAccounts ?? 0),
          failedAccounts: Number(incoming.failedAccounts ?? fallback.failedAccounts ?? 0),
          totalProcessed: Number(incoming.totalProcessed ?? fallback.totalProcessed ?? 0),
          finishedStatus: String(incoming.finishedStatus ?? fallback.finishedStatus ?? ""),
        };
      };
      setGrowthJobs((prev) => ({
        suggest: {
          running: Boolean(jobs.suggest?.running ?? prev.suggest.running),
          stopping: Boolean(jobs.suggest?.stopping ?? prev.suggest.stopping),
          accountIDs: Array.isArray(jobs.suggest?.accountIDs)
            ? jobs.suggest.accountIDs
            : prev.suggest.accountIDs,
          progress: normalizeProgress(jobs.suggest?.progress, prev.suggest.progress),
        },
        cancel: {
          running: Boolean(jobs.cancel?.running ?? prev.cancel.running),
          stopping: Boolean(jobs.cancel?.stopping ?? prev.cancel.stopping),
          accountIDs: Array.isArray(jobs.cancel?.accountIDs)
            ? jobs.cancel.accountIDs
            : prev.cancel.accountIDs,
          progress: normalizeProgress(jobs.cancel?.progress, prev.cancel.progress),
        },
      }));
    },
    []
  );
  const fetchGrowthStatus = useCallback(async () => {
    try {
      const data = await friendsTabAPI.getFriendGrowthStatus();
      applyGrowthJobsFromData(data.jobs);
    } catch {
      return;
    }
  }, [applyGrowthJobsFromData]);
  useEffect(() => {
    if (subTab !== "suggest" && subTab !== "cancel") return;
    const t = setTimeout(() => {
      void fetchGrowthStatus();
    }, 0);
    return () => clearTimeout(t);
  }, [subTab, fetchGrowthStatus]);
  const anyGrowthRunning = growthJobs.suggest.running || growthJobs.cancel.running;
  useEffect(() => {
    if (!anyGrowthRunning) return;
    const timer = setInterval(() => {
      fetchGrowthStatus();
    }, 1000);
    return () => clearInterval(timer);
  }, [anyGrowthRunning, fetchGrowthStatus]);
  const applyCareJobsFromData = useCallback((jobsObj: Record<string, unknown> | undefined) => {
    if (!jobsObj || typeof jobsObj !== "object") return;
    setCareJobs((prev) => {
      const next = { ...prev };
      (["accept", "care", "bday"] as const).forEach((k) => {
        const raw = jobsObj[k] as Partial<CareBatchState> | undefined;
        if (raw && typeof raw === "object") {
          next[k] = {
            running: Boolean(raw.running),
            stopping: Boolean(raw.stopping),
            total: Number(raw.total || 0),
            completed: Number(raw.completed || 0),
            failed: Number(raw.failed || 0),
            skipped: Number(raw.skipped || 0),
            active: Number(raw.active || 0),
          };
        }
      });
      return next;
    });
  }, []);
  const fetchCareStatus = useCallback(async () => {
    try {
      const data = await friendsTabAPI.getCareBatchStatus();
      applyCareJobsFromData(data.jobs);
    } catch {
      return;
    }
  }, [applyCareJobsFromData]);
  useEffect(() => {
    if (subTab !== "care" && subTab !== "accept" && subTab !== "bday") return;
    const t = setTimeout(() => {
      void fetchCareStatus();
    }, 0);
    return () => clearTimeout(t);
  }, [subTab, fetchCareStatus]);
  const anyCareRunning = careJobs.accept.running || careJobs.care.running || careJobs.bday.running;
  useEffect(() => {
    if (!anyCareRunning) return;
    const timer = setInterval(() => {
      void fetchCareStatus();
    }, 1200);
    return () => clearInterval(timer);
  }, [anyCareRunning, fetchCareStatus]);
  const stopCareTool = async (tool: CareBatchKey) => {
    if (careStopBusy[tool] || !careJobs[tool].running || careJobs[tool].stopping) return;
    setCareStopBusy((prev) => ({ ...prev, [tool]: true }));
    try {
      const data = await friendsTabAPI.stopCareBatch(tool);
      applyCareJobsFromData(data.jobs);
      if (data.message) toast.info(data.message);
    } catch (err) {
      toast.error(getAPIErrorMessage(err));
    } finally {
      setCareStopBusy((prev) => ({ ...prev, [tool]: false }));
    }
  };
  const hasInitAccsRef = useRef(false);
  const loggedInIDSet = useMemo(
    () => new Set(accounts.filter((a) => a.status === "loggedIn").map((a) => a.id)),
    [accounts]
  );
  useEffect(() => {
    if (accounts.length === 0) return;
    const t = setTimeout(() => {
      const loggedInIDs = accounts.filter((a) => a.status === "loggedIn").map((a) => a.id);
      const loggedSet = new Set(loggedInIDs);
      const initOrPrune = (prev: string[], fallback: string[]) => {
        if (!hasInitAccsRef.current && prev.length === 0) return fallback;
        const next = prev.filter((id) => loggedSet.has(id));
        return next.length === prev.length ? prev : next;
      };
      setCareAccs((prev) => initOrPrune(prev, loggedInIDs[0] ? [loggedInIDs[0]] : []));
      setAcceptAccs((prev) => initOrPrune(prev, loggedInIDs));
      setSuggestAccs((prev) => initOrPrune(prev, loggedInIDs));
      setCancelAccs((prev) => initOrPrune(prev, loggedInIDs));
      setBdayAccs((prev) => initOrPrune(prev, loggedInIDs));
      hasInitAccsRef.current = true;
    }, 0);
    return () => clearTimeout(t);
  }, [accounts]);
  useEffect(() => {
    const handleClickOutside = (ev: MouseEvent) => {
      if (
        careTagWrapperRef.current &&
        !careTagWrapperRef.current.contains(ev.target as Node)
      ) {
        setCareTagDropdownOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);
  const postToolAction = async (url: string, payload: Record<string, unknown>) => {
    try {
      const data = await friendsTabAPI.postToolAction(url, payload);
      if (data?.jobs) applyCareJobsFromData(data.jobs);
      if (data?.message) toast.success(data.message);
      onSwitchToTerminal();
      return true;
    } catch (err) {
      if (axios.isAxiosError(err)) {
        const status = err.response?.status || 500;
        const data = (err.response?.data || {}) as Record<string, unknown>;
        toast.error(formatAPIErrorDetail(data, status));
        if (status === 403) onLicenseInvalid();
        return false;
      }
      toast.error("Ko Thể Kết Nối Tới Local Server: " + getAPIErrorMessage(err));
      return false;
    }
  };
  const carePickerPlan = useMemo(() => {
    const seenUIDs = new Set<string>();
    const plan: Record<string, string[]> = {};
    let totalTargets = 0;
    let skippedDup = 0;
    for (const accID of careAccs) {
      const map = carePickerSelected[accID] || {};
      const names: string[] = [];
      for (const item of Object.values(map)) {
        if (carePickerDedupUID && seenUIDs.has(item.uid)) {
          skippedDup += 1;
          continue;
        }
        seenUIDs.add(item.uid);
        names.push(item.name);
      }
      if (names.length > 0) {
        plan[accID] = names;
        totalTargets += names.length;
      }
    }
    return {
      plan,
      totalTargets,
      skippedDup,
      activeAccCount: Object.keys(plan).length,
    };
  }, [careAccs, carePickerSelected, carePickerDedupUID]);
  const loadCareZaloTags = useCallback(
    async (openAfter = true) => {
      if (careAccs.length === 0) {
        toast.warning("Vui Lòng Chọn Ít Nhất 1 Tài Khoản Zalo Trước Khi Tải Thẻ Phân Loại!");
        return;
      }
      if (openAfter) setCareTagDropdownOpen(true);
      setCareTagLoading(true);
      setCareTagError("");
      setCareTagWarn("");
      try {
        const data = await friendsTabAPI.getCareTags(careAccs);
        const notLogged: string[] = Array.isArray(data.notLoggedInAccounts)
          ? data.notLoggedInAccounts
          : [];
        if (notLogged.length > 0) {
          setCareTagWarn(
            `Tài Khoản [${notLogged.join(", ")}] Đã Hết Phiên Zalo Web — Vui Lòng Vào Quản Lý Tài Khoản Zalo Bấm "Mở / Quét QR" Để Đăng Nhập Lại!`
          );
        }
        const freshTags: CareZaloTagItem[] = Array.isArray(data.tags) ? data.tags : [];
        setCareLoadedTags(freshTags);
        const validTagNames = new Set(freshTags.map((t) => String(t.name || "").trim().toLowerCase()));
        setCareSelectedTags((prev) =>
          prev.filter((name) => validTagNames.has(name.trim().toLowerCase()))
        );
      } catch (err) {
        if (axios.isAxiosError(err)) {
          setCareTagError(
            formatAPIErrorDetail((err.response?.data || {}) as Record<string, unknown>, err.response?.status || 500)
          );
        } else {
          setCareTagError(getAPIErrorMessage(err));
        }
      } finally {
        setCareTagLoading(false);
      }
    },
    [careAccs]
  );
  const toggleCareTagDropdown = async () => {
    const willOpen = !careTagDropdownOpen;
    setCareTagDropdownOpen(willOpen);
    if (willOpen) {
      if (careLoadedTags.length === 0 && !careTagLoading) {
        await loadCareZaloTags(false);
      }
      setTimeout(() => careTagSearchRef.current?.focus(), 30);
    }
  };
  const toggleCareZaloTagChip = (tagName: string, ev?: React.MouseEvent) => {
    if (ev) ev.stopPropagation();
    setCareSelectedTags((prev) =>
      prev.includes(tagName) ? prev.filter((t) => t !== tagName) : [...prev, tagName]
    );
  };
  const clearCareZaloTagSelection = () => {
    setCareSelectedTags([]);
  };
  const filteredCareTags = useMemo(() => {
    const q = normalizeViText(careTagSearch);
    const list = careLoadedTags.filter(
      (t) =>
        !q ||
        normalizeViText(t.name).includes(q) ||
        normalizeViText((t.accounts || []).join(" ")).includes(q)
    );
    return [...list].sort(
      (a, b) =>
        (careSelectedTags.includes(b.name) ? 1 : 0) -
        (careSelectedTags.includes(a.name) ? 1 : 0)
    );
  }, [careLoadedTags, careTagSearch, careSelectedTags]);
  const tagColorByName = useMemo(() => {
    const colorByName: Record<string, string> = {};
    for (const tag of careLoadedTags) colorByName[tag.name] = tag.color;
    return colorByName;
  }, [careLoadedTags]);
  const openFriendCarePickerModal = async () => {
    if (careAccs.length === 0) {
      toast.warning("Vui Lòng Chọn Ít Nhất 1 Tài Khoản Zalo Trước Khi Mở Danh Sách Bạn Bè!");
      return;
    }
    setCarePickerOpen(true);
    setCarePickerLoading(true);
    setCarePickerError("");
    try {
      const data = await friendsTabAPI.getCareFriends(careAccs);
      const loadedAccs: CarePickerAccount[] = Array.isArray(data.accounts) ? data.accounts : [];
      setCarePickerAccounts(loadedAccs);
      setCarePickerActiveAccID((prev) =>
        prev !== "all" && !loadedAccs.some((a) => a.accountID === prev) ? "all" : prev
      );
    } catch (err) {
      if (axios.isAxiosError(err)) {
        setCarePickerError(
          formatAPIErrorDetail((err.response?.data || {}) as Record<string, unknown>, err.response?.status || 500)
        );
      } else {
        setCarePickerError(getAPIErrorMessage(err));
      }
    } finally {
      setCarePickerLoading(false);
    }
  };
  const filteredCarePickerRows = useMemo(() => {
    const q = normalizeViText(carePickerSearch);
    const rows: {
      accountID: string;
      accountName: string;
      uid: string;
      name: string;
      avatar: string;
    }[] = [];
    for (const acc of carePickerAccounts) {
      if (carePickerActiveAccID !== "all" && acc.accountID !== carePickerActiveAccID) continue;
      for (const fr of acc.friends || []) {
        if (q && !normalizeViText(fr.name).includes(q)) continue;
        rows.push({
          accountID: acc.accountID,
          accountName: acc.accountName,
          uid: fr.uid,
          name: fr.name,
          avatar: fr.avatar,
        });
      }
    }
    return rows;
  }, [carePickerAccounts, carePickerActiveAccID, carePickerSearch]);
  const toggleCarePickerFriend = (
    accID: string,
    uid: string,
    name: string,
    isChecked: boolean
  ) => {
    setCarePickerSelected((prev) => {
      const next = { ...prev };
      const accMap = { ...(next[accID] || {}) };
      if (isChecked) {
        accMap[uid] = { uid, name };
        next[accID] = accMap;
      } else {
        delete accMap[uid];
        if (Object.keys(accMap).length === 0) {
          delete next[accID];
        } else {
          next[accID] = accMap;
        }
      }
      return next;
    });
  };
  const selectAllFilteredCareFriends = () => {
    setCarePickerSelected((prev) => {
      const next = { ...prev };
      for (const r of filteredCarePickerRows) {
        const accMap = { ...(next[r.accountID] || {}) };
        accMap[r.uid] = { uid: r.uid, name: r.name };
        next[r.accountID] = accMap;
      }
      return next;
    });
  };
  const clearFilteredCareFriends = () => {
    setCarePickerSelected((prev) => {
      const next = { ...prev };
      for (const r of filteredCarePickerRows) {
        if (!next[r.accountID]) continue;
        const accMap = { ...next[r.accountID] };
        delete accMap[r.uid];
        if (Object.keys(accMap).length === 0) {
          delete next[r.accountID];
        } else {
          next[r.accountID] = accMap;
        }
      }
      return next;
    });
  };
  const clearAllSelectedCareFriends = () => {
    setCarePickerSelected({});
  };
  const handleCareImages = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    if (files.length === 0) return;
    files.forEach((file) => {
      const reader = new FileReader();
      reader.onload = () => {
        setCareImages((prev) => [
          ...prev,
          { filename: file.name, base64: String(reader.result || "") },
        ]);
      };
      reader.readAsDataURL(file);
    });
    e.target.value = "";
  };
  const handleCareFriends = async () => {
    if (busyAction === "care") return;
    const validCareAccs = careAccs.filter((id) => loggedInIDSet.has(id));
    if (validCareAccs.length !== careAccs.length) setCareAccs(validCareAccs);
    if (validCareAccs.length === 0) {
      toast.warning("Vui Lòng Chọn Ít Nhất 1 Tài Khoản Zalo Đã Đăng Nhập");
      return;
    }
    if (!careMsg.trim() && careImages.length === 0) {
      toast.warning("Vui Lòng Nhập Nội Dung Tin Nhắn Hoặc Chọn Ít Nhất 1 Hình Ảnh Đính Kèm!");
      return;
    }
    const rawMin = Number(careDelayMin) || 15;
    const rawMax = Number(careDelayMax) || 35;
    const delayMin = Math.max(3, Math.min(rawMin, rawMax));
    const delayMax = Math.max(delayMin, rawMax);
    const maxCount = Math.max(1, Number(careMax) || 25);
    const zaloTag = careSelectedTags.join(", ");
    const hasExplicitSelection = carePickerPlan.totalTargets > 0;
    const hasTagFilter = Boolean(zaloTag.trim());
    const targetAccs =
      hasExplicitSelection && !hasTagFilter
        ? validCareAccs.filter((id) => (carePickerPlan.plan[id] || []).length > 0)
        : validCareAccs;
    if (targetAccs.length === 0) {
      toast.warning("Chưa Có Tài Khoản Nào Có Bạn Bè Được Chọn!");
      return;
    }
    setBusyAction("care");
    try {
      await postToolAction("/api/tools/careFriends", {
        accountID: targetAccs[0],
        accountIDs: targetAccs,
        sendMode: careMode,
        zaloTagFilter: zaloTag,
        keywordFilter: "",
        exactNameMatch: false,
        perAccountSelectedFriends: hasExplicitSelection ? carePickerPlan.plan : null,
        maxCount: maxCount,
        delayMin: delayMin,
        delayMax: delayMax,
        message: careMsg,
        images: careImages,
        threads: careThreads,
        isHeadless: careHeadless,
      });
    } finally {
      setBusyAction(null);
    }
  };
  const handleAcceptFriends = async () => {
    if (busyAction === "accept") return;
    const validAcceptAccs = acceptAccs.filter((id) => loggedInIDSet.has(id));
    if (validAcceptAccs.length !== acceptAccs.length) setAcceptAccs(validAcceptAccs);
    if (validAcceptAccs.length === 0) {
      toast.warning("Vui Lòng Chọn Ít Nhất 1 Tài Khoản Zalo Đã Đăng Nhập");
      return;
    }
    setBusyAction("accept");
    try {
      await postToolAction("/api/tools/acceptFriends", {
        accountID: validAcceptAccs[0],
        accountIDs: validAcceptAccs,
        maxCount: acceptMax,
        delaySec: acceptDelay,
        welcomeMessage: "",
        threads: acceptThreads,
        isHeadless: acceptHeadless,
      });
    } finally {
      setBusyAction(null);
    }
  };
  const startGrowthTool = async (
    tool: GrowthToolKey,
    url: string,
    payload: Record<string, unknown>
  ) => {
    if (growthStartLockRef.current[tool] || growthJobs[tool].running) {
      return false;
    }
    growthStartLockRef.current[tool] = true;
    setGrowthBusy((prev) => ({ ...prev, [tool]: true }));
    try {
      const data = await friendsTabAPI.startGrowthTool(url, payload);
      if (data.jobs) {
        applyGrowthJobsFromData(data.jobs);
      } else {
        await fetchGrowthStatus();
      }
      if ((data as Record<string, unknown>).message) {
        toast.success(String((data as Record<string, unknown>).message));
      }
      onSwitchToTerminal();
      return true;
    } catch (err) {
      if (axios.isAxiosError(err)) {
        const status = err.response?.status || 500;
        const data = (err.response?.data || {}) as Record<string, unknown>;
        if (data.jobs) applyGrowthJobsFromData(data.jobs);
        toast.error(formatAPIErrorDetail(data, status));
        if (status === 403) onLicenseInvalid();
        await fetchGrowthStatus();
        return false;
      }
      toast.error("Ko Thể Kết Nối Tới Local Server: " + getAPIErrorMessage(err));
      return false;
    } finally {
      growthStartLockRef.current[tool] = false;
      setGrowthBusy((prev) => ({ ...prev, [tool]: false }));
    }
  };
  const stopGrowthTool = async (tool: GrowthToolKey) => {
    if (growthStopLockRef.current[tool] || !growthJobs[tool].running || growthJobs[tool].stopping) {
      return;
    }
    growthStopLockRef.current[tool] = true;
    setGrowthStopBusy((prev) => ({ ...prev, [tool]: true }));
    try {
      const data = await friendsTabAPI.stopGrowthTool(tool);
      if (data.jobs) {
        applyGrowthJobsFromData(data.jobs);
      } else {
        await fetchGrowthStatus();
      }
      if ((data as Record<string, unknown>).message) {
        toast.info(String((data as Record<string, unknown>).message));
      }
    } catch (err) {
      if (axios.isAxiosError(err)) {
        const data = (err.response?.data || {}) as Record<string, unknown>;
        if (data.jobs) applyGrowthJobsFromData(data.jobs);
        else await fetchGrowthStatus();
        toast.error(formatAPIErrorDetail(data, err.response?.status || 500));
      } else {
        toast.error("Ko Thể Kết Nối Tới Local Server: " + getAPIErrorMessage(err));
      }
    } finally {
      growthStopLockRef.current[tool] = false;
      setGrowthStopBusy((prev) => ({ ...prev, [tool]: false }));
    }
  };
  const handleAddSuggestedFriends = async () => {
    const validSuggestAccs = suggestAccs.filter((id) => loggedInIDSet.has(id));
    if (validSuggestAccs.length !== suggestAccs.length) setSuggestAccs(validSuggestAccs);
    if (validSuggestAccs.length === 0) {
      toast.warning("Vui Lòng Chọn Ít Nhất 1 Tài Khoản Zalo Đã Đăng Nhập");
      return;
    }
    if (!Number.isFinite(suggestMax) || suggestMax < 1) {
      toast.warning("Số Lượng Kết Bạn Tối Đa Phải Từ 1 Trở Lên");
      return;
    }
    if (!Number.isFinite(suggestDelay) || suggestDelay < 2) {
      toast.warning("Delay Giữa Mỗi Người Phải Từ 2 Giây Trở Lên");
      return;
    }
    if (suggestThreads !== "all" && (parseInt(suggestThreads, 10) || 1) > validSuggestAccs.length) {
      toast.warning(`Số Luồng Chạy (${parseInt(suggestThreads, 10) || 1}) Ko Được Lớn Hơn Số Tài Khoản Đã Chọn (${validSuggestAccs.length})!`);
      return;
    }
    await startGrowthTool("suggest", "/api/tools/addSuggestedFriends", {
      accountID: validSuggestAccs[0],
      accountIDs: validSuggestAccs,
      maxCount: suggestMax,
      delaySec: suggestDelay,
      welcomeMessage: suggestGreeting,
      threads: suggestThreads,
      isHeadless: suggestHeadless,
      autoCloseBrowser: suggestHeadless ? true : suggestAutoClose,
    });
  };
  const handleCancelRequests = async () => {
    const validCancelAccs = cancelAccs.filter((id) => loggedInIDSet.has(id));
    if (validCancelAccs.length !== cancelAccs.length) setCancelAccs(validCancelAccs);
    if (validCancelAccs.length === 0) {
      toast.warning("Vui Lòng Chọn Ít Nhất 1 Tài Khoản Zalo Đã Đăng Nhập");
      return;
    }
    if (!Number.isFinite(cancelMax) || cancelMax < 1) {
      toast.warning("Số Lượng Thu Hồi Tối Đa Phải Từ 1 Trở Lên");
      return;
    }
    if (!Number.isFinite(cancelDelay) || cancelDelay < 1) {
      toast.warning("Delay Giữa Mỗi Lần Phải Từ 1 Giây Trở Lên");
      return;
    }
    if (cancelThreads !== "all" && (parseInt(cancelThreads, 10) || 1) > validCancelAccs.length) {
      toast.warning(`Số Luồng Chạy (${parseInt(cancelThreads, 10) || 1}) Ko Được Lớn Hơn Số Tài Khoản Đã Chọn (${validCancelAccs.length})!`);
      return;
    }
    await startGrowthTool("cancel", "/api/tools/cancelRequests", {
      accountID: validCancelAccs[0],
      accountIDs: validCancelAccs,
      maxCount: cancelMax,
      delaySec: cancelDelay,
      threads: cancelThreads,
      isHeadless: cancelHeadless,
      autoCloseBrowser: cancelHeadless ? true : cancelAutoClose,
    });
  };
  const handleBirthdayWishes = async () => {
    if (busyAction === "bday") return;
    const validBdayAccs = bdayAccs.filter((id) => loggedInIDSet.has(id));
    if (validBdayAccs.length !== bdayAccs.length) setBdayAccs(validBdayAccs);
    if (validBdayAccs.length === 0) {
      toast.warning("Vui Lòng Chọn Ít Nhất 1 Tài Khoản Zalo Đã Đăng Nhập Thực Hiện!");
      return;
    }
    if (!bdayMsg.trim()) {
      toast.warning("Vui Lòng Nhập Nội Dung Lời Chúc Mừng Sinh Nhật!");
      return;
    }
    setBusyAction("bday");
    try {
      await postToolAction("/api/tools/birthdayWishes", {
        accountID: validBdayAccs[0],
        accountIDs: validBdayAccs,
        wishTemplate: bdayMsg,
        maxCount: bdayMax,
        delaySec: bdayDelay,
        threads: bdayThreads,
        isHeadless: bdayHeadless,
      });
    } finally {
      setBusyAction(null);
    }
  };
  return (
    <section className="space-y-6">
      {subTab === "care" && (
        <div className="space-y-6">
          <TabBanner
            accent="primary"
            icon={<HeartHandshake className="w-5 h-5" />}
            title="Chăm Sóc & Nhắn Tin Hàng Loạt Cho Bạn Bè Trong Danh Bạ"
            description="Tự Động Quét Danh Sách Bạn Bè Hiện Có, Lọc Theo Thẻ Phân Loại Zalo Hoặc Chọn Bạn Bè Cụ Thể Theo Từng Tài Khoản & Gửi Tin Kèm Nhiều Ảnh"
          />
          <div className="flex flex-col gap-6 items-stretch">
            <div className="min-w-0 glassPanel p-6 rounded-2xl space-y-5">
              <SectionHeader step={1} title="Nội Dung Tin Nhắn Chăm Sóc & Hình Ảnh Đính Kèm" />
              <div>
                <label className="block text-xs font-semibold text-foreground mb-1.5">
                  Nội Dung Tin Nhắn Chăm Sóc · Hỗ Trợ Spintax &amp; {`{name}`} = Tên Bạn Bè Trên Zalo
                </label>
                <textarea
                  rows={5}
                  value={careMsg}
                  onChange={(e) => setCareMsg(e.target.value)}
                  placeholder="{Chào|Chúc} {name} {Ngày Mới Tốt Lành|Buổi Sáng Vui Vẻ}! Bên Em Đang Có Chương Trình Ưu Đãi Tri Ân Khách Hàng Thân Thiết..."
                  className="w-full px-4 py-3 rounded-xl bg-card border border-border text-foreground text-xs focus:outline-none focus:border-primary"
                />
              </div>
              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="block text-xs font-semibold text-foreground">
                    Đính Kèm Hình Ảnh
                  </label>
                  {careImages.length > 0 && (
                    <Button variant="ghost"
                      type="button"
                      onClick={() => setCareImages([])}
                      className="text-xs text-destructive hover:text-destructive font-semibold cursor-pointer"
                    >
                      Xóa Tất Cả Ảnh
                    </Button>
                  )}
                </div>
                <div className="p-4 rounded-xl bg-card border border-dashed border-border space-y-2.5 min-h-[110px]">
                  <div className="flex items-center justify-between">
                    <label
                      htmlFor="friendCareImageFile"
                      className="inline-flex items-center space-x-1.5 px-3.5 py-2 rounded-sm bg-primary-soft hover:bg-primary-soft-hover text-primary-soft-foreground    text-xs font-semibold cursor-pointer transition"
                    >
                      <ImagePlus className="w-4 h-4" />
                      <span>+ Chọn Thêm Hình Ảnh</span>
                    </label>
                    <input
                      type="file"
                      id="friendCareImageFile"
                      accept="image/*"
                      multiple
                      onChange={handleCareImages}
                      className="hidden"
                    />
                    <span className="text-xs text-muted-foreground">
                      {careImages.length > 0 ? (
                        <span className="inline-flex items-center gap-1 text-success font-semibold">
                          <Check className="w-3.5 h-3.5" />
                          <span>Đã Chọn {careImages.length} Ảnh</span>
                        </span>
                      ) : (
                        "Chưa Chọn Ảnh Nào"
                      )}
                    </span>
                  </div>
                  {careImages.length > 0 && (
                    <div className="flex flex-wrap gap-2 pt-1">
                      {careImages.map((img, idx) => (
                        <div
                          key={idx}
                          className="relative group w-14 h-14 rounded-lg overflow-hidden border border-border bg-card shrink-0 shadow"
                        >
                          <img
                            src={img.base64}
                            alt={img.filename}
                            title={img.filename}
                            className="w-full h-full object-cover"
                          />
                          <Button variant="ghost"
                            type="button"
                            onClick={() =>
                              setCareImages((prev) => prev.filter((_, i) => i !== idx))
                            }
                            title="Xóa Ảnh Này"
                            className="absolute top-0.5 right-0.5 w-4 h-4 p-0 rounded-full bg-destructive-hover hover:bg-destructive-hover   text-destructive-foreground text-xs font-semibold flex items-center justify-center shadow cursor-pointer"
                          >
                            ×
                          </Button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
            <div className="min-w-0 glassPanel p-6 rounded-2xl space-y-4">
              <SectionHeader step={2} title="Bộ Lọc Danh Bạ & Thông Số Gửi" />
              <div>
                <label className="block text-xs font-semibold text-foreground mb-1.5">
                  Chọn Tài Khoản Zalo Thực Hiện
                </label>
                <AccountSelector
                  accounts={accounts}
                  selectedIDs={careAccs}
                  onChange={setCareAccs}
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-foreground mb-1.5">
                  Phương Thức Gửi
                </label>
                <Select value={careMode} onValueChange={(v) => setCareMode(v ?? "direct")}>
                  <SelectTrigger className="w-full h-10 px-4 rounded-xl bg-card border border-border text-foreground text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="direct">
                      Gửi Trực Tiếp Từng Người · Cá Nhân Hóa {`{name}`} Từng Khách
                    </SelectItem>
                    <SelectItem value="shareForward">
                      Chia Sẻ / Chuyển Tiếp Từ Cloud Của Tôi · 45 Bạn Bè/Lần
                    </SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="relative space-y-1.5" ref={careTagWrapperRef}>
                <div className="flex items-center justify-between">
                  <label className="block text-xs font-semibold text-foreground">
                    Lọc Thẻ Phân Loại Zalo
                  </label>
                  <Button
                    type="button"
                    variant="ghost"
                    disabled={careTagLoading}
                    onClick={() => loadCareZaloTags(true)}
                    className="h-auto inline-flex items-center gap-1 px-2.5 py-1 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover disabled:opacity-60 !text-primary-soft-foreground    !border-0 text-[11px] font-semibold transition cursor-pointer"
                  >
                    <RefreshCw className={`w-3 h-3 ${careTagLoading ? "animate-spin" : ""}`} />
                    <span>{careTagLoading ? "Đang Tải..." : "Tải Thẻ Từ Zalo"}</span>
                  </Button>
                </div>
                <div
                  onClick={toggleCareTagDropdown}
                  className="min-h-[38px] w-full px-3 py-1.5 rounded-xl bg-card hover:border-primary border border-border text-xs cursor-pointer flex items-center justify-between gap-2 transition"
                >
                  <div className="flex flex-wrap items-center gap-1.5 min-w-0 flex-1">
                    {careSelectedTags.length === 0 ? (
                      <span className="text-muted-foreground">Tất Cả Thẻ</span>
                    ) : (
                      careSelectedTags.map((tagName) => {
                        const tagTheme = getZaloTagTheme(tagColorByName[tagName]);
                        return (
                          <span
                            key={tagName}
                            className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md border text-[11px] font-semibold ${tagTheme.chip}`}
                          >
                            <span className={`w-2 h-2 rounded-full shrink-0 ${tagTheme.dot}`} />
                            <span className="truncate max-w-[140px]">{tagName}</span>
                            <Button
                              type="button"
                              variant="ghost"
                              onClick={(ev) => toggleCareZaloTagChip(tagName, ev)}
                              className="h-auto p-0 text-muted-foreground hover:text-destructive font-semibold ml-0.5 cursor-pointer"
                            >
                              ×
                            </Button>
                          </span>
                        );
                      })
                    )}
                  </div>
                  <ChevronDown
                    className={`w-3.5 h-3.5 text-muted-foreground shrink-0 transition-transform ${careTagDropdownOpen ? "rotate-180" : ""
                      }`}
                  />
                </div>
                {careTagDropdownOpen && (
                  <div className="absolute left-0 right-0 mt-1 z-40 rounded-xl bg-card border border-border shadow-2xl overflow-hidden">
                    <div className="p-2 border-b border-border flex items-center gap-1.5 bg-background">
                      <div className="relative flex-1">
                        <Search className="w-3.5 h-3.5 absolute left-2.5 top-2 text-muted-foreground" />
                        <input
                          ref={careTagSearchRef}
                          type="text"
                          value={careTagSearch}
                          onChange={(e) => setCareTagSearch(e.target.value)}
                          placeholder="Tìm Thẻ..."
                          className="w-full pl-8 pr-2.5 py-1.5 rounded-lg bg-card border border-border text-foreground text-xs focus:outline-none focus:border-primary"
                        />
                      </div>
                      <button
                        type="button"
                        onClick={clearCareZaloTagSelection}
                        className="px-2.5 py-1.5 rounded-sm bg-destructive-soft hover:bg-destructive-soft-hover text-destructive-soft-foreground    text-[11px] font-semibold shrink-0 cursor-pointer"
                      >
                        Xóa Chọn
                      </button>
                    </div>
                    <div className="max-h-56 overflow-y-auto p-1.5 space-y-1">
                      {careTagWarn && (
                        <div className="p-2.5 rounded-lg bg-warning-soft border border-warning text-[11px] text-warning-soft-foreground font-medium leading-relaxed flex items-start gap-1.5">
                          <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                          <span>{careTagWarn}</span>
                        </div>
                      )}
                      {careTagLoading ? (
                        <ListItemsSkeleton rows={3} compact />
                      ) : careTagError ? (
                        <div className="p-3 text-center text-[11px] text-destructive">
                          Lỗi Tải Thẻ: {careTagError}
                        </div>
                      ) : careLoadedTags.length === 0 ? (
                        <div className="p-3 text-center text-[11px] text-muted-foreground">
                          Chưa Tìm Thấy Thẻ Phân Loại Nào Trên Các Tài Khoản Đã Chọn
                        </div>
                      ) : filteredCareTags.length === 0 ? (
                        <div className="p-3 text-center text-[11px] text-muted-foreground">
                          Ko Có Thẻ Nào Khớp Từ Khóa &quot;{careTagSearch}&quot;.
                        </div>
                      ) : (
                        filteredCareTags.map((t) => {
                          const active = careSelectedTags.includes(t.name);
                          const tagTheme = getZaloTagTheme(t.color);
                          const accMeta =
                            t.totalAccounts > 1
                              ? t.accountCount === t.totalAccounts
                                ? `${t.accountCount}/${t.totalAccounts} Tài Khoản`
                                : t.accounts?.length === 1
                                  ? t.accounts[0]
                                  : `${t.accountCount}/${t.totalAccounts} Tài Khoản`
                              : "";
                          const cntMeta = t.friendCount > 0 ? `${t.friendCount} Bạn` : "0 Bạn";
                          const sub = [accMeta, cntMeta].filter(Boolean).join(" • ");
                          return (
                            <div
                              key={t.name}
                              onClick={(ev) => toggleCareZaloTagChip(t.name, ev)}
                              title={(t.accounts || []).join(", ")}
                              className={`flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg cursor-pointer text-xs transition ${active
                                ? `border font-semibold ${tagTheme.chip}`
                                : "hover:bg-muted border border-transparent text-foreground"
                                }`}
                            >
                              <div className="flex items-center gap-2 min-w-0">
                                <input
                                  type="checkbox"
                                  checked={active}
                                  onChange={() => { }}
                                  onClick={(ev) => toggleCareZaloTagChip(t.name, ev)}
                                  className="rounded border-border bg-card accent-primary cursor-pointer"
                                />
                                <span className={`w-2.5 h-2.5 rounded-full shrink-0 ${tagTheme.dot}`} />
                                <span className="truncate">{t.name}</span>
                              </div>
                              <span className="text-[10px] text-muted-foreground shrink-0">{sub}</span>
                            </div>
                          );
                        })
                      )}
                    </div>
                  </div>
                )}
              </div>
              <div className="rounded-xl bg-background border border-border p-3 flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="text-xs font-semibold text-foreground flex items-center gap-1.5">
                    <Users className="w-3.5 h-3.5 text-primary shrink-0" />
                    <span>Chọn Bạn Bè Cụ Thể</span>
                  </div>
                  <div className="text-[11px] text-muted-foreground truncate mt-0.5">
                    {carePickerPlan.totalTargets > 0 ? (
                      <span className="inline-flex items-center gap-1 text-success font-semibold">
                        <Check className="w-3.5 h-3.5 shrink-0" />
                        <span>
                          Đã Chọn Đích Danh {carePickerPlan.totalTargets} Bạn Bè ·{" "}
                          {carePickerPlan.activeAccCount} Tài Khoản
                          {carePickerPlan.skippedDup > 0
                            ? ` • Lọc ${carePickerPlan.skippedDup} Trùng`
                            : ""}
                        </span>
                      </span>
                    ) : (
                      "Chưa Chọn Đích Danh · Đang Dùng Bộ Lọc Ở Trên"
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  {carePickerPlan.totalTargets > 0 && (
                    <button
                      type="button"
                      onClick={clearAllSelectedCareFriends}
                      className="px-2.5 py-1.5 rounded-sm bg-destructive-soft hover:bg-destructive-soft-hover text-destructive-soft-foreground    text-[11px] font-semibold transition cursor-pointer"
                    >
                      Xóa
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={openFriendCarePickerModal}
                    className="px-3 py-1.5 rounded-sm bg-primary-soft hover:bg-primary-soft-hover text-primary-soft-foreground    text-xs font-semibold transition cursor-pointer"
                  >
                    Chọn Bạn Bè
                  </button>
                </div>
              </div>
              <div className="flex flex-col gap-3">
                <div>
                  <label className="block text-xs font-semibold text-muted-foreground mb-1">
                    Số Bạn Tối Đa
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={500}
                    value={careMax}
                    onChange={(e) => setCareMax(Number(e.target.value))}
                    className="w-full px-3 py-2 rounded-xl bg-card border border-border text-foreground text-xs"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-muted-foreground mb-1">
                    Delay Min · Giây
                  </label>
                  <input
                    type="number"
                    min={3}
                    value={careDelayMin}
                    onChange={(e) => setCareDelayMin(Number(e.target.value))}
                    className="w-full px-3 py-2 rounded-xl bg-card border border-border text-foreground text-xs"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-muted-foreground mb-1">
                    Delay Max · Giây
                  </label>
                  <input
                    type="number"
                    min={5}
                    value={careDelayMax}
                    onChange={(e) => setCareDelayMax(Number(e.target.value))}
                    className="w-full px-3 py-2 rounded-xl bg-card border border-border text-foreground text-xs"
                  />
                </div>
              </div>
              <div className="flex flex-col gap-3">
                <div>
                  <label className="block text-xs font-semibold text-muted-foreground mb-1">
                    Số Luồng Chạy
                  </label>
                  <ThreadCountSelect
                    value={careThreads}
                    onChange={setCareThreads}
                    maxThreads={careAccs.length}
                    allLabel="Theo Số Tài Khoản Đã Chọn"
                  />
                </div>
                <label className="flex items-center space-x-2.5 px-3.5 py-2 rounded-xl bg-card border border-border cursor-pointer hover:border-primary transition">
                  <input
                    type="checkbox"
                    checked={careHeadless}
                    onChange={(e) => setCareHeadless(e.target.checked)}
                    className="rounded border-border bg-muted accent-primary"
                  />
                  <span className="text-xs font-medium text-foreground">Chạy Ẩn</span>
                </label>
              </div>
              {careJobs.care.running ? (
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-primary-soft  text-xs">
                    <div className="flex items-center space-x-2 text-primary-soft-foreground font-semibold">
                      <span className="w-2 h-2 rounded-full bg-primary animate-pulse" />
                      <span>
                        {careJobs.care.stopping
                          ? "Đang Dừng Mềm Chăm Sóc Bạn Bè..."
                          : `Đang Chạy Chăm Sóc · ${careJobs.care.completed + careJobs.care.failed}/${careJobs.care.total} Tài Khoản (${careJobs.care.active} Luồng)`}
                      </span>
                    </div>
                  </div>
                  <Button
                    variant="ghost"
                    type="button"
                    onClick={() => void stopCareTool("care")}
                    disabled={careJobs.care.stopping || careStopBusy.care}
                    className="w-full h-auto py-3 !rounded-md !bg-destructive-hover hover:!bg-destructive-hover !text-destructive-foreground !border-0 font-semibold text-xs uppercase tracking-wider flex items-center justify-center gap-2 cursor-pointer"
                  >
                    {careJobs.care.stopping || careStopBusy.care ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <Square className="w-4 h-4" />
                    )}
                    <span>{careJobs.care.stopping ? "Đang Dừng..." : "Dừng Hàng Đợi"}</span>
                  </Button>
                </div>
              ) : (
                <ActionButton
                  loading={busyAction === "care"}
                  onClick={handleCareFriends}
                  icon={<Send className="w-4 h-4" />}
                  label="Bắt Đầu Gửi Tin Chăm Sóc Danh Bạ"
                />
              )}
            </div>
          </div>
        </div>
      )}
      {subTab === "accept" && (
        <div className="space-y-6">
          <TabBanner
            accent="primary"
            icon={<UserCheck className="w-5 h-5" />}
            title="Tự Động Duyệt Lời Mời Kết Bạn"
            description="Tự Động Mở Mục Lời Mời Kết Bạn, Cuộn Danh Sách & Duyệt Các Yêu Cầu Đang Chờ Trên Các Tài Khoản Zalo Đã Chọn"
          />
          <div className="flex flex-col gap-6 items-stretch">
            <div className="min-w-0 glassPanel p-6 rounded-2xl space-y-4">
              <SectionHeader step={1} title="Chọn Tài Khoản Zalo Thực Hiện" />
              {!accounts || accounts.length === 0 ? (
                <div className="p-4 text-center rounded-xl border border-border bg-background text-xs text-muted-foreground">
                  Chưa Có Tài Khoản Zalo Nào. Vui Lòng Thêm Tài Khoản Zalo Trước!
                </div>
              ) : (
                <div className="space-y-2">
                  <AccountSelectorFilter
                    query={acceptSelector.query}
                    onQueryChange={acceptSelector.setQuery}
                    selectedCount={acceptAccs.length}
                    totalCount={accounts.length}
                    onSelectAll={acceptSelector.selectAllVisible}
                    onDeselectAll={acceptSelector.deselectAll}
                    onInvert={acceptSelector.invertVisible}
                    onSelectHighlighted={() => acceptSelector.applyHighlighted(true)}
                    onDeselectHighlighted={() => acceptSelector.applyHighlighted(false)}
                  />
                  <AccountSelectorTable
                    accounts={acceptSelector.visibleAccounts}
                    selectedIDs={acceptAccs}
                    highlightedIDs={acceptSelector.highlightedIDs}
                    onToggleSingle={acceptSelector.toggleSingle}
                    onSelectAll={acceptSelector.selectAllVisible}
                    onDeselectAll={acceptSelector.deselectAll}
                    onRowClick={acceptSelector.handleRowClick}
                    onKeyDown={acceptSelector.handleKeyDown}
                  />
                </div>
              )}
            </div>
            <div className="min-w-0 glassPanel p-6 rounded-2xl space-y-5">
              <SectionHeader step={2} title="Tốc Độ & Khởi Chạy" />
              <div className="flex flex-col gap-3.5">
                <div>
                  <label className="block text-xs font-semibold text-muted-foreground mb-1">
                    Số Lượng Duyệt Tối Đa
                  </label>
                  <input
                    type="number"
                    min={1}
                    value={acceptMax}
                    onChange={(e) => setAcceptMax(Number(e.target.value))}
                    className="w-full px-3.5 py-2.5 rounded-xl bg-card border border-border text-foreground text-xs"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-muted-foreground mb-1">
                    Delay Giữa Mỗi Người · Giây
                  </label>
                  <input
                    type="number"
                    min={1}
                    value={acceptDelay}
                    onChange={(e) => setAcceptDelay(Number(e.target.value))}
                    className="w-full px-3.5 py-2.5 rounded-xl bg-card border border-border text-foreground text-xs"
                  />
                </div>
              </div>
              <div className="flex flex-col gap-3.5">
                <div>
                  <label className="block text-xs font-semibold text-muted-foreground mb-1">
                    Số Luồng Chạy
                  </label>
                  <ThreadCountSelect
                    value={acceptThreads}
                    onChange={setAcceptThreads}
                    maxThreads={acceptAccs.length}
                    allLabel="Theo Số Tài Khoản Đã Chọn"
                  />
                </div>
                <label className="flex items-center space-x-2.5 px-3.5 py-2 rounded-xl bg-card border border-border cursor-pointer hover:border-primary transition">
                  <input
                    type="checkbox"
                    checked={acceptHeadless}
                    onChange={(e) => setAcceptHeadless(e.target.checked)}
                    className="rounded border-border bg-muted accent-primary"
                  />
                  <span className="text-xs font-medium text-foreground">Chạy Ẩn</span>
                </label>
              </div>
              {careJobs.accept.running ? (
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-primary-soft  text-xs">
                    <div className="flex items-center space-x-2 text-primary-soft-foreground font-semibold">
                      <span className="w-2 h-2 rounded-full bg-primary animate-pulse" />
                      <span>
                        {careJobs.accept.stopping
                          ? "Đang Dừng Mềm Duyệt Lời Mời..."
                          : `Đang Duyệt Kết Bạn · ${careJobs.accept.completed + careJobs.accept.failed}/${careJobs.accept.total} Tài Khoản (${careJobs.accept.active} Luồng)`}
                      </span>
                    </div>
                  </div>
                  <Button
                    variant="ghost"
                    type="button"
                    onClick={() => void stopCareTool("accept")}
                    disabled={careJobs.accept.stopping || careStopBusy.accept}
                    className="w-full h-auto py-3 !rounded-md !bg-destructive-hover hover:!bg-destructive-hover !text-destructive-foreground !border-0 font-semibold text-xs uppercase tracking-wider flex items-center justify-center gap-2 cursor-pointer"
                  >
                    {careJobs.accept.stopping || careStopBusy.accept ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <Square className="w-4 h-4" />
                    )}
                    <span>{careJobs.accept.stopping ? "Đang Dừng..." : "Dừng Hàng Đợi"}</span>
                  </Button>
                </div>
              ) : (
                <ActionButton
                  loading={busyAction === "accept"}
                  onClick={handleAcceptFriends}
                  icon={<CheckCircle className="w-4 h-4" />}
                  label="Bắt Đầu Tự Động Duyệt Kết Bạn"
                />
              )}
            </div>
          </div>
        </div>
      )}
      {subTab === "suggest" && (
        <div className="space-y-6">
          <TabBanner
            accent="primary"
            icon={<Sparkles className="w-5 h-5" />}
            title="Kết Bạn Theo Gợi Ý Từ Zalo"
            description="Tự Động Quét Danh Sách Gợi Ý Kết Bạn Của Zalo Chung Nhóm Hoặc Chung Danh Bạ Để Gửi Lời Mời Kết Bạn"
          />
          <div className="flex flex-col gap-6 items-stretch">
            <div className="min-w-0 glassPanel p-6 rounded-2xl space-y-4">
              <SectionHeader step={1} title="Lời Chào Kết Bạn Cá Nhân Hóa" />
              <div>
                <label className="block text-xs font-semibold text-foreground mb-1.5">
                  Nội Dung Lời Chào Khi Gửi Kết Bạn · Tối Đa 150 Ký Tự, Hỗ Trợ Spintax &amp; {`{name}`}
                </label>
                <textarea
                  rows={6}
                  value={suggestGreeting}
                  onChange={(e) => setSuggestGreeting(e.target.value)}
                  placeholder="{Chào|Xin Chào} {name}, Mình Thấy Zalo Gợi Ý Kết Bạn, Rất Vui Được Kết Nối Giao Lưu Cùng Bạn Nhé!"
                  className="w-full px-4 py-3 rounded-xl bg-card border border-border text-foreground text-xs focus:outline-none focus:border-primary resize-none"
                />
              </div>
            </div>
            <div className="min-w-0 glassPanel p-6 rounded-2xl space-y-5">
              <SectionHeader step={2} title="Tài Khoản & Giới Hạn Gửi" />
              <div>
                <label className="block text-xs font-semibold text-foreground mb-1.5">
                  Chọn Tài Khoản Zalo Thực Hiện
                </label>
                <AccountSelector
                  accounts={accounts}
                  selectedIDs={suggestAccs}
                  onChange={setSuggestAccs}
                />
              </div>
              <div className="flex flex-col gap-3.5">
                <div>
                  <label className="block text-xs font-semibold text-muted-foreground mb-1">
                    Số Lượng Kết Bạn Tối Đa / Tài Khoản
                  </label>
                  <input
                    type="number"
                    min={1}
                    value={suggestMax}
                    onChange={(e) => setSuggestMax(Number(e.target.value))}
                    className="w-full px-3.5 py-2 rounded-xl bg-card border border-border text-foreground text-xs"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-muted-foreground mb-1">
                    Delay Giữa Mỗi Người · Giây
                  </label>
                  <input
                    type="number"
                    min={2}
                    value={suggestDelay}
                    onChange={(e) => setSuggestDelay(Number(e.target.value))}
                    className="w-full px-3.5 py-2 rounded-xl bg-card border border-border text-foreground text-xs"
                  />
                </div>
              </div>
              <div className="flex flex-col gap-3.5">
                <div>
                  <label className="block text-xs font-semibold text-muted-foreground mb-1">
                    Số Luồng Chạy
                  </label>
                  <ThreadCountSelect
                    value={suggestThreads}
                    onChange={setSuggestThreads}
                    maxThreads={suggestAccs.length}
                    allLabel="Theo Số Tài Khoản Đã Chọn"
                  />
                </div>
                <label className="flex items-center space-x-2.5 px-3.5 py-2 rounded-xl bg-card border border-border cursor-pointer hover:border-primary transition">
                  <input
                    type="checkbox"
                    checked={suggestHeadless}
                    onChange={(e) => {
                      const checked = e.target.checked;
                      setSuggestHeadless(checked);
                      if (checked) setSuggestAutoClose(true);
                    }}
                    className="rounded border-border bg-muted accent-primary"
                  />
                  <span className="text-xs font-medium text-foreground">Chạy Ẩn</span>
                </label>
              </div>
              <label
                className={`flex items-center space-x-2.5 px-3.5 py-2 rounded-xl bg-card border border-border transition ${
                  suggestHeadless ? "cursor-not-allowed opacity-70" : "cursor-pointer hover:border-primary"
                }`}
              >
                <input
                  type="checkbox"
                  checked={suggestHeadless ? true : suggestAutoClose}
                  disabled={suggestHeadless}
                  onChange={(e) => {
                    if (!suggestHeadless) setSuggestAutoClose(e.target.checked);
                  }}
                  className="rounded border-border bg-primary accent-primary"
                />
                <span className="text-xs font-medium text-foreground">
                  Tự Đóng Chrome Khi Xong
                  {suggestHeadless && (
                    <span className="ml-1.5 text-[11px] font-normal text-muted-foreground">
                      (Tự Động Bật Khi Chạy Ẩn)
                    </span>
                  )}
                </span>
              </label>
              {growthJobs.suggest.running ? (
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-primary-soft  text-xs">
                    <div className="flex items-center space-x-2 text-primary-soft-foreground font-semibold">
                      <span className="w-2 h-2 rounded-full bg-primary animate-pulse" />
                      <span>
                        {growthJobs.suggest.stopping
                          ? "Đang Dừng Luồng Kết Bạn Gợi Ý..."
                          : `Đang Chạy Kết Bạn Gợi Ý · ${growthJobs.suggest.accountIDs.length || suggestAccs.length} Tài Khoản...`}
                      </span>
                    </div>
                  </div>
                  <div className="flex flex-col gap-2.5">
                    <Button variant="ghost"
                      type="button"
                      onClick={() => stopGrowthTool("suggest")}
                      disabled={growthJobs.suggest.stopping || growthStopBusy.suggest}
                      className="h-auto py-3 !rounded-md !bg-destructive-hover hover:!bg-destructive-hover   hover:!text-destructive-foreground disabled:opacity-60 disabled:pointer-events-auto disabled:cursor-not-allowed !text-destructive-foreground !border-0 font-semibold text-xs uppercase tracking-wider transition shadow-sm flex items-center justify-center gap-2 cursor-pointer"
                    >
                      {growthJobs.suggest.stopping || growthStopBusy.suggest ? (
                        <Loader2 className="w-4 h-4 animate-spin" />
                      ) : (
                        <Square className="w-4 h-4" />
                      )}
                      <span>
                        {growthJobs.suggest.stopping || growthStopBusy.suggest
                          ? "Đang Dừng..."
                          : "Dừng Ngay"}
                      </span>
                    </Button>
                    <Button variant="ghost"
                      type="button"
                      onClick={onSwitchToTerminal}
                      className="h-auto py-3 rounded-xl bg-muted hover:bg-muted-hover border border-border text-foreground font-semibold text-xs uppercase tracking-wider transition flex items-center justify-center space-x-2 cursor-pointer"
                    >
                      <Terminal className="w-4 h-4 text-primary" />
                      <span>Xem Terminal</span>
                    </Button>
                  </div>
                </div>
              ) : (
                <ActionButton
                  loading={growthBusy.suggest}
                  onClick={handleAddSuggestedFriends}
                  icon={<UserPlus className="w-4 h-4" />}
                  label="Chạy Kết Bạn Theo Gợi Ý Zalo"
                />
              )}
            </div>
          </div>
        </div>
      )}
      {subTab === "cancel" && (
        <div className="space-y-6">
          <TabBanner
            accent="primary"
            icon={<UserX className="w-5 h-5" />}
            title="Thu Hồi Lời Mời Kết Bạn Đã Gửi"
            description="Giải Phóng Giới Hạn Danh Sách Chờ Kết Bạn Tối Đa 1.000 Lời Mời Đang Chờ Để Tài Khoản Tiếp Tục Đi Kết Bạn Mới"
          />
          <div className="flex flex-col gap-6 items-stretch">
            <div className="min-w-0 glassPanel p-6 rounded-2xl space-y-5">
              <SectionHeader
                step={1}
                title="Cấu Hình Thu Hồi Lời Mời Đã Gửi"
              />
              <div>
                <label className="block text-xs font-semibold text-foreground mb-1.5">
                  Chọn Tài Khoản Zalo Thực Hiện
                </label>
                <AccountSelector
                  accounts={accounts}
                  selectedIDs={cancelAccs}
                  onChange={setCancelAccs}
                />
              </div>
              <div className="flex flex-col gap-3.5">
                <div>
                  <label className="block text-xs font-semibold text-muted-foreground mb-1">
                    Số Lượng Thu Hồi Tối Đa / Tài Khoản
                  </label>
                  <input
                    type="number"
                    min={1}
                    value={cancelMax}
                    onChange={(e) => setCancelMax(Number(e.target.value))}
                    className="w-full px-3.5 py-2 rounded-xl bg-card border border-border text-foreground text-xs"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-muted-foreground mb-1">
                    Delay Giữa Mỗi Lần · Giây
                  </label>
                  <input
                    type="number"
                    min={1}
                    value={cancelDelay}
                    onChange={(e) => setCancelDelay(Number(e.target.value))}
                    className="w-full px-3.5 py-2 rounded-xl bg-card border border-border text-foreground text-xs"
                  />
                </div>
              </div>
              <div className="flex flex-col gap-3.5">
                <div>
                  <label className="block text-xs font-semibold text-muted-foreground mb-1">
                    Số Luồng Chạy
                  </label>
                  <ThreadCountSelect
                    value={cancelThreads}
                    onChange={setCancelThreads}
                    maxThreads={cancelAccs.length}
                    allLabel="Theo Số Tài Khoản Đã Chọn"
                  />
                </div>
                <label className="flex items-center space-x-2.5 px-3.5 py-2 rounded-xl bg-card border border-border cursor-pointer hover:border-primary transition">
                  <input
                    type="checkbox"
                    checked={cancelHeadless}
                    onChange={(e) => {
                      const checked = e.target.checked;
                      setCancelHeadless(checked);
                      if (checked) setCancelAutoClose(true);
                    }}
                    className="rounded border-border bg-muted accent-primary"
                  />
                  <span className="text-xs font-medium text-foreground">Chạy Ẩn</span>
                </label>
              </div>
              <label
                className={`flex items-center space-x-2.5 px-3.5 py-2 rounded-xl bg-card border border-border transition ${
                  cancelHeadless ? "cursor-not-allowed opacity-70" : "cursor-pointer hover:border-primary"
                }`}
              >
                <input
                  type="checkbox"
                  checked={cancelHeadless ? true : cancelAutoClose}
                  disabled={cancelHeadless}
                  onChange={(e) => {
                    if (!cancelHeadless) setCancelAutoClose(e.target.checked);
                  }}
                  className="rounded border-border bg-muted accent-primary"
                />
                <span className="text-xs font-medium text-foreground">
                  Tự Đóng Chrome Khi Xong
                  {cancelHeadless && (
                    <span className="ml-1.5 text-[11px] font-normal text-muted-foreground">
                      (Tự Động Bật Khi Chạy Ẩn)
                    </span>
                  )}
                </span>
              </label>
              {growthJobs.cancel.running ? (
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-primary-soft  text-xs">
                    <div className="flex items-center space-x-2 text-primary-soft-foreground font-semibold">
                      <span className="w-2 h-2 rounded-full bg-warning animate-pulse" />
                      <span>
                        {growthJobs.cancel.stopping
                          ? "Đang Dừng Luồng Thu Hồi Lời Mời..."
                          : `Đang Chạy Thu Hồi Lời Mời · ${growthJobs.cancel.accountIDs.length || cancelAccs.length} Tài Khoản...`}
                      </span>
                    </div>
                  </div>
                  <div className="flex flex-col gap-2.5">
                    <Button variant="ghost"
                      type="button"
                      onClick={() => stopGrowthTool("cancel")}
                      disabled={growthJobs.cancel.stopping || growthStopBusy.cancel}
                      className="h-auto py-3 !rounded-md !bg-destructive-hover hover:!bg-destructive-hover   hover:!text-destructive-foreground disabled:opacity-60 disabled:pointer-events-auto disabled:cursor-not-allowed !text-destructive-foreground !border-0 font-semibold text-xs uppercase tracking-wider transition shadow-sm flex items-center justify-center gap-2 cursor-pointer"
                    >
                      {growthJobs.cancel.stopping || growthStopBusy.cancel ? (
                        <Loader2 className="w-4 h-4 animate-spin" />
                      ) : (
                        <Square className="w-4 h-4" />
                      )}
                      <span>
                        {growthJobs.cancel.stopping || growthStopBusy.cancel
                          ? "Đang Dừng..."
                          : "Dừng Ngay"}
                      </span>
                    </Button>
                    <Button variant="ghost"
                      type="button"
                      onClick={onSwitchToTerminal}
                      className="h-auto py-3 rounded-xl bg-muted hover:bg-muted-hover border border-border text-foreground font-semibold text-xs uppercase tracking-wider transition flex items-center justify-center space-x-2 cursor-pointer"
                    >
                      <Terminal className="w-4 h-4 text-primary" />
                      <span>Xem Terminal</span>
                    </Button>
                  </div>
                </div>
              ) : (
                <ActionButton
                  loading={growthBusy.cancel}
                  onClick={handleCancelRequests}
                  icon={<XCircle className="w-4 h-4" />}
                  label="Bắt Đầu Thu Hồi Lời Mời Đã Gửi"
                />
              )}
            </div>
            <div className="min-w-0 flex flex-col space-y-6">
              <div className="glassPanel p-6 rounded-2xl space-y-4">
                <SectionHeader
                  step={2}
                  title="Tại Sao Cần Thu Hồi Lời Mời Định Kỳ?"
                />
                <div className="space-y-3 text-xs text-foreground leading-relaxed">
                  <div className="p-3.5 rounded-xl bg-background border border-border">
                    <span className="font-semibold text-primary">1. Tránh Đầy Bộ Nhớ Chờ Kết Bạn:</span> Mỗi Tài Khoản Zalo Khi Gửi Lời Mời Kết Bạn Quá Nhiều Mà Khách Chưa Đồng Ý Sẽ Bị Báo Lỗi{" "}
                    <span className="italic">&quot;Danh Sách Lời Mời Kết Bạn Đã Đầy&quot;</span>
                  </div>
                  <div className="p-3.5 rounded-xl bg-background border border-border">
                    <span className="font-semibold text-success">2. Cơ Chế Tự Động:</span> Bot Sẽ Tự Động Vào Mục{" "}
                    <span className="font-semibold">Danh Bạ → Lời Mời Kết Bạn → Lời Mời Đã Gửi</span>, Tự Cuộn Danh Sách &amp; Bấm Thu Hồi Lần Lượt Theo Số Lượng Bạn Cài Đặt
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
      {subTab === "bday" && (
        <div className="space-y-6">
          <TabBanner
            accent="primary"
            icon={<Cake className="w-5 h-5" />}
            title="Tự Động Chúc Mừng Sinh Nhật Bạn Bè Hôm Nay"
            description="Tự Động Kiểm Tra Thông Báo Sinh Nhật Hôm Nay Trên Zalo & Gửi Lời Chúc Mừng Cá Nhân Hóa Giữ Tương Tác Với Khách Hàng"
          />
          <div className="flex flex-col gap-6 items-stretch">
            <div className="min-w-0 glassPanel p-6 rounded-2xl space-y-4">
              <SectionHeader step={1} title="Mẫu Lời Chúc Mừng Sinh Nhật Cá Nhân Hóa" />
              <div>
                <label className="block text-xs font-semibold text-foreground mb-1.5">
                  Nội Dung Lời Chúc Sinh Nhật · Hỗ Trợ Spintax &amp; {`{name}`} = Tên Bạn Bè
                </label>
                <textarea
                  rows={6}
                  value={bdayMsg}
                  onChange={(e) => setBdayMsg(e.target.value)}
                  className="w-full px-4 py-3 rounded-xl bg-card border border-border text-foreground text-xs focus:outline-none focus:border-primary"
                />
              </div>
            </div>
            <div className="min-w-0 glassPanel p-6 rounded-2xl space-y-5">
              <SectionHeader step={2} title="Tài Khoản & Số Lượng Chúc" />
              <div>
                <label className="block text-xs font-semibold text-foreground mb-1.5">
                  Chọn Tài Khoản Zalo Thực Hiện
                </label>
                <AccountSelector
                  accounts={accounts}
                  selectedIDs={bdayAccs}
                  onChange={setBdayAccs}
                />
              </div>
              <div className="flex flex-col gap-3.5">
                <div>
                  <label className="block text-xs font-semibold text-muted-foreground mb-1">
                    Số Người Chúc Tối Đa
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={100}
                    value={bdayMax}
                    onChange={(e) => setBdayMax(Number(e.target.value))}
                    className="w-full px-3.5 py-2 rounded-xl bg-card border border-border text-foreground text-xs"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-muted-foreground mb-1">
                    Delay Giữa Mỗi Người · Giây
                  </label>
                  <input
                    type="number"
                    min={3}
                    value={bdayDelay}
                    onChange={(e) => setBdayDelay(Number(e.target.value))}
                    className="w-full px-3.5 py-2 rounded-xl bg-card border border-border text-foreground text-xs"
                  />
                </div>
              </div>
              <div className="flex flex-col gap-3.5">
                <div>
                  <label className="block text-xs font-semibold text-muted-foreground mb-1">
                    Số Luồng Chạy
                  </label>
                  <ThreadCountSelect
                    value={bdayThreads}
                    onChange={setBdayThreads}
                    maxThreads={bdayAccs.length}
                    allLabel="Theo Số Tài Khoản Đã Chọn"
                  />
                </div>
                <label className="flex items-center space-x-2.5 px-3.5 py-2 rounded-xl bg-card border border-border cursor-pointer hover:border-primary transition">
                  <input
                    type="checkbox"
                    checked={bdayHeadless}
                    onChange={(e) => setBdayHeadless(e.target.checked)}
                    className="rounded border-border bg-muted accent-primary"
                  />
                  <span className="text-xs font-medium text-foreground">Chạy Ẩn</span>
                </label>
              </div>
              {careJobs.bday.running ? (
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-primary-soft  text-xs">
                    <div className="flex items-center space-x-2 text-primary-soft-foreground font-semibold">
                      <span className="w-2 h-2 rounded-full bg-primary animate-pulse" />
                      <span>
                        {careJobs.bday.stopping
                          ? "Đang Dừng Mềm Chúc Mừng Sinh Nhật..."
                          : `Đang Chúc Sinh Nhật · ${careJobs.bday.completed + careJobs.bday.failed}/${careJobs.bday.total} Tài Khoản (${careJobs.bday.active} Luồng)`}
                      </span>
                    </div>
                  </div>
                  <Button
                    variant="ghost"
                    type="button"
                    onClick={() => void stopCareTool("bday")}
                    disabled={careJobs.bday.stopping || careStopBusy.bday}
                    className="w-full h-auto py-3 !rounded-md !bg-destructive-hover hover:!bg-destructive-hover !text-destructive-foreground !border-0 font-semibold text-xs uppercase tracking-wider flex items-center justify-center gap-2 cursor-pointer"
                  >
                    {careJobs.bday.stopping || careStopBusy.bday ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <Square className="w-4 h-4" />
                    )}
                    <span>{careJobs.bday.stopping ? "Đang Dừng..." : "Dừng Hàng Đợi"}</span>
                  </Button>
                </div>
              ) : (
                <ActionButton
                  loading={busyAction === "bday"}
                  onClick={handleBirthdayWishes}
                  icon={<Gift className="w-4 h-4" />}
                  label="Quét & Gửi Chúc Mừng Sinh Nhật"
                />
              )}
            </div>
          </div>
        </div>
      )}
      <Dialog open={carePickerOpen} onOpenChange={setCarePickerOpen}>
        <DialogContent className="sm:max-w-4xl h-[80vh] max-h-[680px] bg-card border border-border rounded-2xl p-0 shadow-2xl flex flex-col gap-0 overflow-hidden">
          <DialogHeader className="px-5 py-3.5 border-b border-border flex flex-col gap-0.5 bg-background text-left">
            <DialogTitle className="text-xs font-semibold text-foreground">
              Chọn Bạn Bè Cụ Thể Theo Từng Tài Khoản Zalo
            </DialogTitle>
            <DialogDescription className="text-[11px] text-muted-foreground">
              Tìm Kiếm Ko Phân Biệt Dấu • Hỗ Trợ Nhiều Tài Khoản Cùng Lúc • Tự Động Chống Gửi Trùng Khách
            </DialogDescription>
          </DialogHeader>
          <div className="flex-1 min-h-0 grid grid-cols-1 sm:grid-cols-12 grid-rows-[minmax(0,35%)_minmax(0,1fr)] sm:grid-rows-1">
            <div className="sm:col-span-4 border-b sm:border-b-0 sm:border-r border-border bg-background flex flex-col min-h-0">
              <div className="px-3.5 py-2.5 border-b border-border text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                Tài Khoản Zalo Đã Chọn
              </div>
              <div className="flex-1 overflow-y-auto p-2 space-y-1">
                {(() => {
                  const totalFriends = carePickerAccounts.reduce(
                    (s, a) => s + (a.friends || []).length,
                    0
                  );
                  const totalSel = carePickerAccounts.reduce(
                    (s, a) => s + Object.keys(carePickerSelected[a.accountID] || {}).length,
                    0
                  );
                  return (
                    <>
                      <button
                        type="button"
                        onClick={() => setCarePickerActiveAccID("all")}
                        className={`w-full text-left px-3 py-2 rounded-sm text-xs flex items-center justify-between transition cursor-pointer ${carePickerActiveAccID === "all"
                          ? "bg-primary-soft hover:bg-primary-soft-hover text-primary-soft-foreground    font-semibold"
                          : "hover:bg-muted text-foreground"
                          }`}
                      >
                        <span className="truncate">
                          Tất Cả · {carePickerAccounts.length} Tài Khoản
                        </span>
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-card border border-border text-primary-soft-foreground font-semibold shrink-0">
                          {totalSel}/{totalFriends}
                        </span>
                      </button>
                      {carePickerAccounts.map((acc) => {
                        const cnt = (acc.friends || []).length;
                        const selCnt = Object.keys(
                          carePickerSelected[acc.accountID] || {}
                        ).length;
                        const active = carePickerActiveAccID === acc.accountID;
                        return (
                          <button
                            key={acc.accountID}
                            type="button"
                            onClick={() => setCarePickerActiveAccID(acc.accountID)}
                            className={`w-full text-left px-3 py-2 rounded-sm text-xs flex items-center justify-between gap-2 transition cursor-pointer ${active
                              ? "bg-primary-soft hover:bg-primary-soft-hover text-primary-soft-foreground    font-semibold"
                              : "hover:bg-muted text-foreground"
                              }`}
                          >
                            <span className="truncate">{acc.accountName}</span>
                            <span
                              className={`text-[10px] px-1.5 py-0.5 rounded font-semibold shrink-0 ${selCnt > 0
                                ? "bg-success-soft text-success-soft-foreground  "
                                : "bg-card border border-border text-muted-foreground"
                                }`}
                            >
                              {selCnt}/{cnt}
                            </span>
                          </button>
                        );
                      })}
                    </>
                  );
                })()}
              </div>
            </div>
            <div className="sm:col-span-8 flex flex-col min-h-0 bg-card">
              <div className="p-3 border-b border-border space-y-2.5 bg-background">
                <div className="flex items-center gap-2">
                  <div className="relative flex-1">
                    <Search className="w-3.5 h-3.5 absolute left-3 top-2.5 text-muted-foreground" />
                    <input
                      type="text"
                      value={carePickerSearch}
                      onChange={(e) => setCarePickerSearch(e.target.value)}
                      placeholder="Gõ Tên Bạn Bè Cần Tìm..."
                      className="w-full pl-8 pr-3.5 py-2 rounded-xl bg-card border border-border text-foreground text-xs focus:outline-none focus:border-primary"
                    />
                  </div>
                  <button
                    type="button"
                    onClick={selectAllFilteredCareFriends}
                    className="px-2.5 py-2 rounded-sm bg-primary-soft hover:bg-primary-soft-hover text-primary-soft-foreground    text-[11px] font-semibold shrink-0 cursor-pointer"
                  >
                    Chọn Đang Lọc
                  </button>
                  <button
                    type="button"
                    onClick={clearFilteredCareFriends}
                    className="px-2.5 py-2 rounded-sm bg-muted hover:bg-muted-hover/80 border border-border text-foreground text-[11px] font-semibold shrink-0 cursor-pointer"
                  >
                    Bỏ Đang Lọc
                  </button>
                </div>
                <div className="flex items-center justify-between text-[11px]">
                  <label className="inline-flex items-center gap-1.5 cursor-pointer select-none text-success font-medium">
                    <input
                      type="checkbox"
                      checked={carePickerDedupUID}
                      onChange={(e) => setCarePickerDedupUID(e.target.checked)}
                      className="rounded border-border bg-card accent-primary cursor-pointer"
                    />
                    <span>Tránh Gửi Trùng 1 Khách Từ Nhiều Tài Khoản</span>
                  </label>
                  <button
                    type="button"
                    onClick={clearAllSelectedCareFriends}
                    className="text-destructive hover:text-destructive font-semibold cursor-pointer"
                  >
                    Bỏ Chọn Tất Cả
                  </button>
                </div>
              </div>
              <div className="flex-1 overflow-y-auto p-2.5 space-y-1">
                {carePickerLoading ? (
                  <ListItemsSkeleton rows={5} showAvatar />
                ) : carePickerError ? (
                  <div className="p-8 text-center text-xs text-destructive">
                    Ko Thể Tải Danh Bạ: {carePickerError}
                  </div>
                ) : filteredCarePickerRows.length === 0 ? (
                  <div className="p-8 text-center text-xs text-muted-foreground">
                    Ko Tìm Thấy Bạn Bè Nào Khớp. Nếu Danh Bạ Trống, Hãy Bấm Đồng Bộ Danh Bạ Ở Mục Quản Lý Tài Khoản Zalo
                  </div>
                ) : (
                  <>
                    {filteredCarePickerRows.slice(0, 300).map((r) => {
                      const checked = Boolean(
                        carePickerSelected[r.accountID] &&
                        carePickerSelected[r.accountID][r.uid]
                      );
                      const avatarURL = normalizeZaloMediaURL(r.avatar);
                      const initial = (r.name || "?").trim().charAt(0).toUpperCase();
                      return (
                        <label
                          key={`${r.accountID}_${r.uid}`}
                          className={`flex items-center justify-between gap-2.5 px-3 py-2 rounded-xl cursor-pointer transition ${checked
                            ? "bg-primary-soft border border-primary"
                            : "bg-background hover:bg-muted border border-border"
                            }`}
                        >
                          <div className="flex items-center gap-2.5 min-w-0">
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={(e) =>
                                toggleCarePickerFriend(
                                  r.accountID,
                                  r.uid,
                                  r.name,
                                  e.target.checked
                                )
                              }
                              className="rounded border-border bg-card accent-primary cursor-pointer"
                            />
                            {avatarURL && avatarURL.startsWith("http") ? (
                              <img
                                src={avatarURL}
                                alt={r.name}
                                className="w-8 h-8 rounded-full object-cover border border-border shrink-0 bg-muted"
                              />
                            ) : (
                              <div className="w-8 h-8 rounded-full bg-primary-soft border border-primary flex items-center justify-center text-xs font-semibold text-primary-soft-foreground shrink-0">
                                {initial}
                              </div>
                            )}
                            <div className="min-w-0">
                              <div className="text-xs font-semibold text-foreground truncate">
                                {r.name}
                              </div>
                              <div className="text-[10px] text-muted-foreground font-mono truncate">
                                UID: {r.uid}
                              </div>
                            </div>
                          </div>
                          <span className="text-[10px] px-2 py-0.5 rounded-md bg-card border border-border text-muted-foreground shrink-0 max-w-[140px] truncate">
                            {r.accountName}
                          </span>
                        </label>
                      );
                    })}
                    {filteredCarePickerRows.length > 300 && (
                      <div className="p-2 text-center text-[11px] text-muted-foreground">
                        Đang Hiện 300/{filteredCarePickerRows.length} Kết Quả — Hãy Gõ Thêm Từ Khóa Để Thu Hẹp
                      </div>
                    )}
                  </>
                )}
              </div>
            </div>
          </div>
          <div className="px-5 py-3 border-t border-border bg-background flex items-center justify-between">
            <div className="text-xs text-foreground">
              {carePickerPlan.totalTargets > 0 ? (
                <>
                  <span className="text-success font-semibold">
                    Đã Chọn {carePickerPlan.totalTargets} Bạn Bè
                  </span>{" "}
                  Trên{" "}
                  <span className="text-primary-soft-foreground font-semibold">
                    {carePickerPlan.activeAccCount} Tài Khoản
                  </span>
                  {carePickerPlan.skippedDup > 0 && (
                    <span className="text-muted-foreground">
                      {" "}
                      · Đã Tự Lọc Bỏ {carePickerPlan.skippedDup} Lượt Trùng UID
                    </span>
                  )}
                </>
              ) : (
                "Chưa Chọn Bạn Bè Cụ Thể · Sẽ Dùng Bộ Lọc Thẻ Phân Loại Zalo"
              )}
            </div>
            <div className="flex items-center gap-2">
              <Button
                type="button"
                variant="ghost"
                onClick={() => setCarePickerOpen(false)}
                className="h-auto px-4 py-2 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold transition shadow-sm cursor-pointer"
              >
                Xác Nhận Danh Sách
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </section>
  );
}