"use client";
import { Check, Copy, Eye, FileVideo, FolderOpen, Layers, Loader2, Pause, Pencil, Play, Plus, Rocket, Send, Trash2, Zap } from "lucide-react";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { CampaignItem, CampaignSubTab, MediaAttachment, ZaloAccount } from "@/types/zalo";
import { DataTable } from "@/components/DataTable";
import { AccountSelector } from "@/components/AccountSelector";
import { SectionHeader } from "@/components/SectionHeader";
import React, { useEffect, useRef, useState } from "react";
import { ActionButton } from "@/components/ActionButton";
import { APIURL, getAPIErrorMessage } from "@/API/axios";
import { ThreadCountSelect } from "@/components/ThreadCountSelect";
import { campaignsTabAPI } from "./API/campaignsTab.API";
import { TabBanner } from "@/components/TabBanner";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
const maxDailyLimit = 130;
interface CampaignsTabProps {
  subTab: CampaignSubTab;
  accounts: ZaloAccount[];
  campaigns: CampaignItem[];
  loading?: boolean;
  onSwitchSubTab: (sub: CampaignSubTab) => void;
  onRefreshCampaigns: () => Promise<void>;
  onStartCampaign: (id: string) => void;
  onStopCampaign: (id: string) => void;
  onDeleteCampaign: (id: string) => void;
  onOpenTargets: (id: string) => void;
  onOpenEditCampaign: (id: string) => void;
  onOpenAppendData: (id: string) => void;
  onOpenCloneCampaign: (id: string) => void;
}
export function CampaignsTab({
  subTab,
  accounts,
  campaigns,
  loading = false,
  onSwitchSubTab,
  onRefreshCampaigns,
  onStartCampaign,
  onStopCampaign,
  onDeleteCampaign,
  onOpenTargets,
  onOpenEditCampaign,
  onOpenAppendData,
  onOpenCloneCampaign,
}: CampaignsTabProps) {
  const [name, setName] = useState("");
  const [spintax, setSpintax] = useState("");
  const [spintaxPreview, setSpintaxPreview] = useState<string | null>(null);
  const [phonesData, setPhonesData] = useState("");
  const [mediaList, setMediaList] = useState<MediaAttachment[]>([]);
  const [uploading, setUploading] = useState(false);
  const [selectedAccs, setSelectedAccs] = useState<string[]>([]);
  const [delayMin, setDelayMin] = useState(25);
  const [delayMax, setDelayMax] = useState(50);
  const [dailyLimit, setDailyLimit] = useState(40);
  const [threads, setThreads] = useState("3");
  const [autoTag, setAutoTag] = useState("");
  const [splitMode, setSplitMode] = useState("split");
  const [scheduledAt, setScheduledAt] = useState("");
  const [autoFriend, setAutoFriend] = useState(true);
  const [friendMessage, setFriendMessage] = useState("");
  const [autoRename, setAutoRename] = useState(true);
  const [isHeadless, setIsHeadless] = useState(false);
  const accsInitRef = useRef(false);
  useEffect(() => {
    if (!accsInitRef.current && accounts.length > 0) {
      accsInitRef.current = true;
      setSelectedAccs(accounts.filter((a) => a.status === "loggedIn").map((a) => a.id));
    }
  }, [accounts]);
  const handleTestSpintax = async () => {
    if (!spintax) return;
    try {
      const data = await campaignsTabAPI.testSpintax(spintax);
      setSpintaxPreview(`Ví Dụ Kết Quả: "${data.result}"`);
    } catch {
      setSpintaxPreview(null);
    }
  };
  const handleImportPhones = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!/\.(txt|csv)$/i.test(file.name)) {
      toast.error("Chỉ Hỗ Trợ Nạp File Định Dạng .txt Hoặc .csv (UTF-8)!");
      e.target.value = "";
      return;
    }
    const reader = new FileReader();
    reader.onload = (ev) => {
      const content = String(ev.target?.result || "");
      const lines = content.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
      const normalized: string[] = [];
      lines.forEach((line) => {
        const lower = line.toLowerCase();
        if (lower.startsWith("phone") || lower.startsWith("sđt") || lower.startsWith("sdt")) return;
        if (line.includes(",")) {
          const parts = line.split(",");
          const p = parts[0].trim().replace(/^["']|["']$/g, "");
          const n = parts.slice(1).join(",").trim().replace(/^["']|["']$/g, "");
          normalized.push(n ? `${p}|${n}` : p);
        } else if (line.includes(";")) {
          const parts = line.split(";");
          const p = parts[0].trim();
          const n = parts.slice(1).join(";").trim();
          normalized.push(n ? `${p}|${n}` : p);
        } else {
          normalized.push(line);
        }
      });
      if (normalized.length > 0) {
        setPhonesData((prev) => {
          const existing = prev.trim();
          return existing ? `${existing}\n${normalized.join("\n")}` : normalized.join("\n");
        });
        toast.success(`Đã Nạp Thành Công ${normalized.length} Dòng SĐT Từ File "${file.name}"!`);
      }
      e.target.value = "";
    };
    reader.readAsText(file, "utf-8");
  };
  const handleMediaSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    if (files.length === 0) return;
    setUploading(true);
    try {
      for (const f of files) {
        const data = await campaignsTabAPI.uploadMedia(f);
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
      toast.error("Lỗi Khi Tải Lên Tệp Media: " + (err instanceof Error ? err.message : String(err)));
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };
  const handleCreateCampaign = async (e: React.FormEvent) => {
    e.preventDefault();
    const validSelectedAccs = selectedAccs.filter(
      (id) => accounts.find((a) => a.id === id)?.status === "loggedIn"
    );
    if (validSelectedAccs.length === 0) {
      toast.warning("Vui Lòng Chọn Ít Nhất 1 Tài Khoản Đã Đăng Nhập!");
      return;
    }
    if (threads !== "all" && (parseInt(threads, 10) || 1) > selectedAccs.length) {
      toast.warning(`Số Luồng Chạy (${parseInt(threads, 10) || 1}) Ko Được Lớn Hơn Số Tài Khoản Đã Chọn (${selectedAccs.length})!`);
      return;
    }
    try {
      const data = await campaignsTabAPI.createCampaign({
        name,
        spintaxContent: spintax,
        phonesData: phonesData,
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
        selectedAccounts: validSelectedAccs,
        mediaPaths: mediaList.map((m) => m.path),
      });
      const dupMsg =
        data.duplicatesSkipped > 0
          ? ` — Đã Tự Động Lọc Bỏ ${data.duplicatesSkipped} SĐT Bị Trùng`
          : "";
      const schedMsg = scheduledAt
        ? `\nChiến Dịch Sẽ Tự Động Chạy Vào Lúc: ${scheduledAt.replace("T", " ")}`
        : "";
      toast.success(
        `Đã Tạo Chiến Dịch Thành Công Với ${data.totalTargets} Lượt Gửi!${dupMsg}${schedMsg}`
      );
      setName("");
      setPhonesData("");
      setFriendMessage("");
      setScheduledAt("");
      setMediaList([]);
      await onRefreshCampaigns();
      onSwitchSubTab("list");
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Lỗi Tạo Chiến Dịch"));
    }
  };
  const imgCount = mediaList.filter((m) => m.type !== "video").length;
  const vidCount = mediaList.filter((m) => m.type === "video").length;
  const countParts: string[] = [];
  if (imgCount > 0) countParts.push(`${imgCount} Ảnh`);
  if (vidCount > 0) countParts.push(`${vidCount} Video`);
  return (
    <section className="space-y-6">
      {subTab === "create" ? (
        <div className="space-y-6">
          <TabBanner
            accent="primary"
            icon={<Send className="w-5 h-5" />}
            title="Khởi Tạo Chiến Dịch Gửi Tin & Kết Bạn Theo SĐT"
            description="Tự Động Tìm SĐT, Gửi Lời Mời Kết Bạn, Đổi Tên Gợi Nhớ, Gắn Thẻ Phân Loại Màu & Nhắn Tin Kèm Nhiều Hình Ảnh"
            actions={
              <Button
                variant="ghost"
                type="button"
                onClick={() => onSwitchSubTab("list")}
                className="px-3.5 py-2 rounded-xl bg-muted hover:bg-muted-hover border border-border text-foreground text-xs font-semibold flex items-center space-x-2 shrink-0 transition"
              >
                <Layers className="w-4 h-4 text-primary" />
                <span>Xem Danh Sách Chiến Dịch Đang Có</span>
              </Button>
            }
          />
          <form
            onSubmit={handleCreateCampaign}
            className="flex flex-col gap-6 items-stretch"
          >
            <div className="min-w-0 glassPanel p-6 rounded-2xl space-y-5">
              <SectionHeader step={1} title="Nội Dung Tin Nhắn & Tệp Khách Hàng SĐT" />
              <div>
                <label className="block text-xs font-semibold text-foreground mb-1.5">
                  Tên Chiến Dịch Quản Lý
                </label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="VD: Chiến Dịch CSKH Bất Động Sản Tháng 11..."
                  className="w-full px-4 py-2.5 rounded-xl bg-card border border-border text-foreground text-sm focus:outline-none focus:border-primary"
                />
              </div>
              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="text-xs font-semibold text-foreground">
                    Nội Dung Tin Nhắn · Hỗ Trợ Spintax {`{A|B}`} &amp; Biến {`{name}`}, {`{phone}`}
                  </label>
                  <Button variant="ghost"
                    type="button"
                    onClick={handleTestSpintax}
                    className="h-auto text-xs text-primary hover:text-primary font-semibold flex items-center space-x-1"
                  >
                    <Eye className="w-3.5 h-3.5" />
                    <span>Xem Thử Spintax</span>
                  </Button>
                </div>
                <textarea
                  rows={4}
                  required
                  value={spintax}
                  onChange={(e) => setSpintax(e.target.value)}
                  placeholder="{Chào Anh/Chị|Xin Chào|Hi} {name}, Bên Em Xin Phép Gửi Thông Tin Ưu Đãi Mới Nhất..."
                  className="w-full px-4 py-2.5 rounded-xl bg-card border border-border text-foreground text-sm focus:outline-none focus:border-primary"
                />
                {spintaxPreview && (
                  <div className="p-3 rounded-xl bg-muted border border-success text-xs text-success mt-2 font-mono">
                    {spintaxPreview}
                  </div>
                )}
              </div>
              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="block text-xs font-semibold text-foreground">
                    Danh Sách Số Điện Thoại
                  </label>
                  <div className="flex items-center space-x-3">
                    <label
                      htmlFor="campPhonesFile"
                      title="Chỉ Hỗ Trợ File .txt, .csv (UTF-8)"
                      className="px-2.5 py-1 rounded-sm bg-primary-soft hover:bg-primary-soft-hover text-primary-soft-foreground    text-xs font-semibold cursor-pointer inline-flex items-center space-x-1 transition"
                    >
                      <FolderOpen className="w-3.5 h-3.5" />
                      <span>Nạp File (.txt, .csv)</span>
                    </label>
                    <input
                      type="file"
                      id="campPhonesFile"
                      accept=".txt,.csv"
                      onChange={handleImportPhones}
                      className="hidden"
                    />
                    <span className="inline-flex items-center gap-1 text-xs text-success font-medium">
                      <Check className="w-3.5 h-3.5" />
                      <span>Tự Lọc Trùng</span>
                    </span>
                  </div>
                </div>
                <textarea
                  rows={5}
                  required
                  value={phonesData}
                  onChange={(e) => setPhonesData(e.target.value)}
                  placeholder={"0912345678|Anh Hoàng\n0987654321|Chị Linh\n0909112233"}
                  className="w-full px-4 py-2.5 rounded-xl bg-card border border-border text-foreground text-xs font-mono focus:outline-none focus:border-primary"
                />
                <p className="text-[11px] text-muted-foreground mt-1.5">
                  Chỉ Hỗ Trợ Nạp File <span className="font-semibold text-foreground">.txt</span>,{" "}
                  <span className="font-semibold text-foreground">.csv</span> (UTF-8) — Mỗi Dòng 1 SĐT Dạng{" "}
                  <code className="text-foreground">SĐT</code>, <code className="text-foreground">SĐT|Tên</code> Hoặc{" "}
                  <code className="text-foreground">SĐT,Tên</code> (Ko Hỗ Trợ Trực Tiếp .xlsx/.xls).
                </p>
              </div>
              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="block text-xs font-semibold text-foreground">
                    Đính Kèm Hình Ảnh &amp; Video
                  </label>
                  {mediaList.length > 0 && (
                    <Button variant="ghost"
                      type="button"
                      onClick={() => setMediaList([])}
                      className="text-xs text-destructive hover:underline font-semibold"
                    >
                      Xóa Tất Cả Tệp
                    </Button>
                  )}
                </div>
                <div className="p-3.5 rounded-xl bg-card border border-dashed border-border flex flex-col justify-between">
                  <div className="flex items-center justify-between gap-2">
                    <label
                      htmlFor="campImageFile"
                      className="capitalize px-3.5 py-2 rounded-sm bg-primary-soft hover:bg-primary-soft-hover text-primary-soft-foreground    text-xs font-semibold cursor-pointer inline-flex items-center space-x-1.5 transition shadow-sm shrink-0"
                    >
                      <FileVideo className="w-4 h-4" />
                      <span>+ Chọn Ảnh Hoặc Video</span>
                    </label>
                    <input
                      type="file"
                      id="campImageFile"
                      accept="image/*,video/*,.mp4,.mov,.avi,.mkv,.webm,.video"
                      multiple
                      onChange={handleMediaSelect}
                      className="hidden"
                    />
                    <span className="text-xs text-muted-foreground truncate">
                      {uploading ? (
                        <span className="inline-flex items-center gap-1.5 text-primary font-semibold animate-pulse">
                          <Loader2 className="w-3.5 h-3.5 animate-spin" />
                          <span>Đang Tải Lên Tệp Media...</span>
                        </span>
                      ) : mediaList.length > 0 ? (
                        <span className="inline-flex items-center gap-1 text-success font-semibold">
                          <Check className="w-3.5 h-3.5" />
                          <span>Đã Chọn {countParts.join(", ")}</span>
                        </span>
                      ) : (
                        "Chưa Chọn Tệp Media Nào"
                      )}
                    </span>
                  </div>
                  {mediaList.length > 0 && (
                    <div className="flex flex-wrap gap-2 mt-3">
                      {mediaList.map((item, idx) => {
                        const previewURL = APIURL(
                          item.previewURL ||
                          `/api/campaigns/mediaPreview?path=${encodeURIComponent(item.path)}`
                        );
                        return item.type === "video" ? (
                          <div
                            key={`${item.path}-${idx}`}
                            className="relative group w-20 h-20 rounded-xl overflow-hidden border border-primary bg-foreground shrink-0 shadow-md"
                            title={`${item.filename} (${item.sizeMB || 0} MB)`}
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
                            <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-foreground/90 via-foreground/60 to-transparent px-1 py-0.5 flex items-center justify-between">
                              <span className="inline-flex items-center gap-1 text-xs text-background font-semibold">
                                <Play className="w-2.5 h-2.5 fill-current" />
                                <span>VIDEO</span>
                              </span>
                              <span className="text-xs text-background/90 font-mono">
                                {item.sizeMB || 0}MB
                              </span>
                            </div>
                            <Button variant="ghost"
                              type="button"
                              onClick={() =>
                                setMediaList((prev) => prev.filter((_, i) => i !== idx))
                              }
                              title="Xóa Video Này"
                              className="absolute top-1 right-1 w-4 h-4 p-0 rounded-full bg-destructive-hover hover:bg-destructive-hover   text-destructive-foreground text-xs font-semibold flex items-center justify-center shadow z-10"
                            >
                              ×
                            </Button>
                          </div>
                        ) : (
                          <div
                            key={`${item.path}-${idx}`}
                            className="relative group w-20 h-20 rounded-xl overflow-hidden border border-primary bg-card shrink-0 shadow-md"
                            title={`${item.filename} (${item.sizeMB || 0} MB)`}
                          >
                            <img
                              src={previewURL}
                              alt={item.filename}
                              className="w-full h-full object-cover"
                            />
                            <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-foreground/85 via-foreground/50 to-transparent px-1 py-0.5 flex items-center justify-between">
                              <span className="text-xs text-background font-semibold">ẢNH</span>
                              <span className="text-xs text-background/90 font-mono">
                                {item.sizeMB || 0}MB
                              </span>
                            </div>
                            <Button variant="ghost"
                              type="button"
                              onClick={() =>
                                setMediaList((prev) => prev.filter((_, i) => i !== idx))
                              }
                              title="Xóa Ảnh Này"
                              className="absolute top-1 right-1 w-4 h-4 p-0 rounded-full bg-destructive-hover hover:bg-destructive-hover   text-destructive-foreground text-xs font-semibold flex items-center justify-center shadow z-10"
                            >
                              ×
                            </Button>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              </div>
            </div>
            <div className="min-w-0 glassPanel p-6 rounded-2xl space-y-5">
              <SectionHeader step={2} title="Cấu Hình Tài Khoản & Thông Số An Toàn" />
              <div>
                <label className="block text-xs font-semibold text-foreground mb-1.5">
                  Chọn Các Tài Khoản Zalo Tham Gia Chạy
                </label>
                <AccountSelector
                  accounts={accounts}
                  selectedIDs={selectedAccs}
                  onChange={setSelectedAccs}
                  disableLoggedOut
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
                    value={delayMin}
                    onChange={(e) => setDelayMin(Number(e.target.value))}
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
                    value={delayMax}
                    onChange={(e) => setDelayMax(Number(e.target.value))}
                    className="w-full px-3.5 py-2 rounded-xl bg-card border border-border text-foreground text-xs"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-muted-foreground mb-1">
                    Giới Hạn / Ngày / Tài Khoản{" "}
                    <span className="font-normal text-muted-foreground/80">(Tối Đa {maxDailyLimit})</span>
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={maxDailyLimit}
                    value={dailyLimit}
                    onChange={(e) => {
                      const val = Number(e.target.value);
                      if (Number.isNaN(val)) return;
                      setDailyLimit(Math.min(maxDailyLimit, Math.max(0, val)));
                    }}
                    onBlur={() => setDailyLimit((prev) => Math.min(maxDailyLimit, Math.max(1, prev || 1)))}
                    className="w-full px-3.5 py-2 rounded-xl bg-card border border-border text-foreground text-xs"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-muted-foreground mb-1 flex items-center justify-between">
                    <span>Số Luồng Chạy</span>
                    <span className="inline-flex items-center gap-1 text-xs text-warning font-semibold">
                      <Zap className="w-3.5 h-3.5" />
                      <span>Đa Luồng</span>
                    </span>
                  </label>
                  <ThreadCountSelect
                    value={threads}
                    onChange={setThreads}
                    maxThreads={selectedAccs.length}
                    allLabel="Tối Đa Theo Tài Khoản"
                  />
                </div>
                <div className="col-span-2">
                  <label className="block text-xs font-semibold text-muted-foreground mb-1">
                    Gắn Thẻ Zalo
                  </label>
                  <input
                    type="text"
                    list="zaloTagsList"
                    value={autoTag}
                    onChange={(e) => setAutoTag(e.target.value)}
                    placeholder="VD: Khách Hàng..."
                    className="w-full px-3.5 py-2 rounded-xl bg-card border border-border text-foreground text-xs focus:outline-none focus:border-primary"
                  />
                  <datalist id="zaloTagsList">
                    <option value="Khách hàng" />
                    <option value="Công việc" />
                    <option value="Gia đình" />
                    <option value="Bạn bè" />
                    <option value="Trả Lời Sau" />
                  </datalist>
                </div>
              </div>
              <div>
                <label className="block text-xs font-semibold text-muted-foreground mb-1">
                  Chế Độ Phân Bổ Tệp SĐT Cho Các Tài Khoản
                </label>
                <Select value={splitMode} onValueChange={(v) => setSplitMode(v ?? "split")}>
                  <SelectTrigger className="w-full h-9 px-3.5 rounded-xl bg-card border border-border text-foreground text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="split">
                      Chia Đều Danh Sách SĐT Cho Các Tài Khoản Đã Chọn
                    </SelectItem>
                    <SelectItem value="all">
                      Tất Cả Các Tài Khoản Cùng Gửi Chung Toàn Bộ Danh Sách SĐT
                    </SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-muted-foreground mb-1">
                  Đặt Lịch Chạy Tự Động
                </label>
                <input
                  type="datetime-local"
                  value={scheduledAt}
                  onChange={(e) => setScheduledAt(e.target.value)}
                  className="w-full px-3.5 py-2 rounded-xl bg-card border border-border text-foreground text-xs focus:outline-none focus:border-primary"
                />
              </div>
              <div className="p-3.5 rounded-xl bg-background border border-border space-y-2.5">
                <label className="flex items-center space-x-2.5 cursor-pointer">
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
                  <div className="pl-6 pt-1 space-y-1">
                    <label className="block text-xs font-semibold text-primary">
                      Nội Dung Lời Mời Kết Bạn · Hỗ Trợ Spintax {`{A|B}`} &amp; Biến {`{name}`}
                    </label>
                    <textarea
                      rows={2}
                      value={friendMessage}
                      onChange={(e) => setFriendMessage(e.target.value)}
                      placeholder="{Chào Bạn|Xin Chào|Hi} {name}, Mình Kết Bạn Trao Đổi Nhé!"
                      className="w-full px-3 py-1.5 rounded-lg bg-muted border border-border text-foreground text-xs focus:outline-none focus:border-primary"
                    />
                    <p className="text-xs text-muted-foreground">
                      Để Trống Nếu Muốn Dùng Lời Chào Mặc Định Của Zalo
                    </p>
                  </div>
                )}
                <label className="flex items-center space-x-2.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={autoRename}
                    onChange={(e) => setAutoRename(e.target.checked)}
                    className="rounded bg-muted text-primary focus:ring-0"
                  />
                  <span className="text-xs text-foreground font-medium">
                    Tự Động Đổi Tên Gợi Nhớ Zalo
                  </span>
                </label>
                <label className="flex items-center space-x-2.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={isHeadless}
                    onChange={(e) => setIsHeadless(e.target.checked)}
                    className="rounded bg-muted text-primary focus:ring-0"
                  />
                  <span className="text-xs text-foreground font-medium">
                    Chạy Ẩn Ngầm Chrome
                  </span>
                </label>
              </div>
              <ActionButton
                type="submit"
                icon={<Rocket className="w-4 h-4" />}
                label="Lưu & Khởi Tạo Chiến Dịch"
              />
            </div>
          </form>
        </div>
      ) : (
        <div className="space-y-5">
          <div className="glassPanel p-5 rounded-2xl flex items-center justify-between border-l-4 border-l-primary">
            <div className="flex items-center space-x-3.5">
              <div className="w-11 h-11 rounded-2xl bg-primary-soft border border-primary flex items-center justify-center text-primary-soft-foreground">
                <Layers className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-semibold text-foreground">
                  Danh Sách Chiến Dịch Đang Quản Lý
                </h3>
                <p className="text-xs text-muted-foreground mt-0.5">
                  Theo Dõi Tiến Độ Gửi Thực Tế, Bổ Sung Thêm SĐT, Lọc Xuất SĐT Ko Có Zalo Hoặc Chạy Lại Remarketing
                </p>
              </div>
            </div>
            <Button variant="ghost"
              type="button"
              onClick={() => onSwitchSubTab("create")}
              className="h-auto px-4 py-2.5 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 text-xs font-semibold flex items-center gap-1.5 transition shadow-sm"
            >
              <Plus className="w-4 h-4" />
              <span>Tạo Chiến Dịch Mới</span>
            </Button>
          </div>
          <DataTable
            data={campaigns}
            loading={loading}
            skeletonRows={4}
            batchSize={10}
            totalLabel="Chiến Dịch"
            tableClassName="w-full min-w-[960px] text-left text-sm text-foreground"
            emptyMessage="Chưa Có Chiến Dịch Nào Được Tạo"
            columns={[
              { header: "Tên Chiến Dịch & Cấu Hình", className: "w-[44%] px-3.5 py-2.5" },
              { header: "Tiến Độ Thực Hiện", className: "w-[21%] px-3.5 py-2.5" },
              { header: "Trạng Thái", className: "w-[13%] px-3.5 py-2.5 whitespace-nowrap" },
              { header: "Thao Tác Quản Lý", className: "w-[22%] px-3.5 py-2.5 text-center" },
            ]}
            renderRow={(c) => {
              const doneCount =
                (c.sentCount || 0) + (c.noZaloCount || 0) + (c.failedCount || 0);
              const pct = c.totalTargets
                ? Math.round((doneCount / c.totalTargets) * 100)
                : 0;
              const statusBadgeClass =
                c.status === "running"
                  ? "bg-primary-soft text-primary-soft-foreground border border-primary animate-pulse"
                  : c.status === "completed"
                    ? "bg-success-soft text-success-soft-foreground border border-success"
                    : c.status === "scheduled" || c.status === "incomplete"
                      ? "bg-warning-soft text-warning-soft-foreground border border-warning"
                      : "bg-muted text-muted-foreground";
              const statusText =
                c.status === "running"
                  ? "Đang Chạy"
                  : c.status === "completed"
                    ? "Hoàn Thành"
                    : c.status === "incomplete"
                      ? "Chưa Hoàn Thành"
                      : c.status === "paused"
                        ? "Tạm Dừng"
                        : c.status === "scheduled"
                          ? "Đã Hẹn Giờ"
                          : "Sẵn Sàng";
              return (
                <tr key={c.id} className="hover:bg-background transition">
                  <td className="px-3.5 py-2.5">
                    <div className="font-semibold text-foreground">{c.name}</div>
                    <div className="text-xs text-muted-foreground">
                      {c.autoAddFriend ? "Kiêm Kết Bạn" : "Chỉ Nhắn Tin"}
                      {c.autoRename ? " • Đổi Tên" : ""}
                      {c.autoTag && (
                        <>
                          {" "}
                          • <span className="text-warning">Thẻ: {c.autoTag}</span>
                        </>
                      )}
                      {c.dataSplitMode === "all" ? (
                        <>
                          {" "}
                          • <span className="text-primary">Tất Cả Tài Khoản Cùng Chạy</span>
                        </>
                      ) : (
                        " • Chia Đều Data"
                      )}
                      {c.imagePath && (
                        <>
                          {" "}
                          • <span className="text-primary">Kèm Ảnh</span>
                        </>
                      )}
                      {c.scheduledAt && (
                        <>
                          {" "}
                          •{" "}
                          <span className="text-success">
                            Hẹn Giờ: {c.scheduledAt.replace("T", " ")}
                          </span>
                        </>
                      )}{" "}
                      • Tối Đa {c.dailyLimit || 40} Tin/Ngày/Tài Khoản •{" "}
                      <span className="text-primary font-medium">
                        {c.threads === 0 ? "Tối Đa Theo TK" : `${c.threads || 1} Luồng`}
                      </span>
                    </div>
                  </td>
                  <td className="px-4 py-3.5 text-xs text-foreground">
                    <div className="font-medium">
                      {c.sentCount} / {c.totalTargets} SĐT Thành Công
                    </div>
                    <div className="text-xs text-muted-foreground mt-0.5">
                      Ko Zalo: {c.noZaloCount || 0} • Lỗi: {c.failedCount || 0}
                    </div>
                    <div className="w-36 bg-muted rounded-full h-1.5 mt-1 overflow-hidden">
                      <div
                        className="bg-primary h-1.5 rounded-full transition-all duration-300"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </td>
                  <td className="px-3.5 py-2.5 whitespace-nowrap">
                    <span
                      className={`inline-flex items-center whitespace-nowrap px-2.5 py-1 rounded-sm text-xs font-semibold ${statusBadgeClass}`}
                    >
                      {statusText}
                    </span>
                  </td>
                  <td className="px-3.5 py-2.5 text-center whitespace-nowrap">
                    <div className="inline-flex items-center justify-center gap-1.5">
                      <Button variant="ghost"
                        type="button"
                        onClick={() => onOpenTargets(c.id)}
                        title="Xem Danh Sách SĐT"
                        aria-label="Xem SĐT"
                        className="w-8 h-8 p-0 !rounded-sm bg-muted hover:bg-muted-hover/80 text-foreground cursor-pointer"
                      >
                        <Eye className="w-4 h-4" />
                      </Button>
                      <Button variant="ghost"
                        type="button"
                        onClick={() => onOpenEditCampaign(c.id)}
                        title="Sửa Chiến Dịch"
                        aria-label="Sửa Chiến Dịch"
                        className="w-8 h-8 p-0 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 cursor-pointer"
                      >
                        <Pencil className="w-4 h-4" />
                      </Button>
                      <Button variant="ghost"
                        type="button"
                        onClick={() => onOpenAppendData(c.id)}
                        title="Thêm Data SĐT"
                        aria-label="Thêm Data"
                        className="w-8 h-8 p-0 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 cursor-pointer"
                      >
                        <Plus className="w-4 h-4" />
                      </Button>
                      <Button variant="ghost"
                        type="button"
                        onClick={() => onOpenCloneCampaign(c.id)}
                        title="Nhân Bản / Tạo Mới"
                        aria-label="Nhân Bản Chiến Dịch"
                        className="w-8 h-8 p-0 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 cursor-pointer"
                      >
                        <Copy className="w-4 h-4" />
                      </Button>
                      {c.status !== "running" ? (
                        <Button variant="ghost"
                          type="button"
                          onClick={() => onStartCampaign(c.id)}
                          title="Bắt Đầu Chiến Dịch"
                          aria-label="Bắt Đầu"
                          className="w-8 h-8 p-0 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 cursor-pointer"
                        >
                          <Play className="w-4 h-4" />
                        </Button>
                      ) : (
                        <Button variant="ghost"
                          type="button"
                          onClick={() => onStopCampaign(c.id)}
                          title="Tạm Dừng Chiến Dịch"
                          aria-label="Tạm Dừng"
                          className="w-8 h-8 p-0 !rounded-sm !bg-primary-soft hover:!bg-primary-soft-hover !text-primary-soft-foreground    !border-0 cursor-pointer"
                        >
                          <Pause className="w-4 h-4" />
                        </Button>
                      )}
                      <Button variant="ghost"
                        type="button"
                        onClick={() => onDeleteCampaign(c.id)}
                        title="Xóa Chiến Dịch"
                        aria-label="Xóa Chiến Dịch"
                        className="w-8 h-8 p-0 !rounded-sm !bg-destructive-soft hover:!bg-destructive-soft-hover !text-destructive-soft-foreground    !border-0 cursor-pointer"
                      >
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    </div>
                  </td>
                </tr>
              );
            }}
          />
        </div>
      )}
    </section>
  );
}