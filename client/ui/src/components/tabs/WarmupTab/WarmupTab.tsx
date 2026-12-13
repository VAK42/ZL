"use client";
import { Flame, Key, Play, Save, Sparkles, Square, Trash2, WandSparkles } from "lucide-react";
import { ThreadCountSelect } from "@/components/ThreadCountSelect";
import { AccountSelector } from "@/components/AccountSelector";
import { SectionHeader } from "@/components/SectionHeader";
import React, { useEffect, useRef, useState } from "react";
import { useConfirm } from "@/components/ConfirmProvider";
import { ActionButton } from "@/components/ActionButton";
import { WarmupTabProps } from "./types/warmupTab.types";
import { TabBanner } from "@/components/TabBanner";
import { warmupTabAPI } from "./API/warmupTab.API";
import { getAPIErrorMessage } from "@/API/axios";
import { Button } from "@/components/ui/button";
import { APIFetch } from "@/lib/API";
import { toast } from "sonner";
const sampleScript = [
  "A: {Alo|Chào bạn} {name}, {dạo này công việc sao rồi|đợt này làm ăn thế nào}?",
  "B: {Vẫn đều đều bạn ạ|Cũng ổn bạn ơi}, {còn bạn thế nào|bên bạn thì sao}?",
  "A: {Bên mình cũng vậy|Mình thì hơi bận chút}, {cuối tuần cà phê nhé|rảnh hú nhau nhé}",
  "B: {Ok chốt vậy nhé|Được đó, nhắn mình nhé}",
].join("\n");
interface SavedScript {
  id: string;
  name: string;
  content: string;
  updatedAt: string;
}
export function WarmupTab({
  accounts,
  warmupRunning,
  onRefreshStatus,
  onSwitchToTerminal,
}: WarmupTabProps) {
  const confirm = useConfirm();
  const [warmupAccs, setWarmupAccs] = useState<string[]>([]);
  const [warmupScripts, setWarmupScripts] = useState(sampleScript);
  const [savedScripts, setSavedScripts] = useState<SavedScript[]>([]);
  const [selectedScriptID, setSelectedScriptID] = useState("");
  const [scriptName, setScriptName] = useState("");
  const [savingScript, setSavingScript] = useState(false);
  const [rounds, setRounds] = useState(8);
  const [delayMin, setDelayMin] = useState(15);
  const [delayMax, setDelayMax] = useState(35);
  const [warmupThreads, setWarmupThreads] = useState("2");
  const [warmupHeadless, setWarmupHeadless] = useState(false);
  const [aiKeyInfo, setAIKeyInfo] = useState<{ hasAPIKey: boolean; maskedKey: string }>({ hasAPIKey: false, maskedKey: "" });
  const [aiKeyInput, setAIKeyInput] = useState("");
  const [editingKey, setEditingKey] = useState(false);
  const [aiTopic, setAITopic] = useState("");
  const [aiCount, setAICount] = useState(6);
  const [aiTurns, setAITurns] = useState(4);
  const [aiGenerating, setAIGenerating] = useState(false);
  const [aiStatus, setAIStatus] = useState<{ text: string; kind: "info" | "ok" | "err" }>({ text: "", kind: "info" });
  const aiAbortRef = useRef<AbortController | null>(null);
  const AIRequestIDRef = useRef("");
  const accsInitRef = useRef(false);
  useEffect(() => {
    if (!accsInitRef.current && accounts.length > 0) {
      accsInitRef.current = true;
      const loggedInIDs = accounts.filter((a) => a.status === "loggedIn").map((a) => a.id);
      setWarmupAccs(loggedInIDs);
    }
  }, [accounts]);
  const loadSavedScripts = async () => {
    try {
      const res = await APIFetch("/api/tools/warmup/scripts");
      if (res.ok) {
        const d = await res.json();
        setSavedScripts(d.scripts || []);
      }
    } catch {}
  };
  const loadAISettings = async () => {
    try {
      const res = await APIFetch("/api/AI/settings");
      if (res.ok) setAIKeyInfo(await res.json());
    } catch {}
  };
  useEffect(() => {
    const t = setTimeout(() => {
      void loadSavedScripts();
      void loadAISettings();
    }, 0);
    return () => clearTimeout(t);
  }, []);
  const handleSelectScript = (id: string) => {
    setSelectedScriptID(id);
    const item = savedScripts.find((x) => x.id === id);
    if (item) {
      setWarmupScripts(item.content);
      setScriptName(item.name);
    } else {
      setScriptName("");
    }
  };
  const handleSaveScript = async (asNew = false) => {
    if (!scriptName.trim()) {
      toast.warning("Vui Lòng Đặt Tên Cho Kịch Bản Trước Khi Lưu!");
      return;
    }
    if (!warmupScripts.trim()) {
      toast.warning("Nội Dung Kịch Bản Đang Trống!");
      return;
    }
    const isUpdate = !!selectedScriptID && !asNew;
    setSavingScript(true);
    try {
      const res = await APIFetch(
        isUpdate ? `/api/tools/warmup/scripts/${selectedScriptID}` : "/api/tools/warmup/scripts",
        {
          method: isUpdate ? "PUT" : "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ name: scriptName.trim(), content: warmupScripts }),
        }
      );
      const d = await res.json();
      if (!res.ok) throw new Error(d.detail || "Lưu Kịch Bản Thất Bại");
      setSelectedScriptID(d.id);
      setScriptName(d.name);
      await loadSavedScripts();
      toast.success(isUpdate ? "Đã Cập Nhật Kịch Bản" : "Đã Lưu Kịch Bản");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : String(e));
    } finally {
      setSavingScript(false);
    }
  };
  const handleDeleteScript = async () => {
    const item = savedScripts.find((x) => x.id === selectedScriptID);
    if (!item) return;
    const ok = await confirm({
      title: "Xóa Kịch Bản",
      description: `Xóa Kịch Bản "${item.name}"?`,
      confirmLabel: "Xóa Kịch Bản",
      variant: "destructive",
    });
    if (!ok) return;
    try {
      const res = await APIFetch(`/api/tools/warmup/scripts/${item.id}`, { method: "DELETE" });
      if (!res.ok) {
        toast.error("Ko Xóa Được Kịch Bản");
        return;
      }
      setSelectedScriptID("");
      setScriptName("");
      await loadSavedScripts();
      toast.success("Đã Xóa Kịch Bản");
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Xóa Được Kịch Bản"));
    }
  };
  const handleSaveAIKey = async () => {
    const key = aiKeyInput.trim();
    if (!key) {
      toast.warning("Vui Lòng Dán Khóa API Gemini!");
      return;
    }
    try {
      const res = await APIFetch("/api/AI/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ geminiAPIKey: key }),
      });
      if (res.ok) {
        setAIKeyInfo(await res.json());
        setAIKeyInput("");
        setEditingKey(false);
        toast.success("Đã Lưu Khóa API Gemini");
      } else {
        toast.error("Ko Lưu Được Khóa API");
      }
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Lưu Được Khóa API"));
    }
  };
  const handleClearAIKey = async () => {
    const ok = await confirm({
      title: "Xóa Khóa API Gemini",
      description: "Xóa Khóa API Gemini Đã Lưu Trên Máy Này?",
      confirmLabel: "Xóa Khóa",
      variant: "destructive",
    });
    if (!ok) return;
    try {
      const res = await APIFetch("/api/AI/settings/APIKey", { method: "DELETE" });
      if (!res.ok) {
        toast.error("Ko Xóa Được Khóa API");
        return;
      }
      setAIKeyInfo(await res.json());
      setEditingKey(false);
      toast.success("Đã Xóa Khóa API Gemini");
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Xóa Được Khóa API"));
    }
  };
  const handleStartWarmup = async () => {
    if (warmupAccs.length < 2) {
      toast.warning("Vui Lòng Tích Chọn Ít Nhất 2 Tài Khoản Zalo Để Nuôi Tương Tác Chéo!");
      return;
    }
    if (!warmupScripts.trim()) {
      toast.warning("Chưa Có Kịch Bản Hội Thoại. Nhập, Chọn Kịch Bản Đã Lưu Hoặc Tạo Bằng AI Trước Khi Chạy!");
      return;
    }
    try {
      await warmupTabAPI.startWarmup({
        accountIDs: warmupAccs,
        rounds,
        delayMin: delayMin,
        delayMax: delayMax,
        customScriptsText: warmupScripts,
        threads: warmupThreads,
        isHeadless: warmupHeadless,
      });
      await onRefreshStatus();
      onSwitchToTerminal();
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Thể Khởi Chạy Nuôi Tài Khoản"));
    }
  };
  const handleGenerateAIScripts = async () => {
    if (!aiKeyInfo.hasAPIKey) {
      setAIStatus({ text: "Chưa Có Khóa API Gemini. Dán Khóa Rồi Bấm Lưu Khóa", kind: "err" });
      return;
    }
    const current = warmupScripts.trim();
    if (current && current !== sampleScript) {
      const ok = await confirm({
        title: "Thay Thế Kịch Bản Hiện Tại?",
        description: "Kịch Bản Hiện Có Sẽ Bị Thay Thế. Tiếp Tục?",
        confirmLabel: "Tiếp Tục",
        variant: "default",
      });
      if (!ok) return;
    }
    const controller = new AbortController();
    const requestID = `${Date.now()}-${Math.random().toString(36).slice(2)}`;
    aiAbortRef.current = controller;
    AIRequestIDRef.current = requestID;
    setAIGenerating(true);
    setAIStatus({ text: "Gemini Đang Viết Kịch Bản, Chờ Khoảng 10–30 Giây...", kind: "info" });
    try {
      const res = await APIFetch("/api/AI/scripts/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          topic: aiTopic.trim(),
          count: aiCount || 6,
          turns: aiTurns || 4,
          requestID: requestID,
        }),
        signal: controller.signal,
      });
      const d = await res.json();
      if (res.status === 409) {
        setAIStatus({ text: "Đã Dừng Tạo Kịch Bản", kind: "info" });
        return;
      }
      if (!res.ok) throw new Error(d.detail || "Tạo Kịch Bản Thất Bại");
      setWarmupScripts(d.scriptsText);
      setSelectedScriptID("");
      setAIStatus({
        text: `Đã Tạo ${d.scriptCount} Kịch Bản · ${(d.turnCounts || []).join(", ")} Lượt. Đọc Lại, Sửa Nếu Cần, Đặt Tên Rồi Bấm Lưu Để Dùng Lại Lần Sau`,
        kind: "ok",
      });
    } catch (e) {
      if (controller.signal.aborted) {
        setAIStatus({ text: "Đã Dừng Tạo Kịch Bản", kind: "info" });
      } else {
        setAIStatus({ text: e instanceof Error ? e.message : String(e), kind: "err" });
      }
    } finally {
      if (aiAbortRef.current === controller) aiAbortRef.current = null;
      setAIGenerating(false);
    }
  };
  const handleCancelAIScripts = async () => {
    const requestID = AIRequestIDRef.current;
    aiAbortRef.current?.abort();
    if (requestID) {
      APIFetch("/api/AI/scripts/cancel", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ requestID: requestID }),
      }).catch(() => {});
    }
  };
  const handleStopWarmup = async () => {
    try {
      await warmupTabAPI.stopWarmup();
      await onRefreshStatus();
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Thể Dừng Nuôi Tài Khoản"));
    }
  };
  return (
    <section className="space-y-6">
      <div className="space-y-6">
        <TabBanner
          accent="primary"
          icon={<Flame className="w-5 h-5" />}
          title="Nuôi Tài Khoản & Tương Tác Chéo Tự Động Giữa Các Tài Khoản"
          description="Mỗi Vòng Xáo Ngẫu Nhiên Rồi Ghép Cặp Liền Nhau, Số Lẻ Thì Tài Khoản Cuối Ghép Với Tài Khoản Đầu. Mỗi Cặp Diễn Trọn 1 Kịch Bản Hội Thoại Nhiều Lượt"
          actions={
            <span
              className={
                warmupRunning
                  ? "inline-flex items-center whitespace-nowrap px-2.5 py-0.5 rounded-full text-xs font-semibold bg-primary-soft text-primary-soft-foreground border border-primary animate-pulse"
                  : "px-3 py-1 rounded-full text-xs font-semibold bg-muted text-muted-foreground"
              }
            >
              {warmupRunning ? "ĐANG NUÔI CHÉO" : "ĐANG NGHỈ"}
            </span>
          }
        />
        <div className="flex flex-col gap-6 items-stretch">
          <div className="min-w-0 glassPanel p-6 rounded-2xl space-y-4">
            <SectionHeader step={1} title="Kịch Bản Hội Thoại Nuôi Tài Khoản" />
            <div>
              <label className="block text-xs font-semibold text-foreground mb-1.5">
                Kịch Bản Đã Lưu
              </label>
              <div className="flex items-center gap-2 mb-3">
                <select
                  value={selectedScriptID}
                  onChange={(e) => handleSelectScript(e.target.value)}
                  className="flex-1 min-w-0 px-3 py-2 rounded-lg bg-card border border-border text-foreground text-xs focus:outline-none focus:border-primary"
                >
                  <option value="">— Kịch Bản Mới —</option>
                  {savedScripts.map((x) => (
                    <option key={x.id} value={x.id}>
                      {x.name}
                    </option>
                  ))}
                </select>
                {selectedScriptID && (
                  <Button variant="ghost"
                    type="button"
                    onClick={handleDeleteScript}
                    title="Xóa Kịch Bản Đang Chọn"
                    className="h-auto px-3 py-2 !rounded-sm !bg-destructive-soft hover:!bg-destructive-soft-hover !text-destructive-soft-foreground    !border-0 text-xs font-semibold flex items-center gap-1"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    <span>Xóa</span>
                  </Button>
                )}
              </div>
              <label className="block text-xs font-semibold text-foreground mb-1.5">
                Nội Dung Kịch Bản
              </label>
              <p className="text-[11px] text-muted-foreground mb-2 leading-relaxed">
                Mỗi Dòng 1 Lượt Lời, <code className="text-primary">A:</code> Là Bên Mở Lời,{" "}
                <code className="text-primary">B:</code> Là Bên Đáp.{" "}
                <strong className="text-foreground">Dòng Trống</strong> Ngăn Cách Các Kịch Bản. Mỗi Cặp Tài Khoản Sẽ Diễn
                Trọn 1 Kịch Bản, Vòng Sau Tự Đổi Sang Kịch Bản Khác
              </p>
              <textarea
                rows={10}
                value={warmupScripts}
                onChange={(e) => setWarmupScripts(e.target.value)}
                placeholder={"A: Câu Mở Lời\nB: Câu Đáp\nA: ...\n\nA: Kịch Bản Thứ Hai..."}
                className="w-full px-4 py-3 rounded-xl bg-card border border-border text-foreground text-xs font-mono focus:outline-none focus:border-primary"
              />
              <div className="flex flex-wrap items-center gap-2 mt-2">
                <input
                  type="text"
                  value={scriptName}
                  onChange={(e) => setScriptName(e.target.value)}
                  placeholder="Tên Kịch Bản — Ví Dụ: Hỏi Thăm Công Việc"
                  maxLength={120}
                  className="flex-1 min-w-[180px] px-3 py-2 rounded-lg bg-card border border-border text-foreground text-xs focus:outline-none focus:border-primary"
                />
                <Button variant="ghost"
                  type="button"
                  onClick={() => handleSaveScript(false)}
                  disabled={savingScript}
                  className="h-auto px-3 py-2 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold flex items-center gap-1.5 shadow-sm"
                >
                  <Save className="w-3.5 h-3.5" />
                  <span>{selectedScriptID ? "Cập Nhật" : "Lưu Kịch Bản"}</span>
                </Button>
                {selectedScriptID && (
                  <Button variant="ghost"
                    type="button"
                    onClick={() => handleSaveScript(true)}
                    disabled={savingScript}
                    className="h-auto px-3 py-2 !rounded-sm bg-muted hover:bg-muted/80 text-foreground border border-border text-xs font-semibold"
                  >
                    Lưu Thành Bản Mới
                  </Button>
                )}
              </div>
            </div>
            <div className="rounded-xl bg-primary-soft/80  border border-border p-4 space-y-3">
              <div className="flex items-center space-x-2">
                <Sparkles className="w-4 h-4 text-primary" />
                <span className="text-xs font-semibold uppercase tracking-wider text-primary">Tạo Kịch Bản Bằng AI</span>
              </div>
              <div className="space-y-1.5">
                {aiKeyInfo.hasAPIKey && !editingKey ? (
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <Key className="w-3.5 h-3.5 text-primary" />
                    <span className="text-muted-foreground">Khóa API Đã Lưu:</span>
                    <code className="font-mono text-foreground">{aiKeyInfo.maskedKey}</code>
                    <Button variant="ghost"
                      type="button"
                      onClick={() => setEditingKey(true)}
                      className="h-auto px-2 py-1 rounded-md text-primary text-xs font-semibold"
                    >
                      Đổi Khóa
                    </Button>
                    <Button variant="ghost"
                      type="button"
                      onClick={handleClearAIKey}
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
                      value={aiKeyInput}
                      onChange={(e) => setAIKeyInput(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") handleSaveAIKey();
                      }}
                      placeholder="Dán Khóa API Gemini Vào Đây"
                      className="flex-1 min-w-0 px-3 py-2 rounded-lg bg-card border border-border text-foreground text-xs focus:outline-none focus:border-primary"
                    />
                    <Button variant="default"
                      type="button"
                      onClick={handleSaveAIKey}
                      className="capitalize h-auto px-3 py-2 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold shadow-sm"
                    >
                      Lưu Khóa
                    </Button>
                    {aiKeyInfo.hasAPIKey && (
                      <Button variant="ghost"
                        type="button"
                        onClick={() => {
                          setEditingKey(false);
                          setAIKeyInput("");
                        }}
                        className="h-auto px-3 py-2 rounded-lg text-muted-foreground text-xs"
                      >
                        Hủy
                      </Button>
                    )}
                  </div>
                )}
                <p className="text-[11px] text-muted-foreground leading-relaxed">
                  Lấy Khóa Miễn Phí Tại{" "}
                  <a href="https://aistudio.google.com/apikey" target="_blank" rel="noopener noreferrer" className="text-primary underline">
                    Google AI Studio
                  </a>
                  . Khóa Được Lưu Trên Máy Này, Lần Sau Ko Cần Dán Lại
                </p>
              </div>
              <div className="space-y-2.5">
                <input
                  type="text"
                  value={aiTopic}
                  onChange={(e) => setAITopic(e.target.value)}
                  placeholder="Chủ Đề Hội Thoại — Ví Dụ: Hỏi Thăm Công Việc, Hẹn Cà Phê Cuối Tuần"
                  className="w-full px-3 py-2 rounded-lg bg-card border border-border text-foreground text-xs focus:outline-none focus:border-primary"
                />
                <div className="flex flex-wrap items-center gap-2">
                  <div className="flex items-center gap-1.5">
                    <label className="text-[11px] text-muted-foreground whitespace-nowrap">Số Kịch Bản</label>
                    <input
                      type="number"
                      min={1}
                      max={20}
                      value={aiCount}
                      onChange={(e) => setAICount(Number(e.target.value))}
                      className="w-14 px-2 py-2 rounded-lg bg-card border border-border text-foreground text-xs"
                    />
                  </div>
                  <div className="flex items-center gap-1.5">
                    <label className="text-[11px] text-muted-foreground whitespace-nowrap">Số Lượt/Kịch Bản</label>
                    <input
                      type="number"
                      min={2}
                      max={10}
                      value={aiTurns}
                      onChange={(e) => setAITurns(Number(e.target.value))}
                      className="w-14 px-2 py-2 rounded-lg bg-card border border-border text-foreground text-xs"
                    />
                  </div>
                  {aiGenerating ? (
                    <Button variant="ghost"
                      type="button"
                      onClick={handleCancelAIScripts}
                      className="h-auto flex-1 min-w-[140px] px-3 py-2.5 !rounded-sm !bg-destructive-soft hover:!bg-destructive-soft-hover !text-destructive-soft-foreground    !border-0 text-xs font-semibold transition flex items-center justify-center gap-1.5"
                    >
                      <Square className="w-3.5 h-3.5" />
                      <span>Dừng Tạo</span>
                    </Button>
                  ) : (
                    <Button variant="default"
                      type="button"
                      onClick={handleGenerateAIScripts}
                      className="capitalize h-auto flex-1 min-w-[140px] px-3 py-2.5 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold transition flex items-center justify-center gap-1.5 shadow-sm"
                    >
                      <WandSparkles className="w-3.5 h-3.5" />
                      <span>Tạo Kịch Bản</span>
                    </Button>
                  )}
                </div>
                {aiStatus.text && (
                  <p
                    className={
                      "text-[11px] " +
                      (aiStatus.kind === "ok" ? "text-success" : aiStatus.kind === "err" ? "text-destructive" : "text-muted-foreground")
                    }
                  >
                    {aiStatus.text}
                  </p>
                )}
              </div>
            </div>
          </div>
          <div className="min-w-0 glassPanel p-6 rounded-2xl space-y-5">
            <SectionHeader step={2} title="Chọn Tài Khoản Tham Gia & Chu Kỳ Nuôi" />
            <div>
              <label className="block text-xs font-semibold text-foreground mb-1.5">
                Chọn Các Tài Khoản Zalo Tham Gia Nuôi Chéo
              </label>
              <AccountSelector
                accounts={accounts}
                selectedIDs={warmupAccs}
                onChange={setWarmupAccs}
              />
            </div>
            <div className="flex flex-col gap-3">
              <div>
                <label className="block text-xs font-semibold text-muted-foreground mb-1">
                  Số Vòng Tương Tác
                </label>
                <input
                  type="number"
                  min={1}
                  max={100}
                  value={rounds}
                  onChange={(e) => setRounds(Number(e.target.value))}
                  className="w-full px-3 py-2 rounded-xl bg-card border border-border text-foreground text-xs"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-muted-foreground mb-1">
                  Delay Min · Giây
                </label>
                <input
                  type="number"
                  min={5}
                  value={delayMin}
                  onChange={(e) => setDelayMin(Number(e.target.value))}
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
                  value={delayMax}
                  onChange={(e) => setDelayMax(Number(e.target.value))}
                  className="w-full px-3 py-2 rounded-xl bg-card border border-border text-foreground text-xs"
                />
              </div>
            </div>
            <div className="flex flex-col gap-3">
              <div>
                <label className="block text-xs font-semibold text-muted-foreground mb-1">
                  Số Cặp Chạy Song Song
                </label>
                <ThreadCountSelect
                  value={warmupThreads}
                  onChange={setWarmupThreads}
                  maxThreads={Math.max(1, Math.floor(warmupAccs.length / 2))}
                  allLabel="Tất Cả Các Cặp"
                />
              </div>
              <label className="flex items-center space-x-2.5 px-3.5 py-2 rounded-xl bg-card border border-border cursor-pointer hover:border-primary transition">
                <input
                  type="checkbox"
                  checked={warmupHeadless}
                  onChange={(e) => setWarmupHeadless(e.target.checked)}
                  className="rounded border-border bg-muted accent-primary"
                />
                <span className="text-xs font-medium text-foreground">Chạy Ẩn</span>
              </label>
            </div>
            <div className="flex items-center gap-3 pt-1">
              <ActionButton
                onClick={handleStartWarmup}
                icon={<Play className="w-4 h-4" />}
                label="Bắt Đầu Nuôi Tài Khoản Chéo"
                className="flex-1"
              />
              <Button variant="ghost"
                type="button"
                onClick={handleStopWarmup}
                className="h-auto px-5 py-3.5 !rounded-md !bg-destructive-soft hover:!bg-destructive-soft-hover !text-destructive-soft-foreground    !border-0 font-semibold text-xs transition"
              >
                Dừng
              </Button>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}