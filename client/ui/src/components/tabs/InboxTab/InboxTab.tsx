"use client";
import { AtSign, Bot, Check, ChevronDown, ClipboardPaste, Contact, Download, ExternalLink, FileText, Flag, History, Image, Loader2, Maximize2, MessageSquare, MessageSquareDashed, Mic, MoreHorizontal, Paperclip, Pause, PhoneCall, PhoneMissed, Play, RefreshCw, RotateCw, Search, Smile, Sparkles, Sticker, ThumbsUp, Trash2, Type, User, UserCheck, Video, X, Zap } from "lucide-react";
import { ContactCardPayload, FriendContact, InboxAccount, InboxConversation, InboxMessage, MediaAttachment } from "@/types/zalo";
import { formatChatTime, normalizeZaloMediaURL, parseZaloMsg } from "@/lib/zaloMessage";
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ListItemsSkeleton } from "@/components/LoadingSkeletons";
import { APIURL, getAPIErrorMessage } from "@/API/axios";
import { useTheme } from "@/components/ThemeProvider";
import { TabBanner } from "@/components/TabBanner";
import { inboxTabAPI } from "./API/inboxTab.API";
import { Button } from "@/components/ui/button";
import emojiMartData from "@emoji-mart/data";
import dynamic from "next/dynamic";
import { toast } from "sonner";
const EmojiMartPicker = dynamic(() => import("@emoji-mart/react"), { ssr: false });
const getCurrentTs = () => Date.now();
function htmlNodeToMarkdown(node: Node): string {
  if (node.nodeType === Node.TEXT_NODE) {
    return (node.textContent || "").replace(/\u00a0/g, " ");
  }
  if (node.nodeType !== Node.ELEMENT_NODE) return "";
  const el = node as HTMLElement;
  const tag = el.tagName.toLowerCase();
  if (tag === "br") return "\n";
  if (tag === "ul") {
    const items = Array.from(el.children)
      .filter((c) => c.tagName.toLowerCase() === "li")
      .map((li) => `• ${htmlNodeToMarkdown(li).replace(/\n+/g, " ").trim()}`)
      .filter((s) => s !== "•");
    return items.join("\n") + "\n";
  }
  if (tag === "ol") {
    const items = Array.from(el.children)
      .filter((c) => c.tagName.toLowerCase() === "li")
      .map((li, idx) => `${idx + 1}. ${htmlNodeToMarkdown(li).replace(/\n+/g, " ").trim()}`)
      .filter((s) => !/^\d+\.\s*$/.test(s));
    return items.join("\n") + "\n";
  }
  const inner = Array.from(el.childNodes).map(htmlNodeToMarkdown).join("");
  if (tag === "b" || tag === "strong") {
    return inner.trim() ? `**${inner}**` : inner;
  }
  if (tag === "i" || tag === "em") {
    return inner.trim() ? `*${inner}*` : inner;
  }
  if (tag === "u") {
    return inner.trim() ? `__${inner}__` : inner;
  }
  if (tag === "s" || tag === "strike" || tag === "del") {
    return inner.trim() ? `~~${inner}~~` : inner;
  }
  if (tag === "h1" || tag === "h2" || tag === "h3") {
    const cleaned = inner.replace(/\n+$/, "");
    return cleaned ? `# ${cleaned}\n` : "";
  }
  if (tag === "div" || tag === "p") {
    const cleaned = inner.replace(/\n$/, "");
    return cleaned + "\n";
  }
  return inner;
}
function serializeEditorToMarkdown(root: HTMLElement | null): string {
  if (!root) return "";
  const raw = Array.from(root.childNodes).map(htmlNodeToMarkdown).join("");
  return raw.replace(/\r/g, "").replace(/\n+$/, "");
}
interface InboxTabProps {
  isActive: boolean;
  autoReplyRunning: boolean;
  accountStatusVersion?: number;
  realtimeMessageEvent: { accountID?: string; convID?: string; msg?: InboxMessage } | null;
  onOpenAIBotModal: () => void;
  onUnreadTotalChange: (total: number) => void;
  onIncomingMessage?: (ev: {
    accountID: string;
    convID: string;
    convName?: string;
    isGroup?: boolean;
    isMuted?: boolean;
    senderName: string;
    message: string;
    timestamp?: number;
  }) => void;
}
const makeStickerPack = (pid: number, name: string, startID: number, count = 40) => ({
  id: `pack_${pid}`,
  name,
  icon: `https://stickershop.line-scdn.net/stickershop/v1/sticker/${startID}/android/sticker.png`,
  items: Array.from({ length: count }, (_, i) => {
    const sid = startID + i;
    return {
      id: String(sid),
      url: `https://stickershop.line-scdn.net/stickershop/v1/sticker/${sid}/android/sticker.png`,
      label: `${name} #${i + 1}`,
    };
  }),
});
const zaloStickerPacks = [
  makeStickerPack(789, "Gà Sally", 10855, 40),
  makeStickerPack(1002, "Gấu Brown", 16063, 40),
  makeStickerPack(1003, "Thỏ Cony", 16103, 40),
  makeStickerPack(1001, "Moon Dễ Thương", 16023, 40),
  makeStickerPack(1004, "James Hài Hước", 16143, 40),
  makeStickerPack(1008, "Ếch Keroppi", 16343, 40),
];
const defaultQuickReplies = [
  "Dạ vâng ạ!",
  "Bạn Kiểm Tra Tin Nhắn Giúp Mình Nhé!",
  "Bên Mình Đang Có Chương Trình Ưu Đãi Đặc Biệt Hôm Nay.",
  "Cảm Ơn Bạn Đã Liên Hệ. Mình Hỗ Trợ Bạn Ngay Đây Ạ.",
  "Chào {name}, anh/chị cần tư vấn mẫu nào để em báo giá chi tiết ạ?",
];
function RichTextContent({ text }: { text: string }) {
  const lines = text.split("\n");
  const renderInlineTokens = (text: string, keyPrefix: string): React.ReactNode => {
    const tokenRe = /(\*\*\*[\s\S]+?\*\*\*|\*\*[\s\S]+?\*\*|__[\s\S]+?__|~~[\s\S]+?~~|\*[^*\n]+\*|@All|@[A-Za-zÀ-ỹ0-9_]+(?:\s[A-Za-zÀ-ỹ0-9_]+){0,2})/g;
    const parts: React.ReactNode[] = [];
    let lastIdx = 0;
    let match: RegExpExecArray | null;
    let partIdx = 0;
    while ((match = tokenRe.exec(text)) !== null) {
      if (match.index > lastIdx) {
        parts.push(
          <React.Fragment key={`${keyPrefix}-t-${partIdx++}`}>
            {text.slice(lastIdx, match.index)}
          </React.Fragment>
        );
      }
      const tok = match[0];
      const k = `${keyPrefix}-m-${partIdx++}`;
      if (tok.startsWith("***") && tok.endsWith("***") && tok.length > 6) {
        parts.push(
          <strong key={k}>
            <em>{renderInlineTokens(tok.slice(3, -3), k)}</em>
          </strong>
        );
      } else if (tok.startsWith("**") && tok.endsWith("**") && tok.length > 4) {
        parts.push(<strong key={k}>{renderInlineTokens(tok.slice(2, -2), k)}</strong>);
      } else if (tok.startsWith("__") && tok.endsWith("__") && tok.length > 4) {
        parts.push(<u key={k}>{renderInlineTokens(tok.slice(2, -2), k)}</u>);
      } else if (tok.startsWith("~~") && tok.endsWith("~~") && tok.length > 4) {
        parts.push(<del key={k}>{renderInlineTokens(tok.slice(2, -2), k)}</del>);
      } else if (tok.startsWith("*") && tok.endsWith("*") && tok.length > 2) {
        parts.push(<em key={k}>{renderInlineTokens(tok.slice(1, -1), k)}</em>);
      } else if (tok.startsWith("@") && tok.length > 1) {
        parts.push(
          <span key={k} className="font-semibold underline decoration-primary/60">
            {tok}
          </span>
        );
      } else {
        parts.push(<React.Fragment key={k}>{tok}</React.Fragment>);
      }
      lastIdx = match.index + tok.length;
    }
    if (lastIdx < text.length) {
      parts.push(
        <React.Fragment key={`${keyPrefix}-e-${partIdx++}`}>
          {text.slice(lastIdx)}
        </React.Fragment>
      );
    }
    return parts;
  };
  const renderFormattedLine = (line: string, lineIdx: number) => {
    const isHeading = line.startsWith("# ");
    const content = isHeading ? line.slice(2) : line;
    const rendered = renderInlineTokens(content, `l${lineIdx}`);
    if (isHeading) {
      return <span className="text-sm font-semibold block mb-0.5">{rendered}</span>;
    }
    return rendered;
  };
  return (
    <>
      {lines.map((line, idx) => (
        <React.Fragment key={idx}>
          {renderFormattedLine(line, idx)}
          {idx < lines.length - 1 && <br />}
        </React.Fragment>
      ))}
    </>
  );
}
function InboxImageBubble({ thumb, viewURL }: { thumb: string; viewURL: string }) {
  const [src, setSrc] = useState(APIURL(thumb));
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    setSrc(APIURL(thumb));
    setFailed(false);
  }, [thumb]);
  if (failed) {
    return (
      <div className="my-1 max-w-xs">
        <a
          href={APIURL(viewURL)}
          target="_blank"
          rel="noreferrer"
          className="p-3 text-muted-foreground text-xs bg-muted rounded-lg flex items-center space-x-1.5"
        >
          <Image className="w-4 h-4" />
          <span>[Hình Ảnh]</span>
        </a>
      </div>
    );
  }
  return (
    <div className="my-1 max-w-xs">
      <a
        href={APIURL(viewURL)}
        target="_blank"
        rel="noreferrer"
        className="block group relative overflow-hidden rounded-xl border border-border shadow-md bg-card"
      >
        <img
          src={src}
          alt="Zalo"
          onError={() => {
            const fallback = src.replace("/jxl/", "/jpg/").replace(".jxl", ".jpg");
            if (fallback !== src) setSrc(fallback);
            else setFailed(true);
          }}
          className="w-full max-h-64 object-cover group-hover:scale-105 transition duration-200"
          loading="lazy"
        />
        <div className="absolute bottom-1.5 right-1.5 px-2 py-0.5 rounded-md bg-foreground/70 text-background text-xs flex items-center space-x-1 opacity-0 group-hover:opacity-100 transition backdrop-blur-sm">
          <Maximize2 className="w-2.5 h-2.5" />
          <span>Xem Ảnh Lớn</span>
        </div>
      </a>
    </div>
  );
}
export function InboxTab({
  isActive,
  autoReplyRunning,
  accountStatusVersion = 0,
  realtimeMessageEvent,
  onOpenAIBotModal,
  onUnreadTotalChange,
  onIncomingMessage,
}: InboxTabProps) {
  const onIncomingMessageRef = useRef(onIncomingMessage);
  onIncomingMessageRef.current = onIncomingMessage;
  const { resolvedTheme } = useTheme();
  const [mobilePane, setMobilePane] = useState<"accounts" | "conversations" | "chat">("accounts");
  const [accounts, setAccounts] = useState<InboxAccount[]>([]);
  const [pausedAIConvs, setPausedAIConvs] = useState<string[]>([]);
  const [suggestingAI, setSuggestingAI] = useState(false);
  const [selectedAccountID, setSelectedAccountID] = useState<string | null>(null);
  const [conversations, setConversations] = useState<InboxConversation[]>([]);
  const [selectedConvID, setSelectedConvID] = useState<string | null>(null);
  const [draftConv, setDraftConv] = useState<InboxConversation | null>(null);
  const [messages, setMessages] = useState<InboxMessage[]>([]);
  const [messageLimit, setMessageLimit] = useState(60);
  const [convSearch, setConvSearch] = useState("");
  const [convFilter, setConvFilter] = useState<"all" | "unread" | "user" | "group">("all");
  const [loadingConvs, setLoadingConvs] = useState(false);
  const [loadingMsgs, setLoadingMsgs] = useState(false);
  const [syncingInbox, setSyncingInbox] = useState(false);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [sending, setSending] = useState(false);
  const sendingRef = useRef(false);
  const pollingInFlightRef = useRef(false);
  const [composerText, setComposerText] = useState("");
  const [pendingAttachments, setPendingAttachments] = useState<MediaAttachment[]>([]);
  const [priority, setPriority] = useState<"" | "important" | "urgent">("");
  const refreshAIPausedState = useCallback(async () => {
    try {
      const st = await inboxTabAPI.getAIBotConfig();
      setPausedAIConvs(st.pausedConversations || []);
    } catch {
      return;
    }
  }, []);
  useEffect(() => {
    if (!isActive) return;
    const t = setTimeout(() => {
      void refreshAIPausedState();
    }, 0);
    return () => clearTimeout(t);
  }, [isActive, autoReplyRunning, refreshAIPausedState]);
  const currentAIConvKey = useMemo(() => {
    if (!selectedAccountID || !selectedConvID) return "";
    const cid = selectedConvID.startsWith("g") && /^\d+$/.test(selectedConvID.slice(1))
      ? selectedConvID.slice(1)
      : selectedConvID;
    return `${selectedAccountID}:${cid}`;
  }, [selectedAccountID, selectedConvID]);
  const isCurrentConvAIPaused = Boolean(currentAIConvKey && pausedAIConvs.includes(currentAIConvKey));
  const handleToggleConvAIPause = async () => {
    if (!selectedAccountID || !selectedConvID) return;
    try {
      const res = isCurrentConvAIPaused
        ? await inboxTabAPI.resumeAIConversation(selectedAccountID, selectedConvID)
        : await inboxTabAPI.pauseAIConversation(selectedAccountID, selectedConvID);
      setPausedAIConvs(res.pausedConversations || []);
      toast.success(
        isCurrentConvAIPaused
          ? "Đã Bật Lại AI Tự Động Trả Lời Cho Hội Thoại Này"
          : "Đã Tạm Dừng AI Cho Hội Thoại Này"
      );
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Cập Nhật Được Trạng Thái AI"));
    }
  };
  const handleSuggestAIReply = async () => {
    if (!selectedAccountID || !selectedConvID || suggestingAI) return;
    const targetAccID = selectedAccountID;
    const targetConvID = selectedConvID;
    const convName = conversations.find((c) => c.convID === targetConvID)?.name || "";
    setSuggestingAI(true);
    try {
      const res = await inboxTabAPI.suggestAIReply({
        accountID: targetAccID,
        convID: targetConvID,
        convName: convName,
      });
      if (selectedAccountRef.current !== targetAccID || selectedConvRef.current !== targetConvID) return;
      if (inputRef.current) inputRef.current.innerText = res.reply;
      setComposerText(res.reply);
      toast.success(`AI Đã Gợi Ý Câu Trả Lời (${res.model})`);
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Tạo Được Gợi Ý AI"));
    } finally {
      setSuggestingAI(false);
    }
  };
  const [openPopover, setOpenPopover] = useState<
    null | "emoji" | "sticker" | "contact" | "quickreply" | "priority" | "more"
  >(null);
  const [stickerSearch, setStickerSearch] = useState("");
  const [activeStickerPack, setActiveStickerPack] = useState<string>("all");
  const [recentStickers, setRecentStickers] = useState<Array<{ id: string; url: string; label: string }>>(() => {
    if (typeof window === "undefined") return [];
    try {
      const raw = localStorage.getItem("zaloRecentStickers");
      return raw ? JSON.parse(raw) : [];
    } catch {
      return [];
    }
  });
  const [showRichTextBar, setShowRichTextBar] = useState(false);
  const [quickReplies, setQuickReplies] = useState<string[]>(defaultQuickReplies);
  const [newQuickReply, setNewQuickReply] = useState("");
  const [cachedFriends, setCachedFriends] = useState<Record<string, FriendContact[]>>({});
  const [cachedGroups, setCachedGroups] = useState<
    Record<string, Array<{ groupID: string; name: string; avatar?: string; totalMembers?: number }>>
  >({});
  const [contactSearch, setContactSearch] = useState("");
  const [customContactName, setCustomContactName] = useState("");
  const [customContactPhone, setCustomContactPhone] = useState("");
  const messagesBoxRef = useRef<HTMLDivElement | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLDivElement | null>(null);
  const photoInputRef = useRef<HTMLInputElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const pollTickRef = useRef(0);
  const selectedAccountRef = useRef<string | null>(null);
  const selectedConvRef = useRef<string | null>(null);
  const messagesRef = useRef<InboxMessage[]>([]);
  const messagesCacheRef = useRef<Record<string, InboxMessage[]>>({});
  const shouldAutoScrollRef = useRef(true);
  useEffect(() => {
    selectedAccountRef.current = selectedAccountID;
    selectedConvRef.current = selectedConvID;
    messagesRef.current = messages;
    if (selectedAccountID && selectedConvID && messages.length > 0) {
      messagesCacheRef.current[`${selectedAccountID}:${selectedConvID}`] = messages;
    }
  }, [selectedAccountID, selectedConvID, messages]);
  useEffect(() => {
    const t = setTimeout(() => {
      try {
        const saved = localStorage.getItem("zaloProQuickReplies");
        if (saved) setQuickReplies(JSON.parse(saved));
      } catch {
        setQuickReplies(defaultQuickReplies);
      }
    }, 0);
    return () => clearTimeout(t);
  }, []);
  const saveQuickReplies = (list: string[]) => {
    setQuickReplies(list);
    try {
      localStorage.setItem("zaloProQuickReplies", JSON.stringify(list));
    } catch {
      return;
    }
  };
  const scrollToBottom = useCallback(() => {
    const doScroll = () => {
      const box = messagesBoxRef.current;
      if (box) {
        box.scrollTop = box.scrollHeight;
      }
      messagesEndRef.current?.scrollIntoView({ block: "end" });
    };
    requestAnimationFrame(() => {
      doScroll();
      requestAnimationFrame(doScroll);
    });
    setTimeout(doScroll, 80);
    setTimeout(doScroll, 250);
  }, []);
  useEffect(() => {
    if (shouldAutoScrollRef.current && selectedConvID && messages.length > 0) {
      scrollToBottom();
    }
  }, [selectedConvID, messages, scrollToBottom]);
  const mergeServerMessages = useCallback((prev: InboxMessage[], serverMsgs: InboxMessage[]) => {
    const isImgMsg = (s: string) =>
      typeof s === "string" && (s.includes("thumbUrl") || s.includes("rawUrl") || s.includes("oriUrl"));
    const dedupedNext = serverMsgs.filter((m, _, arr) => {
      if (
        m.isMe === 1 &&
        typeof m.msgID === "string" &&
        m.msgID.startsWith("sent_") &&
        isImgMsg(m.message)
      ) {
        const mTs = Number(m.timestamp || 0);
        const hasReal = arr.some(
          (o) =>
            o.isMe === 1 &&
            typeof o.msgID === "string" &&
            !o.msgID.startsWith("sent_") &&
            isImgMsg(o.message) &&
            Math.abs(Number(o.timestamp || 0) - mTs) < 25000
        );
        if (hasReal) return false;
      }
      return true;
    });
    const nowMs = Date.now();
    const pendingOpts = prev.filter(
      (p) =>
        p.isMe === 1 &&
        typeof p.msgID === "string" &&
        p.msgID.startsWith("sent_") &&
        nowMs - Number(p.timestamp || 0) < 15000 &&
        !dedupedNext.some(
          (d) =>
            d.msgID === p.msgID ||
            (d.isMe === 1 &&
              Math.abs(Number(d.timestamp || 0) - Number(p.timestamp || 0)) < 25000 &&
              ((isImgMsg(p.message) && isImgMsg(d.message)) || d.message === p.message))
        )
    );
    return pendingOpts.length > 0 ? [...dedupedNext, ...pendingOpts] : dedupedNext;
  }, []);
  const loadInboxMessages = useCallback(
    async (
      accountID: string,
      convID: string,
      sync = false,
      limit = 60,
      autoScroll = true,
      markRead = false
    ) => {
      try {
        const nextMsgs = await inboxTabAPI.getMessages(accountID, convID, sync, limit, markRead);
        if (selectedAccountRef.current === accountID && selectedConvRef.current === convID) {
          shouldAutoScrollRef.current = autoScroll;
          setMessages((prev) => mergeServerMessages(prev, nextMsgs));
          if (autoScroll) scrollToBottom();
        }
      } catch {
        return;
      } finally {
        if (selectedAccountRef.current === accountID && selectedConvRef.current === convID) {
          setLoadingMsgs(false);
        }
      }
    },
    [scrollToBottom, mergeServerMessages]
  );
  const selectConversation = useCallback(
    async (convID: string, accountIDOverride?: string) => {
      const accID = accountIDOverride || selectedAccountRef.current;
      if (!accID) return;
      selectedConvRef.current = convID;
      shouldAutoScrollRef.current = true;
      setSelectedConvID(convID);
      setConversations((prev) =>
        prev.map((c) => (c.convID === convID ? { ...c, unread: 0 } : c))
      );
      const cached = messagesCacheRef.current[`${accID}:${convID}`] || [];
      setMessages(cached);
      setLoadingMsgs(cached.length === 0);
      setMessageLimit(60);
      setOpenPopover(null);
      await loadInboxMessages(accID, convID, false, 60, true, false);
      void loadInboxMessages(accID, convID, true, 60, true, true);
    },
    [loadInboxMessages]
  );
  const loadConversations = useCallback(
    async (
      accountID: string,
      sync = false,
      autoPickFirst = false,
      silent = false
    ): Promise<InboxConversation[]> => {
      if (sync && !silent) setLoadingConvs(true);
      try {
        const convs = await inboxTabAPI.getConversations(accountID, sync, 300);
        if (selectedAccountRef.current === accountID) {
          const curCID = selectedConvRef.current;
          setConversations((prev) => {
            const normalized = curCID
              ? convs.map((c) => (c.convID === curCID ? { ...c, unread: 0 } : c))
              : convs;
            if (curCID && !normalized.some((c) => c.convID === curCID)) {
              const existingCur = prev.find((c) => c.convID === curCID);
              if (existingCur) return [existingCur, ...normalized];
            }
            return normalized;
          });
          if (autoPickFirst && !selectedConvRef.current && convs.length > 0) {
            await selectConversation(convs[0].convID, accountID);
          }
        }
        return convs;
      } finally {
        if (sync && !silent) setLoadingConvs(false);
      }
    },
    [selectConversation]
  );
  const selectAccount = useCallback(
    async (accountID: string) => {
      setSelectedAccountID(accountID);
      selectedAccountRef.current = accountID;
      setSelectedConvID(null);
      selectedConvRef.current = null;
      setDraftConv(null);
      setMessages([]);
      inboxTabAPI
        .getAccountContactsAndGroups(accountID)
        .then(({ friends, groups }) => {
          setCachedFriends((prev) => ({ ...prev, [accountID]: friends }));
          setCachedGroups((prev) => ({ ...prev, [accountID]: groups }));
        })
        .catch(() => {});
      const convs = await loadConversations(accountID, false, false);
      if (selectedAccountRef.current === accountID) {
        void loadConversations(accountID, true, false, convs.length > 0);
      }
    },
    [loadConversations]
  );
  const loadInboxAccounts = useCallback(async () => {
    try {
      const accs = await inboxTabAPI.getAccounts();
      setAccounts(accs);
      const totalUnread = accs.reduce((sum, a) => sum + (a.unreadCount || 0), 0);
      onUnreadTotalChange(totalUnread);
      const curAccID = selectedAccountRef.current;
      const loggedInAccs = accs.filter((a) => a.status === "loggedIn");
      const stillValid = Boolean(curAccID && loggedInAccs.some((a) => a.id === curAccID));
      if (loggedInAccs.length === 0) {
        setSelectedAccountID(null);
        selectedAccountRef.current = null;
        setConversations([]);
        setSelectedConvID(null);
        selectedConvRef.current = null;
        setDraftConv(null);
        setMessages([]);
        setConvSearch("");
        messagesCacheRef.current = {};
      } else if (!stillValid) {
        await selectAccount(loggedInAccs[0].id);
      } else if (curAccID) {
        void loadConversations(curAccID, true, false, true);
      }
    } catch {
      return;
    }
  }, [onUnreadTotalChange, selectAccount]);
  useEffect(() => {
    if (!isActive) return;
    const t = setTimeout(() => {
      void loadInboxAccounts();
    }, 0);
    return () => clearTimeout(t);
  }, [isActive, accountStatusVersion, loadInboxAccounts]);
  useEffect(() => {
    if (!isActive || !selectedAccountID) return;
    pollTickRef.current = 0;
    const timer = setInterval(async () => {
      if (sendingRef.current || pollingInFlightRef.current) return;
      pollingInFlightRef.current = true;
      try {
        pollTickRef.current += 1;
        const accID = selectedAccountRef.current;
        const convID = selectedConvRef.current;
        if (!accID) return;
        if (convID) {
          try {
            const newMsgs = await inboxTabAPI.getMessages(accID, convID, true, messageLimit);
            if (
              newMsgs.length > 0 &&
              selectedAccountRef.current === accID &&
              selectedConvRef.current === convID
            ) {
              const cur = messagesRef.current;
              const lastCur = cur.length > 0 ? cur[cur.length - 1] : null;
              const lastNew = newMsgs[newMsgs.length - 1];
              if (!lastCur || lastCur.msgID !== lastNew.msgID || newMsgs.length !== cur.length) {
                if (lastCur && lastCur.msgID !== lastNew.msgID && lastNew.isMe !== 1) {
                  const curConvObj = conversations.find((x) => x.convID === convID);
                  onIncomingMessageRef.current?.({
                    accountID: accID,
                    convID: convID,
                    convName: curConvObj?.name || "",
                    isGroup: Boolean(curConvObj?.isGroup || convID.startsWith("g")),
                    isMuted: Boolean(curConvObj?.isMuted),
                    senderName: lastNew.senderName || curConvObj?.name || "Khách Hàng",
                    message: lastNew.message || "[Tin Nhắn Mới]",
                    timestamp: lastNew.timestamp,
                  });
                }
                const box = messagesBoxRef.current;
                const isNearBottom = box
                  ? box.scrollHeight - box.scrollTop - box.clientHeight < 150
                  : true;
                shouldAutoScrollRef.current = isNearBottom || shouldAutoScrollRef.current;
                setMessages((prev) => mergeServerMessages(prev, newMsgs));
                if (shouldAutoScrollRef.current) scrollToBottom();
                setConversations((prev) =>
                  prev.map((c) =>
                    c.convID === convID
                      ? { ...c, lastMsg: lastNew.message, lastTime: lastNew.timestamp }
                      : c
                  )
                );
              }
            }
          } catch {
            return;
          }
        }
        if (pollTickRef.current % 3 === 0) {
          try {
            const convs = await inboxTabAPI.getConversations(accID, true, 300);
            if (convs.length > 0 && selectedAccountRef.current === accID) {
              const curCID = selectedConvRef.current;
              setConversations((prev) => {
                if (prev.length > 0 && onIncomingMessageRef.current) {
                  const prevMap = new Map(prev.map((p) => [p.convID, p]));
                  for (const c of convs) {
                    const old = prevMap.get(c.convID);
                    const newTs = Number(c.lastTime || 0);
                    const oldTs = Number(old?.lastTime || 0);
                    const isNewer =
                      old &&
                      (newTs > oldTs ||
                        (newTs === oldTs && String(c.lastMsg || "") !== String(old.lastMsg || "")));
                    if (isNewer && Number(c.unread || 0) > 0 && !c.isMuted) {
                      onIncomingMessageRef.current({
                        accountID: accID,
                        convID: c.convID,
                        convName: c.name || "",
                        isGroup: Boolean(c.isGroup || String(c.convID || "").startsWith("g")),
                        isMuted: Boolean(c.isMuted),
                        senderName: c.name || "Khách Hàng",
                        message: String(c.lastMsg || "[Tin Nhắn Mới]"),
                        timestamp: newTs,
                      });
                    }
                  }
                }
                const normalized = curCID
                  ? convs.map((c) => (c.convID === curCID ? { ...c, unread: 0 } : c))
                  : convs;
                if (curCID && !normalized.some((c) => c.convID === curCID)) {
                  const existingCur = prev.find((c) => c.convID === curCID);
                  if (existingCur) return [existingCur, ...normalized];
                }
                return normalized;
              });
            }
          } catch {
            return;
          }
        }
      } finally {
        pollingInFlightRef.current = false;
      }
    }, 1000);
    return () => clearInterval(timer);
  }, [isActive, selectedAccountID, selectedConvID, messageLimit]);
  useEffect(() => {
    if (!realtimeMessageEvent?.msg || !realtimeMessageEvent.accountID) return;
    const msg = realtimeMessageEvent.msg;
    const eventConvID = realtimeMessageEvent.convID || "";
    if (selectedAccountRef.current !== realtimeMessageEvent.accountID) return;
    setConversations((prev) => {
      const target = prev.find(
        (c) =>
          c.convID === eventConvID ||
          c.convID === eventConvID.replace(/^g/, "") ||
          `g${c.convID}` === eventConvID
      );
      if (!target) return prev;
      const updated: InboxConversation = {
        ...target,
        lastMsg: msg.message,
        lastTime: msg.timestamp || Date.now(),
        unread:
          msg.isMe !== 1 &&
            selectedConvRef.current !== eventConvID &&
            selectedConvRef.current !== target.convID
            ? (target.unread || 0) + 1
            : target.unread,
      };
      return [updated, ...prev.filter((c) => c.convID !== target.convID)];
    });
    if (
      selectedConvRef.current &&
      (selectedConvRef.current === eventConvID ||
        selectedConvRef.current === eventConvID.replace(/^g/, "") ||
        `g${selectedConvRef.current}` === eventConvID)
    ) {
      setMessages((prev) => {
        const msgTs = Number(msg.timestamp || Date.now());
        const exactIdx = prev.findIndex((m) => m.msgID === msg.msgID);
        const dupIdx =
          exactIdx !== -1
            ? exactIdx
            : prev.findIndex(
              (m) =>
                m.isMe === 1 &&
                msg.isMe === 1 &&
                typeof m.msgID === "string" &&
                m.msgID.startsWith("sent_") &&
                Math.abs(Number(m.timestamp || 0) - msgTs) < 15000 &&
                (m.message === msg.message ||
                  (typeof m.message === "string" &&
                    typeof msg.message === "string" &&
                    ((m.message.includes("recommened.user") &&
                      msg.message.includes("recommened.user")) ||
                      (m.message.includes("thumbUrl") &&
                        msg.message.includes("thumbUrl")))))
            );
        if (dupIdx !== -1) {
          const next = [...prev];
          const existing = next[dupIdx];
          const keepStickerMsg =
            typeof existing.message === "string" && existing.message.includes('"[Nhãn dán]"');
          next[dupIdx] = {
            ...existing,
            ...msg,
            msgID: existing.msgID,
            message: keepStickerMsg ? existing.message : msg.message,
          };
          return next;
        }
        return [...prev, msg];
      });
      scrollToBottom();
    }
  }, [realtimeMessageEvent]);
  const selectedConv = useMemo(
    () =>
      conversations.find((c) => c.convID === selectedConvID) ||
      (draftConv && draftConv.convID === selectedConvID ? draftConv : null),
    [conversations, selectedConvID, draftConv]
  );
  const filteredConvs = useMemo(() => {
    const kw = convSearch.trim().toLowerCase();
    return conversations.filter((c) => {
      const preview = parseZaloMsg(c.lastMsg).text;
      if (
        kw &&
        !(c.name || "").toLowerCase().includes(kw) &&
        !(c.convID || "").toLowerCase().includes(kw) &&
        !preview.toLowerCase().includes(kw)
      ) {
        return false;
      }
      if (convFilter === "unread") return (c.unread || 0) > 0;
      if (convFilter === "user") return !c.isGroup;
      if (convFilter === "group") return Boolean(c.isGroup);
      return true;
    });
  }, [conversations, convSearch, convFilter]);
  const extraSearchContacts = useMemo(() => {
    const kw = convSearch.trim().toLowerCase();
    if (!kw || !selectedAccountID || convFilter === "unread") return [];
    const existingIDs = new Set(
      conversations.flatMap((c) => {
        const cid = String(c.convID || "");
        return [cid, cid.replace(/^g/, ""), `g${cid.replace(/^g/, "")}`];
      })
    );
    const items: Array<{ convID: string; name: string; avatar: string; isGroup: number }> = [];
    if (convFilter === "all" || convFilter === "user") {
      for (const f of cachedFriends[selectedAccountID] || []) {
        const fid = String(f.userID || "");
        if (!fid || existingIDs.has(fid)) continue;
        if ((f.name || "").toLowerCase().includes(kw) || fid.toLowerCase().includes(kw)) {
          items.push({ convID: fid, name: f.name || fid, avatar: f.avatar || "", isGroup: 0 });
        }
      }
    }
    if (convFilter === "all" || convFilter === "group") {
      for (const g of cachedGroups[selectedAccountID] || []) {
        const gid = String(g.groupID || "");
        if (!gid || existingIDs.has(gid)) continue;
        if ((g.name || "").toLowerCase().includes(kw) || gid.toLowerCase().includes(kw)) {
          items.push({
            convID: gid.startsWith("g") ? gid : `g${gid}`,
            name: g.name || gid,
            avatar: g.avatar || "",
            isGroup: 1,
          });
        }
      }
    }
    return items.slice(0, 20);
  }, [convSearch, selectedAccountID, convFilter, conversations, cachedFriends, cachedGroups]);
  const openExtraTargetChat = useCallback(
    async (target: { convID: string; name: string; avatar?: string; isGroup?: number }) => {
      const accID = selectedAccountRef.current;
      if (!accID) return;
      const nextConv: InboxConversation = {
        convID: target.convID,
        name: target.name,
        avatar: target.avatar || "",
        isGroup: target.isGroup ? 1 : 0,
        unread: 0,
        totalMsg: 0,
        lastMsg: "",
        lastTime: Date.now(),
      };
      setDraftConv(nextConv);
      setConversations((prev) => {
        if (prev.some((c) => c.convID === target.convID)) return prev;
        return [nextConv, ...prev];
      });
      await selectConversation(target.convID, accID);
    },
    [selectConversation]
  );
  const handleSyncCurrentInbox = async () => {
    if (!selectedAccountID) {
      toast.warning("Vui Lòng Chọn Tài Khoản Zalo Cần Đồng Bộ");
      return;
    }
    setSyncingInbox(true);
    try {
      await loadConversations(selectedAccountID, true, true);
      if (selectedConvID) {
        await loadInboxMessages(selectedAccountID, selectedConvID, true, messageLimit, true);
      }
    } catch (err) {
      toast.error("Lỗi Đồng Bộ: " + (err instanceof Error ? err.message : String(err)));
    } finally {
      setSyncingInbox(false);
    }
  };
  const handleLoadMoreOlder = async () => {
    if (!selectedAccountID || !selectedConvID) return;
    const nextLimit = messageLimit + 60;
    setMessageLimit(nextLimit);
    setLoadingOlder(true);
    const prevHeight = messagesBoxRef.current?.scrollHeight || 0;
    await loadInboxMessages(selectedAccountID, selectedConvID, true, nextLimit, false);
    requestAnimationFrame(() => {
      if (messagesBoxRef.current) {
        messagesBoxRef.current.scrollTop = messagesBoxRef.current.scrollHeight - prevHeight;
      }
      setLoadingOlder(false);
    });
  };
  const handleFilesSelected = async (files: FileList | File[]) => {
    const arr = Array.from(files || []);
    if (arr.length === 0) return;
    for (const file of arr) {
      try {
        const data = await inboxTabAPI.uploadMedia(file);
        if (data?.file) {
          setPendingAttachments((prev) => [...prev, data.file!]);
        }
      } catch (err) {
        toast.error(getAPIErrorMessage(err, `Ko Thể Tải Lên Tệp "${file.name}"`));
        continue;
      }
    }
    if (photoInputRef.current) photoInputRef.current.value = "";
    if (fileInputRef.current) fileInputRef.current.value = "";
  };
  const syncEditorToState = useCallback(() => {
    const el = inputRef.current;
    if (!el) return;
    const md = serializeEditorToMarkdown(el);
    setComposerText(md);
    if (md === "/") setOpenPopover("quickreply");
  }, []);
  const clearStickyFormatting = useCallback(() => {
    const el = inputRef.current;
    if (!el) return;
    try {
      el.focus();
      for (const cmd of ["bold", "italic", "underline", "strikeThrough"] as const) {
        if (document.queryCommandState(cmd)) {
          document.execCommand(cmd);
        }
      }
      document.execCommand("removeFormat");
    } catch {
      return;
    }
  }, []);
  const setEditorText = useCallback(
    (val: string) => {
      if (inputRef.current) {
        if (!val) {
          inputRef.current.innerHTML = "";
          clearStickyFormatting();
        } else {
          inputRef.current.innerText = val;
        }
      }
      setComposerText(val);
    },
    [clearStickyFormatting]
  );
  const insertToken = (token: string) => {
    const el = inputRef.current;
    if (!el) {
      setComposerText((prev) => prev + token);
      return;
    }
    el.focus();
    const sel = window.getSelection();
    if (!sel || sel.rangeCount === 0 || !el.contains(sel.anchorNode)) {
      const range = document.createRange();
      range.selectNodeContents(el);
      range.collapse(false);
      sel?.removeAllRanges();
      sel?.addRange(range);
    }
    try {
      document.execCommand("insertText", false, token);
    } catch {
      el.appendChild(document.createTextNode(token));
    }
    syncEditorToState();
  };
  const applyRichFormat = (
    type: "bold" | "italic" | "underline" | "strike" | "heading" | "bullet" | "number"
  ) => {
    const el = inputRef.current;
    if (!el) return;
    el.focus();
    const sel = window.getSelection();
    if (!sel || sel.rangeCount === 0 || !el.contains(sel.anchorNode)) {
      const range = document.createRange();
      range.selectNodeContents(el);
      range.collapse(false);
      sel?.removeAllRanges();
      sel?.addRange(range);
    }
    if (type === "bold") {
      document.execCommand("bold");
    } else if (type === "italic") {
      document.execCommand("italic");
    } else if (type === "underline") {
      document.execCommand("underline");
    } else if (type === "strike") {
      document.execCommand("strikeThrough");
    } else if (type === "heading") {
      let node: Node | null = sel?.anchorNode || null;
      let inHeading = false;
      while (node && node !== el) {
        if (node.nodeType === Node.ELEMENT_NODE && /^H[1-3]$/.test((node as HTMLElement).tagName)) {
          inHeading = true;
          break;
        }
        node = node.parentNode;
      }
      document.execCommand("formatBlock", false, inHeading ? "div" : "h3");
    } else if (type === "bullet") {
      document.execCommand("insertUnorderedList");
    } else if (type === "number") {
      document.execCommand("insertOrderedList");
    }
    syncEditorToState();
  };
  const openContactPopover = async () => {
    if (openPopover === "contact") {
      setOpenPopover(null);
      return;
    }
    setOpenPopover("contact");
    if (!selectedAccountID) return;
    if (!cachedFriends[selectedAccountID]) {
      try {
        const friends = await inboxTabAPI.getAccountContacts(selectedAccountID);
        setCachedFriends((prev) => ({ ...prev, [selectedAccountID]: friends }));
      } catch {
        setCachedFriends((prev) => ({ ...prev, [selectedAccountID]: [] }));
      }
    }
  };
  const sendMessage = async (opts?: {
    stickerOverride?: string;
    stickerURLOverride?: string;
    contactCardOverride?: ContactCardPayload;
  }) => {
    if (!selectedAccountID || !selectedConvID) {
      toast.warning("Vui Lòng Chọn Cuộc Hội Thoại Trước");
      return;
    }
    let rawText = opts?.stickerOverride || opts?.stickerURLOverride ? "" : composerText.trim();
    const sticker = opts?.stickerOverride || "";
    const stickerURL = opts?.stickerURLOverride || "";
    let contactCard: ContactCardPayload | null = opts?.contactCardOverride || null;
    const attachments =
      opts?.stickerOverride || opts?.stickerURLOverride || opts?.contactCardOverride ? [] : [...pendingAttachments];
    const mediaPaths = attachments.map((a) => a.path);
    const activePriority = priority;
    if (!contactCard && !sticker && !stickerURL && mediaPaths.length === 0 && rawText) {
      const cleanPhone = rawText.replace(/[\s.\-()]/g, "");
      if (/^(?:\+?84|0)[0-9]{8,10}$/.test(cleanPhone)) {
        contactCard = { name: cleanPhone, phone: cleanPhone, avatar: "" };
        rawText = "";
      }
    }
    if (!rawText && !sticker && !stickerURL && !contactCard && mediaPaths.length === 0) return;
    const convName = selectedConv?.name || "";
    const nowTs = getCurrentTs();
    const optimisticMsgs: InboxMessage[] = [];
    let displayText = rawText;
    if (convName && displayText.includes("{name}")) {
      displayText = displayText.replace(/\{name\}/g, convName);
    }
    if (activePriority === "important" && displayText && !displayText.startsWith("[QUAN TRỌNG]")) {
      displayText = `[QUAN TRỌNG]\n${displayText}`;
    } else if (activePriority === "urgent" && displayText && !displayText.startsWith("[KHẨN CẤP]")) {
      displayText = `[KHẨN CẤP]\n${displayText}`;
    }
    if (sticker && !displayText) displayText = sticker === "__LIKE__" ? "[Like]" : sticker;
    if (stickerURL) {
      optimisticMsgs.push({
        msgID: `sent_${nowTs}`,
        isMe: 1,
        message: JSON.stringify({
          title: "[Nhãn dán]",
          thumbUrl: stickerURL,
          oriUrl: stickerURL,
          params: JSON.stringify({ width: 240, height: 240 }),
        }),
        timestamp: nowTs,
        senderName: "Bạn",
      });
    } else if (displayText) {
      optimisticMsgs.push({
        msgID: `sent_${nowTs}`,
        isMe: 1,
        message: displayText,
        timestamp: nowTs,
        senderName: "Bạn",
      });
    }
    const skipOptimisticCard = Boolean(
      contactCard && !contactCard.avatar && contactCard.name === contactCard.phone
    );
    if (contactCard && !skipOptimisticCard) {
      optimisticMsgs.push({
        msgID: `sent_${nowTs + 1}`,
        isMe: 1,
        message: JSON.stringify({
          action: "recommened.user",
          title: contactCard.name || "Danh Thiếp Zalo",
          thumbUrl: contactCard.avatar || "",
          description: JSON.stringify({ phone: contactCard.phone || "" }),
        }),
        timestamp: nowTs + 1,
        senderName: "Bạn",
      });
    }
    attachments.forEach((att, idx) => {
      let msgJson = "";
      if (att.type === "image") {
        msgJson = JSON.stringify({
          title: att.filename,
          thumbUrl: att.previewURL,
          oriUrl: att.previewURL,
          params: JSON.stringify({ width: 800, height: 600 }),
        });
      } else if (att.type === "video") {
        msgJson = JSON.stringify({
          title: att.filename,
          oriUrl: att.previewURL,
          duration: 10000,
          fileSize: att.sizeBytes || 0,
          params: JSON.stringify({
            video_height: 720,
            duration: 10000,
            fileSize: att.sizeBytes || 0,
            fileExt: "mp4",
          }),
        });
      } else {
        const ext = (att.filename.split(".").pop() || "file").toLowerCase();
        msgJson = JSON.stringify({
          title: att.filename,
          href: att.previewURL,
          fileSize: att.sizeBytes || 0,
          params: JSON.stringify({ fileExt: ext, fileSize: att.sizeBytes || 0 }),
        });
      }
      optimisticMsgs.push({
        msgID: `sent_${nowTs + 2 + idx}`,
        isMe: 1,
        message: msgJson,
        timestamp: nowTs + 2 + idx,
        senderName: "Bạn",
      });
    });
    setMessages((prev) => [...prev, ...optimisticMsgs]);
    scrollToBottom();
    if (!opts?.stickerOverride && !opts?.stickerURLOverride && !opts?.contactCardOverride) {
      setEditorText("");
      setPendingAttachments([]);
      setPriority("");
    }
    if (selectedConv && optimisticMsgs.length > 0) {
      const lastOpt = optimisticMsgs[optimisticMsgs.length - 1];
      setConversations((prev) => {
        const updated = {
          ...selectedConv,
          lastMsg: lastOpt.message,
          lastTime: lastOpt.timestamp,
        };
        return [updated, ...prev.filter((c) => c.convID !== selectedConv.convID)];
      });
    }
    sendingRef.current = true;
    setSending(true);
    try {
      const data = await inboxTabAPI.sendMessage(selectedAccountID, selectedConvID, {
        text: rawText,
        convName: convName,
        mediaPaths: mediaPaths,
        contactCard: contactCard,
        sticker,
        stickerURL: stickerURL,
        priority: activePriority,
      });
      if (contactCard && data.data) {
        const rawData = data.data as Record<string, unknown> | Record<string, unknown>[];
        const recs: Record<string, unknown>[] = Array.isArray(rawData)
          ? rawData
          : Array.isArray((rawData as { records?: Record<string, unknown>[] }).records)
            ? ((rawData as { records: Record<string, unknown>[] }).records)
            : [rawData as Record<string, unknown>];
        const srvCard =
          recs.find(
            (r) => r && typeof r.message === "string" && r.message.includes("recommened.user")
          ) || recs[0];
        if (srvCard && typeof srvCard.message === "string" && srvCard.message) {
          const srvMsgStr = srvCard.message;
          const srvMsgID = String(srvCard.msgID || `sent_${nowTs + 1}`);
          const srvTs = Number(srvCard.timestamp || nowTs + 1);
          setMessages((prev) => {
            const optIdx = prev.findIndex((m) => m.msgID === `sent_${nowTs + 1}`);
            const dupWSIdx = prev.findIndex((m) => m.msgID === srvMsgID);
            if (optIdx !== -1) {
              const next = [...prev];
              next[optIdx] = { ...next[optIdx], msgID: srvMsgID, message: srvMsgStr, timestamp: srvTs };
              return next;
            }
            if (dupWSIdx === -1) {
              return [
                ...prev,
                {
                  msgID: srvMsgID,
                  isMe: 1,
                  message: srvMsgStr,
                  timestamp: srvTs,
                  senderName: "Bạn",
                },
              ];
            }
            return prev;
          });
          scrollToBottom();
          if (selectedConv) {
            setConversations((prev) => {
              const updated = {
                ...selectedConv,
                lastMsg: srvMsgStr,
                lastTime: srvTs,
              };
              return [updated, ...prev.filter((c) => c.convID !== selectedConv.convID)];
            });
          }
        }
      }
      if (autoReplyRunning) void refreshAIPausedState();
    } catch (err) {
      toast.error("Lỗi Khi Gửi Tin Nhắn: " + getAPIErrorMessage(err, "Ko Thể Gửi Tin Nhắn"));
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  };
  const pasteFromClipboard = async () => {
    try {
      if (navigator.clipboard && navigator.clipboard.read) {
        const items = await navigator.clipboard.read();
        const files: File[] = [];
        for (const item of items) {
          for (const type of item.types) {
            if (type.startsWith("image/")) {
              const blob = await item.getType(type);
              const ext = type.split("/")[1] || "png";
              files.push(new File([blob], `clipboard_${Date.now()}.${ext}`, { type }));
            }
          }
        }
        if (files.length > 0) {
          await handleFilesSelected(files);
          return;
        }
      }
      toast.info(
        "Hãy Nhấn Tổ Hợp Phím Win + Shift + S Để Chụp Vùng Màn Hình, Sau Đó Bấm Vào Ô Nhập Tin Nhắn & Nhấn Ctrl + V Để Dán Ảnh!"
      );
    } catch {
      toast.info(
        "Bạn Có Thể Nhấn Trực Tiếp Ctrl + V Vào Ô Nhập Tin Nhắn Để Dán Ảnh Chụp Màn Hình Từ Clipboard!"
      );
    }
  };
  const filteredFriends = useMemo(() => {
    if (!selectedAccountID) return [];
    const kw = contactSearch.trim().toLowerCase();
    const isSystemContact = (name: string) => {
      const n = name.trim().toLowerCase();
      return n === "my documents" || n === "cloud của tôi" || n === "truyền file";
    };
    return (cachedFriends[selectedAccountID] || [])
      .filter(
        (f) =>
          !isSystemContact(f.name || "") &&
          (!kw ||
            (f.name || "").toLowerCase().includes(kw) ||
            (f.userID || "").includes(kw))
      )
      .slice(0, 40);
  }, [cachedFriends, selectedAccountID, contactSearch]);
  const hasContent = composerText.trim().length > 0 || pendingAttachments.length > 0;
  const renderParsedBody = (rawMsg: string) => {
    const parsed = parseZaloMsg(rawMsg);
    if (parsed.type === "text") {
      return (
        <>
          {parsed.priorityBadge === "important" && (
            <div className="mb-1 inline-flex items-center space-x-1 px-1.5 py-0.5 rounded bg-warning-soft border border-warning text-warning-soft-foreground text-xs font-semibold uppercase tracking-wider">
              <span>Quan Trọng</span>
            </div>
          )}
          {parsed.priorityBadge === "urgent" && (
            <div className="mb-1 inline-flex items-center space-x-1 px-1.5 py-0.5 rounded bg-destructive-soft border border-destructive text-destructive-soft-foreground text-xs font-semibold uppercase tracking-wider">
              <span>Khẩn Cấp</span>
            </div>
          )}
          {parsed.priorityBadge && <br />}
          <RichTextContent text={parsed.rawText} />
        </>
      );
    }
    if (parsed.type === "cardList") {
      return (
        <div className="space-y-1">
          {parsed.items.map((item, idx) => (
            <div
              key={idx}
              className="flex items-start space-x-2.5 p-2 bg-background rounded-xl my-1 border border-border text-left"
            >
              {item.thumb && (
                <img
                  src={APIURL(item.thumb)}
                  alt={item.title}
                  className="w-14 h-14 rounded-lg object-cover shrink-0 border border-border"
                />
              )}
              <div className="flex-1 min-w-0">
                <div className="font-semibold text-xs text-foreground leading-tight">{item.title}</div>
                {item.description && (
                  <div className="text-xs text-foreground mt-0.5 line-clamp-2 leading-relaxed">
                    {item.description}
                  </div>
                )}
                {item.href && (
                  <a
                    href={item.href}
                    target="_blank"
                    rel="noreferrer"
                    className="text-primary hover:underline text-xs mt-1 inline-flex items-center space-x-1 font-semibold"
                  >
                    <span>Xem Tin Tức</span>
                    <ExternalLink className="w-2.5 h-2.5" />
                  </a>
                )}
              </div>
            </div>
          ))}
        </div>
      );
    }
    if (parsed.type === "friendWelcome") {
      return null;
    }
    if (parsed.type === "video") {
      return (
        <div className="rounded-xl overflow-hidden bg-card border border-border my-1 max-w-sm text-left shadow-lg">
          <div className="relative bg-foreground flex items-center justify-center min-h-[140px] max-h-64 group overflow-hidden">
            {parsed.thumb ? (
              <img src={APIURL(parsed.thumb)} alt={parsed.title} className="w-full h-full object-cover" />
            ) : (
              <div className="w-full h-36 bg-muted flex items-center justify-center text-muted-foreground">
                <Video className="w-10 h-10" />
              </div>
            )}
            <div className="absolute inset-0 bg-foreground/40 flex items-center justify-center group-hover:bg-foreground/25 transition">
              {parsed.targetLink ? (
                <a
                  href={APIURL(parsed.targetLink)}
                  target="_blank"
                  rel="noreferrer"
                  className="w-12 h-12 rounded-full bg-primary/90 hover:bg-primary-hover text-primary-foreground flex items-center justify-center shadow-xl hover:scale-110 transition"
                >
                  <Play className="w-5 h-5 ml-0.5" />
                </a>
              ) : (
                <div className="w-12 h-12 rounded-full bg-primary/90 text-primary-foreground flex items-center justify-center shadow-xl">
                  <Play className="w-5 h-5 ml-0.5" />
                </div>
              )}
            </div>
            {parsed.badge && (
              <div className="absolute bottom-2 right-2 px-2 py-0.5 rounded-md bg-foreground/75 text-background text-xs font-semibold backdrop-blur-sm">
                {parsed.badge}
              </div>
            )}
          </div>
          <div className="p-2.5 flex items-center justify-between text-xs bg-muted border-t border-border">
            <span className="text-foreground font-medium truncate mr-2">{parsed.title}</span>
            {parsed.targetLink && (
              <a
                href={APIURL(parsed.targetLink)}
                target="_blank"
                rel="noreferrer"
                download
                className="px-2 py-1 rounded bg-primary hover:bg-primary-hover text-second text-xs font-semibold shrink-0"
              >
                Mở / Tải
              </a>
            )}
          </div>
        </div>
      );
    }
    if (parsed.type === "image") {
      return <InboxImageBubble thumb={parsed.thumb} viewURL={parsed.viewURL} />;
    }
    if (parsed.type === "voice") {
      return (
        <div className="flex items-center space-x-2.5 p-2.5 bg-card rounded-xl my-1 border border-border max-w-xs shadow">
          <div className="w-8 h-8 rounded-full bg-primary flex items-center justify-center text-primary-foreground shrink-0">
            <Mic className="w-4 h-4" />
          </div>
          <div className="flex-1 min-w-0">
            <div className="text-xs font-semibold text-foreground">Tin Nhắn Thoại</div>
            <div className="text-xs text-muted-foreground">{parsed.dur}</div>
          </div>
          {parsed.href && (
            <a
              href={APIURL(parsed.href)}
              target="_blank"
              rel="noreferrer"
              className="text-primary text-xs hover:underline font-semibold shrink-0"
            >
              Nghe
            </a>
          )}
        </div>
      );
    }
    if (parsed.type === "call") {
      return (
        <div
          className={`inline-flex items-center space-x-2 px-3 py-1.5 rounded-xl my-1 border ${parsed.isMissed
            ? "text-destructive-soft-foreground bg-destructive-soft border-destructive"
            : "text-success-soft-foreground bg-success-soft border-success"
            }`}
        >
          {parsed.isMissed ? <PhoneMissed className="w-4 h-4 shrink-0" /> : <PhoneCall className="w-4 h-4 shrink-0" />}
          <span className="text-xs font-semibold">{parsed.label}</span>
        </div>
      );
    }
    if (parsed.type === "contact") {
      return (
        <div className="w-[310px] max-w-full rounded-xl overflow-hidden border border-border shadow-xl text-left bg-card my-1">
          <div className="px-4 pt-3.5 pb-3.5 bg-primary text-primary-foreground relative">
            <div className="flex items-start space-x-3">
              {parsed.avatar ? (
                <img
                  src={parsed.avatar}
                  alt={parsed.contactName}
                  className="w-12 h-12 rounded-full object-cover shrink-0 border border-border/25 shadow"
                />
              ) : (
                <div className="w-12 h-12 rounded-full bg-card/20 text-primary-foreground flex items-center justify-center font-semibold text-xs shrink-0">
                  <User className="w-5 h-5" />
                </div>
              )}
              <div className="min-w-0 flex-1 pt-0.5">
                <div className="font-semibold text-[15px] text-primary-foreground truncate leading-snug">
                  {parsed.contactName}
                </div>
                {parsed.phone ? (
                  <div className="text-[13px] text-primary-foreground mt-0.5 tracking-wide font-mono">
                    {parsed.phone}
                  </div>
                ) : (
                  <div className="text-xs text-primary-foreground mt-0.5">Danh Thiếp Zalo</div>
                )}
              </div>
            </div>
            {parsed.QRURL ? (
              <div className="flex justify-end mt-3">
                <a
                  href={parsed.QRURL}
                  target="_blank"
                  rel="noreferrer"
                  title="Xem Mã QR"
                  className="p-1.5 bg-card rounded-lg shadow-md hover:scale-105 transition inline-block"
                >
                  <img
                    src={parsed.QRURL}
                    alt="QR"
                    className="w-16 h-16 object-contain"
                  />
                </a>
              </div>
            ) : (
              <div className="h-6" />
            )}
          </div>
          <div className="flex items-center bg-card text-[13px] font-semibold text-card-foreground border-t border-border">
            <button
              type="button"
              onClick={() => {
                if (parsed.phone) {
                  navigator.clipboard?.writeText(parsed.phone);
                  toast.success(`Đã Copy SĐT: ${parsed.phone}`);
                } else {
                  toast.warning("Danh Thiếp Ko Có SĐT");
                }
              }}
              className="flex-1 py-2.5 hover:bg-muted-hover/50 transition text-center cursor-pointer"
            >
              Gọi Điện
            </button>
            <div className="w-px h-4 bg-muted-foreground/50" />
            <button
              type="button"
              onClick={() => {
                setConvSearch(parsed.contactName);
              }}
              className="flex-1 py-2.5 hover:bg-muted-hover/50 transition text-center cursor-pointer"
            >
              Nhắn Tin
            </button>
          </div>
        </div>
      );
    }
    if (parsed.type === "file") {
      return (
        <div className="flex items-center space-x-3 p-2.5 bg-card rounded-xl my-1 border border-border max-w-sm text-left shadow">
          <div className="w-9 h-9 rounded-lg bg-warning-soft text-warning-soft-foreground flex items-center justify-center shrink-0">
            <FileText className="w-5 h-5" />
          </div>
          <div className="flex-1 min-w-0">
            <div className="text-xs font-semibold text-foreground truncate">{parsed.fileName}</div>
            {parsed.fileSize && <div className="text-xs text-muted-foreground">{parsed.fileSize}</div>}
          </div>
          {parsed.href && (
            <a
              href={APIURL(parsed.href)}
              target="_blank"
              rel="noreferrer"
              download
              className="px-2.5 py-1 rounded bg-primary hover:bg-primary-hover text-second text-xs font-semibold shrink-0"
            >
              Tải Về
            </a>
          )}
        </div>
      );
    }
    return (
      <div className="rounded-xl overflow-hidden bg-card border border-border my-1 max-w-sm text-left shadow-md">
        {parsed.thumb && (
          <img src={APIURL(parsed.thumb)} alt={parsed.cardTitle} className="w-full h-32 object-cover" />
        )}
        <div className="p-2.5">
          <div className="font-semibold text-xs text-foreground leading-tight">{parsed.cardTitle}</div>
          {parsed.desc && (
            <div className="text-xs text-foreground mt-1 line-clamp-2 leading-relaxed">
              {parsed.desc}
            </div>
          )}
          {parsed.href && (
            <a
              href={parsed.href}
              target="_blank"
              rel="noreferrer"
              className="text-primary hover:underline text-xs mt-1.5 inline-flex items-center space-x-1 font-semibold truncate max-w-full"
            >
              <span>{parsed.href.replace(/^https?:\/\//, "").split("/")[0]}</span>
              <ExternalLink className="w-2.5 h-2.5 ml-1" />
            </a>
          )}
        </div>
      </div>
    );
  };
  return (
    <section
      className="flex flex-col space-y-4"
      style={{ height: "calc(100dvh - 120px)" }}
    >
      <TabBanner
        accent="primary"
        className="shrink-0"
        icon={<MessageSquare className="w-5 h-5" />}
        title={
          <span className="flex flex-wrap items-center gap-2">
            <span>Quản Lý Tin Nhắn Tập Trung</span>
            <span className="px-2 py-0.5 rounded-full text-xs font-semibold bg-success-soft text-success-soft-foreground border border-success">
              Live Chat
            </span>
          </span>
        }
        description="Kiểm Soát Hội Thoại Đa Tài Khoản, Gửi Tin Nhắn Trực Tiếp, Xuất Lịch Sử Chat & Tự Động Trả Lời"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="ghost"
              type="button"
              onClick={onOpenAIBotModal}
              className={
                autoReplyRunning
                  ? "h-auto px-3.5 py-2 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold flex items-center gap-1.5 transition"
                  : "h-auto px-3.5 py-2 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold flex items-center gap-1.5 transition"
              }
            >
              <Bot className="w-3.5 h-3.5" />
              <span>{autoReplyRunning ? "AI Đang Trực" : "AI Tự Động Trả Lời"}</span>
              {autoReplyRunning && (
                <span className="w-2 h-2 rounded-full bg-success animate-pulse" />
              )}
            </Button>
            <Button
              variant="default"
              type="button"
              disabled={syncingInbox}
              onClick={handleSyncCurrentInbox}
              className="capitalize h-auto px-3.5 py-2 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold flex items-center gap-1.5 transition shadow-sm"
            >
              <RefreshCw
                className={`w-3.5 h-3.5 ${syncingInbox ? "animate-spin" : ""}`}
              />
              <span>{syncingInbox ? "Đang Đồng Bộ..." : "Đồng Bộ Tin Nhắn"}</span>
            </Button>
          </div>
        }
      />
      <div className="flex gap-1 sm:hidden" aria-label="Điều Hướng Tin Nhắn">
        {([['accounts', 'Tài khoản'], ['conversations', 'Hội thoại'], ['chat', 'Tin nhắn']] as const).map(([pane, label]) => <button key={pane} type="button" aria-pressed={mobilePane === pane} onClick={() => setMobilePane(pane)} className={`flex-1 rounded-lg px-2 py-2 text-xs font-semibold ${mobilePane === pane ? 'bg-primary-soft text-primary-soft-foreground' : 'bg-card text-muted-foreground'}`}>{label}</button>)}
      </div>
      <div className="glassPanel flex-1 flex rounded-2xl overflow-hidden min-h-0">
        <div className={`${mobilePane === "accounts" ? "flex" : "hidden"} w-full sm:w-40 lg:w-52 xl:w-60 2xl:w-64 border-r border-border sm:flex flex-col shrink-0`}>
          <div className="p-3 border-b border-border flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-foreground uppercase tracking-wider truncate">
              Tài Khoản Zalo
            </span>
            <span className="text-xs font-mono text-muted-foreground whitespace-nowrap shrink-0">{accounts.length} Tài Khoản</span>
          </div>
          <div className="flex-1 overflow-y-auto p-2 space-y-1.5 divide-y divide-border">
            {accounts.length === 0 ? (
              <div className="text-center text-muted-foreground text-xs py-8">
                Chưa Có Tài Khoản Zalo
              </div>
            ) : (
              accounts.map((a) => {
                const isSel = a.id === selectedAccountID;
                const initial = (a.name || "?").trim().charAt(0).toUpperCase();
                const isOnline = a.status === "loggedIn";
                return (
                  <div
                    key={a.id}
                    onClick={() => {
                      if (isOnline) { void selectAccount(a.id); setMobilePane("conversations"); }
                    }}
                    title={!isOnline ? "Tài Khoản Chưa Đăng Nhập — Ko Thể Chọn" : undefined}
                    className={`p-2.5 rounded-xl transition flex items-center justify-between space-x-2.5 ${
                      !isOnline
                        ? "opacity-50 cursor-not-allowed"
                        : isSel
                          ? "bg-primary-soft border border-primary cursor-pointer"
                          : "hover:bg-muted cursor-pointer"
                    }`}
                  >
                    <div className="relative shrink-0">
                      {a.avatarURL && a.avatarURL.startsWith("http") ? (
                        <img
                          src={a.avatarURL}
                          alt={a.name || "Zalo"}
                          className="w-8 h-8 rounded-full object-cover shrink-0 bg-muted"
                        />
                      ) : (
                        <div className="w-8 h-8 rounded-full bg-primary-soft text-primary-soft-foreground flex items-center justify-center text-xs font-semibold shrink-0">
                          {initial}
                        </div>
                      )}
                      <span
                        className={`absolute -bottom-0.5 -right-0.5 w-2.5 h-2.5 rounded-full border-2 border-border ${isOnline ? "bg-success" : "bg-muted-foreground"
                          }`}
                      />
                    </div>
                    <div className="min-w-0 flex-1">
                      <div
                        className={`text-xs font-semibold truncate ${isSel ? "text-primary" : "text-foreground"
                          }`}
                      >
                        {a.name || "Tài Khoản Zalo"}
                      </div>
                      <div className="text-xs text-muted-foreground truncate">
                        {a.phone || "Chưa Có SĐT"}
                      </div>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>
        <div className={`${mobilePane === "conversations" ? "flex" : "hidden"} w-full sm:w-52 lg:w-64 xl:w-72 2xl:w-80 border-r border-border sm:flex flex-col shrink-0`}>
          <div className="p-3 border-b border-border space-y-2">
            <div className="relative">
              <Search className="w-3.5 h-3.5 absolute left-3 top-2.5 text-muted-foreground" />
              <input
                type="text"
                value={convSearch}
                onChange={(e) => setConvSearch(e.target.value)}
                placeholder="Tìm Theo Tên Khách, Nhóm..."
                className="w-full bg-muted border border-border rounded-xl pl-9 pr-3 py-1.5 text-xs text-foreground placeholder:text-muted-foreground focus:outline-none focus:border-primary"
              />
            </div>
            <div className="flex flex-wrap items-center gap-1 text-xs font-medium text-muted-foreground">
              {(
                [
                  { id: "all", label: "Tất Cả" },
                  { id: "unread", label: "Chưa Đọc" },
                  { id: "user", label: "Khách Lẻ" },
                  { id: "group", label: "Nhóm" },
                ] as const
              ).map((f) => {
                const hasUnread =
                  f.id === "unread" && conversations.some((c) => (c.unread || 0) > 0);
                return (
                  <Button
                    variant="ghost"
                    key={f.id}
                    type="button"
                    onClick={() => setConvFilter(f.id)}
                    className={
                      convFilter === f.id
                        ? "h-auto px-2.5 py-1 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold inline-flex items-center gap-1.5"
                        : "h-auto px-2 py-1 !rounded-sm hover:text-foreground text-muted-foreground inline-flex items-center gap-1.5"
                    }
                  >
                    <span>{f.label}</span>
                    {hasUnread && (
                      <span className="w-2 h-2 rounded-full bg-destructive shrink-0" />
                    )}
                  </Button>
                );
              })}
            </div>
          </div>
          <div className="flex-1 overflow-y-auto divide-y divide-border">
            {loadingConvs ? (
              <ListItemsSkeleton rows={6} showAvatar />
            ) : filteredConvs.length === 0 && extraSearchContacts.length === 0 ? (
              <div className="text-center text-muted-foreground text-xs py-8 px-4 space-y-3">
                <div>
                  {convSearch.trim()
                    ? "Ko Tìm Thấy Trong Danh Sách Chat"
                    : convFilter === "unread"
                      ? "Ko Có Tin Nhắn Chưa Đọc"
                      : "Ko Có Cuộc Trò Chuyện Nào"}
                </div>
                {convSearch.trim() && selectedAccountID && (
                  <Button
                    variant="ghost"
                    type="button"
                    onClick={() => {
                      const q = convSearch.trim();
                      const cleanPhone = q.replace(/[\s.-]/g, "");
                      const convID = /^\+?\d{9,12}$/.test(cleanPhone) ? cleanPhone : `search_${Date.now()}`;
                      void openExtraTargetChat({ convID: convID, name: q, isGroup: 0 });
                    }}
                    className="h-auto px-3 py-1.5 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold"
                  >
                    Nhắn Tin Tới &quot;{convSearch.trim()}&quot;
                  </Button>
                )}
              </div>
            ) : (
              <>
                {filteredConvs.map((c) => {
                  const isSel = c.convID === selectedConvID;
                  const isUnread = (c.unread || 0) > 0;
                  const initial = (c.name || "?").trim().charAt(0).toUpperCase();
                  const cAvatar = normalizeZaloMediaURL(c.avatar);
                  const previewText = parseZaloMsg(c.lastMsg).text || "Chưa Có Tin Nhắn";
                  return (
                    <div
                      key={c.convID}
                      onClick={() => { void selectConversation(c.convID); setMobilePane("chat"); }}
                      className={`p-3 cursor-pointer transition flex items-center space-x-3 ${isSel
                          ? "bg-primary-soft border-l-4 border-primary"
                          : isUnread
                            ? "bg-primary-soft/50  hover:bg-muted"
                            : "hover:bg-muted"
                        }`}
                    >
                      <div className="shrink-0">
                        {cAvatar && cAvatar.startsWith("http") ? (
                          <img
                            src={cAvatar}
                            alt={c.name || "Avatar"}
                            className="w-10 h-10 rounded-full object-cover shrink-0 bg-muted"
                          />
                        ) : (
                          <div className="w-10 h-10 rounded-full bg-primary-soft text-primary-soft-foreground flex items-center justify-center text-xs font-semibold shrink-0">
                            {initial}
                          </div>
                        )}
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center justify-between mb-0.5">
                          <div
                            className={`text-xs truncate mr-1.5 flex items-center space-x-1 ${isUnread ? "font-semibold text-foreground" : "font-semibold text-foreground"
                              }`}
                          >
                            <span className="truncate">{c.name || "Khách"}</span>
                            {Boolean(c.isGroup) && (
                              <span className="px-1.5 py-0.2 rounded bg-primary-soft text-primary-soft-foreground text-xs border border-primary">
                                Nhóm
                              </span>
                            )}
                          </div>
                          <div
                            className={`text-xs whitespace-nowrap shrink-0 ${isUnread ? "font-semibold text-foreground" : "text-muted-foreground"
                              }`}
                          >
                            {c.lastTime ? formatChatTime(c.lastTime) : ""}
                          </div>
                        </div>
                        <div className="flex items-center justify-between gap-1.5">
                          <div
                            className={`text-xs truncate pr-1 ${isUnread ? "font-semibold text-foreground" : "text-muted-foreground"
                              }`}
                          >
                            {previewText}
                          </div>
                          {isUnread && (
                            <span className="w-2.5 h-2.5 rounded-full bg-destructive shrink-0" />
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })}
                {extraSearchContacts.length > 0 && (
                  <>
                    <div className="px-3 py-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground bg-muted/50">
                      Danh Bạ &amp; Nhóm ({extraSearchContacts.length})
                    </div>
                    {extraSearchContacts.map((item) => {
                      const cAvatar = normalizeZaloMediaURL(item.avatar);
                      const initial = (item.name || "?").trim().charAt(0).toUpperCase();
                      return (
                        <div
                          key={`extra-${item.convID}`}
                          onClick={() => { void openExtraTargetChat(item); setMobilePane("chat"); }}
                          className="p-3 cursor-pointer hover:bg-muted transition flex items-center space-x-3"
                        >
                          <div className="shrink-0">
                            {cAvatar && cAvatar.startsWith("http") ? (
                              <img
                                src={cAvatar}
                                alt={item.name}
                                className="w-9 h-9 rounded-full object-cover shrink-0 bg-muted"
                              />
                            ) : (
                              <div className="w-9 h-9 rounded-full bg-primary-soft text-primary-soft-foreground flex items-center justify-center text-xs font-semibold shrink-0">
                                {initial}
                              </div>
                            )}
                          </div>
                          <div className="min-w-0 flex-1">
                            <div className="text-xs font-semibold text-foreground truncate flex items-center gap-1.5">
                              <span className="truncate">{item.name}</span>
                              {Boolean(item.isGroup) && (
                                <span className="px-1.5 py-0.2 rounded bg-primary-soft text-primary-soft-foreground text-[10px] border border-primary">
                                  Nhóm
                                </span>
                              )}
                            </div>
                            <div className="text-[11px] text-muted-foreground truncate">
                              Bấm Để Bắt Đầu Nhắn Tin
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </>
                )}
              </>
            )}
          </div>
        </div>
        <div className={`${mobilePane === "chat" ? "flex" : "hidden"} flex-1 sm:flex flex-col min-w-0`}>
          <div className="px-4 py-3 border-b border-border flex flex-wrap items-center justify-between gap-2 shrink-0">
            <div className="flex items-center space-x-3 min-w-0 flex-1">
              {selectedConv ? (
                selectedConv.avatar && selectedConv.avatar.startsWith("http") ? (
                  <img
                    src={normalizeZaloMediaURL(selectedConv.avatar)}
                    alt={selectedConv.name || "Avatar"}
                    className="w-10 h-10 rounded-full object-cover shrink-0 bg-muted"
                  />
                ) : (
                  <div
                    className={`w-10 h-10 rounded-full ${selectedConv.isGroup
                      ? "bg-primary-soft text-primary-soft-foreground"
                      : "bg-primary-soft text-primary-soft-foreground"
                      } shrink-0 flex items-center justify-center font-semibold text-xs`}
                  >
                    {(selectedConv.name || "?").trim().charAt(0).toUpperCase()}
                  </div>
                )
              ) : (
                <div className="w-10 h-10 rounded-full bg-muted shrink-0 flex items-center justify-center font-semibold text-foreground">
                  ?
                </div>
              )}
              <div className="min-w-0">
                <div className="flex items-center space-x-2">
                  <h4 className="font-semibold text-sm text-foreground truncate">
                    {selectedConv ? selectedConv.name || "Khách" : "Chưa Chọn Hội Thoại"}
                  </h4>
                  {selectedConv && (
                    <span
                      className={
                        selectedConv.isGroup
                          ? "inline-flex items-center whitespace-nowrap shrink-0 px-2 py-0.5 rounded-full text-xs font-semibold bg-primary-soft text-primary-soft-foreground border border-primary"
                          : "inline-flex items-center whitespace-nowrap shrink-0 px-2 py-0.5 rounded-full text-xs font-semibold bg-primary-soft text-primary-soft-foreground border border-primary"
                      }
                    >
                      {selectedConv.isGroup ? "Nhóm Chat" : "Bạn Bè / Khách"}
                    </span>
                  )}
                </div>
                <div className="text-xs text-muted-foreground font-mono truncate">
                  {selectedConv
                    ? `${selectedConv.isGroup ? "Nhóm ID" : "UID"}: ${selectedConv.convID}`
                    : "Chọn 1 Cuộc Hội Thoại Bên Trái Để Bắt Đầu Chat"}
                </div>
              </div>
            </div>
            {selectedConv && (
              <div className="flex items-center space-x-2 shrink-0">
                {(autoReplyRunning || isCurrentConvAIPaused) && (
                  <Button
                    variant="ghost"
                    type="button"
                    onClick={handleToggleConvAIPause}
                    title={
                      isCurrentConvAIPaused
                        ? "Bật Lại AI Tự Động Trả Lời Cho Khách Này"
                        : "Tạm Dừng AI Để Bạn Tự Nhắn Với Khách Này"
                    }
                    className={
                      isCurrentConvAIPaused
                        ? "h-auto px-3 py-1.5 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold flex items-center gap-1.5 transition"
                        : "h-auto px-3 py-1.5 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold flex items-center gap-1.5 transition"
                    }
                  >
                    {isCurrentConvAIPaused ? (
                      <>
                        <Play className="w-3.5 h-3.5" />
                        <span>Bật Lại AI</span>
                      </>
                    ) : (
                      <>
                        <Pause className="w-3.5 h-3.5" />
                        <span>Tạm Dừng AI</span>
                      </>
                    )}
                  </Button>
                )}
                <Button variant="ghost"
                  type="button"
                  onClick={() =>
                    window.open(
                      APIURL(
                        `/api/inbox/${selectedAccountID}/conversations/${selectedConvID}/export`
                      ),
                      "_blank"
                    )
                  }
                  title="Tải Toàn Bộ Lịch Sử Tin Nhắn Dạng CSV"
                  className="px-3 py-1.5 rounded-lg bg-muted hover:bg-muted-hover text-foreground text-xs font-semibold flex items-center space-x-1.5 transition"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>Xuất CSV</span>
                </Button>
                <Button variant="ghost"
                  type="button"
                  onClick={() =>
                    selectedAccountID &&
                    selectedConvID &&
                    loadInboxMessages(selectedAccountID, selectedConvID, true, messageLimit, true)
                  }
                  title="Làm Mới Tin Nhắn"
                  className="p-2 rounded-lg bg-muted hover:bg-muted-hover text-muted-foreground hover:text-foreground transition"
                >
                  <RotateCw className="w-3.5 h-3.5" />
                </Button>
              </div>
            )}
          </div>
          <div
            ref={messagesBoxRef}
            onScroll={() => {
              const box = messagesBoxRef.current;
              if (!box) return;
              shouldAutoScrollRef.current =
                box.scrollHeight - box.scrollTop - box.clientHeight < 150;
            }}
            onLoadCapture={() => {
              if (shouldAutoScrollRef.current && messagesBoxRef.current) {
                messagesBoxRef.current.scrollTop = messagesBoxRef.current.scrollHeight;
              }
            }}
            className="flex-1 overflow-y-auto p-5 space-y-3 min-h-0"
          >
            {!selectedConv ? (
              <div className="flex flex-col items-center justify-center h-full text-muted-foreground text-xs py-16 space-y-2">
                <MessageSquareDashed className="w-10 h-10 text-muted-foreground" />
                <span>Chưa Chọn Cuộc Hội Thoại Nào</span>
              </div>
            ) : loadingMsgs && messages.length === 0 ? (
              <div className="flex flex-col items-center justify-center h-full text-muted-foreground text-xs py-16 space-y-2">
                <Loader2 className="w-6 h-6 animate-spin text-primary" />
                <span>Đang Tải Tin Nhắn Từ Zalo...</span>
              </div>
            ) : messages.length === 0 ? (
              <div className="flex flex-col items-center justify-center h-full text-muted-foreground text-xs py-16 space-y-2">
                <MessageSquare className="w-8 h-8 text-muted-foreground" />
                <span>Chưa Có Tin Nhắn Trong Cuộc Hội Thoại Này</span>
              </div>
            ) : (
              <>
                {messages.length >= 50 && (
                  <div className="text-center py-2 mb-3">
                    <Button variant="ghost"
                      type="button"
                      onClick={handleLoadMoreOlder}
                      disabled={loadingOlder}
                      className="h-auto px-4 py-1.5 rounded-full bg-muted hover:bg-muted-hover text-foreground border border-border text-xs font-semibold inline-flex items-center space-x-1.5 transition shadow"
                    >
                      {loadingOlder ? (
                        <Loader2 className="w-3.5 h-3.5 text-primary animate-spin" />
                      ) : (
                        <History className="w-3.5 h-3.5 text-primary" />
                      )}
                      <span>
                        {loadingOlder ? "Đang Nạp Tin Nhắn Cũ..." : "Tải Thêm Tin Nhắn Cũ Hơn"}
                      </span>
                    </Button>
                  </div>
                )}
                {messages.map((m) => {
                  const isMe = m.isMe === 1;
                  const timeStr = m.timestamp ? formatChatTime(m.timestamp) : "";
                  const parsedQuick = parseZaloMsg(m.message);
                  if (parsedQuick.type === "friendWelcome") {
                    const friendDisplayName =
                      (m.senderName && m.senderName !== "Bạn" ? m.senderName : "") ||
                      selectedConv?.name ||
                      "Bạn";
                    return (
                      <div key={m.msgID} className="flex justify-center my-4">
                        <div className="w-full max-w-sm rounded-2xl bg-card border border-border shadow-md overflow-hidden text-center">
                          <div className="px-5 pt-5 pb-4 bg-gradient-to-b from-primary/10 via-primary/5 to-transparent space-y-2.5">
                            <div className="relative mx-auto w-16 h-16">
                              {parsedQuick.avatar ? (
                                <img
                                  src={parsedQuick.avatar}
                                  alt={friendDisplayName}
                                  className="w-16 h-16 rounded-full object-cover border-2 border-card shadow-md"
                                />
                              ) : (
                                <div className="w-16 h-16 rounded-full bg-primary/15 text-primary flex items-center justify-center font-semibold text-xl border-2 border-card shadow-md">
                                  {friendDisplayName.charAt(0).toUpperCase()}
                                </div>
                              )}
                              <span className="absolute -bottom-1 -right-1 w-6 h-6 rounded-full bg-success text-success-foreground text-xs flex items-center justify-center shadow border-2 border-card">
                                <UserCheck className="w-3.5 h-3.5" />
                              </span>
                            </div>
                            <div>
                              <div className="text-sm font-semibold text-foreground">
                                Bạn &amp; {friendDisplayName} Đã Trở Thành Bạn
                              </div>
                              <div className="text-xs text-muted-foreground mt-0.5">
                                {parsedQuick.notifyText} • Chọn Lời Chào Để Bắt Đầu Trò Chuyện
                              </div>
                            </div>
                          </div>
                          <div className="px-4 pb-4 pt-1 flex flex-wrap items-center justify-center gap-2">
                            {[
                              { label: "Chào Bạn!", text: `Chào ${friendDisplayName} Nhé!` },
                              { label: "Rất Vui Làm Quen", text: "Rất Vui Được Kết Bạn Với Bạn!" },
                              { label: "Xin Chào", text: "Xin Chào!" },
                            ].map((q) => (
                              <button
                                key={q.label}
                                type="button"
                                onClick={() => sendMessage({ stickerOverride: q.text })}
                                className="px-3 py-1.5 rounded-full bg-primary/10 hover:bg-primary/20 border border-primary/25 text-primary text-xs font-semibold transition cursor-pointer"
                              >
                                {q.label}
                              </button>
                            ))}
                          </div>
                        </div>
                      </div>
                    );
                  }
                  let isSmallStickerPhoto = false;
                  if (parsedQuick.type === "image" && typeof m.message === "string") {
                    const wm = m.message.match(/\\"width\\"\s*:\s*(\d+)/);
                    const hm = m.message.match(/\\"height\\"\s*:\s*(\d+)/);
                    if (wm && hm && Number(wm[1]) <= 260 && Number(hm[1]) <= 260) {
                      isSmallStickerPhoto = true;
                    }
                  }
                  const isStickerBubble =
                    isSmallStickerPhoto ||
                    (typeof m.message === "string" &&
                      (m.message.includes('"[Nhãn dán]"') ||
                        m.message.includes("stickershop.line-scdn.net") ||
                        m.message.includes("zaloStickersCache")));
                  return isMe ? (
                    <div key={m.msgID} className="flex justify-end items-end space-x-1.5 my-2">
                      {isStickerBubble && parsedQuick.type === "image" ? (
                        <div className="flex flex-col items-end">
                          <img
                            src={APIURL(parsedQuick.thumb || parsedQuick.viewURL)}
                            alt="Sticker"
                            className="w-32 h-32 object-contain drop-shadow-sm"
                          />
                          <div className="text-[11px] text-muted-foreground mt-0.5 flex items-center space-x-1">
                            <span>{timeStr}</span>
                            <Check className="w-2.5 h-2.5 inline" />
                          </div>
                        </div>
                      ) : parsedQuick.type === "image" || parsedQuick.type === "video" || parsedQuick.type === "contact" ? (
                        <div className="max-w-sm flex flex-col items-end">
                          <div className="message-body">{renderParsedBody(m.message)}</div>
                          <div className="text-[11px] text-muted-foreground mt-0.5 flex items-center space-x-1">
                            <span>{timeStr}</span>
                            <Check className="w-2.5 h-2.5 inline" />
                          </div>
                        </div>
                      ) : (
                        <div className="max-w-md bg-primary text-primary-foreground rounded-2xl rounded-br-none px-4 py-2.5 text-xs shadow-md leading-relaxed break-words">
                          <div className="message-body">{renderParsedBody(m.message)}</div>
                          <div className="text-xs text-primary-foreground text-right mt-1 flex items-center justify-end space-x-1">
                            <span>{timeStr}</span>
                            <Check className="w-2.5 h-2.5 inline" />
                          </div>
                        </div>
                      )}
                    </div>
                  ) : (
                    <div key={m.msgID} className="flex justify-start items-end space-x-2 my-2">
                      <div className="max-w-md bg-muted text-foreground border border-border rounded-2xl rounded-bl-none px-4 py-2.5 text-xs shadow-md leading-relaxed break-words">
                        {m.senderName && m.senderName !== "Bạn" && (
                          <div className="text-xs font-semibold text-primary mb-1 flex items-center space-x-1">
                            <span>{m.senderName}</span>
                          </div>
                        )}
                        <div className="message-body">{renderParsedBody(m.message)}</div>
                        <div className="text-xs text-muted-foreground text-right mt-1">{timeStr}</div>
                      </div>
                    </div>
                  );
                })}
                <div ref={messagesEndRef} />
              </>
            )}
          </div>
          {selectedConv && (
            <div
              onDragOver={(e) => {
                e.preventDefault();
                e.stopPropagation();
              }}
              onDrop={async (e) => {
                e.preventDefault();
                e.stopPropagation();
                if (e.dataTransfer?.files?.length) {
                  await handleFilesSelected(e.dataTransfer.files);
                }
              }}
              className="border-t border-border bg-card shrink-0 relative select-none"
            >
              <input
                ref={photoInputRef}
                type="file"
                accept="image/*"
                multiple
                className="hidden"
                onChange={(e) => e.target.files && handleFilesSelected(e.target.files)}
              />
              <input
                ref={fileInputRef}
                type="file"
                multiple
                className="hidden"
                onChange={(e) => e.target.files && handleFilesSelected(e.target.files)}
              />
              {openPopover === "sticker" && (() => {
                const q = stickerSearch.trim().toLowerCase();
                const allPacks = recentStickers.length > 0
                  ? [{ id: "recent", name: "Gần Đây", icon: "", items: recentStickers }, ...zaloStickerPacks]
                  : zaloStickerPacks;
                const handleSendSticker = (st: { id: string; url: string; label: string }) => {
                  setOpenPopover(null);
                  setRecentStickers((prev) => {
                    const next = [st, ...prev.filter((x) => x.url !== st.url)].slice(0, 16);
                    try {
                      localStorage.setItem("zaloRecentStickers", JSON.stringify(next));
                    } catch { }
                    return next;
                  });
                  sendMessage({ stickerURLOverride: st.url });
                };
                return (
                  <div className="absolute bottom-full left-2 mb-2 w-[360px] max-w-[calc(100vw-3rem)] bg-card border border-border rounded-xl shadow-2xl z-40 overflow-hidden">
                    <div className="px-3 pt-2 pb-2 border-b border-border bg-background space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold text-primary border-b-2 border-primary pb-1">
                          STICKER
                        </span>
                        <Button
                          variant="ghost"
                          type="button"
                          onClick={() => setOpenPopover(null)}
                          className="h-auto p-1 text-muted-foreground hover:text-foreground"
                        >
                          <X className="w-3.5 h-3.5" />
                        </Button>
                      </div>
                      <div className="relative">
                        <Search className="w-3.5 h-3.5 text-muted-foreground absolute left-2.5 top-1/2 -translate-y-1/2" />
                        <input
                          type="text"
                          value={stickerSearch}
                          onChange={(e) => setStickerSearch(e.target.value)}
                          placeholder="Tìm Kiếm Sticker..."
                          className="w-full bg-muted/60 border border-border rounded-lg pl-8 pr-2.5 py-1.5 text-xs text-foreground placeholder:text-muted-foreground focus:outline-none focus:border-primary"
                        />
                      </div>
                    </div>
                    <div className="p-2.5 h-72 overflow-y-auto space-y-3">
                      {allPacks
                        .filter((pack) => activeStickerPack === "all" || pack.id === activeStickerPack)
                        .map((pack) => {
                          const filteredItems = q
                            ? pack.items.filter(
                              (st) =>
                                pack.name.toLowerCase().includes(q) ||
                                st.label.toLowerCase().includes(q)
                            )
                            : pack.items;
                          if (filteredItems.length === 0) return null;
                          return (
                            <div key={pack.id} className="space-y-1.5">
                              <div className="text-xs font-semibold text-foreground px-1">
                                {pack.name}
                              </div>
                              <div className="grid grid-cols-4 gap-2">
                                {filteredItems.map((st, idx) => (
                                  <button
                                    key={`${pack.id}-${st.id}-${idx}`}
                                    type="button"
                                    onClick={() => handleSendSticker(st)}
                                    title={st.label}
                                    className="aspect-square flex items-center justify-center p-1 rounded-xl hover:bg-muted/80 hover:scale-105 active:scale-95 transition cursor-pointer"
                                  >
                                    <img
                                      src={st.url}
                                      alt={st.label}
                                      loading="lazy"
                                      className="w-full h-full object-contain"
                                    />
                                  </button>
                                ))}
                              </div>
                            </div>
                          );
                        })}
                    </div>
                    <div className="px-2 py-1.5 border-t border-border bg-background flex items-center gap-1.5 overflow-x-auto">
                      <button
                        type="button"
                        onClick={() => setActiveStickerPack("all")}
                        title="Tất Cả Nhãn Dán"
                        className={`px-2 py-1 rounded-lg text-xs font-medium shrink-0 transition cursor-pointer ${activeStickerPack === "all"
                            ? "bg-primary/15 text-primary ring-1 ring-primary/30"
                            : "text-muted-foreground hover:bg-muted hover:text-foreground"
                          }`}
                      >
                        Tất Cả
                      </button>
                      {zaloStickerPacks.map((pack) => (
                        <button
                          key={pack.id}
                          type="button"
                          onClick={() => setActiveStickerPack(pack.id)}
                          title={pack.name}
                          className={`p-1 rounded-lg shrink-0 transition cursor-pointer ${activeStickerPack === pack.id
                              ? "bg-primary/15 ring-1 ring-primary/30"
                              : "hover:bg-muted"
                            }`}
                        >
                          <img
                            src={pack.icon}
                            alt={pack.name}
                            className="w-7 h-7 object-contain"
                          />
                        </button>
                      ))}
                    </div>
                  </div>
                );
              })()}
              {openPopover === "emoji" && (
                <div className="absolute bottom-full right-2 mb-2 bg-card border border-border rounded-xl shadow-2xl z-40 overflow-hidden max-h-[390px] flex flex-col">
                  <div className="flex items-center justify-between px-3 py-2 border-b border-border bg-background shrink-0">
                    <span className="text-xs font-semibold text-foreground">
                      Biểu Tượng Cảm Xúc
                    </span>
                    <Button
                      variant="ghost"
                      type="button"
                      onClick={() => setOpenPopover(null)}
                      className="h-auto p-1 text-muted-foreground hover:text-foreground"
                    >
                      <X className="w-3.5 h-3.5" />
                    </Button>
                  </div>
                  <div className="overflow-y-auto">
                    <EmojiMartPicker
                      data={emojiMartData}
                      locale="vi"
                      set="native"
                      theme={resolvedTheme === "dark" ? "dark" : "light"}
                      previewPosition="none"
                      skinTonePosition="none"
                      emojiSize={22}
                      emojiButtonSize={32}
                      perLine={8}
                      onEmojiSelect={(em: { native?: string }) => {
                        if (em?.native) insertToken(em.native);
                      }}
                    />
                  </div>
                </div>
              )}
              {openPopover === "contact" && (
                <div className="absolute bottom-full left-0 sm:left-12 mb-2 w-80 max-w-[calc(100vw-3rem)] bg-card border border-border rounded-xl shadow-2xl z-40 p-3 space-y-2.5">
                  <div className="flex items-center justify-between border-b border-border pb-2">
                    <span className="text-xs font-semibold text-foreground flex items-center space-x-1.5">
                      <Contact className="w-4 h-4 text-primary" />
                      <span>Gửi Danh Thiếp Zalo</span>
                    </span>
                    <Button variant="ghost"
                      type="button"
                      onClick={() => setOpenPopover(null)}
                      className="text-muted-foreground hover:text-foreground"
                    >
                      <X className="w-3.5 h-3.5" />
                    </Button>
                  </div>
                  <input
                    type="text"
                    value={contactSearch}
                    onChange={(e) => setContactSearch(e.target.value)}
                    placeholder="Tìm Bạn Bè Hoặc Nhập Tên|SĐT..."
                    className="w-full bg-card border border-border rounded-lg px-2.5 py-1.5 text-xs text-foreground focus:outline-none focus:border-primary"
                  />
                  <div className="max-h-44 overflow-y-auto space-y-1 divide-y divide-border text-xs">
                    {filteredFriends.length === 0 ? (
                      <div className="text-center text-muted-foreground py-3 text-xs">
                        Ko Tìm Thấy Bạn Bè Trong Danh Bạ. Bạn Có Thể Nhập Tên & SĐT Ở Dưới Để Gửi Danh Thiếp
                      </div>
                    ) : (
                      filteredFriends.map((f) => (
                        <div
                          key={f.userID}
                          onClick={() => {
                            setOpenPopover(null);
                            sendMessage({
                              contactCardOverride: {
                                userID: f.userID,
                                name: f.name,
                                phone: "",
                                avatar: f.avatar,
                              },
                            });
                          }}
                          className="py-1.5 px-2 hover:bg-muted rounded-lg cursor-pointer flex items-center justify-between space-x-2"
                        >
                          <div className="flex items-center space-x-2 min-w-0">
                            {f.avatar && f.avatar.startsWith("http") ? (
                              <img
                                src={normalizeZaloMediaURL(f.avatar)}
                                alt={f.name}
                                className="w-7 h-7 rounded-full object-cover shrink-0"
                              />
                            ) : (
                              <div className="w-7 h-7 rounded-full bg-primary-soft text-primary-soft-foreground flex items-center justify-center text-xs font-semibold shrink-0">
                                {(f.name || "?").charAt(0)}
                              </div>
                            )}
                            <span className="text-foreground truncate font-medium">{f.name}</span>
                          </div>
                          <span className="text-xs text-primary font-semibold shrink-0">
                            Gửi Thẻ
                          </span>
                        </div>
                      ))
                    )}
                  </div>
                  <div className="pt-1 border-t border-border flex items-center space-x-1.5">
                    <input
                      type="text"
                      value={customContactName}
                      onChange={(e) => setCustomContactName(e.target.value)}
                      placeholder="Tên Danh Thiếp"
                      className="w-1/2 bg-card border border-border rounded-lg px-2 py-1 text-xs text-foreground"
                    />
                    <input
                      type="text"
                      value={customContactPhone}
                      onChange={(e) => setCustomContactPhone(e.target.value)}
                      placeholder="Số Điện Thoại"
                      className="w-1/2 bg-card border border-border rounded-lg px-2 py-1 text-xs text-foreground"
                    />
                    <Button variant="ghost"
                      type="button"
                      onClick={() => {
                        if (!customContactName.trim() && !customContactPhone.trim()) {
                          toast.warning("Vui Lòng Nhập Tên Hoặc Số Điện Thoại Danh Thiếp");
                          return;
                        }
                        const name = customContactName.trim() || customContactPhone.trim();
                        const phone = customContactPhone.trim();
                        setCustomContactName("");
                        setCustomContactPhone("");
                        setOpenPopover(null);
                        sendMessage({
                          contactCardOverride: { name, phone, avatar: "" },
                        });
                      }}
                      className="h-auto px-2.5 py-1 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold shrink-0 shadow-sm"
                    >
                      Gửi
                    </Button>
                  </div>
                </div>
              )}
              {openPopover === "quickreply" && (
                <div className="absolute bottom-full left-0 sm:left-36 mb-2 w-80 max-w-[calc(100vw-3rem)] bg-card border border-border rounded-xl shadow-2xl z-40 p-3 space-y-2">
                  <div className="flex items-center justify-between border-b border-border pb-1.5">
                    <span className="text-xs font-semibold text-foreground flex items-center space-x-1.5">
                      <Zap className="w-3.5 h-3.5 text-warning" />
                      <span>Tin Nhắn Nhanh</span>
                    </span>
                    <Button variant="ghost"
                      type="button"
                      onClick={() => setOpenPopover(null)}
                      className="text-muted-foreground hover:text-foreground"
                    >
                      <X className="w-3.5 h-3.5" />
                    </Button>
                  </div>
                  <div className="max-h-44 overflow-y-auto space-y-1 text-xs">
                    {quickReplies.length === 0 ? (
                      <div className="text-center text-muted-foreground py-3">Chưa Có Mẫu Câu Nào</div>
                    ) : (
                      quickReplies.map((txt, idx) => (
                        <div
                          key={idx}
                          className="group flex items-center justify-between p-1.5 rounded-lg hover:bg-muted cursor-pointer"
                        >
                          <div
                            onClick={() => {
                              setEditorText(txt);
                              setOpenPopover(null);
                              inputRef.current?.focus();
                            }}
                            className="flex-1 text-foreground truncate pr-2"
                          >
                            {txt}
                          </div>
                          <Button variant="ghost"
                            type="button"
                            onClick={() =>
                              saveQuickReplies(quickReplies.filter((_, i) => i !== idx))
                            }
                            className="opacity-0 group-hover:opacity-100 text-muted-foreground hover:text-destructive px-1"
                          >
                            ×
                          </Button>
                        </div>
                      ))
                    )}
                  </div>
                  <div className="pt-1.5 border-t border-border flex items-center space-x-1.5">
                    <input
                      type="text"
                      value={newQuickReply}
                      onChange={(e) => setNewQuickReply(e.target.value)}
                      placeholder="Thêm Câu Trả Lời Nhanh Mới..."
                      className="flex-1 bg-card border border-border rounded-lg px-2.5 py-1 text-xs text-foreground"
                    />
                    <Button variant="ghost"
                      type="button"
                      onClick={() => {
                        if (!newQuickReply.trim()) return;
                        saveQuickReplies([newQuickReply.trim(), ...quickReplies]);
                        setNewQuickReply("");
                      }}
                      className="h-auto px-2.5 py-1 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold shrink-0 shadow-sm"
                    >
                      + Lưu
                    </Button>
                  </div>
                </div>
              )}
              {openPopover === "priority" && (
                <div className="absolute bottom-full left-0 sm:left-48 mb-2 w-56 max-w-[calc(100vw-3rem)] bg-card border border-border rounded-xl shadow-2xl z-40 p-1.5 space-y-1 text-xs">
                  <Button variant="ghost"
                    type="button"
                    onClick={() => {
                      setPriority("");
                      setOpenPopover(null);
                    }}
                    className="w-full px-2.5 py-1.5 rounded-lg hover:bg-muted text-left flex items-center justify-between text-foreground"
                  >
                    <span>Tin Nhắn Thường</span>
                    {!priority && <Check className="w-3.5 h-3.5 text-primary" />}
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    onClick={() => {
                      setPriority("important");
                      setOpenPopover(null);
                    }}
                    className="w-full px-2.5 py-1.5 rounded-lg hover:bg-muted text-left flex items-center justify-between text-warning font-semibold"
                  >
                    <span>Đánh Dấu Quan Trọng</span>
                    {priority === "important" && <Check className="w-3.5 h-3.5" />}
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    onClick={() => {
                      setPriority("urgent");
                      setOpenPopover(null);
                    }}
                    className="w-full px-2.5 py-1.5 rounded-lg hover:bg-muted text-left flex items-center justify-between text-destructive font-semibold"
                  >
                    <span>Đánh Dấu Khẩn Cấp</span>
                    {priority === "urgent" && <Check className="w-3.5 h-3.5" />}
                  </Button>
                </div>
              )}
              {openPopover === "more" && (
                <div className="absolute bottom-full left-0 sm:left-60 mb-2 w-56 max-w-[calc(100vw-3rem)] bg-card border border-border rounded-xl shadow-2xl z-40 p-1.5 space-y-1 text-xs">
                  <Button variant="ghost"
                    type="button"
                    onClick={() => {
                      insertToken("{name}");
                      setOpenPopover(null);
                    }}
                    className="w-full px-2.5 py-1.5 rounded-lg hover:bg-muted text-left flex items-center space-x-2 text-foreground"
                  >
                    <UserCheck className="w-3.5 h-3.5 text-primary" />
                    <span>
                      Chèn Tên Khách <code>{`{name}`}</code>
                    </span>
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    onClick={() => {
                      insertToken("@All ");
                      setOpenPopover(null);
                    }}
                    className="w-full px-2.5 py-1.5 rounded-lg hover:bg-muted text-left flex items-center space-x-2 text-foreground"
                  >
                    <AtSign className="w-3.5 h-3.5 text-primary" />
                    <span>
                      Nhắc Cả Nhóm <code>@All</code>
                    </span>
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    onClick={() => {
                      setEditorText("");
                      setPendingAttachments([]);
                      setPriority("");
                      setOpenPopover(null);
                    }}
                    className="w-full px-2.5 py-1.5 rounded-lg hover:bg-muted text-left flex items-center space-x-2 text-destructive"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    <span>Xóa Nội Dung Đang Soạn</span>
                  </Button>
                </div>
              )}
                <div className="px-3 py-1.5 border-b border-border flex items-center justify-between bg-card overflow-x-auto">
                <div className="flex items-center space-x-1 text-foreground">
                  <Button variant="ghost"
                    type="button"
                    onClick={() =>
                      setOpenPopover(openPopover === "sticker" ? null : "sticker")
                    }
                    title="Gửi Nhãn Dán"
                    className={`p-1.5 rounded-lg hover:bg-muted hover:text-foreground transition ${openPopover === "sticker" ? "bg-primary-soft text-primary-soft-foreground" : ""
                      }`}
                  >
                    <Sticker className="w-4.5 h-4.5" />
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    onClick={() => photoInputRef.current?.click()}
                    title="Gửi Hình Ảnh"
                    className="p-1.5 rounded-lg hover:bg-muted hover:text-foreground transition"
                  >
                    <Image className="w-4.5 h-4.5" />
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    title="Đính Kèm Tệp Tin / Video / Tài Liệu"
                    className="p-1.5 rounded-lg hover:bg-muted hover:text-foreground transition"
                  >
                    <Paperclip className="w-4.5 h-4.5" />
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    onClick={openContactPopover}
                    title="Gửi Danh Thiếp Zalo"
                    className="h-auto p-1.5 rounded-lg hover:bg-muted hover:text-foreground transition"
                  >
                    <Contact className="w-4.5 h-4.5" />
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    onClick={pasteFromClipboard}
                    title="Dán Nhanh Ảnh Chụp Màn Hình Từ Clipboard"
                    className="h-auto p-1.5 rounded-lg hover:bg-muted hover:text-foreground transition flex items-center space-x-0.5"
                  >
                    <ClipboardPaste className="w-4.5 h-4.5" />
                    <ChevronDown className="w-3 h-3 text-muted-foreground" />
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    onClick={() => {
                      setShowRichTextBar((prev) => {
                        const next = !prev;
                        if (!next) {
                          const el = inputRef.current;
                          if (el) {
                            const plain = (el.innerText || "").replace(/\r/g, "");
                            el.innerHTML = "";
                            if (plain.trim()) el.innerText = plain;
                            setComposerText(plain.replace(/\n+$/, ""));
                            clearStickyFormatting();
                          }
                        }
                        return next;
                      });
                    }}
                    title="Định Dạng Phông Chữ"
                    className={`p-1.5 rounded-lg hover:bg-muted hover:text-foreground transition ${showRichTextBar ? "bg-primary-soft text-primary-soft-foreground" : ""
                      }`}
                  >
                    <Type className="w-4.5 h-4.5" />
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    onClick={() =>
                      setOpenPopover(openPopover === "quickreply" ? null : "quickreply")
                    }
                    title="Tin Nhắn Nhanh / Mẫu Câu Trả Lời Có Sẵn"
                    className="p-1.5 rounded-lg hover:bg-muted hover:text-foreground transition"
                  >
                    <Zap className="w-4.5 h-4.5" />
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    disabled={suggestingAI}
                    onClick={handleSuggestAIReply}
                    title="Dùng Gemini AI Gợi Ý Câu Trả Lời Theo Lịch Sử Hội Thoại"
                    className="p-1.5 rounded-lg hover:bg-primary-soft text-primary-soft-foreground transition disabled:opacity-50"
                  >
                    {suggestingAI ? (
                      <Loader2 className="w-4.5 h-4.5 animate-spin" />
                    ) : (
                      <Sparkles className="w-4.5 h-4.5" />
                    )}
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    onClick={() =>
                      setOpenPopover(openPopover === "priority" ? null : "priority")
                    }
                    title="Đánh Dấu Tin Nhắn Quan Trọng / Khẩn Cấp"
                    className="p-1.5 rounded-lg hover:bg-muted hover:text-foreground transition"
                  >
                    <Flag className="w-4.5 h-4.5" />
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    onClick={() => setOpenPopover(openPopover === "more" ? null : "more")}
                    title="Tùy Chọn Khác"
                    className="p-1.5 rounded-lg hover:bg-muted hover:text-foreground transition"
                  >
                    <MoreHorizontal className="w-[18px] h-[18px]" />
                  </Button>
                </div>
                {priority && (
                  <div
                    className={
                      priority === "important"
                        ? "flex items-center space-x-1 px-2 py-0.5 rounded bg-warning-soft border border-warning text-xs font-semibold text-warning-soft-foreground"
                        : "flex items-center space-x-1 px-2 py-0.5 rounded bg-destructive-soft border border-destructive text-xs font-semibold text-destructive-soft-foreground"
                    }
                  >
                    <span>
                      {priority === "important" ? "QUAN TRỌNG" : "KHẨN CẤP"}
                    </span>
                    <Button variant="ghost"
                      type="button"
                      onClick={() => setPriority("")}
                      className="hover:text-foreground ml-1"
                    >
                      ×
                    </Button>
                  </div>
                )}
              </div>
              {showRichTextBar && (
                <div className="px-3 py-1.5 border-b border-border bg-background flex items-center space-x-1 text-xs text-foreground">
                  <Button variant="ghost"
                    type="button"
                    onMouseDown={(e) => e.preventDefault()}
                    onClick={() => applyRichFormat("bold")}
                    title="In Đậm (Ctrl+B)"
                    className="px-2 py-1 rounded hover:bg-muted font-semibold"
                  >
                    B
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    onMouseDown={(e) => e.preventDefault()}
                    onClick={() => applyRichFormat("italic")}
                    title="In Nghiêng (Ctrl+I)"
                    className="px-2 py-1 rounded hover:bg-muted italic font-serif"
                  >
                    I
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    onMouseDown={(e) => e.preventDefault()}
                    onClick={() => applyRichFormat("underline")}
                    title="Gạch Chân (Ctrl+U)"
                    className="px-2 py-1 rounded hover:bg-muted underline"
                  >
                    U
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    onMouseDown={(e) => e.preventDefault()}
                    onClick={() => applyRichFormat("strike")}
                    title="Gạch Ngang"
                    className="px-2 py-1 rounded hover:bg-muted line-through"
                  >
                    S
                  </Button>
                  <span className="h-3.5 w-[1px] bg-muted mx-1" />
                  <Button variant="ghost"
                    type="button"
                    onMouseDown={(e) => e.preventDefault()}
                    onClick={() => applyRichFormat("heading")}
                    title="Tiêu Đề Lớn"
                    className="px-2 py-1 rounded hover:bg-muted font-semibold text-primary"
                  >
                    H1
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    onMouseDown={(e) => e.preventDefault()}
                    onClick={() => applyRichFormat("bullet")}
                    title="Danh Sách Chấm Đầu Dòng"
                    className="px-2 py-1 rounded hover:bg-muted"
                  >
                    • Danh Sách
                  </Button>
                  <Button variant="ghost"
                    type="button"
                    onMouseDown={(e) => e.preventDefault()}
                    onClick={() => applyRichFormat("number")}
                    title="Danh Sách Đánh Số"
                    className="px-2 py-1 rounded hover:bg-muted"
                  >
                    1. Số Thứ Tự
                  </Button>
                  <span className="text-xs text-muted-foreground ml-auto">
                    Bôi Đen Chữ Rồi Chọn Định Dạng
                  </span>
                </div>
              )}
              {pendingAttachments.length > 0 && (
                <div className="px-3 py-2 border-b border-border bg-background flex items-center space-x-2 overflow-x-auto">
                  {pendingAttachments.map((it, idx) =>
                    it.type === "image" ? (
                      <div
                        key={idx}
                        className="relative group w-16 h-16 rounded-lg overflow-hidden border border-border bg-card shrink-0"
                      >
                        <img
                          src={APIURL(it.previewURL || "")}
                          alt={it.filename}
                          className="w-full h-full object-cover"
                        />
                        <Button variant="ghost"
                          type="button"
                          onClick={() =>
                            setPendingAttachments((prev) => prev.filter((_, i) => i !== idx))
                          }
                          className="absolute top-0.5 right-0.5 w-4 h-4 p-0 rounded-full bg-foreground/80 text-background text-xs flex items-center justify-center hover:bg-destructive-hover hover:text-destructive-foreground"
                        >
                          ×
                        </Button>
                      </div>
                    ) : (
                      <div
                        key={idx}
                        className="relative group flex items-center space-x-2 p-2 rounded-lg border border-border bg-card shrink-0 max-w-[180px]"
                      >
                        <div
                          className={`w-8 h-8 rounded flex items-center justify-center shrink-0 ${it.type === "video"
                            ? "bg-primary-soft text-primary-soft-foreground"
                            : "bg-warning-soft text-warning-soft-foreground"
                            }`}
                        >
                          {it.type === "video" ? (
                            <Video className="w-4 h-4" />
                          ) : (
                            <FileText className="w-4 h-4" />
                          )}
                        </div>
                        <div className="min-w-0 flex-1 pr-3">
                          <div className="text-xs font-semibold text-foreground truncate">
                            {it.filename}
                          </div>
                          <div className="text-xs text-muted-foreground">{it.sizeMB} MB</div>
                        </div>
                        <Button variant="ghost"
                          type="button"
                          onClick={() =>
                            setPendingAttachments((prev) => prev.filter((_, i) => i !== idx))
                          }
                          className="absolute top-1 right-1 w-4 h-4 p-0 rounded-full bg-muted text-foreground text-xs flex items-center justify-center hover:bg-destructive-hover hover:text-destructive-foreground"
                        >
                          ×
                        </Button>
                      </div>
                    )
                  )}
                </div>
              )}
              <div className="px-3.5 py-2.5 flex items-center space-x-2 bg-card">
                <div className="relative flex-1 min-w-0">
                  {!composerText && (
                    <span className="pointer-events-none absolute inset-y-0 left-0 flex items-center text-xs text-muted-foreground truncate max-w-full py-1">
                      {`Nhập @, Tin Nhắn Tới ${selectedConv.name || "Khách Hàng"}`}
                    </span>
                  )}
                  <div
                    ref={inputRef}
                    contentEditable
                    suppressContentEditableWarning
                    role="textbox"
                    aria-multiline="true"
                    onInput={syncEditorToState}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        sendMessage();
                      } else if (e.key === "Escape") {
                        setOpenPopover(null);
                      }
                    }}
                    onPaste={async (e) => {
                      const items = e.clipboardData?.items;
                      if (items) {
                        const files: File[] = [];
                        for (const item of Array.from(items)) {
                          if (item.kind === "file") {
                            const f = item.getAsFile();
                            if (f) files.push(f);
                          }
                        }
                        if (files.length > 0) {
                          e.preventDefault();
                          await handleFilesSelected(files);
                          return;
                        }
                      }
                      e.preventDefault();
                      const plain = e.clipboardData?.getData("text/plain") || "";
                      if (plain) {
                        document.execCommand("insertText", false, plain);
                        syncEditorToState();
                      }
                    }}
                    className="w-full bg-transparent border-0 text-xs text-foreground focus:outline-none max-h-28 overflow-y-auto leading-relaxed py-1 min-h-[24px] break-words [&_h1]:text-sm [&_h1]:font-semibold [&_h2]:text-sm [&_h2]:font-semibold [&_h3]:text-sm [&_h3]:font-semibold [&_ul]:list-disc [&_ul]:pl-4 [&_ol]:list-decimal [&_ol]:pl-4"
                  />
                </div>
                <div className="flex items-center space-x-1.5 shrink-0">
                  <Button variant="ghost"
                    type="button"
                    onClick={() =>
                      setOpenPopover(openPopover === "emoji" ? null : "emoji")
                    }
                    title="Biểu Tượng Cảm Xúc"
                    className={`p-1.5 rounded-full hover:text-foreground hover:bg-muted transition ${openPopover === "emoji" ? "bg-primary-soft text-primary-soft-foreground" : "text-muted-foreground"
                      }`}
                  >
                    <Smile className="w-5 h-5" />
                  </Button>
                  {!hasContent ? (
                    <Button variant="ghost"
                      type="button"
                      onClick={() => sendMessage({ stickerOverride: "__LIKE__" })}
                      title="Gửi Nhanh Biểu Tượng Like"
                      className="p-1.5 rounded-lg hover:bg-muted transition text-primary flex items-center justify-center"
                    >
                      <ThumbsUp className="w-4 h-4" />
                    </Button>
                  ) : (
                    <Button variant="ghost"
                      type="button"
                      disabled={sending}
                      onClick={() => sendMessage()}
                      className="h-auto px-3.5 py-1.5 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold text-xs flex items-center gap-1 transition shadow-sm"
                    >
                      <span>{sending ? "Đang Gửi..." : "Gửi"}</span>
                    </Button>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}