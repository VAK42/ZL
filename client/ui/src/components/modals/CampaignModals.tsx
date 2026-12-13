"use client";
import { AccountSelectorFilter, AccountSelectorTable, useAccountSelector } from "@/components/AccountSelector";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { AlertTriangle, Ban, Check, Edit3, FileSpreadsheet, Play, Plus, Save, X } from "lucide-react";
import { CampaignItem, CampaignTarget, MediaAttachment, ZaloAccount } from "@/types/zalo";
import { APIClient, APIURL, getAPIErrorMessage } from "@/API/axios";
import { DataTable } from "@/components/DataTable";
import { ThreadCountSelect } from "@/components/ThreadCountSelect";
import React, { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
interface AppendDataModalProps {
  campaignID: string | null;
  onClose: () => void;
  onSuccess: () => Promise<void>;
}
export function AppendDataModal({
  campaignID,
  onClose,
  onSuccess,
}: AppendDataModalProps) {
  const [phones, setPhones] = useState("");
  useEffect(() => {
    if (!campaignID) return;
    const t = setTimeout(() => setPhones(""), 0);
    return () => clearTimeout(t);
  }, [campaignID]);
  if (!campaignID) return null;
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const { data } = await APIClient.post<{
        duplicatesSkipped: number;
        addedCount: number;
      }>(`/api/campaigns/${campaignID}/appendData`, { phonesData: phones });
      const dupMsg =
        data.duplicatesSkipped > 0
          ? ` — Đã Lọc Bỏ ${data.duplicatesSkipped} Số Bị Trùng`
          : "";
      toast.success(`Đã Bổ Sung Thành Công ${data.addedCount} SĐT Vào Chiến Dịch!${dupMsg}`);
      onClose();
      await onSuccess();
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Lỗi Khi Thêm Data"));
    }
  };
  return (
    <Dialog open={Boolean(campaignID)} onOpenChange={(nextOpen) => { if (!nextOpen) onClose(); }}>
      <DialogContent className="glassPanel sm:max-w-md p-6 rounded-2xl border border-border shadow-2xl">
        <DialogHeader className="text-left mb-2">
          <DialogTitle className="text-base font-semibold">Bổ Sung Data SĐT Vào Chiến Dịch</DialogTitle>
          <DialogDescription className="text-xs text-muted-foreground">
            Thêm Nhanh SĐT Mà Ko Cần Tạo Chiến Dịch Mới
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-foreground mb-1">
              Danh Sách SĐT Thêm Mới
            </label>
            <textarea
              rows={5}
              required
              value={phones}
              onChange={(e) => setPhones(e.target.value)}
              placeholder={"0911223344|Anh Tuấn\n0988776655"}
              className="w-full px-4 py-2.5 rounded-xl bg-muted border border-border text-foreground text-sm font-mono"
            />
          </div>
          <Button variant="default"
            type="submit"
            className="capitalize h-auto w-full py-3 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold text-sm transition shadow-sm"
          >
            Bổ Sung Data
          </Button>
        </form>
      </DialogContent>
    </Dialog>
  );
}
interface CloneCampaignModalProps {
  campaignID: string | null;
  onClose: () => void;
  onSuccess: () => Promise<void>;
}
export function CloneCampaignModal({
  campaignID,
  onClose,
  onSuccess,
}: CloneCampaignModalProps) {
  const [newName, setNewName] = useState("");
  const [filterStatus, setFilterStatus] = useState("noZalo");
  useEffect(() => {
    if (!campaignID) return;
    const t = setTimeout(() => {
      setNewName("");
      setFilterStatus("noZalo");
    }, 0);
    return () => clearTimeout(t);
  }, [campaignID]);
  if (!campaignID) return null;
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const { data } = await APIClient.post<{ clonedCount: number }>(
        `/api/campaigns/${campaignID}/cloneFromFilter`,
        { newName: newName, filterStatus: filterStatus }
      );
      toast.success(`Đã Tạo Thành Công Chiến Dịch Mới '${newName}' Với ${data.clonedCount} SĐT!`);
      onClose();
      await onSuccess();
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Thể Tạo Chiến Dịch"));
    }
  };
  return (
    <Dialog open={Boolean(campaignID)} onOpenChange={(nextOpen) => { if (!nextOpen) onClose(); }}>
      <DialogContent className="glassPanel sm:max-w-md p-6 rounded-2xl border border-border shadow-2xl">
        <DialogHeader className="text-left mb-2">
          <DialogTitle className="text-base font-semibold">Tạo Chiến Dịch Mới Từ Data Cũ</DialogTitle>
          <DialogDescription className="text-xs text-muted-foreground">
            Lọc Khách Hàng Ko Có Zalo, Thất Bại Hoặc Đã Gửi Để Chạy Lại
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-foreground mb-1">
              Tên Chiến Dịch Mới
            </label>
            <input
              type="text"
              required
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="VD: Remarketing Khách Cũ Đợt 2"
              className="w-full px-4 py-2.5 rounded-xl bg-muted border border-border text-foreground text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-foreground mb-1">
              Lọc Theo Trạng Thái Data
            </label>
            <Select value={filterStatus} onValueChange={(v) => setFilterStatus(v ?? "noZalo")}>
              <SelectTrigger className="w-full h-10 px-4 rounded-xl bg-muted border border-border text-foreground text-sm">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="noZalo">
                  SĐT Ko Có Zalo / Bị Chặn
                </SelectItem>
                <SelectItem value="failed">Thất Bại</SelectItem>
                <SelectItem value="sent">
                  Đã Gửi Thành Công
                </SelectItem>
              </SelectContent>
            </Select>
          </div>
          <Button variant="default"
            type="submit"
            className="capitalize h-auto w-full py-3 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 font-semibold text-sm transition shadow-sm"
          >
            Khởi Tạo Chiến Dịch Mới
          </Button>
        </form>
      </DialogContent>
    </Dialog>
  );
}
interface EditCampaignModalProps {
  campaignID: string | null;
  accounts: ZaloAccount[];
  onClose: () => void;
  onSuccess: () => Promise<void>;
}
export function EditCampaignModal({
  campaignID,
  accounts,
  onClose,
  onSuccess,
}: EditCampaignModalProps) {
  const [name, setName] = useState("");
  const [spintax, setSpintax] = useState("");
  const [autoFriend, setAutoFriend] = useState(true);
  const [friendMessage, setFriendMessage] = useState("");
  const [autoRename, setAutoRename] = useState(true);
  const [isHeadless, setIsHeadless] = useState(false);
  const [delayMin, setDelayMin] = useState(25);
  const [delayMax, setDelayMax] = useState(50);
  const [dailyLimit, setDailyLimit] = useState(40);
  const [threads, setThreads] = useState("1");
  const [splitMode, setSplitMode] = useState("split");
  const [autoTag, setAutoTag] = useState("");
  const [phonesData, setPhonesData] = useState("");
  const [selectedAccIDs, setSelectedAccIDs] = useState<string[]>([]);
  const accSelector = useAccountSelector({
    accounts,
    selectedIDs: selectedAccIDs,
    onChange: setSelectedAccIDs,
    disableLoggedOut: true,
  });
  const [mediaList, setMediaList] = useState<MediaAttachment[]>([]);
  const [scheduledAt, setScheduledAt] = useState("");
  useEffect(() => {
    if (!campaignID) return;
    let cancelled = false;
    APIClient
      .get<{ campaign?: CampaignItem }>(`/api/campaigns/${campaignID}`)
      .then(({ data }) => {
        if (cancelled) return;
        const camp: CampaignItem | undefined = data.campaign;
        if (!camp) return;
        setName(camp.name || "");
        setSpintax(camp.spintaxContent || "");
        setAutoFriend(Boolean(camp.autoAddFriend));
        setFriendMessage(camp.friendMessage || "");
        setAutoRename(Boolean(camp.autoRename));
        setIsHeadless(Boolean(camp.isHeadless));
        setDelayMin(camp.delayMin || 25);
        setDelayMax(camp.delayMax || 50);
        setDailyLimit(camp.dailyLimit || 40);
        setThreads(camp.threads === 0 ? "all" : String(camp.threads || 1));
        setSplitMode(camp.dataSplitMode || "split");
        setAutoTag(camp.autoTag || "");
        setScheduledAt(camp.scheduledAt || "");
        setPhonesData("");
        try {
          setSelectedAccIDs(JSON.parse(camp.selectedAccounts || "[]"));
        } catch {
          setSelectedAccIDs([]);
        }
        const parsedMedia: MediaAttachment[] = [];
        if (camp.imagePath) {
          try {
            const raw = JSON.parse(camp.imagePath);
            const arr = Array.isArray(raw) ? raw : [camp.imagePath];
            arr.forEach((p: string) => {
              if (!p) return;
              const fn = p.split(/[\\/]/).pop() || p;
              const isVid = /\.(mp4|mov|avi|mkv|webm|video)$/i.test(fn);
              parsedMedia.push({
                filename: fn,
                path: p,
                type: isVid ? "video" : "image",
                previewURL: `/api/campaigns/mediaPreview?path=${encodeURIComponent(p)}`,
              });
            });
          } catch {
            const fn = camp.imagePath.split(/[\\/]/).pop() || camp.imagePath;
            const isVid = /\.(mp4|mov|avi|mkv|webm|video)$/i.test(fn);
            parsedMedia.push({
              filename: fn,
              path: camp.imagePath,
              type: isVid ? "video" : "image",
              previewURL: `/api/campaigns/mediaPreview?path=${encodeURIComponent(camp.imagePath)}`,
            });
          }
        }
        setMediaList(parsedMedia);
      })
      .catch((err) => {
        if (!cancelled) toast.error("Ko Thể Tải Thông Tin Chiến Dịch: " + getAPIErrorMessage(err));
      });
    return () => {
      cancelled = true;
    };
  }, [campaignID]);
  if (!campaignID) return null;
  const handleMediaUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    if (files.length === 0) return;
    try {
      for (const f of files) {
        const { data } = await APIClient.post<{
          status?: string;
          files?: MediaAttachment[];
        }>(`/api/campaigns/uploadMedia?filename=${encodeURIComponent(f.name)}`, f, {
          headers: { "Content-Type": "application/octet-stream" },
        });
        if (data.status === "success" && data.files) {
          const added: MediaAttachment[] = data.files.map((item: MediaAttachment) => ({
            filename: item.filename,
            path: item.path,
            type: item.type,
            sizeMB: item.sizeMB,
            previewURL: item.previewURL || URL.createObjectURL(f),
          }));
          setMediaList((prev) => [...prev, ...added]);
        }
      }
    } catch (err) {
      toast.error("Lỗi Tải Lên Media: " + (err instanceof Error ? err.message : String(err)));
    } finally {
      e.target.value = "";
    }
  };
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const validAccIDs = selectedAccIDs.filter(
      (id) => accounts.find((a) => a.id === id)?.status === "loggedIn"
    );
    if (validAccIDs.length === 0) {
      toast.warning("Vui Lòng Chọn Ít Nhất 1 Tài Khoản Đã Đăng Nhập!");
      return;
    }
    if (threads !== "all" && (parseInt(threads, 10) || 1) > selectedAccIDs.length) {
      toast.warning(`Số Luồng Chạy (${parseInt(threads, 10) || 1}) Ko Được Lớn Hơn Số Tài Khoản Đã Chọn (${selectedAccIDs.length})!`);
      return;
    }
    const payload: Record<string, unknown> = {
      name,
      spintaxContent: spintax,
      delayMin: delayMin,
      delayMax: delayMax,
      dailyLimit: dailyLimit,
      threads: threads === "all" ? 0 : Math.max(1, parseInt(threads, 10) || 1),
      autoAddFriend: autoFriend,
      friendMessage: friendMessage,
      autoRename: autoRename,
      autoTag: autoTag,
      dataSplitMode: splitMode,
      scheduledAt: scheduledAt,
      isHeadless: isHeadless,
      selectedAccounts: validAccIDs,
      mediaPaths: mediaList.map((m) => m.path),
    };
    if (phonesData.trim()) {
      payload.phonesData = phonesData.trim();
    }
    try {
      await APIClient.put(`/api/campaigns/${campaignID}`, payload);
      toast.success("Đã Cập Nhật Chiến Dịch Thành Công!");
      onClose();
      await onSuccess();
    } catch (err) {
      toast.error("Lỗi Khi Lưu Chiến Dịch: " + getAPIErrorMessage(err, "Ko Thể Cập Nhật Chiến Dịch"));
    }
  };
  return (
    <Dialog open={Boolean(campaignID)} onOpenChange={(nextOpen) => { if (!nextOpen) onClose(); }}>
      <DialogContent className="glassPanel sm:max-w-2xl p-0 rounded-2xl border border-border shadow-2xl overflow-hidden">
        <div className="max-h-[90vh] overflow-y-auto p-6">
        <DialogHeader className="text-left mb-2">
          <div className="flex items-center space-x-2.5">
            <Edit3 className="w-5 h-5 text-warning" />
            <DialogTitle className="text-base font-semibold text-foreground">
              Chỉnh Sửa Chiến Dịch Gửi Tin
            </DialogTitle>
          </div>
          <DialogDescription className="text-xs text-muted-foreground">
            Cập Nhật Nội Dung, Thông Số Luồng Chạy, Tài Khoản Tham Gia &amp; Media Của Chiến Dịch
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-foreground mb-1">
              Tên Chiến Dịch
            </label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full px-3.5 py-2 rounded-xl bg-card border border-border text-foreground text-xs focus:outline-none focus:border-primary"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-foreground mb-1">
              Nội Dung Tin Nhắn · Hỗ Trợ Spintax {`{A|B}`} &amp; Biến {`{name}`}, {`{phone}`}
            </label>
            <textarea
              rows={3}
              required
              value={spintax}
              onChange={(e) => setSpintax(e.target.value)}
              className="w-full px-3.5 py-2 rounded-xl bg-card border border-border text-foreground text-xs focus:outline-none focus:border-primary"
            />
          </div>
          <div className="p-3 rounded-xl bg-background border border-border space-y-2">
            <label className="flex items-center space-x-2 cursor-pointer">
              <input
                type="checkbox"
                checked={autoFriend}
                onChange={(e) => setAutoFriend(e.target.checked)}
                className="rounded bg-muted text-primary focus:ring-0"
              />
              <span className="text-xs text-foreground font-medium">
                Tự Động Gửi Lời Mời Kết Bạn Trước Khi Nhắn Tin
              </span>
            </label>
            {autoFriend && (
              <div className="pl-5 space-y-1">
                <label className="block text-xs font-semibold text-primary">
                  Lời Mời Kết Bạn Tùy Chỉnh · Hỗ Trợ {`{name}`}, {`{phone}`}
                </label>
                <textarea
                  rows={2}
                  value={friendMessage}
                  onChange={(e) => setFriendMessage(e.target.value)}
                  placeholder="Để Trống Nếu Dùng Mặc Định Của Zalo..."
                  className="w-full px-3 py-1.5 rounded-lg bg-muted border border-border text-foreground text-xs"
                />
              </div>
            )}
            <div className="flex items-center space-x-4 pt-1">
              <label className="flex items-center space-x-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={autoRename}
                  onChange={(e) => setAutoRename(e.target.checked)}
                  className="rounded bg-muted text-primary focus:ring-0"
                />
                <span className="text-xs text-foreground font-medium">Tự Đổi Tên Gợi Nhớ</span>
              </label>
              <label className="flex items-center space-x-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={isHeadless}
                  onChange={(e) => setIsHeadless(e.target.checked)}
                  className="rounded bg-muted text-primary focus:ring-0"
                />
                <span className="text-xs text-foreground font-medium">Chạy Ẩn Ngầm Chrome</span>
              </label>
            </div>
          </div>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div>
              <label className="block text-xs font-semibold text-muted-foreground mb-1">
                Delay Min · Giây
              </label>
              <input
                type="number"
                min={5}
                value={delayMin}
                onChange={(e) => setDelayMin(Number(e.target.value))}
                className="w-full px-3 py-1.5 rounded-xl bg-card border border-border text-foreground text-xs"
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
                className="w-full px-3 py-1.5 rounded-xl bg-card border border-border text-foreground text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-muted-foreground mb-1">
                Giới Hạn / Ngày{" "}
                <span className="font-normal text-muted-foreground/80">(Tối Đa 130)</span>
              </label>
              <input
                type="number"
                min={1}
                max={130}
                value={dailyLimit}
                onChange={(e) => {
                  const val = Number(e.target.value);
                  if (Number.isNaN(val)) return;
                  setDailyLimit(Math.min(130, Math.max(0, val)));
                }}
                onBlur={() => setDailyLimit((prev) => Math.min(130, Math.max(1, prev || 1)))}
                className="w-full px-3 py-1.5 rounded-xl bg-card border border-border text-foreground text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-muted-foreground mb-1">
                Số Luồng Chạy
              </label>
              <ThreadCountSelect
                value={threads}
                onChange={setThreads}
                maxThreads={selectedAccIDs.length}
                allLabel="Tối Đa Theo Tài Khoản"
                triggerClassName="h-8 px-3"
                inputClassName="h-8 px-2.5"
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-muted-foreground mb-1">
                Chế Độ Phân Bổ SĐT
              </label>
              <Select value={splitMode} onValueChange={(v) => setSplitMode(v ?? "split")}>
                <SelectTrigger className="w-full h-8 px-3 rounded-xl bg-card border border-border text-foreground text-xs">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="split">Chia Đều Data Cho Các Tài Khoản</SelectItem>
                  <SelectItem value="all">Tất Cả Các Tài Khoản Cùng Gửi Chung</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-muted-foreground mb-1">
                Gắn Thẻ Zalo
              </label>
              <input
                type="text"
                value={autoTag}
                onChange={(e) => setAutoTag(e.target.value)}
                placeholder="VD: Khách Hàng..."
                className="w-full px-3 py-1.5 rounded-xl bg-card border border-border text-foreground text-xs"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-semibold text-foreground mb-1">
              Chọn Tài Khoản Zalo Tham Gia Chạy
            </label>
            {accounts.length === 0 ? (
              <div className="p-3 rounded-xl bg-card border border-border text-xs text-muted-foreground">
                Chưa Có Tài Khoản Nào Trong Hệ Thống
              </div>
            ) : (
              <div className="space-y-2">
                <AccountSelectorFilter
                  query={accSelector.query}
                  onQueryChange={accSelector.setQuery}
                  selectedCount={selectedAccIDs.length}
                  totalCount={accounts.length}
                  onSelectAll={accSelector.selectAllVisible}
                  onDeselectAll={accSelector.deselectAll}
                  onInvert={accSelector.invertVisible}
                  onSelectHighlighted={() => accSelector.applyHighlighted(true)}
                  onDeselectHighlighted={() => accSelector.applyHighlighted(false)}
                />
                <AccountSelectorTable
                  accounts={accSelector.visibleAccounts}
                  selectedIDs={selectedAccIDs}
                  highlightedIDs={accSelector.highlightedIDs}
                  disableLoggedOut
                  onToggleSingle={accSelector.toggleSingle}
                  onSelectAll={accSelector.selectAllVisible}
                  onDeselectAll={accSelector.deselectAll}
                  onRowClick={accSelector.handleRowClick}
                  onKeyDown={accSelector.handleKeyDown}
                />
              </div>
            )}
          </div>
          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="block text-xs font-semibold text-foreground">
                Đính Kèm Media
              </label>
              <label
                htmlFor="editCampMediaFile"
                className="text-xs text-primary hover:underline cursor-pointer font-semibold flex items-center gap-1"
              >
                <Plus className="w-3.5 h-3.5" /> Thêm Media
              </label>
              <input
                type="file"
                id="editCampMediaFile"
                accept="image/*,video/*,.mp4,.mov,.avi,.mkv,.webm,.video"
                multiple
                onChange={handleMediaUpload}
                className="hidden"
              />
            </div>
            <div className="flex flex-wrap gap-2 p-3 rounded-xl bg-background border border-border min-h-[50px] items-center">
              {mediaList.length === 0 ? (
                <span className="text-xs text-muted-foreground">Chưa Có Tệp Đính Kèm Nào</span>
              ) : (
                mediaList.map((m, idx) => {
                  const previewURL = APIURL(
                    m.previewURL ||
                      `/api/campaigns/mediaPreview?path=${encodeURIComponent(m.path)}`
                  );
                  return m.type === "video" ? (
                    <div
                      key={`${m.path}-${idx}`}
                      className="relative group w-16 h-16 rounded-xl overflow-hidden border border-primary bg-foreground shrink-0 shadow"
                      title={m.filename}
                    >
                      <video
                        src={`${previewURL}#t=0.5`}
                        className="w-full h-full object-cover"
                        muted
                        playsInline
                        preload="metadata"
                        onLoadedData={(e) => {
                          if (e.currentTarget.currentTime === 0) {
                            e.currentTarget.currentTime = 0.5;
                          }
                        }}
                        onMouseOver={(e) => {
                          e.currentTarget.play().catch(() => {
                            return;
                          });
                        }}
                        onMouseOut={(e) => {
                          e.currentTarget.pause();
                          e.currentTarget.currentTime = 0.5;
                        }}
                      />
                      <div className="absolute inset-x-0 bottom-0 bg-foreground/80 px-1 py-0.5 text-xs text-background font-semibold inline-flex items-center justify-center gap-1">
                        <Play className="w-2.5 h-2.5 fill-current" />
                        <span>VIDEO</span>
                      </div>
                      <Button variant="ghost"
                        type="button"
                        onClick={() => setMediaList((prev) => prev.filter((_, i) => i !== idx))}
                        className="absolute top-0.5 right-0.5 w-4 h-4 p-0 rounded-full bg-destructive-hover hover:bg-destructive-hover   text-destructive-foreground text-xs font-semibold flex items-center justify-center"
                      >
                        ×
                      </Button>
                    </div>
                  ) : (
                    <div
                      key={`${m.path}-${idx}`}
                      className="relative group w-16 h-16 rounded-xl overflow-hidden border border-primary bg-card shrink-0 shadow"
                      title={m.filename}
                    >
                      <img
                        src={previewURL}
                        alt={m.filename}
                        className="w-full h-full object-cover"
                      />
                      <div className="absolute inset-x-0 bottom-0 bg-foreground/75 px-1 py-0.5 text-xs text-background font-semibold text-center">
                        ẢNH
                      </div>
                      <Button variant="ghost"
                        type="button"
                        onClick={() => setMediaList((prev) => prev.filter((_, i) => i !== idx))}
                        className="absolute top-0.5 right-0.5 w-4 h-4 p-0 rounded-full bg-destructive-hover hover:bg-destructive-hover   text-destructive-foreground text-xs font-semibold flex items-center justify-center"
                      >
                        ×
                      </Button>
                    </div>
                  );
                })
              )}
            </div>
          </div>
          <div>
            <label className="block text-xs font-semibold text-foreground mb-1">
              Cập Nhật / Bổ Sung Danh Sách SĐT
            </label>
            <textarea
              rows={3}
              value={phonesData}
              onChange={(e) => setPhonesData(e.target.value)}
              placeholder={"0912345678|Anh Tuấn\n0987654321..."}
              className="w-full px-3.5 py-2 rounded-xl bg-card border border-border text-foreground text-xs font-mono"
            />
            <p className="text-xs text-muted-foreground mt-1">
              Lưu Ý: Nếu Nhập SĐT Mới, Các SĐT Đang Ở Trạng Thái Chờ Sẽ Được Làm Mới Theo Danh Sách Này, Những Số Đã Gửi Thành Công Trước Đó Vẫn Được Giữ Nguyên
            </p>
          </div>
          <div className="flex items-center justify-end space-x-2 pt-2 border-t border-border">
            <Button variant="ghost"
              type="button"
              onClick={onClose}
              className="h-auto px-4 py-2 !rounded-sm bg-muted hover:bg-muted/80 text-foreground text-xs font-semibold transition"
            >
              Hủy
            </Button>
            <Button variant="ghost"
              type="submit"
              className="h-auto px-5 py-2 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold transition flex items-center gap-1.5 shadow-sm"
            >
              <Save className="w-4 h-4" />
              <span>Lưu Thay Đổi Chiến Dịch</span>
            </Button>
          </div>
        </form>
        </div>
      </DialogContent>
    </Dialog>
  );
}
interface TargetsModalProps {
  campaignID: string | null;
  onClose: () => void;
}
export function TargetsModal({ campaignID, onClose }: TargetsModalProps) {
  const [targets, setTargets] = useState<CampaignTarget[]>([]);
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    if (!campaignID) return;
    let cancelled = false;
    setLoading(true);
    APIClient
      .get<{ targets?: CampaignTarget[] }>(`/api/campaigns/${campaignID}/targets`)
      .then(({ data }) => {
        if (!cancelled) setTargets(data.targets || []);
      })
      .catch(() => {
        if (!cancelled) setTargets([]);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [campaignID]);
  if (!campaignID) return null;
  const exportSms = () => {
    if (targets.length === 0) {
      toast.warning("Ko Có Dữ Liệu Để Xuất");
      return;
    }
    const noZaloPhones = targets
      .filter((t) => t.status === "noZalo" || t.status === "failed")
      .map((t) => `${t.targetPhone}|${t.targetName || ""}`)
      .join("\n");
    if (!noZaloPhones) {
      toast.info("Ko Có Số Điện Thoại Nào Thuộc Diện Thất Bại Hoặc Ko Có Zalo");
      return;
    }
    navigator.clipboard.writeText(noZaloPhones);
    toast.success(
      `Đã Sao Chép Danh Sách SĐT Ko Có Zalo / Thất Bại Vào Clipboard Để Chạy SMS Brandname!\nTổng: ${noZaloPhones.split("\n").length} Số`
    );
  };
  const renderStatusBadge = (status: string) => {
    if (status === "sent") {
      return (
        <span className="inline-flex items-center gap-1 whitespace-nowrap px-2 py-0.5 rounded text-xs font-semibold bg-success-soft text-success-soft-foreground border border-success">
          <Check className="w-3 h-3" />
          <span>Thành Công</span>
        </span>
      );
    }
    if (status === "strangerBlocked") {
      return (
        <span className="inline-flex items-center gap-1 whitespace-nowrap px-2 py-0.5 rounded text-xs font-semibold bg-warning-soft text-warning-soft-foreground border border-warning">
          <Ban className="w-3 h-3" />
          <span>Chặn Người Lạ</span>
        </span>
      );
    }
    if (status === "rateLimited") {
      return (
        <span className="inline-flex items-center gap-1 whitespace-nowrap px-2 py-0.5 rounded text-xs font-semibold bg-warning-soft text-warning-soft-foreground border border-warning">
          <AlertTriangle className="w-3 h-3" />
          <span>Bị Giới Hạn</span>
        </span>
      );
    }
    if (status === "noZalo") {
      return (
        <span className="inline-flex items-center gap-1 whitespace-nowrap px-2 py-0.5 rounded text-xs font-semibold bg-destructive-soft text-destructive-soft-foreground border border-destructive">
          <X className="w-3 h-3" />
          <span>Ko Có Zalo</span>
        </span>
      );
    }
    if (status === "failed") {
      return (
        <span className="inline-flex items-center gap-1 whitespace-nowrap px-2 py-0.5 rounded text-xs font-semibold bg-destructive-soft text-destructive-soft-foreground border border-destructive">
          <X className="w-3 h-3" />
          <span>Thất Bại</span>
        </span>
      );
    }
    return (
      <span className="px-2 py-0.5 rounded text-xs font-semibold bg-muted text-muted-foreground">
        {status}
      </span>
    );
  };
  return (
    <Dialog open={Boolean(campaignID)} onOpenChange={(nextOpen) => { if (!nextOpen) onClose(); }}>
      <DialogContent className="glassPanel sm:max-w-2xl p-6 rounded-2xl border border-border shadow-2xl">
        <DialogHeader className="flex flex-row items-center justify-between space-y-0 mb-2 pr-8 text-left">
          <div>
            <DialogTitle className="text-base font-semibold">
              Danh Sách Khách Hàng Trong Chiến Dịch
            </DialogTitle>
            <DialogDescription className="text-xs text-muted-foreground">
              Trạng Thái Gửi &amp; Fallback SMS
            </DialogDescription>
          </div>
          <Button variant="ghost"
            type="button"
            onClick={exportSms}
            className="h-auto px-3 py-1.5 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold flex items-center space-x-1.5 shrink-0"
          >
            <FileSpreadsheet className="w-3.5 h-3.5" />
            <span>Xuất SĐT Cho SMS Fallback</span>
          </Button>
        </DialogHeader>
        <DataTable
          data={targets}
          loading={loading}
          skeletonRows={5}
          batchSize={20}
          resetKey={campaignID || ""}
          totalLabel="SĐT"
          containerClassName="rounded-xl border border-border overflow-hidden"
          maxHeightClassName="max-h-80"
          tableClassName="w-full text-left text-xs text-foreground"
          theadClassName="sticky top-0 z-10 bg-muted/95 backdrop-blur-sm text-muted-foreground uppercase text-xs"
          tbodyClassName="divide-y divide-border font-mono"
          emptyMessage="Chiến Dịch Chưa Có SĐT Nào"
          columns={[
            { header: "Số Điện Thoại", className: "w-[22%] px-3 py-2" },
            { header: "Tên", className: "w-[26%] px-3 py-2" },
            { header: "Trạng Thái", className: "w-[26%] px-3 py-2" },
            { header: "Kết Quả", className: "w-[26%] px-3 py-2" },
          ]}
          renderRow={(t) => (
            <tr key={t.id}>
              <td className="px-3 py-2 font-semibold text-foreground truncate">{t.targetPhone}</td>
              <td className="px-3 py-2 text-foreground font-medium truncate">
                {t.targetName || (
                  <span className="text-muted-foreground italic">Chưa Xác Định</span>
                )}
              </td>
              <td className="px-3 py-2">{renderStatusBadge(t.status)}</td>
              <td className="px-3 py-2 text-muted-foreground text-xs truncate" title={t.resultMessage || ""}>
                {t.resultMessage || ""}
              </td>
            </tr>
          )}
        />
      </DialogContent>
    </Dialog>
  );
}