"use client";
import { GroupBatchJobState, JoinGroupLinksTabProps } from "../types/groupTab.types";
import { groupTabAPI, useJoinGroupsByLinks } from "../API/groupTab.API";
import { ThreadCountSelect } from "@/components/ThreadCountSelect";
import { AccountSelector } from "@/components/AccountSelector";
import { SectionHeader } from "@/components/SectionHeader";
import { ActionButton } from "@/components/ActionButton";
import { TabBanner } from "@/components/TabBanner";
import { getAPIErrorMessage } from "@/API/axios";
import { Button } from "@/components/ui/button";
import { Link, Loader2, LogIn, Square } from "lucide-react";
import React, { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
const zaloGroupLinkRE = /(?:https?:\/\/)?(zalo\.me\/g\/[A-Za-z0-9_-]+)/i;
function normalizeZaloGroupLink(raw: string): string | null {
  const match = raw.trim().match(zaloGroupLinkRE);
  return match ? `https://${match[1]}` : null;
}
export function JoinGroupLinksTab({
  accounts,
  onSwitchToTerminal,
}: JoinGroupLinksTabProps) {
  const [joinLinks, setJoinLinks] = useState("");
  const [joinNote, setJoinNote] = useState("");
  const [joinDelayMin, setJoinDelayMin] = useState(15);
  const [joinDelayMax, setJoinDelayMax] = useState(30);
  const [joinThreads, setJoinThreads] = useState("3");
  const [joinHeadless, setJoinHeadless] = useState(false);
  const [batchJob, setBatchJob] = useState<GroupBatchJobState | null>(null);
  const [stoppingBatch, setStoppingBatch] = useState(false);
  const [selectedAccs, setSelectedAccs] = useState<string[] | null>(null);
  const firstLoggedIn = accounts.find((a) => a.status === "loggedIn");
  const joinAccs = selectedAccs ?? (firstLoggedIn ? [firstLoggedIn.id] : []);
  const { trigger: joinGroups, isMutating: joining } = useJoinGroupsByLinks();
  const fetchBatchStatus = useCallback(async () => {
    try {
      const data = await groupTabAPI.getGroupBatchStatus();
      if (data.jobs?.join) setBatchJob(data.jobs.join);
    } catch {
      return;
    }
  }, []);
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
      const data = await groupTabAPI.stopGroupBatch("join");
      if (data.jobs?.join) setBatchJob(data.jobs.join);
      if (data.message) toast.info(data.message);
    } catch (err) {
      toast.error(getAPIErrorMessage(err));
    } finally {
      setStoppingBatch(false);
    }
  };
  const handleImportLinks = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (ev) => {
      const content = String(ev.target?.result || "");
      const existingLinks = joinLinks
        .split(/\r?\n/)
        .map((l) => normalizeZaloGroupLink(l) || l.trim())
        .filter(Boolean);
      const seen = new Set<string>(existingLinks);
      let validCount = 0;
      let duplicateCount = 0;
      const newLinks: string[] = [];
      for (const rawLine of content.split(/\r?\n/)) {
        const normalized = normalizeZaloGroupLink(rawLine);
        if (!normalized) continue;
        validCount += 1;
        if (seen.has(normalized)) {
          duplicateCount += 1;
          continue;
        }
        seen.add(normalized);
        newLinks.push(normalized);
      }
      if (validCount === 0) {
        toast.warning("Ko Tìm Thấy Đường Link Zalo Hợp Lệ Nào Trong File!");
      } else if (newLinks.length === 0) {
        toast.info(`Tất Cả ${validCount} Link Trong "${file.name}" Đều Đã Tồn Tại`);
      } else {
        setJoinLinks((prev) => {
          const existing = prev.trim();
          return existing ? `${existing}\n${newLinks.join("\n")}` : newLinks.join("\n");
        });
        const dupNote = duplicateCount > 0 ? ` · Bỏ Qua ${duplicateCount} Link Trùng` : "";
        toast.success(`Đã Nạp ${newLinks.length} Link Mới Từ File "${file.name}"${dupNote}!`);
      }
      e.target.value = "";
    };
    reader.readAsText(file, "utf-8");
  };
  const handleJoinGroups = async () => {
    if (joinAccs.length === 0) {
      toast.warning("Vui Lòng Chọn Ít Nhất 1 Tài Khoản Zalo Thực Hiện!");
      return;
    }
    const validLinks = Array.from(
      new Set(
        joinLinks
          .split(/\r?\n/)
          .map((line) => normalizeZaloGroupLink(line))
          .filter((link): link is string => Boolean(link))
      )
    );
    if (validLinks.length === 0) {
      toast.warning("Vui Lòng Nhập Ít Nhất 1 Link Nhóm Zalo Hợp Lệ");
      return;
    }
    const delayMin = Number(joinDelayMin);
    const delayMax = Number(joinDelayMax);
    if (!Number.isFinite(delayMin) || !Number.isFinite(delayMax) || delayMin < 5 || delayMax < 5) {
      toast.warning("Delay Tối Thiểu & Tối Đa Phải Từ 5 Giây Trở Lên!");
      return;
    }
    if (delayMin > delayMax) {
      toast.warning("Delay Tối Thiểu Ko Được Lớn Hơn Delay Tối Đa!");
      return;
    }
    try {
      const res = await joinGroups({
        accountID: joinAccs[0],
        accountIDs: joinAccs,
        linksText: validLinks.join("\n"),
        joinNote: joinNote.trim(),
        delayMin: delayMin,
        delayMax: delayMax,
        threads: joinThreads,
        isHeadless: joinHeadless,
      });
      if (res?.jobs?.join) setBatchJob(res.jobs.join);
      toast.success(
        res?.message || `Đã Bắt Đầu Tham Gia ${validLinks.length} Nhóm Cho ${joinAccs.length} Tài Khoản Zalo!`
      );
      onSwitchToTerminal();
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Lỗi Khi Chạy Tham Gia Nhóm Qua Link"));
    }
  };
  return (
    <div className="space-y-6">
      <TabBanner
        accent="primary"
        icon={<Link className="w-5 h-5" />}
        title="Tham Gia Nhóm Zalo Hàng Loạt Qua Link"
        description='Tự Động Mở Link Nhóm Qua "Cloud Của Tôi" Ngay Trên Zalo Web & Gửi Yêu Cầu Tham Gia Nhóm'
      />
      <div className="flex flex-col gap-6 items-stretch">
        <div className="min-w-0 glassPanel p-6 rounded-2xl space-y-4">
          <SectionHeader
            step={1}
            title="Danh Sách Link Nhóm Zalo Mục Tiêu"
            right={
              <label
                htmlFor="groupLinksFile"
                className="px-2.5 py-1 rounded-sm bg-primary-soft hover:bg-primary-soft-hover text-primary-soft-foreground    text-xs font-semibold cursor-pointer transition"
              >
                Nạp File Link
              </label>
            }
          />
          <div className="hidden">
            <input
              type="file"
              id="groupLinksFile"
              accept=".txt,.csv"
              onChange={handleImportLinks}
              className="hidden"
            />
          </div>
          <textarea
            rows={12}
            value={joinLinks}
            onChange={(e) => setJoinLinks(e.target.value)}
            placeholder={
              "https://zalo.me/g/abcxyz123\nhttps://zalo.me/g/defuvw456\nhttps://zalo.me/g/ghijkl789"
            }
            className="w-full px-4 py-3 rounded-xl bg-card border border-border text-foreground text-xs font-mono focus:outline-none focus:border-primary"
          />
        </div>
        <div className="min-w-0 glassPanel p-6 rounded-2xl space-y-5">
          <SectionHeader step={2} title="Cấu Hình Tham Gia Nhóm" />
          <div>
            <label className="block text-xs font-semibold text-foreground mb-1.5">
              Chọn Tài Khoản Zalo Tham Gia
            </label>
            <AccountSelector
              accounts={accounts}
              selectedIDs={joinAccs}
              onChange={setSelectedAccs}
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-foreground mb-1.5">
              Lý Do Xin Vào Nhóm
            </label>
            <input
              type="text"
              value={joinNote}
              onChange={(e) => setJoinNote(e.target.value)}
              placeholder="VD: Cho Mình Xin Phép Tham Gia Nhóm Giao Lưu Nhé!"
              className="w-full px-4 py-2.5 rounded-xl bg-card border border-border text-foreground text-xs"
            />
          </div>
          <div className="flex flex-col gap-3.5">
            <div>
              <label className="block text-xs font-semibold text-muted-foreground mb-1">
                Delay Tối Thiểu · Giây
              </label>
              <input
                type="number"
                min={5}
                value={joinDelayMin}
                onChange={(e) => setJoinDelayMin(Number(e.target.value))}
                className="w-full px-3.5 py-2 rounded-xl bg-card border border-border text-foreground text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-muted-foreground mb-1">
                Delay Tối Đa · Giây
              </label>
              <input
                type="number"
                min={5}
                value={joinDelayMax}
                onChange={(e) => setJoinDelayMax(Number(e.target.value))}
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
                value={joinThreads}
                onChange={setJoinThreads}
                maxThreads={joinAccs.length}
                allLabel="Theo Số Tài Khoản Đã Chọn"
              />
            </div>
            <label className="flex items-center space-x-2.5 px-3.5 py-2 rounded-xl bg-card border border-border cursor-pointer hover:border-primary transition">
              <input
                type="checkbox"
                checked={joinHeadless}
                onChange={(e) => setJoinHeadless(e.target.checked)}
                className="rounded border-border bg-muted accent-primary"
              />
              <span className="text-xs font-medium text-foreground">Chạy Ẩn</span>
            </label>
          </div>
          {batchJob?.running ? (
            <div className="space-y-2.5">
              <div className="flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-primary-soft  text-xs">
                <div className="flex items-center space-x-2 text-primary-soft-foreground font-semibold">
                  <span className="w-2 h-2 rounded-full bg-primary animate-pulse" />
                  <span>
                    {batchJob.stopping
                      ? "Đang Dừng Mềm Tham Gia Nhóm..."
                      : `Đang Tham Gia Nhóm · ${batchJob.completed + batchJob.failed}/${batchJob.total} Tài Khoản (${batchJob.active} Luồng)`}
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
              loading={joining}
              onClick={handleJoinGroups}
              icon={<LogIn className="w-4 h-4" />}
              label="Tham Gia Nhóm Hàng Loạt Qua Link"
              loadingLabel="Đang Gửi Yêu Cầu..."
            />
          )}
        </div>
      </div>
    </div>
  );
}