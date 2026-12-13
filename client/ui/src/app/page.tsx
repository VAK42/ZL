"use client";
import { CampaignItem, CampaignSubTab, FriendSubTab, GroupSubTab, InboxMessage, LicenseInfo, LicenseNotice, LogItem, ProxyCheckStatus, ProxyItem, TabID, UpdateInfo, ZaloAccount } from "@/types/zalo";
import { Breadcrumb, BreadcrumbItem, BreadcrumbLink, BreadcrumbList, BreadcrumbPage, BreadcrumbSeparator } from "@/components/ui/breadcrumb";
import { AppendDataModal, CloneCampaignModal, EditCampaignModal, TargetsModal } from "@/components/modals/CampaignModals";
import { GroupFriendJobResponse, GroupMessageJobResponse } from "@/components/tabs/GroupsTab/types/groupTab.types";
import { Alert, AlertAction, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { AddAccountModal, EditAccountModal } from "@/components/modals/AccountModals";
import { GroupProgressEntry, TerminalTab } from "@/components/tabs/TerminalTab";
import { APIClient, getAPIErrorMessage, getWSLogsURL } from "@/API/axios";
import { invalidateGroupQuotas, invalidateJoinedGroups } from "@/API/SWR";
import React, { useCallback, useEffect, useRef, useState } from "react";
import { InboxAIBotModal } from "@/components/modals/InboxAIBotModal";
import { ContactsModal } from "@/components/modals/ContactsModal";
import { GroupsTab } from "@/components/tabs/GroupsTab/GroupsTab";
import { AlertCircle, CheckCircle2, Cpu, Menu, X } from "lucide-react";
import { CampaignsTab } from "@/components/tabs/CampaignsTab";
import { DashboardTab } from "@/components/tabs/DashboardTab";
import { LogoutModal } from "@/components/modals/LogoutModal";
import { CloudBackupModal } from "@/components/modals/CloudBackupModal";
import { UpdateModal } from "@/components/modals/UpdateModal";
import { AccountsTab } from "@/components/tabs/AccountsTab";
import { ProxyModal } from "@/components/modals/ProxyModal";
import { FriendsTab } from "@/components/tabs/FriendsTab";
import { ProxiesTab } from "@/components/tabs/ProxiesTab";
import { useConfirm } from "@/components/ConfirmProvider";
import { WarmupTab } from "@/components/tabs/WarmupTab";
import { ThemeToggle } from "@/components/ThemeToggle";
import { parseZaloMsg } from "@/lib/zaloMessage";
import { NotificationCenter } from "@/components/NotificationCenter";
import {
  closeAllActiveNotifications,
  defaultPushPrefs,
  getNotificationPermission,
  loadPushPrefs,
  PushCategory,
  PushNotificationItem,
  PushNotificationPrefs,
  PushTone,
  requestNotificationPermission,
  savePushPrefs,
  sendDesktopNotification,
} from "@/lib/pushNotifications";
import { InboxTab } from "@/components/tabs/InboxTab";
import { Skeleton } from "@/components/ui/skeleton";
import { LoginPage } from "@/components/LoginPage";
import { Button } from "@/components/ui/button";
import { Sidebar } from "@/components/Sidebar";
import { toast } from "sonner";
const tabLabels: Record<TabID, string> = {
  dashboard: "Bảng Điều Khiển Tổng Quan",
  accounts: "Quản Lý Tài Khoản Zalo & Profile Chromium",
  inbox: "Quản Lý Tin Nhắn Tập Trung",
  proxies: "Cấu Hình & Quản Lý Proxy",
  campaigns: "Chiến Dịch Gửi Tin",
  groups: "Quản Trị Group Zalo",
  friends: "Kết Bạn & Chăm Sóc",
  warmup: "Nuôi Tài Khoản Tương Tác Chéo",
  terminal: "Nhật Ký Tác Vụ Realtime",
};
const subLabels: Record<string, string> = {
  "campaigns-create": "Tạo Chiến Dịch SĐT Mới",
  "campaigns-list": "Danh Sách Chiến Dịch Đang Có",
  "groups-scrape": "Quét & Chăm Sóc Thành Viên Nhóm",
  "groups-send": "Gửi Tin & Ảnh Hàng Loạt Vào Nhóm",
  "groups-invite": "Kéo / Mời Bạn Bè Tham Gia Nhóm",
  "groups-join": "Tham Gia Nhóm Hàng Loạt Qua Link",
  "friends-care": "Nhắn Tin Chăm Sóc Danh Bạ Bạn Bè",
  "friends-accept": "Tự Động Duyệt Lời Mời Kết Bạn",
  "friends-suggest": "Kết Bạn Theo Gợi Ý Từ Zalo",
  "friends-cancel": "Thu Hồi Lời Mời Kết Bạn Đã Gửi",
  "friends-bday": "Tự Động Chúc Mừng Sinh Nhật Bạn Bè",
};
export default function HomePage() {
  const confirm = useConfirm();
  const [activeTab, setActiveTab] = useState<TabID>("dashboard");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  useEffect(() => {
    if (!mobileMenuOpen) return;
    const onKey = (event: KeyboardEvent) => { if (event.key === "Escape") setMobileMenuOpen(false); };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [mobileMenuOpen]);
  const [campaignSub, setCampaignSub] = useState<CampaignSubTab>("create");
  const [groupSub, setGroupSub] = useState<GroupSubTab>("scrape");
  const [friendSub, setFriendSub] = useState<FriendSubTab>("care");
  const [openDropdowns, setOpenDropdowns] = useState<Record<string, boolean>>({});
  const [license, setLicense] = useState<LicenseInfo | null>(null);
  const [licenseChecked, setLicenseChecked] = useState(false);
  const [accounts, setAccounts] = useState<ZaloAccount[]>([]);
  const [maxAllowedAccounts, setMaxAllowedAccounts] = useState(0);
  const [proxies, setProxies] = useState<ProxyItem[]>([]);
  const [initialLoading, setInitialLoading] = useState(true);
  const [proxyCheckMap, setProxyCheckMap] = useState<Record<string, ProxyCheckStatus>>({});
  const [checkingAccountIDs, setCheckingAccountIDs] = useState<Record<string, boolean>>({});
  const [campaigns, setCampaigns] = useState<CampaignItem[]>([]);
  const [warmupRunning, setWarmupRunning] = useState(false);
  const [autoReplyRunning, setAutoReplyRunning] = useState(false);
  const [logs, setLogs] = useState<LogItem[]>([]);
  const [groupFriendProgress, setGroupFriendProgress] =
    useState<GroupProgressEntry<GroupFriendJobResponse> | null>(null);
  const [groupMessageProgress, setGroupMessageProgress] =
    useState<GroupProgressEntry<GroupMessageJobResponse> | null>(null);
  const handleGroupFriendJobChange = useCallback(
    (job: GroupFriendJobResponse | null, stop?: () => void) => {
      setGroupFriendProgress(job ? { job, onStop: stop ?? (() => {}) } : null);
    },
    []
  );
  const handleGroupMessageJobChange = useCallback(
    (job: GroupMessageJobResponse | null, stop?: () => void) => {
      setGroupMessageProgress(job ? { job, onStop: stop ?? (() => {}) } : null);
    },
    []
  );
  const [installedVersion, setInstalledVersion] = useState("1.0.0");
  const [inboxUnreadTotal, setInboxUnreadTotal] = useState(0);
  const [accountStatusVersion, setAccountStatusVersion] = useState(0);
  const [realtimeInboxEvent, setRealtimeInboxEvent] = useState<{
    accountID?: string;
    convID?: string;
    msg?: InboxMessage;
  } | null>(null);
  const [addAccountOpen, setAddAccountOpen] = useState(false);
  const [editingAccount, setEditingAccount] = useState<ZaloAccount | null>(null);
  const [contactsModalTarget, setContactsModalTarget] = useState<{
    account: ZaloAccount;
    tab: "friends" | "groups";
  } | null>(null);
  const [aiBotModalOpen, setAIBotModalOpen] = useState(false);
  const [proxyModalOpen, setProxyModalOpen] = useState(false);
  const [editingProxy, setEditingProxy] = useState<ProxyItem | null>(null);
  const [appendCampID, setAppendCampID] = useState<string | null>(null);
  const [cloneCampID, setCloneCampID] = useState<string | null>(null);
  const [editCampID, setEditCampID] = useState<string | null>(null);
  const [targetsCampID, setTargetsCampID] = useState<string | null>(null);
  const [logoutModalOpen, setLogoutModalOpen] = useState(false);
  const [backupModalOpen, setBackupModalOpen] = useState(false);
  const [updateInfo, setUpdateInfo] = useState<UpdateInfo | null>(null);
  const [availableUpdate, setAvailableUpdate] = useState<UpdateInfo | null>(null);
  const [updateNotice, setUpdateNotice] = useState<{
    variant: "default" | "destructive";
    title: string;
    description: string;
  } | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const updateNoticeTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const licenseValidRef = useRef(false);
  const [pushPrefs, setPushPrefs] = useState<PushNotificationPrefs>(defaultPushPrefs);
  const [pushPermission, setPushPermission] = useState<NotificationPermission | "unsupported">("default");
  const [pushItems, setPushItems] = useState<PushNotificationItem[]>([]);
  const pushPrefsRef = useRef<PushNotificationPrefs>(defaultPushPrefs);
  const activeTabRef = useRef<TabID>(activeTab);
  const accountsRef = useRef<ZaloAccount[]>(accounts);
  const campaignsRef = useRef<CampaignItem[]>(campaigns);
  const seenPushMsgIDsRef = useRef<Set<string>>(new Set());
  const notifiedUpdateVersionRef = useRef<string>("");
  const availableUpdateRef = useRef<UpdateInfo | null>(null);
  useEffect(() => {
    activeTabRef.current = activeTab;
  }, [activeTab]);
  useEffect(() => {
    accountsRef.current = accounts;
  }, [accounts]);
  useEffect(() => {
    campaignsRef.current = campaigns;
  }, [campaigns]);
  useEffect(() => {
    availableUpdateRef.current = availableUpdate;
  }, [availableUpdate]);
  useEffect(() => {
    const syncPrefs = () => {
      const loaded = loadPushPrefs();
      setPushPrefs(loaded);
      pushPrefsRef.current = loaded;
    };
    syncPrefs();
    const syncPermission = () => setPushPermission(getNotificationPermission());
    syncPermission();
    const onStorage = (e: StorageEvent) => {
      if (!e.key || e.key === "zaloPushPrefsV1") {
        syncPrefs();
      }
    };
    window.addEventListener("storage", onStorage);
    window.addEventListener("pywebviewready", syncPermission);
    return () => {
      window.removeEventListener("storage", onStorage);
      window.removeEventListener("pywebviewready", syncPermission);
    };
  }, []);
  const handleUpdatePushPrefs = useCallback((next: PushNotificationPrefs) => {
    setPushPrefs(next);
    pushPrefsRef.current = next;
    savePushPrefs(next);
    if (!next.enabled) {
      closeAllActiveNotifications();
    }
  }, []);
  const triggerPushNotification = useCallback(
    (opts: {
      category: PushCategory;
      title: string;
      body: string;
      tone?: PushTone;
      tag?: string;
      targetTab?: TabID;
      openUpdateModal?: boolean;
      skipDesktopPopup?: boolean;
      forceDesktopPopup?: boolean;
      skipInAppToast?: boolean;
    }) => {
      const prefs = loadPushPrefs();
      pushPrefsRef.current = prefs;
      if (!prefs.enabled || !prefs.events[opts.category]) return;
      const nowStr = new Date().toLocaleTimeString("vi-VN", {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      });
      const item: PushNotificationItem = {
        id: `${Date.now()}_${Math.random().toString(36).slice(2, 8)}`,
        category: opts.category,
        tone: opts.tone || "info",
        title: opts.title,
        body: opts.body,
        timestamp: nowStr,
        read: false,
        targetTab: opts.targetTab,
        openUpdateModal: opts.openUpdateModal,
      };
      setPushItems((prev) => [item, ...prev].slice(0, 40));
      const navigateTarget = () => {
        setPushItems((prev) =>
          prev.map((x) => (x.id === item.id ? { ...x, read: true } : x))
        );
        if (opts.openUpdateModal && availableUpdateRef.current) {
          setUpdateInfo(availableUpdateRef.current);
        } else if (opts.targetTab) {
          setActiveTab(opts.targetTab);
          if (["campaigns", "groups", "friends"].includes(opts.targetTab)) {
            setOpenDropdowns((prev) => ({ ...prev, [opts.targetTab!]: true }));
          }
        }
      };
      const isInTool =
        typeof document !== "undefined" &&
        document.visibilityState === "visible";
      const shouldSkipDesktop = opts.forceDesktopPopup
        ? false
        : (opts.skipDesktopPopup ?? isInTool);
      sendDesktopNotification({
        title: opts.title,
        body: opts.body,
        category: opts.category,
        tone: opts.tone,
        tag: opts.tag,
        prefs,
        skipDesktopPopup: shouldSkipDesktop,
        onClick: navigateTarget,
      });
      if (isInTool && !opts.forceDesktopPopup && !opts.skipInAppToast) {
        const toastOpts = {
          description: opts.body,
          duration: 6000,
          action: opts.targetTab
            ? { label: "Xem", onClick: navigateTarget }
            : undefined,
        };
        if (opts.tone === "warning") toast.warning(opts.title, toastOpts);
        else if (opts.tone === "success") toast.success(opts.title, toastOpts);
        else toast.info(opts.title, toastOpts);
      }
    },
    []
  );
  const handleRequestPushPermission = useCallback(async () => {
    const res = await requestNotificationPermission();
    setPushPermission(res);
    if (res === "granted") {
      toast.success("Đã Bật Thông Báo Đẩy Desktop Thành Công!");
      sendDesktopNotification({
        title: "ADA Zalo Automator — Thông Báo Đẩy Đã Sẵn Sàng",
        body: "Bạn Sẽ Nhận Được Thông Báo Ngay Khi Có Tin Nhắn Mới, Tài Khoản Đăng Xuất Hoặc Hoàn Tất Tác Vụ.",
        category: "systemAndLicense",
        tone: "success",
        tag: "zaloProPushReady",
        prefs: pushPrefsRef.current,
      });
    } else if (res === "denied") {
      toast.error("Trình Duyệt Đang Chặn Quyền Thông Báo. Vui Lòng Mở Lại Trong Cài Đặt Trang Web.");
    } else if (res === "unsupported") {
      toast.warning("Trình Duyệt Hiện Tại Ko Hỗ Trợ Notification API.");
    }
  }, []);
  const handleTestPush = useCallback(async () => {
    let perm = getNotificationPermission();
    if (perm === "default") {
      perm = await requestNotificationPermission();
      setPushPermission(perm);
    }
    if (perm === "denied") {
      toast.error("Trình Duyệt Đang Chặn Thông Báo — Hãy Bật Lại Quyền Thông Báo Trên Thanh Địa Chỉ.");
      return;
    }
    triggerPushNotification({
      category: "systemAndLicense",
      title: "ADA Zalo Automator — Thông Báo Thử Nghiệm",
      body: "Thông Báo Đẩy Desktop Và Âm Thanh Đang Hoạt Động Bình Thường!",
      tone: "success",
      tag: `zaloProTest${Date.now()}`,
      targetTab: "dashboard",
      forceDesktopPopup: true,
    });
  }, [triggerPushNotification]);
  const notifyIncomingMessage = useCallback(
    (ev: {
      accountID?: string;
      convID?: string;
      convName?: string;
      isGroup?: boolean | number;
      isMuted?: boolean | number;
      senderName?: string;
      message?: string;
      timestamp?: number;
      msgID?: string;
    }) => {
      if (ev.isMuted) return;
      const parsedPreview = parseZaloMsg(ev.message || "").text;
      const cleanBody = String(parsedPreview || ev.message || "[Tin Nhắn Mới]").trim().slice(0, 120);
      if (ev.timestamp && ev.timestamp > 1_000_000_000_000 && Date.now() - ev.timestamp > 120_000) {
        return;
      }
      const fpKey = `${ev.convID || ""}:${ev.timestamp || 0}:${cleanBody.slice(0, 50)}`;
      const msgKey = ev.msgID ? `id:${ev.msgID}` : fpKey;
      if (
        seenPushMsgIDsRef.current.has(fpKey) ||
        seenPushMsgIDsRef.current.has(msgKey)
      ) {
        return;
      }
      seenPushMsgIDsRef.current.add(fpKey);
      seenPushMsgIDsRef.current.add(msgKey);
      if (seenPushMsgIDsRef.current.size > 400) {
        const iter = seenPushMsgIDsRef.current.values();
        for (let i = 0; i < 100; i++) {
          const v = iter.next().value;
          if (!v) break;
          seenPushMsgIDsRef.current.delete(v);
        }
      }
      const acc = accountsRef.current.find((a) => a.id === ev.accountID);
      const accLabel = acc?.name ? ` (${acc.name})` : "";
      const isGroup = Boolean(ev.isGroup || String(ev.convID || "").startsWith("g"));
      const groupName = (ev.convName || "").trim();
      const sender = (ev.senderName || "").trim() || "Khách Hàng";
      const title = isGroup
        ? `Nhóm: ${groupName || sender}${accLabel}`
        : `${sender}${accLabel}`;
      const body =
        isGroup && groupName && sender && sender.toLowerCase() !== groupName.toLowerCase()
          ? `${sender}: ${cleanBody}`
          : cleanBody;
      triggerPushNotification({
        category: "inbox",
        title,
        body,
        tone: "message",
        tag: `inbox_${ev.convID || "msg"}_${Date.now()}`,
        targetTab: "inbox",
      });
    },
    [triggerPushNotification]
  );
  const showUpdateNotice = useCallback(
    (
      notice: {
        variant: "default" | "destructive";
        title: string;
        description: string;
      } | null
    ) => {
      if (updateNoticeTimerRef.current) {
        clearTimeout(updateNoticeTimerRef.current);
        updateNoticeTimerRef.current = null;
      }
      setUpdateNotice(notice);
      if (notice) {
        updateNoticeTimerRef.current = setTimeout(() => {
          setUpdateNotice(null);
          updateNoticeTimerRef.current = null;
        }, 10000);
      }
    },
    []
  );
  const appendLog = useCallback((item: LogItem) => {
    setLogs((prev) => (prev.length >= 1000 ? [...prev.slice(-999), item] : [...prev, item]));
  }, []);
  const clearProtectedData = useCallback(() => {
    setAccounts([]);
    setMaxAllowedAccounts(0);
    setProxies([]);
    setProxyCheckMap({});
    setCampaigns([]);
    setLogs([]);
    setInboxUnreadTotal(0);
    setRealtimeInboxEvent(null);
    setGroupFriendProgress(null);
    setGroupMessageProgress(null);
    setAddAccountOpen(false);
    setEditingAccount(null);
    setContactsModalTarget(null);
    setAIBotModalOpen(false);
    setProxyModalOpen(false);
    setEditingProxy(null);
    setAppendCampID(null);
    setCloneCampID(null);
    setEditCampID(null);
    setTargetsCampID(null);
    setLogoutModalOpen(false);
  }, []);
  const showLicenseNotices = useCallback((notices?: LicenseNotice[]) => {
    if (!notices || notices.length === 0) return;
    let seen: string[] = [];
    try {
      const parsed = JSON.parse(localStorage.getItem("zaloSeenNotices") || "[]");
      seen = Array.isArray(parsed) ? parsed : [];
    } catch {
      seen = [];
    }
    const fresh = notices.filter((n) => n.id && !seen.includes(n.id));
    if (fresh.length === 0) return;
    fresh.forEach((n) => {
      const opts = { description: n.message, duration: 15000 };
      if (n.level === "warning") toast.warning(n.title, opts);
      else if (n.level === "success") toast.success(n.title, opts);
      else toast.info(n.title, opts);
      triggerPushNotification({
        category: "systemAndLicense",
        title: n.title || "Thông Báo Từ Hệ Thống",
        body: n.message,
        tone: n.level === "warning" ? "warning" : n.level === "success" ? "success" : "info",
        tag: `notice_${n.id}`,
        targetTab: "dashboard",
        skipInAppToast: true,
      });
    });
    const ids = Array.from(new Set([...fresh.map((n) => n.id), ...seen])).slice(0, 100);
    try {
      localStorage.setItem("zaloSeenNotices", JSON.stringify(ids));
    } catch {
    }
  }, []);
  const loadLicense = useCallback(async (): Promise<LicenseInfo | null> => {
    try {
      const { data } = await APIClient.get<LicenseInfo>("/api/license");
      licenseValidRef.current = Boolean(data.isValid);
      setLicense(data);
      if (!data.isValid) {
        clearProtectedData();
      } else {
        showLicenseNotices(data.notices);
      }
      return data;
    } catch {
      return null;
    } finally {
      setLicenseChecked(true);
    }
  }, [clearProtectedData, showLicenseNotices]);
  const loadAccounts = useCallback(async () => {
    try {
      const { data } = await APIClient.get<{
        accounts?: ZaloAccount[];
        maxAllowed?: number;
        count?: number;
      }>("/api/accounts");
      setAccounts(data.accounts || []);
      setMaxAllowedAccounts(data.maxAllowed ?? data.count ?? 0);
    } catch {
      return;
    }
  }, []);
  const loadProxies = useCallback(async () => {
    try {
      const { data } = await APIClient.get<{ proxies?: ProxyItem[] }>("/api/proxies");
      const list = data.proxies || [];
      setProxies(list);
      setProxyCheckMap((prev) => {
        const next: Record<string, ProxyCheckStatus> = {};
        for (const p of list) {
          if (prev[p.id]?.status === "checking") {
            next[p.id] = prev[p.id];
          } else if (p.status === "live" || p.status === "die") {
            next[p.id] = {
              status: p.status,
              ip: p.lastIP || undefined,
              location: p.lastLocation || undefined,
              latencyMS: p.lastLatencyMS || undefined,
              error: p.lastError || undefined,
              checkedAt: p.lastCheckedAt || undefined,
            };
          }
        }
        return next;
      });
    } catch {
      return;
    }
  }, []);
  const loadCampaigns = useCallback(async () => {
    try {
      const { data } = await APIClient.get<{ campaigns?: CampaignItem[] }>("/api/campaigns");
      setCampaigns(data.campaigns || []);
    } catch {
      return;
    }
  }, []);
  const refreshAutomationStatus = useCallback(async () => {
    try {
      const { data } = await APIClient.get<{
        warmupRunning?: boolean;
        autoReplyRunning?: boolean;
      }>("/api/autoReply/status");
      setWarmupRunning(Boolean(data.warmupRunning));
      setAutoReplyRunning(Boolean(data.autoReplyRunning));
    } catch {
      return;
    }
  }, []);
  const loadRecentLogs = useCallback(async () => {
    try {
      const { data } = await APIClient.get<{ logs?: LogItem[] }>("/api/logs/recent");
      const recent: LogItem[] = (data.logs || []).map((item: LogItem) => ({
        timestamp: item.timestamp ? item.timestamp.split("T").pop()?.substring(0, 8) || "" : "",
        level: item.level,
        message: item.message,
        accountID: item.accountID,
      }));
      setLogs((prev) => (prev.length > 0 ? prev : recent));
    } catch {
      return;
    }
  }, []);
  const checkAppUpdate = useCallback(async (silent = true) => {
    if (!silent) showUpdateNotice(null);
    try {
      const { data } = await APIClient.get<UpdateInfo>("/api/updater/check");
      if (data.installedVersion) {
        setInstalledVersion(data.installedVersion);
      }
      if (data.hasUpdate) {
        setAvailableUpdate(data);
        showUpdateNotice(null);
        if (data.latestVersion && notifiedUpdateVersionRef.current !== data.latestVersion) {
          notifiedUpdateVersionRef.current = data.latestVersion;
          triggerPushNotification({
            category: "systemAndLicense",
            title: `ADA Zalo Automator Có Bản Cập Nhật Mới v${data.latestVersion}`,
            body: data.changelog
              ? data.changelog.slice(0, 120)
              : "Bấm Vào Thông Báo Này Để Xem Chi Tiết Và Cập Nhật.",
            tone: "info",
            tag: `update_${data.latestVersion}`,
            openUpdateModal: true,
          });
        }
        if (!silent || data.isMandatory) {
          setUpdateInfo(data);
        }
      } else if (data.error) {
        if (!silent) {
          showUpdateNotice({
            variant: "destructive",
            title: "Lỗi Kiểm Tra Cập Nhật",
            description: data.error,
          });
        }
      } else {
        setAvailableUpdate(null);
        if (!silent) {
          showUpdateNotice({
            variant: "default",
            title: "Phiên Bản Mới Nhất",
            description: `Bạn Đang Sử Dụng Phiên Bản Mới Nhất (v${data.installedVersion || "1.0.0"})!`,
          });
        }
      }
    } catch (err) {
      if (!silent) {
        showUpdateNotice({
          variant: "destructive",
          title: "Lỗi Kiểm Tra Cập Nhật",
          description:
            "Ko Thể Kiểm Tra Bản Cập Nhật: " +
            (err instanceof Error ? err.message : String(err)),
        });
      }
    }
  }, [showUpdateNotice]);
  useEffect(() => {
    let active = true;
    loadLicense().then((lic) => {
      if (!active) return;
      if (!lic?.isValid) {
        setInitialLoading(false);
        return;
      }
      Promise.allSettled([
        loadAccounts(),
        loadProxies(),
        loadCampaigns(),
        refreshAutomationStatus(),
        loadRecentLogs(),
      ]).finally(() => setInitialLoading(false));
    });
    const onLicenseRequired = (ev: Event) => {
      const customEv = ev as CustomEvent<{ reason?: string }>;
      const reason = customEv.detail?.reason || "";
      licenseValidRef.current = false;
      setLicense((prev) =>
        prev
          ? { ...prev, isValid: false, revokedReason: reason }
          : { isValid: false, HWID: "", maxZaloAccounts: 0, revokedReason: reason }
      );
      setLicenseChecked(true);
      clearProtectedData();
    };
    window.addEventListener("zalo:licenseRequired", onLicenseRequired);
    const updateTimer = setTimeout(() => checkAppUpdate(true), 0);
    let hasConnectedWs = false;
    const connectWs = () => {
      if (!active) return;
      try {
        const ws = new WebSocket(getWSLogsURL());
        wsRef.current = ws;
        ws.onopen = () => {
          if (!active) return;
          if (hasConnectedWs || !licenseValidRef.current) {
            const wasValid = licenseValidRef.current;
            void loadLicense().then((lic) => {
              if (!active || !lic?.isValid) return;
              if (!wasValid) {
                void Promise.allSettled([
                  loadAccounts(),
                  loadProxies(),
                  loadCampaigns(),
                  refreshAutomationStatus(),
                  loadRecentLogs(),
                ]);
              } else {
                void refreshAutomationStatus();
              }
            });
          }
          hasConnectedWs = true;
        };
        ws.onmessage = (event) => {
          if (!active) return;
          let raw: Record<string, unknown>;
          try {
            raw = JSON.parse(event.data);
          } catch {
            return;
          }
          if (raw.event === "licenseChanged" && raw.license) {
            const nextLic = raw.license as LicenseInfo;
            const wasValid = licenseValidRef.current;
            licenseValidRef.current = Boolean(nextLic.isValid);
            setLicense(nextLic);
            setLicenseChecked(true);
            if (!nextLic.isValid) {
              clearProtectedData();
              triggerPushNotification({
                category: "systemAndLicense",
                title: "Cảnh Báo Bản Quyền ADA Zalo Automator",
                body:
                  nextLic.revokedReason ||
                  "Phiên Bản Quyền Đã Hết Hạn Hoặc Bị Thu Hồi. Vui Lòng Kiểm Tra Lại.",
                tone: "warning",
                tag: "licenseInvalid",
              });
            } else {
              setMaxAllowedAccounts(nextLic.maxZaloAccounts ?? 0);
              showLicenseNotices(nextLic.notices);
              if (!wasValid) {
                Promise.allSettled([
                  loadAccounts(),
                  loadProxies(),
                  loadCampaigns(),
                  refreshAutomationStatus(),
                  loadRecentLogs(),
                ]);
              }
            }
            return;
          }
          if (raw.event === "automationStatusChanged" && raw.status) {
            const st = raw.status as { warmupRunning?: boolean; autoReplyRunning?: boolean };
            setWarmupRunning(Boolean(st.warmupRunning));
            setAutoReplyRunning(Boolean(st.autoReplyRunning));
            return;
          }
          if (raw.event === "appUpdateAvailable") {
            void checkAppUpdate(true);
            return;
          }
          const item = raw as unknown as LogItem;
          appendLog(item);
          if (item.event === "accountStatusChanged") {
            loadAccounts();
            void invalidateJoinedGroups(item.accountID);
            void invalidateGroupQuotas(item.accountID);
            setAccountStatusVersion((v) => v + 1);
            const isLoggedOut =
              raw.status === "notLoggedIn" ||
              item.level === "warning" ||
              (item.message || "").toLowerCase().includes("đăng xuất");
            if (isLoggedOut) {
              triggerPushNotification({
                category: "accountStatus",
                title: "Tài Khoản Zalo Bị Đăng Xuất",
                body: item.message || "Một Tài Khoản Zalo Vừa Bị Đăng Xuất Khỏi Zalo Web.",
                tone: "warning",
                tag: `accLogout${item.accountID || "unknown"}_${Math.floor(Date.now() / 5000)}`,
                targetTab: "accounts",
              });
            }
          }
          if (item.event === "accountDuplicate") {
            loadAccounts();
            setAccountStatusVersion((v) => v + 1);
            const dupMsg = item.message || "Tài Khoản Zalo Này Đã Tồn Tại Trong Hệ Thống!";
            toast.warning(dupMsg, { duration: 6000 });
            triggerPushNotification({
              category: "accountStatus",
              title: "Phát Hiện Tài Khoản Zalo Trùng",
              body: dupMsg,
              tone: "warning",
              tag: `accDup${item.accountID || "unknown"}_${Math.floor(Date.now() / 5000)}`,
              targetTab: "accounts",
            });
          }
          if (item.event === "campaignProgress") {
            loadCampaigns();
            loadAccounts();
          }
          if (item.event === "newInboxMsg") {
            const msg = item.msg || item.data;
            if (msg) {
              setRealtimeInboxEvent({
                accountID: item.accountID,
                convID: item.convID,
                msg,
              });
              if (msg.isMe !== 1) {
                const colonIdx = (item.message || "").indexOf(": ");
                const bodyPreview =
                  colonIdx >= 0
                    ? item.message.slice(colonIdx + 2)
                    : (msg.message || "[Tin Nhắn Mới]").slice(0, 120);
                notifyIncomingMessage({
                  accountID: item.accountID,
                  convID: item.convID,
                  convName: item.convName,
                  isGroup: item.isGroup,
                  isMuted: item.isMuted,
                  senderName: msg.senderName || item.convName || "Khách Hàng",
                  message: bodyPreview,
                  timestamp: msg.timestamp,
                  msgID: msg.msgID,
                });
              }
            }
            return;
          }
          const msgLower = (item.message || "").toLowerCase();
          if (item.event !== "accountStatusChanged" && item.event !== "accountDuplicate") {
            if (item.level === "error") {
              triggerPushNotification({
                category: "campaignsAndTasks",
                title: item.campaignID ? "Lỗi Chiến Dịch Gửi Tin" : "Lỗi Tác Vụ ADA Zalo Automator",
                body: item.message,
                tone: "warning",
                tag: `taskErr${item.campaignID || item.accountID || "sys"}_${Math.floor(Date.now() / 5000)}`,
                targetTab: item.campaignID ? "campaigns" : "terminal",
              });
            } else if (
              msgLower.includes("hoàn tất") ||
              msgLower.includes("hoàn thành") ||
              msgLower.includes("kết thúc chiến dịch") ||
              msgLower.includes("đã hoàn thành")
            ) {
              const acc = item.accountID
                ? accountsRef.current.find((a) => a.id === item.accountID)
                : undefined;
              const accLabel = acc?.name || acc?.phone || "";
              const quotedTask = (item.message || "").match(/['"]([^'"]{3,60})['"]/)?.[1];
              const camp = item.campaignID
                ? campaignsRef.current.find((c) => c.id === item.campaignID)
                : undefined;
              let title = "Đã Chạy Xong Tác Vụ";
              let body = "";
              if (item.campaignID) {
                title = "Đã Chạy Xong Chiến Dịch";
                body = camp?.name
                  ? `Chiến Dịch "${camp.name}" Đã Chạy Xong.`
                  : "Chiến Dịch Gửi Tin Đã Chạy Xong.";
              } else if (quotedTask) {
                title = `Đã Chạy Xong: ${quotedTask}`;
                body = accLabel
                  ? `Tài Khoản ${accLabel} Đã Hoàn Tất Tác Vụ.`
                  : `Đã Hoàn Tất Tác Vụ ${quotedTask}.`;
              } else {
                const cleaned = (item.message || "")
                  .replace(/^\[[^\]]+\]\s*/, "")
                  .replace(/đã tự động đóng trình duyệt chrome sau khi\s*/i, "")
                  .trim();
                body = accLabel
                  ? `${accLabel}: ${cleaned || "Đã Chạy Xong Tác Vụ."}`
                  : cleaned || "Đã Chạy Xong Tác Vụ.";
              }
              triggerPushNotification({
                category: "campaignsAndTasks",
                title,
                body,
                tone: "success",
                tag: `taskDone${item.campaignID || item.accountID || "sys"}_${Math.floor(Date.now() / 5000)}`,
                targetTab: item.campaignID ? "campaigns" : "terminal",
              });
            }
          }
        };
        ws.onclose = () => {
          if (!active) return;
          reconnectTimerRef.current = setTimeout(connectWs, 3000);
        };
      } catch {
        if (!active) return;
        reconnectTimerRef.current = setTimeout(connectWs, 3000);
      }
    };
    connectWs();
    return () => {
      active = false;
      clearTimeout(updateTimer);
      if (updateNoticeTimerRef.current) {
        clearTimeout(updateNoticeTimerRef.current);
        updateNoticeTimerRef.current = null;
      }
      if (reconnectTimerRef.current) {
        clearTimeout(reconnectTimerRef.current);
        reconnectTimerRef.current = null;
      }
      if (wsRef.current) {
        wsRef.current.onclose = null;
        wsRef.current.close();
        wsRef.current = null;
      }
      window.removeEventListener("zalo:licenseRequired", onLicenseRequired);
    };
  }, [
    appendLog,
    checkAppUpdate,
    clearProtectedData,
    loadAccounts,
    loadCampaigns,
    loadLicense,
    loadProxies,
    loadRecentLogs,
    refreshAutomationStatus,
    showLicenseNotices,
  ]);
  const switchTab = (tabID: TabID) => {
    setActiveTab(tabID);
    if (["campaigns", "groups", "friends"].includes(tabID)) {
      setOpenDropdowns((prev) => ({ ...prev, [tabID]: true }));
    }
  };
  const toggleDropdown = (group: "campaigns" | "groups" | "friends") => {
    const nextOpen = !openDropdowns[group];
    setOpenDropdowns((prev) => ({ ...prev, [group]: nextOpen }));
    if (nextOpen) setActiveTab(group);
  };
  const switchCampaignSub = (sub: CampaignSubTab) => {
    switchTab("campaigns");
    setCampaignSub(sub);
  };
  const switchGroupSub = (sub: GroupSubTab) => {
    switchTab("groups");
    setGroupSub(sub);
  };
  const switchFriendSub = (sub: FriendSubTab) => {
    switchTab("friends");
    setFriendSub(sub);
  };
  const subKey =
    activeTab === "campaigns"
      ? `campaigns-${campaignSub}`
      : activeTab === "groups"
        ? `groups-${groupSub}`
        : activeTab === "friends"
          ? `friends-${friendSub}`
          : null;
  const subLabel = subKey ? subLabels[subKey] : null;
  const handleOpenAccountBrowser = async (id: string) => {
    const toastID = toast.loading("Đang Mở Trình Duyệt Chrome Cho Tài Khoản Zalo...");
    appendLog({
      timestamp: new Date().toLocaleTimeString("vi-VN", { hour12: false }),
      level: "info",
      message: "Đang Mở Chromium Cho Tài Khoản Zalo...",
      accountID: id,
    });
    try {
      const { data } = await APIClient.post<{ message?: string }>(`/api/accounts/${id}/open`);
      toast.success(data.message || "Đã Mở Trình Duyệt Zalo Web", { id: toastID });
      await loadAccounts();
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Thể Mở Trình Duyệt Cho Tài Khoản Này"), { id: toastID });
    }
  };
  const handleCheckAccountStatus = async (id: string) => {
    if (checkingAccountIDs[id]) return;
    setCheckingAccountIDs((prev) => ({ ...prev, [id]: true }));
    try {
      const { data } = await APIClient.post<{ status?: string }>(`/api/accounts/${id}/check`);
      toast.info(`Trạng Thái Tài Khoản: ${data.status}`);
      await loadAccounts();
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Thể Kiểm Tra Trạng Thái Tài Khoản"));
    } finally {
      setCheckingAccountIDs((prev) => {
        const next = { ...prev };
        delete next[id];
        return next;
      });
    }
  };
  const handleDeleteAccount = async (id: string) => {
    await confirm({
      title: "Xác Nhận Xóa Tài Khoản",
      description: "Bạn Có Chắc Chắn Muốn Xóa Tài Khoản Zalo Này?",
      confirmLabel: "Xóa Tài Khoản",
      variant: "destructive",
      onConfirm: async () => {
        try {
          await APIClient.delete(`/api/accounts/${id}`);
          await loadAccounts();
          toast.success("Đã Xóa Tài Khoản Zalo Thành Công");
        } catch (err) {
          toast.error(getAPIErrorMessage(err, "Ko Thể Xóa Tài Khoản"));
        }
      },
    });
  };
  const handleCheckProxyLive = async (id: string) => {
    setProxyCheckMap((prev) => ({ ...prev, [id]: { status: "checking" } }));
    try {
      const { data } = await APIClient.post<ProxyCheckStatus>(`/api/proxies/${id}/check`);
      setProxyCheckMap((prev) => ({ ...prev, [id]: data }));
    } catch (err) {
      setProxyCheckMap((prev) => ({
        ...prev,
        [id]: { status: "die", error: getAPIErrorMessage(err) },
      }));
    }
  };
  const handleCheckAllProxiesLive = async () => {
    if (proxies.length === 0) {
      toast.warning("Chưa Có Proxy Nào Trong Danh Sách Để Kiểm Tra!");
      return;
    }
    if (proxies.some((p) => proxyCheckMap[p.id]?.status === "checking")) {
      return;
    }
    const checkingState: Record<string, ProxyCheckStatus> = {};
    proxies.forEach((p) => {
      checkingState[p.id] = { status: "checking" };
    });
    setProxyCheckMap((prev) => ({ ...prev, ...checkingState }));
    await Promise.all(proxies.map((p) => handleCheckProxyLive(p.id)));
  };
  const handleDeleteProxy = async (id: string) => {
    try {
      await APIClient.delete(`/api/proxies/${id}`);
      setProxyCheckMap((prev) => {
        const next = { ...prev };
        delete next[id];
        return next;
      });
      toast.success("Đã Xóa Proxy Thành Công!");
      await loadProxies();
      await loadAccounts();
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Thể Xóa Proxy"));
    }
  };
  const handleStartCampaign = async (id: string) => {
    try {
      await APIClient.post(`/api/campaigns/${id}/start`);
      switchTab("terminal");
      await loadCampaigns();
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Thể Khởi Chạy Chiến Dịch"));
    }
  };
  const handleStopCampaign = async (id: string) => {
    try {
      await APIClient.post(`/api/campaigns/${id}/stop`);
      await loadCampaigns();
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Thể Dừng Chiến Dịch"));
    }
  };
  const handleDeleteCampaign = async (id: string) => {
    await confirm({
      title: "Xác Nhận Xóa Chiến Dịch",
      description: "Bạn Có Chắc Chắn Muốn Xóa Chiến Dịch Này & Toàn Bộ Danh Sách SĐT Bên Trong?",
      confirmLabel: "Xóa Chiến Dịch",
      variant: "destructive",
      onConfirm: async () => {
        try {
          await APIClient.delete(`/api/campaigns/${id}`);
          await loadCampaigns();
          toast.success("Đã Xóa Chiến Dịch Thành Công");
        } catch (err) {
          toast.error(getAPIErrorMessage(err, "Ko Thể Xóa Chiến Dịch"));
        }
      },
    });
  };
  const isLicenseLocked = licenseChecked && !license?.isValid;
  if (!licenseChecked) {
    return (
      <div className="h-screen w-full flex items-center justify-center bg-background text-muted-foreground text-xs">
        <span>Đang Kiểm Tra Bản Quyền...</span>
      </div>
    );
  }
  if (isLicenseLocked) {
    return (
      <>
        <LoginPage
          license={license}
          installedVersion={installedVersion}
          availableUpdate={availableUpdate}
          onOpenUpdateModal={() => {
            if (availableUpdate) setUpdateInfo(availableUpdate);
            else void checkAppUpdate(false);
          }}
          onSuccess={async () => {
            const lic = await loadLicense();
            if (lic?.isValid) {
              await Promise.all([
                loadAccounts(),
                loadProxies(),
                loadCampaigns(),
                refreshAutomationStatus(),
                loadRecentLogs(),
              ]);
            }
          }}
        />
        <UpdateModal updateInfo={updateInfo} onClose={() => setUpdateInfo(null)} />
      </>
    );
  }
  return (
    <div className="h-dvh w-full flex overflow-hidden">
      <div className="flex flex-1 min-w-0 h-full overflow-hidden">
      {mobileMenuOpen && <button type="button" aria-label="Đóng Menu" className="fixed inset-0 z-40 bg-foreground/50 lg:hidden" onClick={() => setMobileMenuOpen(false)} />}
      <div id="appNavigation" className={`${mobileMenuOpen ? "flex" : "hidden"} fixed inset-y-0 left-0 z-50 max-w-[85vw] lg:static lg:z-auto lg:flex lg:max-w-none`}>
      <Sidebar
        activeTab={activeTab}
        campaignSub={campaignSub}
        groupSub={groupSub}
        friendSub={friendSub}
        openDropdowns={openDropdowns}
        installedVersion={installedVersion}
        availableUpdate={availableUpdate}
        inboxUnreadTotal={inboxUnreadTotal}
        license={license}
        accountCount={accounts.length}
        maxAllowedAccounts={maxAllowedAccounts}
        loading={initialLoading}
        onSwitchTab={(tab) => { switchTab(tab); setMobileMenuOpen(false); }}
        onToggleDropdown={toggleDropdown}
        onSwitchCampaignSub={(sub) => { switchCampaignSub(sub); setMobileMenuOpen(false); }}
        onSwitchGroupSub={(sub) => { switchGroupSub(sub); setMobileMenuOpen(false); }}
        onSwitchFriendSub={(sub) => { switchFriendSub(sub); setMobileMenuOpen(false); }}
        onCheckUpdateManual={() => checkAppUpdate(false)}
        onOpenUpdateModal={() => {
          if (availableUpdate) setUpdateInfo(availableUpdate);
          else void checkAppUpdate(false);
        }}
        onOpenBackupModal={() => setBackupModalOpen(true)}
        onOpenLogoutModal={() => setLogoutModalOpen(true)}
      />
      </div>
      <main className="flex-1 min-w-0 flex flex-col overflow-hidden">
        <header className="relative z-30 h-16 glassPanel border-b border-border px-3 lg:px-6 2xl:px-8 flex items-center justify-between gap-2 lg:gap-4 shrink-0">
          <button type="button" aria-label="Mở Menu" aria-controls="appNavigation" aria-expanded={mobileMenuOpen} onClick={() => setMobileMenuOpen(true)} className="lg:hidden p-2 rounded-lg text-foreground hover:bg-muted shrink-0"><Menu className="w-5 h-5" /></button>
          <Breadcrumb className="min-w-0 overflow-hidden">
            <BreadcrumbList className="flex-nowrap min-w-0">
              {activeTab === "dashboard" ? (
                <BreadcrumbItem>
                  <BreadcrumbPage className="text-base font-semibold">
                    {tabLabels.dashboard}
                  </BreadcrumbPage>
                </BreadcrumbItem>
              ) : (
                <>
                  <BreadcrumbItem>
                    <BreadcrumbLink
                      render={
                        <Button
                          type="button"
                          variant="link"
                          size="sm"
                          onClick={() => switchTab("dashboard")}
                          className="h-auto p-0 text-inherit cursor-pointer"
                        />
                      }
                    >
                      Tổng Quan
                    </BreadcrumbLink>
                  </BreadcrumbItem>
                  <BreadcrumbSeparator />
                  {subLabel ? (
                    <>
                      <BreadcrumbItem>
                        <BreadcrumbLink
                          render={
                            <Button
                              type="button"
                              variant="link"
                              size="sm"
                              onClick={() => switchTab(activeTab)}
                              className="h-auto p-0 text-inherit cursor-pointer"
                            />
                          }
                        >
                          {tabLabels[activeTab]}
                        </BreadcrumbLink>
                      </BreadcrumbItem>
                      <BreadcrumbSeparator />
                      <BreadcrumbItem className="min-w-0">
                        <BreadcrumbPage className="text-base font-semibold truncate">
                          {subLabel}
                        </BreadcrumbPage>
                      </BreadcrumbItem>
                    </>
                  ) : (
                    <BreadcrumbItem className="min-w-0">
                      <BreadcrumbPage className="text-base font-semibold truncate">
                        {tabLabels[activeTab]}
                      </BreadcrumbPage>
                    </BreadcrumbItem>
                  )}
                </>
              )}
            </BreadcrumbList>
          </Breadcrumb>
          <div className="flex items-center space-x-3 shrink-0">
            <div className="hidden xl:flex items-center space-x-2 px-3 py-1.5 rounded-lg bg-muted border border-border text-xs font-mono text-muted-foreground">
              <Cpu className="w-3.5 h-3.5 text-primary" />
              <span>HWID:</span>
              {initialLoading && !license?.HWID ? (
                <Skeleton className="h-3.5 w-44" />
              ) : (
                <span className="text-foreground">
                  {license?.HWID || "..."}
                </span>
              )}
            </div>
            <NotificationCenter
              items={pushItems}
              prefs={pushPrefs}
              permission={pushPermission}
              onUpdatePrefs={handleUpdatePushPrefs}
              onRequestPermission={handleRequestPushPermission}
              onTestPush={() => void handleTestPush()}
              onSelectItem={(item) => {
                setPushItems((prev) =>
                  prev.map((x) => (x.id === item.id ? { ...x, read: true } : x))
                );
                if (item.openUpdateModal && availableUpdate) {
                  setUpdateInfo(availableUpdate);
                } else if (item.targetTab) {
                  switchTab(item.targetTab);
                }
              }}
              onMarkAllRead={() =>
                setPushItems((prev) => prev.map((x) => ({ ...x, read: true })))
              }
              onClearAll={() => setPushItems([])}
            />
            <ThemeToggle />
          </div>
        </header>
        <div className="flex-1 overflow-y-auto p-3 lg:p-4">
          <div className={activeTab === "dashboard" ? "" : "hidden"}>
            <DashboardTab
              accounts={accounts}
              campaigns={campaigns}
              license={license}
              logs={logs}
              isActive={activeTab === "dashboard"}
              loading={initialLoading}
              onSwitchTab={switchTab}
              onOpenAddAccount={() => setAddAccountOpen(true)}
              onOpenCreateCampaign={() => switchCampaignSub("create")}
              onOpenCampaignsList={() => switchCampaignSub("list")}
              onOpenAccountBrowser={handleOpenAccountBrowser}
            />
          </div>
          <div className={activeTab === "accounts" ? "" : "hidden"}>
            <AccountsTab
              accounts={accounts}
              loading={initialLoading}
              onOpenAddAccount={() => setAddAccountOpen(true)}
              onOpenEditAccount={(id) => {
                const found = accounts.find((a) => a.id === id) || null;
                setEditingAccount(found);
              }}
              onOpenContactsModal={(id, tab) => {
                const found = accounts.find((a) => a.id === id);
                if (found) setContactsModalTarget({ account: found, tab });
              }}
              onOpenBrowser={handleOpenAccountBrowser}
              onCheckStatus={handleCheckAccountStatus}
              checkingAccountIDs={checkingAccountIDs}
              onDeleteAccount={handleDeleteAccount}
            />
          </div>
          <div className={activeTab === "inbox" ? "" : "hidden"}>
            <InboxTab
              isActive={activeTab === "inbox"}
              autoReplyRunning={autoReplyRunning}
              accountStatusVersion={accountStatusVersion}
              realtimeMessageEvent={realtimeInboxEvent}
              onOpenAIBotModal={() => setAIBotModalOpen(true)}
              onUnreadTotalChange={setInboxUnreadTotal}
              onIncomingMessage={notifyIncomingMessage}
            />
          </div>
          <div className={activeTab === "proxies" ? "" : "hidden"}>
            <ProxiesTab
              proxies={proxies}
              checkMap={proxyCheckMap}
              loading={initialLoading}
              onOpenAddProxy={() => {
                setEditingProxy(null);
                setProxyModalOpen(true);
              }}
              onOpenEditProxy={(p) => {
                setEditingProxy(p);
                setProxyModalOpen(true);
              }}
              onCheckProxyLive={handleCheckProxyLive}
              onCheckAllProxiesLive={handleCheckAllProxiesLive}
              onDeleteProxy={handleDeleteProxy}
            />
          </div>
          <div className={activeTab === "campaigns" ? "" : "hidden"}>
            <CampaignsTab
              subTab={campaignSub}
              accounts={accounts}
              campaigns={campaigns}
              loading={initialLoading}
              onSwitchSubTab={switchCampaignSub}
              onRefreshCampaigns={loadCampaigns}
              onStartCampaign={handleStartCampaign}
              onStopCampaign={handleStopCampaign}
              onDeleteCampaign={handleDeleteCampaign}
              onOpenTargets={(id) => setTargetsCampID(id)}
              onOpenEditCampaign={(id) => setEditCampID(id)}
              onOpenAppendData={(id) => setAppendCampID(id)}
              onOpenCloneCampaign={(id) => setCloneCampID(id)}
            />
          </div>
          <div className={activeTab === "groups" ? "" : "hidden"}>
            <GroupsTab
              subTab={groupSub}
              accounts={accounts}
              onSwitchToTerminal={() => switchTab("terminal")}
              onAddLog={appendLog}
              onGroupFriendJobChange={handleGroupFriendJobChange}
              onGroupMessageJobChange={handleGroupMessageJobChange}
            />
          </div>
          <div className={activeTab === "friends" ? "" : "hidden"}>
            <FriendsTab
              subTab={friendSub}
              accounts={accounts}
              onSwitchToTerminal={() => switchTab("terminal")}
              onLicenseInvalid={() => {
                void loadLicense();
              }}
            />
          </div>
          <div className={activeTab === "warmup" ? "" : "hidden"}>
            <WarmupTab
              accounts={accounts}
              warmupRunning={warmupRunning}
              onRefreshStatus={refreshAutomationStatus}
              onSwitchToTerminal={() => switchTab("terminal")}
            />
          </div>
          <div className={activeTab === "terminal" ? "" : "hidden"}>
            <TerminalTab
              logs={logs}
              accounts={accounts}
              isActive={activeTab === "terminal"}
              groupFriendProgress={groupFriendProgress}
              groupMessageProgress={groupMessageProgress}
              onDismissFriendProgress={() => setGroupFriendProgress(null)}
              onDismissMessageProgress={() => setGroupMessageProgress(null)}
              onClear={() => {
                void APIClient.delete("/api/logs").catch(() => {});
                setLogs([
                  {
                    timestamp: new Date().toLocaleTimeString("vi-VN", { hour12: false }),
                    level: "info",
                    message: "Đã Xóa Nhật Ký",
                  },
                ]);
              }}
            />
          </div>
        </div>
      </main>
      </div>
      <AddAccountModal
        open={addAccountOpen}
        proxies={proxies}
        onClose={() => setAddAccountOpen(false)}
        onSuccess={async (createdAccountID) => {
          await loadProxies();
          await loadAccounts();
          await handleOpenAccountBrowser(createdAccountID);
        }}
      />
      <EditAccountModal
        account={editingAccount}
        proxies={proxies}
        onClose={() => setEditingAccount(null)}
        onSuccess={async () => {
          await loadProxies();
          await loadAccounts();
        }}
      />
      <ContactsModal
        account={contactsModalTarget?.account || null}
        initialTab={contactsModalTarget?.tab || "friends"}
        onClose={() => setContactsModalTarget(null)}
        onRefreshAccounts={loadAccounts}
      />
      <InboxAIBotModal
        open={aiBotModalOpen}
        accounts={accounts}
        onClose={() => setAIBotModalOpen(false)}
        onStatusChange={setAutoReplyRunning}
      />
      <ProxyModal
        open={proxyModalOpen}
        editingProxy={editingProxy}
        proxies={proxies}
        onClose={() => {
          setProxyModalOpen(false);
          setEditingProxy(null);
        }}
        onSuccess={async (savedProxyID) => {
          const editedID = editingProxy?.id;
          if (editedID) {
            setProxyCheckMap((prev) => {
              const next = { ...prev };
              delete next[editedID];
              return next;
            });
          }
          await loadProxies();
          await loadAccounts();
          if (savedProxyID) {
            void handleCheckProxyLive(savedProxyID);
          }
        }}
      />
      <AppendDataModal
        campaignID={appendCampID}
        onClose={() => setAppendCampID(null)}
        onSuccess={loadCampaigns}
      />
      <CloneCampaignModal
        campaignID={cloneCampID}
        onClose={() => setCloneCampID(null)}
        onSuccess={loadCampaigns}
      />
      <EditCampaignModal
        campaignID={editCampID}
        accounts={accounts}
        onClose={() => setEditCampID(null)}
        onSuccess={loadCampaigns}
      />
      <TargetsModal campaignID={targetsCampID} onClose={() => setTargetsCampID(null)} />
      <LogoutModal
        open={logoutModalOpen}
        email={license?.session?.email}
        onClose={() => setLogoutModalOpen(false)}
        onSuccess={async () => {
          await loadLicense();
        }}
      />
      <CloudBackupModal
        open={backupModalOpen}
        onClose={() => setBackupModalOpen(false)}
        onRestored={async () => {
          setLogs([]);
          await Promise.all([
            loadAccounts(),
            loadProxies(),
            loadCampaigns(),
            loadRecentLogs(),
          ]);
          void invalidateJoinedGroups();
          void invalidateGroupQuotas();
          setAccountStatusVersion((v) => v + 1);
        }}
      />
      <UpdateModal updateInfo={updateInfo} onClose={() => setUpdateInfo(null)} />
      {updateNotice && (
        <div className="fixed top-5 right-5 z-50 w-full max-w-md px-4 sm:px-0">
          <Alert
            variant={updateNotice.variant}
            className="shadow-lg animate-in fade-in slide-in-from-top-2 duration-200"
          >
            {updateNotice.variant === "destructive" ? (
              <AlertCircle />
            ) : (
              <CheckCircle2 className="text-success" />
            )}
            <AlertTitle>{updateNotice.title}</AlertTitle>
            <AlertDescription>{updateNotice.description}</AlertDescription>
            <AlertAction>
              <Button
                type="button"
                variant="ghost"
                size="icon-xs"
                onClick={() => showUpdateNotice(null)}
                aria-label="Đóng Thông Báo"
                className="p-1 rounded-md text-muted-foreground hover:text-foreground hover:bg-muted"
              >
                <X className="w-4 h-4" />
              </Button>
            </AlertAction>
          </Alert>
        </div>
      )}
    </div>
  );
}