import { APIClient, APIURL } from "@/API/axios";
import { TabID } from "@/types/zalo";
export type PushCategory =
  | "inbox"
  | "accountStatus"
  | "campaignsAndTasks"
  | "systemAndLicense";
export type PushTone = "message" | "warning" | "success" | "info";
export interface PushNotificationPrefs {
  enabled: boolean;
  sound: boolean;
  events: Record<PushCategory, boolean>;
}
export interface PushNotificationItem {
  id: string;
  category: PushCategory;
  tone: PushTone;
  title: string;
  body: string;
  timestamp: string;
  read: boolean;
  targetTab?: TabID;
  openUpdateModal?: boolean;
}
const prefsStorageKey = "zaloPushPrefsV1";
export const defaultPushPrefs: PushNotificationPrefs = {
  enabled: true,
  sound: true,
  events: {
    inbox: true,
    accountStatus: true,
    campaignsAndTasks: true,
    systemAndLicense: true,
  },
};
const toneNotes: Record<PushTone, Array<[number, number, number]>> = {
  warning: [
    [520, 0, 0.14],
    [390, 0.16, 0.18],
  ],
  success: [
    [587.33, 0, 0.1],
    [880, 0.11, 0.16],
  ],
  message: [
    [740, 0, 0.08],
    [987.77, 0.09, 0.14],
  ],
  info: [[660, 0, 0.12]],
};
export function loadPushPrefs(): PushNotificationPrefs {
  if (typeof window === "undefined") return defaultPushPrefs;
  try {
    const raw = localStorage.getItem(prefsStorageKey);
    if (!raw) return defaultPushPrefs;
    const parsed = JSON.parse(raw) as Partial<PushNotificationPrefs>;
    return {
      enabled: parsed.enabled ?? defaultPushPrefs.enabled,
      sound: parsed.sound ?? defaultPushPrefs.sound,
      events: {
        ...defaultPushPrefs.events,
        ...(parsed.events || {}),
      },
    };
  } catch {
    return defaultPushPrefs;
  }
}
export function savePushPrefs(prefs: PushNotificationPrefs): void {
  if (typeof window === "undefined") return;
  try {
    localStorage.setItem(prefsStorageKey, JSON.stringify(prefs));
  } catch {
    return;
  }
}
export function isDesktopWebView(): boolean {
  if (typeof window === "undefined") return false;
  if ("pywebview" in window) return true;
  if (Boolean((window as unknown as { chrome?: { webview?: unknown } }).chrome?.webview)) {
    return true;
  }
  const ua = typeof navigator !== "undefined" ? navigator.userAgent || "" : "";
  return /\bwv\b|WebView/i.test(ua);
}
export function isNotificationSupported(): boolean {
  return typeof window !== "undefined" && "Notification" in window;
}
export function getNotificationPermission(): NotificationPermission | "unsupported" {
  if (isDesktopWebView()) return "granted";
  if (!isNotificationSupported()) return "unsupported";
  return Notification.permission;
}
export async function requestNotificationPermission(): Promise<
  NotificationPermission | "unsupported"
> {
  if (isDesktopWebView()) return "granted";
  if (!isNotificationSupported()) return "unsupported";
  try {
    if (Notification.permission === "granted") return "granted";
    return await Notification.requestPermission();
  } catch {
    return Notification.permission;
  }
}
function sendNativeWindowsToast(title: string, body: string, silent: boolean): void {
  void APIClient
    .post("/api/notifications/desktop", { title, body, silent })
    .catch(() => {});
}
let sharedAudioCtx: AudioContext | null = null;
function getAudioContext(): AudioContext | null {
  if (typeof window === "undefined") return null;
  const Ctor =
    window.AudioContext ||
    (window as unknown as { webkitAudioContext?: typeof AudioContext })
      .webkitAudioContext;
  if (!Ctor) return null;
  if (!sharedAudioCtx) {
    sharedAudioCtx = new Ctor();
  }
  if (sharedAudioCtx.state === "suspended") {
    void sharedAudioCtx.resume().catch(() => {});
  }
  return sharedAudioCtx;
}
export function playNotificationSound(tone: PushTone = "info"): void {
  try {
    const ctx = getAudioContext();
    if (!ctx) return;
    const now = ctx.currentTime;
    const notes = toneNotes[tone] || toneNotes.info;
    for (const [freq, offset, dur] of notes) {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = tone === "warning" ? "triangle" : "sine";
      osc.frequency.setValueAtTime(freq, now + offset);
      gain.gain.setValueAtTime(0.0001, now + offset);
      gain.gain.exponentialRampToValueAtTime(0.12, now + offset + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + offset + dur);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now + offset);
      osc.stop(now + offset + dur + 0.02);
    }
  } catch {
    return;
  }
}
const recentTagTimestamps = new Map<string, number>();
const activeNotifications = new Set<Notification>();
const recentDesktopTimestamps: number[] = [];
function reserveDesktopPopupSlot(now: number): boolean {
  while (recentDesktopTimestamps.length > 0 && now - recentDesktopTimestamps[0] > 5000) {
    recentDesktopTimestamps.shift();
  }
  if (recentDesktopTimestamps.length >= 3) {
    return false;
  }
  recentDesktopTimestamps.push(now);
  return true;
}
export function closeAllActiveNotifications(): void {
  for (const n of Array.from(activeNotifications)) {
    try {
      n.close();
    } catch {
      void 0;
    }
    activeNotifications.delete(n);
  }
}
export interface SendDesktopNotificationOptions {
  title: string;
  body: string;
  category: PushCategory;
  tone?: PushTone;
  tag?: string;
  prefs: PushNotificationPrefs;
  skipDesktopPopup?: boolean;
  onClick?: () => void;
}
export function sendDesktopNotification({
  title,
  body,
  category,
  tone = "info",
  tag,
  prefs,
  skipDesktopPopup = false,
  onClick,
}: SendDesktopNotificationOptions): boolean {
  if (!prefs.enabled || !prefs.events[category]) return false;
  const dedupKey = tag || `${category}:${title}:${body.slice(0, 60)}`;
  const now = Date.now();
  const prevTs = recentTagTimestamps.get(dedupKey) || 0;
  if (now - prevTs < 1500) return false;
  recentTagTimestamps.set(dedupKey, now);
  if (recentTagTimestamps.size > 120) {
    for (const [k, v] of recentTagTimestamps.entries()) {
      if (now - v > 15000) recentTagTimestamps.delete(k);
    }
  }
  if (prefs.sound) {
    playNotificationSound(tone);
  }
  if (skipDesktopPopup) return true;
  if (isDesktopWebView() || !isNotificationSupported()) {
    if (!reserveDesktopPopupSlot(now)) return false;
    sendNativeWindowsToast(title, body, prefs.sound);
    return true;
  }
  if (Notification.permission !== "granted") {
    return false;
  }
  if (!reserveDesktopPopupSlot(now)) return false;
  try {
    const n = new Notification(title, {
      body,
      icon: APIURL("/icon.png"),
      badge: APIURL("/icon.png"),
      tag: tag || undefined,
      silent: prefs.sound,
    });
    activeNotifications.add(n);
    n.onclose = () => {
      activeNotifications.delete(n);
    };
    n.onclick = () => {
      try {
        window.focus();
      } catch {
        void 0;
      }
      onClick?.();
      n.close();
    };
    return true;
  } catch {
    sendNativeWindowsToast(title, body, prefs.sound);
    return true;
  }
}