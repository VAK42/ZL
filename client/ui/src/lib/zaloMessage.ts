export type ParsedMessage =
  | { type: "text"; text: string; priorityBadge?: "important" | "urgent"; rawText: string }
  | { type: "cardList"; text: string; items: { title: string; description: string; thumb: string; href: string }[] }
  | { type: "video"; text: string; title: string; thumb: string; targetLink: string; badge: string }
  | { type: "image"; text: string; thumb: string; viewURL: string }
  | { type: "voice"; text: string; dur: string; href: string }
  | { type: "call"; text: string; label: string; isMissed: boolean }
  | { type: "contact"; text: string; contactName: string; phone: string; avatar: string; QRURL: string }
  | { type: "friendWelcome"; text: string; notifyText: string; avatar: string; bannerURL: string }
  | { type: "file"; text: string; fileName: string; fileSize: string; href: string }
  | { type: "link"; text: string; cardTitle: string; desc: string; thumb: string; href: string };
export function normalizeZaloMediaURL(url?: string | null): string {
  if (!url || typeof url !== "string") return "";
  let u = url.trim();
  if (u.includes(".jxl") || u.includes("/jxl/")) {
    u = u
      .replace(/\/jxl\//g, "/jpg/")
      .replace(/\.jxl(?=[\?&#]|$)/gi, ".jpg")
      .replace(/([?&])jxlstatus=\d+&?/g, (_m, sep: string) => (sep === "?" ? "?" : ""))
      .replace(/[?&]$/, "");
  }
  return u;
}
export function formatChatTime(ts?: number | null): string {
  if (!ts) return "";
  const d = new Date(ts);
  const now = new Date();
  if (d.toDateString() === now.toDateString()) {
    return d.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
  }
  return `${d.getDate()}/${d.getMonth() + 1}`;
}
export function parseZaloMsg(raw?: string | null): ParsedMessage {
  if (!raw || typeof raw !== "string") {
    const strVal = String(raw || "");
    return { type: "text", text: strVal, rawText: strVal };
  }
  const trimmed = raw.trim();
  if (trimmed.startsWith("[QUAN TRỌNG]")) {
    return {
      type: "text",
      text: trimmed,
      priorityBadge: "important",
      rawText: trimmed.replace(/^\[QUAN TRỌNG\]\n?/, ""),
    };
  }
  if (trimmed.startsWith("[KHẨN CẤP]")) {
    return {
      type: "text",
      text: trimmed,
      priorityBadge: "urgent",
      rawText: trimmed.replace(/^\[KHẨN CẤP\]\n?/, ""),
    };
  }
  if (!trimmed.startsWith("{") && !trimmed.startsWith("[")) {
    return { type: "text", text: trimmed, rawText: trimmed };
  }
  try {
    let data = JSON.parse(trimmed) as Record<string, unknown> | Record<string, unknown>[];
    if (Array.isArray(data)) {
      if (data.length === 1) {
        data = data[0];
      } else {
        const items = data.map(it => ({
          title: String(it.title || ""),
          description: String(it.description || ""),
          thumb: normalizeZaloMediaURL(String(it.thumb || it.thumbUrl || "")),
          href: String(it.href || ""),
        }));
        const summary = items.map(it => it.title || it.description).filter(Boolean).join(" | ");
        return {
          type: "cardList",
          text: summary || "[Danh Sách Liên Kết]",
          items,
        };
      }
    }
    let params: Record<string, unknown> = {};
    if (typeof data.params === "string") {
      try {
        params = JSON.parse(data.params);
      } catch {
        params = {};
      }
    } else if (typeof data.params === "object" && data.params) {
      params = data.params as Record<string, unknown>;
    }
    let descObj: Record<string, unknown> | null = null;
    if (typeof data.description === "string" && data.description.trim().startsWith("{")) {
      try {
        descObj = JSON.parse(data.description);
      } catch {
        descObj = null;
      }
    }
    const action = String(data.action || "");
    const title = String(data.title || params.mediaTitle || "");
    if ("catID" in data || (data.id !== undefined && (data.type === 7 || data.type === "7" || data.type === "sticker"))) {
      return { type: "text", text: "[Nhãn Dán]", rawText: "[Nhãn Dán]" };
    }
    if (action === "rtf" && title) {
      const styles = Array.isArray(params.styles)
        ? (params.styles as Array<{ start?: number; len?: number; st?: string }>)
        : [];
      let formatted = title;
      if (styles.length > 0) {
        const sorted = [...styles]
          .filter((s) => typeof s.start === "number" && typeof s.len === "number" && (s.len || 0) > 0 && s.st)
          .sort((a, b) => (b.start || 0) - (a.start || 0));
        for (const s of sorted) {
          const stIdx = Math.max(0, s.start || 0);
          const endIdx = Math.min(formatted.length, stIdx + (s.len || 0));
          if (stIdx >= endIdx) continue;
          const flags = new Set(String(s.st || "").split(",").map((x) => x.trim().toLowerCase()));
          let chunk = formatted.slice(stIdx, endIdx);
          if (flags.has("s")) chunk = `~~${chunk}~~`;
          if (flags.has("u")) chunk = `__${chunk}__`;
          if (flags.has("b") && flags.has("i")) chunk = `***${chunk}***`;
          else if (flags.has("b")) chunk = `**${chunk}**`;
          else if (flags.has("i")) chunk = `*${chunk}*`;
          formatted = formatted.slice(0, stIdx) + chunk + formatted.slice(endIdx);
        }
      }
      return { type: "text", text: title, rawText: formatted };
    }
    const desc = descObj ? String(descObj.caption || descObj.phone || "") : String(data.description || "");
    const rawThumb = String(data.thumbUrl || data.thumb || data.normalUrl || data.oriUrl || (descObj ? descObj.qrCodeUrl || "" : ""));
    const rawHref = String(data.href || data.oriUrl || data.normalUrl || params.streamUrl || "");
    const thumb = normalizeZaloMediaURL(rawThumb);
    const href = normalizeZaloMediaURL(rawHref);
    const isVoiceOrCall = Boolean(
      action.includes("voice") ||
      params.fType === 2 ||
      action.includes("calltime") ||
      action.includes("misscall")
    );
    const isVideo = !isVoiceOrCall && Boolean(
      data.video_height ||
      data.duration ||
      params.duration ||
      params.video_height ||
      (typeof params.fileExt === "string" && params.fileExt.toLowerCase() === "mp4") ||
      href.includes(".mp4") ||
      title.toLowerCase().endsWith(".mp4")
    );
    if (isVideo) {
      const rawDur = Number(data.duration || params.duration || 0);
      const durSec = rawDur > 1000 ? Math.round(rawDur / 1000) : Math.round(rawDur);
      const durStr = durSec > 0 ? (durSec >= 60 ? `${Math.floor(durSec / 60)}p${durSec % 60}s` : `${durSec}s`) : "";
      const rawSize = Number(data.fileSize || params.fileSize || 0);
      const sizeMb = rawSize > 0 ? `${(rawSize / (1024 * 1024)).toFixed(1)} MB` : "";
      const badge = [durStr, sizeMb].filter(Boolean).join(" • ");
      return {
        type: "video",
        text: `[Video${badge ? " - " + badge : ""}]`,
        title: title || "Video Zalo",
        thumb,
        targetLink: href || thumb,
        badge,
      };
    }
    if (
      action === "show.profile" ||
      Boolean(data.versionEcardNewFr) ||
      (typeof params.previewTxt === "string" && params.previewTxt.includes("[Thiệp]"))
    ) {
      const notifyText = String(params.notifyTxt || desc || "Đã Trở Thành Bạn Bè Trên Zalo").trim();
      return {
        type: "friendWelcome",
        text: notifyText,
        notifyText,
        avatar: thumb,
        bannerURL: href,
      };
    }
    if (
      action.includes("recommened.user") ||
      action.includes("user") ||
      (descObj && (descObj.phone || descObj.qrCodeUrl))
    ) {
      const contactName = title || "Danh Thiếp Zalo";
      const phone = descObj ? String(descObj.phone || "") : "";
      const QRURL =
        descObj && descObj.qrCodeUrl ? normalizeZaloMediaURL(String(descObj.qrCodeUrl)) : "";
      const avatar = thumb || QRURL;
      return {
        type: "contact",
        text: `[Danh Thiếp: ${contactName}${phone ? " - " + phone : ""}]`,
        contactName,
        phone,
        avatar,
        QRURL,
      };
    }
    const isImage = Boolean(
      thumb &&
      (thumb.includes("photo-") ||
        thumb.includes(".jxl") ||
        thumb.includes(".jpg") ||
        thumb.includes(".png") ||
        thumb.includes(".jpeg") ||
        thumb.includes(".webp") ||
        params.width ||
        params.height)
    );
    if (isImage) {
      return {
        type: "image",
        text: "[Hình Ảnh]",
        thumb,
        viewURL: href || thumb,
      };
    }
    if (action.includes("voice") || params.fType === 2) {
      const dur = params.duration ? `${Math.round(Number(params.duration) / 1000)}s` : "";
      return {
        type: "voice",
        text: dur ? `[Tin Nhắn Thoại ${dur}]` : "[Tin Nhắn Thoại]",
        dur: dur || "Giọng Nói",
        href,
      };
    }
    if (action.includes("calltime") || action.includes("misscall")) {
      const isMissed = action.includes("misscall") || Number(params.reason) > 0;
      const durSec = Number(params.duration || 0);
      const durText = durSec > 0
        ? (durSec >= 60 ? `${Math.floor(durSec / 60)} Phút ${durSec % 60} Giây` : `${durSec} Giây`)
        : "";
      const label = isMissed ? "Cuộc Gọi Nhỡ" : (durText ? `Cuộc Gọi Thoại (${durText})` : "Cuộc Gọi Thoại");
      return {
        type: "call",
        text: label,
        label,
        isMissed,
      };
    }
    if (
      params.fileExt ||
      (title && (title.includes(".pdf") || title.includes(".doc") || title.includes(".xls") || title.includes(".zip") || title.includes(".rar")))
    ) {
      const fileName = title || "Tệp Đính Kèm";
      const rawSize = Number(params.fileSize || data.fileSize || 0);
      const fileSize = rawSize > 0 ? `${(rawSize / (1024 * 1024)).toFixed(2)} MB` : "";
      return {
        type: "file",
        text: `[Tệp Tin: ${fileName}${fileSize ? " (" + fileSize + ")" : ""}]`,
        fileName,
        fileSize,
        href,
      };
    }
    if (title || desc || href) {
      const cardTitle = title || "Liên Kết Zalo";
      return {
        type: "link",
        text: cardTitle,
        cardTitle,
        desc,
        thumb,
        href,
      };
    }
    const cleanFallback = String(data.message || data.title || data.description || "Tin Nhắn Phương Tiện");
    return { type: "text", text: cleanFallback, rawText: cleanFallback };
  } catch {
    return { type: "text", text: trimmed, rawText: trimmed };
  }
}