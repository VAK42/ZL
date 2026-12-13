"use client";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Bot, Key, Loader2, Power, Save, Send, Sparkles, Square } from "lucide-react";
import { inboxTabAPI } from "@/components/tabs/InboxTab/API/inboxTab.API";
import React, { useCallback, useEffect, useState } from "react";
import { AccountSelector } from "@/components/AccountSelector";
import { InboxAIBotStatus, ZaloAccount } from "@/types/zalo";
import { useConfirm } from "@/components/ConfirmProvider";
import { getAPIErrorMessage } from "@/API/axios";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
interface InboxAIBotModalProps {
  open: boolean;
  accounts: ZaloAccount[];
  onClose: () => void;
  onStatusChange?: (running: boolean) => void;
}
export function InboxAIBotModal({
  open,
  accounts,
  onClose,
  onStatusChange,
}: InboxAIBotModalProps) {
  const confirm = useConfirm();
  const [status, setStatus] = useState<InboxAIBotStatus | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [toggling, setToggling] = useState(false);
  const [apiKeyInput, setAPIKeyInput] = useState("");
  const [editingKey, setEditingKey] = useState(false);
  const [accountIDs, setAccountIDs] = useState<string[]>([]);
  const [systemPrompt, setSystemPrompt] = useState("");
  const [pollInterval, setPollInterval] = useState(10);
  const [replyDelayMin, setReplyDelayMin] = useState(2);
  const [replyDelayMax, setReplyDelayMax] = useState(5);
  const [maxHistory, setMaxHistory] = useState(12);
  const [skipGroups, setSkipGroups] = useState(true);
  const [autoPauseOnManual, setAutoPauseOnManual] = useState(true);
  const [testInput, setTestInput] = useState("");
  const [testing, setTesting] = useState(false);
  const [testReply, setTestReply] = useState<{ text: string; model: string } | null>(null);
  const applyStatus = useCallback(
    (data: InboxAIBotStatus) => {
      setStatus(data);
      setAccountIDs(data.config.accountIDs || []);
      setSystemPrompt(data.config.systemPrompt || "");
      setPollInterval(data.config.pollInterval ?? 10);
      setReplyDelayMin(data.config.replyDelayMin ?? 2);
      setReplyDelayMax(data.config.replyDelayMax ?? 5);
      setMaxHistory(data.config.maxHistoryMessages ?? 12);
      setSkipGroups(data.config.skipGroups ?? true);
      setAutoPauseOnManual(data.config.autoPauseOnManualReply ?? true);
      onStatusChange?.(Boolean(data.running));
    },
    [onStatusChange]
  );
  const loadConfig = useCallback(async () => {
    setLoading(true);
    try {
      const data = await inboxTabAPI.getAIBotConfig();
      applyStatus(data);
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Tải Được Cấu Hình AI Trả Lời Tự Động"));
    } finally {
      setLoading(false);
    }
  }, [applyStatus]);
  useEffect(() => {
    if (!open) return;
    const t = setTimeout(() => {
      void loadConfig();
    }, 0);
    return () => clearTimeout(t);
  }, [open, loadConfig]);
  if (!open) return null;
  const buildPayload = () => ({
    accountIDs: accountIDs,
    systemPrompt: systemPrompt,
    pollInterval: Math.max(5, Number(pollInterval) || 10),
    replyDelayMin: Math.max(0, Number(replyDelayMin) || 0),
    replyDelayMax: Math.max(Math.max(0, Number(replyDelayMin) || 0), Number.isFinite(Number(replyDelayMax)) ? Number(replyDelayMax) : 5),
    skipGroups: skipGroups,
    autoPauseOnManualReply: autoPauseOnManual,
    maxHistoryMessages: Math.max(4, Math.min(30, Number(maxHistory) || 12)),
  });
  const handleSaveAPIKey = async () => {
    const key = apiKeyInput.trim();
    if (!key) {
      toast.warning("Vui Lòng Dán Khóa API Gemini");
      return;
    }
    setSaving(true);
    try {
      const data = await inboxTabAPI.saveAIBotConfig({ geminiAPIKey: key });
      applyStatus(data);
      setAPIKeyInput("");
      setEditingKey(false);
      toast.success("Đã Lưu Khóa API Gemini");
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Lưu Được Khóa API"));
    } finally {
      setSaving(false);
    }
  };
  const handleClearAPIKey = async () => {
    const ok = await confirm({
      title: "Xóa Khóa API Gemini",
      description: "Xóa Khóa API Gemini Đã Lưu Trên Máy Này?",
      confirmLabel: "Xóa Khóa",
      variant: "destructive",
    });
    if (!ok) return;
    try {
      const data = await inboxTabAPI.clearAIBotKey();
      applyStatus(data);
      setEditingKey(false);
      toast.success("Đã Xóa Khóa API Gemini");
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Xóa Được Khóa API"));
    }
  };
  const handleSaveConfig = async () => {
    setSaving(true);
    try {
      const data = await inboxTabAPI.saveAIBotConfig({
        ...buildPayload(),
        ...(apiKeyInput.trim() ? { geminiAPIKey: apiKeyInput.trim() } : {}),
      });
      applyStatus(data);
      setAPIKeyInput("");
      setEditingKey(false);
      toast.success("Đã Lưu Cấu Hình AI Tự Động Trả Lời");
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Lưu Cấu Hình Thất Bại"));
    } finally {
      setSaving(false);
    }
  };
  const handleStart = async () => {
    if (!status?.hasAPIKey && !apiKeyInput.trim()) {
      toast.warning("Vui Lòng Nhập & Lưu Khóa API Gemini Trước");
      return;
    }
    if (accountIDs.length === 0) {
      toast.warning("Vui Lòng Chọn Ít Nhất 1 Tài Khoản Zalo Để AI Trực Tin Nhắn");
      return;
    }
    setToggling(true);
    try {
      const data = await inboxTabAPI.startAIBot({
        ...buildPayload(),
        ...(apiKeyInput.trim() ? { geminiAPIKey: apiKeyInput.trim() } : {}),
      });
      applyStatus(data);
      setAPIKeyInput("");
      setEditingKey(false);
      toast.success("Đã Bật AI Tự Động Trả Lời Khách Hàng");
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Thể Bật AI Tự Động Trả Lời"));
    } finally {
      setToggling(false);
    }
  };
  const handleStop = async () => {
    setToggling(true);
    try {
      const data = await inboxTabAPI.stopAIBot();
      applyStatus(data);
      toast.success("Đã Tắt AI Tự Động Trả Lời");
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Thể Tắt AI"));
    } finally {
      setToggling(false);
    }
  };
  const handleTest = async () => {
    const sample = testInput.trim();
    if (!sample) {
      toast.error("Nhập 1 Câu Hỏi Mẫu Của Khách Để Thử");
      return;
    }
    setTesting(true);
    try {
      const res = await inboxTabAPI.testAIBot({
        message: sample,
        systemPrompt: systemPrompt,
        geminiAPIKey: apiKeyInput.trim() || undefined,
      });
      setTestReply({ text: res.reply, model: res.model });
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Thử Được Phản Hồi AI"));
    } finally {
      setTesting(false);
    }
  };
  const isRunning = Boolean(status?.running);
  return (
    <Dialog open={open} onOpenChange={(nextOpen) => { if (!nextOpen) onClose(); }}>
      <DialogContent className="bg-card border border-border rounded-2xl sm:max-w-3xl p-0 shadow-2xl flex flex-col gap-0 max-h-[88vh] overflow-hidden">
        <DialogHeader className="flex flex-row items-center justify-between gap-3 space-y-0 px-6 py-4 border-b border-border text-left">
          <div className="flex items-center space-x-2.5 min-w-0">
            <div className="w-9 h-9 rounded-xl bg-primary-soft text-primary-soft-foreground flex items-center justify-center shrink-0">
              <Bot className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <DialogTitle className="text-sm font-semibold text-foreground flex items-center gap-2">
                <span>AI Tự Động Trả Lời Khách Hàng</span>
                <span
                  className={
                    isRunning
                      ? "inline-flex items-center whitespace-nowrap px-2 py-0.5 rounded-full text-[11px] font-semibold bg-success-soft text-success-soft-foreground border border-success animate-pulse"
                      : "inline-flex items-center whitespace-nowrap px-2 py-0.5 rounded-full text-[11px] font-semibold bg-muted text-muted-foreground"
                  }
                >
                  {isRunning ? "Đang Trực AI" : "Đang Tắt"}
                </span>
              </DialogTitle>
              <DialogDescription className="text-xs text-muted-foreground">
                Tự Động Đọc Ngữ Cảnh Hội Thoại &amp; Dùng Gemini AI Phản Hồi Tin Nhắn Mới Từ Khách Hàng
              </DialogDescription>
            </div>
          </div>
          {status?.stats && status.stats.repliedCount > 0 && (
            <div className="text-right text-[11px] text-muted-foreground shrink-0 pr-6">
              <div>Đã Trả Lời: <strong className="text-foreground">{status.stats.repliedCount}</strong></div>
              {status.stats.lastModel && <div className="font-mono">{status.stats.lastModel}</div>}
            </div>
          )}
        </DialogHeader>
        <div className="flex-1 overflow-y-auto p-5 space-y-5">
          {loading && !status ? (
            <div className="py-10 text-center text-xs text-muted-foreground flex items-center justify-center gap-2">
              <Loader2 className="w-4 h-4 animate-spin" />
              <span>Đang Tải Cấu Hình AI...</span>
            </div>
          ) : (
            <>
              <div className="rounded-xl border border-primary/40 bg-primary-soft/50 p-4 space-y-2">
                <div className="flex items-center space-x-2">
                  <Key className="w-4 h-4 text-primary" />
                  <span className="text-xs font-semibold uppercase tracking-wider text-primary">
                    Khóa API Gemini
                  </span>
                </div>
                {status?.hasAPIKey && !editingKey ? (
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span className="text-muted-foreground">Đã Lưu:</span>
                    <code className="font-mono text-foreground px-2 py-0.5 rounded bg-card border border-border">
                      {status.maskedKey}
                    </code>
                    <Button
                      variant="ghost"
                      type="button"
                      onClick={() => setEditingKey(true)}
                      className="h-auto px-2 py-1 rounded-md text-primary text-xs font-semibold"
                    >
                      Đổi Khóa
                    </Button>
                    <Button
                      variant="ghost"
                      type="button"
                      onClick={handleClearAPIKey}
                      className="h-auto px-2 py-1 rounded-md text-destructive text-xs font-semibold"
                    >
                      Xóa Khóa
                    </Button>
                  </div>
                ) : (
                  <div className="flex items-center gap-2">
                    <input
                      type="password"
                      autoComplete="off"
                      value={apiKeyInput}
                      onChange={(e) => setAPIKeyInput(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") handleSaveAPIKey();
                      }}
                      placeholder="Dán Khóa API Gemini Vào Đây..."
                      className="flex-1 min-w-0 px-3 py-2 rounded-lg bg-card border border-border text-foreground text-xs focus:outline-none focus:border-primary"
                    />
                    <Button
                      variant="default"
                      type="button"
                      disabled={saving}
                      onClick={handleSaveAPIKey}
                      className="capitalize h-auto px-3 py-2 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold shadow-sm"
                    >
                      Lưu Khóa
                    </Button>
                    {status?.hasAPIKey && (
                      <Button
                        variant="ghost"
                        type="button"
                        onClick={() => {
                          setEditingKey(false);
                          setAPIKeyInput("");
                        }}
                        className="h-auto px-3 py-2 rounded-lg text-muted-foreground text-xs"
                      >
                        Hủy
                      </Button>
                    )}
                  </div>
                )}
                <p className="text-[11px] text-muted-foreground">
                  Lấy Khóa Miễn Phí Tại{" "}
                  <a
                    href="https://aistudio.google.com/apikey"
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-primary underline"
                  >
                    Google AI Studio
                  </a>
                  {" — "}Tự Động Dùng Model Tối Ưu Chi Phí
                </p>
              </div>
              <div className="space-y-1.5">
                <label className="block text-xs font-semibold text-foreground">
                  Thông Tin Shop, Sản Phẩm &amp; Phong Cách Trả Lời Của AI
                </label>
                <p className="text-[11px] text-muted-foreground">
                  Nhập Bảng Giá, Chính Sách Ship, Giờ Làm Việc, Cách Xưng Hô &amp; Lưu Ý Quan Trọng — AI Sẽ Đọc Kèm 10–12 Tin Nhắn Gần Nhất Để Trả Lời Tự Nhiên
                </p>
                <textarea
                  rows={6}
                  value={systemPrompt}
                  onChange={(e) => setSystemPrompt(e.target.value)}
                  placeholder="VD: Bạn Là Nhân Viên Tư Vấn Shop ABC. Sản Phẩm Chính: ... Giá Bán: ... Freeship Đơn Từ 300k..."
                  className="w-full px-3.5 py-2.5 rounded-xl bg-background border border-border text-foreground text-xs leading-relaxed focus:outline-none focus:border-primary"
                />
              </div>
              <div className="space-y-1.5">
                <label className="block text-xs font-semibold text-foreground">
                  Chọn Tài Khoản Zalo Bật AI Trực Tin Nhắn
                </label>
                <AccountSelector
                  accounts={accounts}
                  selectedIDs={accountIDs}
                  onChange={setAccountIDs}
                />
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div>
                  <label className="block text-[11px] font-semibold text-muted-foreground mb-1">
                    Chu Kỳ Kiểm Tra · Giây
                  </label>
                  <input
                    type="number"
                    min={5}
                    max={120}
                    value={pollInterval}
                    onChange={(e) => setPollInterval(Number(e.target.value))}
                    className="w-full px-3 py-2 rounded-lg bg-background border border-border text-foreground text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-muted-foreground mb-1">
                    Delay Trả Lời Min · Giây
                  </label>
                  <input
                    type="number"
                    min={0}
                    max={30}
                    value={replyDelayMin}
                    onChange={(e) => setReplyDelayMin(Number(e.target.value))}
                    className="w-full px-3 py-2 rounded-lg bg-background border border-border text-foreground text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-muted-foreground mb-1">
                    Delay Trả Lời Max · Giây
                  </label>
                  <input
                    type="number"
                    min={0}
                    max={60}
                    value={replyDelayMax}
                    onChange={(e) => setReplyDelayMax(Number(e.target.value))}
                    className="w-full px-3 py-2 rounded-lg bg-background border border-border text-foreground text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-muted-foreground mb-1">
                    Tin Ngữ Cảnh Gần Nhất
                  </label>
                  <input
                    type="number"
                    min={4}
                    max={30}
                    value={maxHistory}
                    onChange={(e) => setMaxHistory(Number(e.target.value))}
                    className="w-full px-3 py-2 rounded-lg bg-background border border-border text-foreground text-xs"
                  />
                </div>
              </div>
              <div className="flex flex-wrap gap-4 text-xs text-foreground">
                <label className="inline-flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={skipGroups}
                    onChange={(e) => setSkipGroups(e.target.checked)}
                    className="rounded border-border"
                  />
                  <span>Bỏ Qua Nhóm Chat, Chỉ Trả Lời Tin Nhắn Riêng</span>
                </label>
                <label className="inline-flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={autoPauseOnManual}
                    onChange={(e) => setAutoPauseOnManual(e.target.checked)}
                    className="rounded border-border"
                  />
                  <span>Tự Tạm Dừng AI Cho Khách Đó Khi Bạn Nhắn Thủ Công</span>
                </label>
              </div>
              <div className="rounded-xl border border-border bg-muted/50 p-3.5 space-y-2.5">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-foreground">
                  <Sparkles className="w-3.5 h-3.5 text-primary" />
                  <span>Thử Phản Hồi AI Trước Khi Bật</span>
                </div>
                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    value={testInput}
                    onChange={(e) => setTestInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") handleTest();
                    }}
                    placeholder="Nhập Tin Nhắn Mẫu Của Khách Để Thử Phản Hồi AI..."
                    className="flex-1 min-w-0 px-3 py-2 rounded-lg bg-card border border-border text-foreground text-xs focus:outline-none focus:border-primary"
                  />
                  <Button
                    variant="ghost"
                    type="button"
                    disabled={testing}
                    onClick={handleTest}
                    className="h-auto px-3 py-2 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold flex items-center gap-1.5 shrink-0"
                  >
                    {testing ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
                    <span>Thử AI</span>
                  </Button>
                </div>
                {testReply && (
                  <div className="p-3 rounded-lg bg-card border border-border text-xs space-y-1">
                    <div className="text-[11px] text-muted-foreground font-mono">
                      Phản Hồi Mẫu · {testReply.model}:
                    </div>
                    <div className="text-foreground whitespace-pre-wrap leading-relaxed">
                      {testReply.text}
                    </div>
                  </div>
                )}
              </div>
              {status?.stats?.lastError && (
                <div className="p-3 rounded-xl bg-destructive-soft border border-destructive text-xs text-destructive-soft-foreground">
                  Lỗi Gần Nhất: {status.stats.lastError}
                </div>
              )}
            </>
          )}
        </div>
        <div className="px-6 py-3.5 border-t border-border bg-muted/30 flex flex-wrap items-center justify-between gap-2">
          <Button
            variant="ghost"
            type="button"
            disabled={saving}
            onClick={handleSaveConfig}
            className="h-auto px-4 py-2 !rounded-sm bg-muted hover:bg-muted/80 text-foreground border border-border text-xs font-semibold flex items-center gap-1.5"
          >
            <Save className="w-3.5 h-3.5" />
            <span>{saving ? "Đang Lưu..." : "Lưu Cấu Hình"}</span>
          </Button>
          <div className="flex items-center gap-2">
            {isRunning ? (
              <Button
                variant="ghost"
                type="button"
                disabled={toggling}
                onClick={handleStop}
                className="h-auto px-4 py-2 !rounded-sm !bg-destructive-soft hover:!bg-destructive-soft-hover !text-destructive-soft-foreground    !border-0 text-xs font-semibold flex items-center gap-1.5"
              >
                <Square className="w-3.5 h-3.5" />
                <span>{toggling ? "Đang Tắt..." : "Tắt AI Tự Động"}</span>
              </Button>
            ) : (
              <Button
                variant="default"
                type="button"
                disabled={toggling}
                onClick={handleStart}
                className="capitalize h-auto px-5 py-2 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold flex items-center gap-1.5 shadow-sm"
              >
                <Power className="w-3.5 h-3.5" />
                <span>{toggling ? "Đang Bật..." : "Bật AI Trả Lời Tự Động"}</span>
              </Button>
            )}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}