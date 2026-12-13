import axios, { AxiosError, AxiosInstance, AxiosRequestConfig, Method } from "axios";
import { setupInterceptors } from "./interceptors";
export function getAPIBase(): string {
  const envBase = process.env.nextPublicAPIURL;
  if (envBase) return envBase.replace(/\/$/, "");
  if (typeof window !== "undefined") {
    if (window.location.port !== "3000") return "";
    return `http://${window.location.hostname || "127.0.0.1"}:8800`;
  }
  return "http://127.0.0.1:8800";
}
export function APIURL(path: string): string {
  if (
    path.startsWith("http://") ||
    path.startsWith("https://") ||
    path.startsWith("blob:") ||
    path.startsWith("data:")
  ) {
    return path;
  }
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${getAPIBase()}${normalized}`;
}
export function getWSLogsURL(): string {
  const envBase = process.env.nextPublicAPIURL;
  if (envBase) {
    return `${envBase.replace(/^http/, "ws").replace(/\/$/, "")}/ws/logs`;
  }
  if (typeof window !== "undefined") {
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const host = window.location.hostname || "127.0.0.1";
    if (window.location.port !== "3000") {
      return `${proto}://${window.location.host || host}/ws/logs`;
    }
    return `${proto}://${host}:8800/ws/logs`;
  }
  return "ws://127.0.0.1:8800/ws/logs";
}
export const APIClient: AxiosInstance = setupInterceptors(
  axios.create({
    timeout: 120000,
    headers: {
      "Content-Type": "application/json",
    },
  })
);
export function getAPIErrorMessage(err: unknown, fallback = "Đã Xảy Ra Lỗi Kết Nối API"): string {
  if (axios.isAxiosError(err)) {
    const axErr = err as AxiosError<{ detail?: unknown; message?: string }>;
    const detail = axErr.response?.data?.detail;
    if (typeof detail === "string" && detail.trim()) return detail;
    if (Array.isArray(detail) && detail.length > 0) {
      const joined = detail
        .map((item) =>
          typeof item === "string"
            ? item
            : item && typeof item === "object" && "msg" in item
              ? String((item as { msg?: unknown }).msg || "")
              : ""
        )
        .filter(Boolean)
        .join("; ");
      if (joined) return joined;
    }
    const serverMsg = axErr.response?.data?.message;
    if (typeof serverMsg === "string" && serverMsg.trim()) return serverMsg;
    if (axErr.code === "ERR_NETWORK" || axErr.message === "Network Error") {
      return "Ko Thể Kết Nối Tới Máy Chủ Nội Bộ (Kiểm Tra Ứng Dụng Đang Chạy)";
    }
    if (axErr.code === "ECONNABORTED" || /timeout/i.test(axErr.message || "")) {
      return "Yêu Cầu Quá Thời Gian Phản Hồi (Timeout)";
    }
    const status = axErr.response?.status;
    if (status && status >= 500) {
      return `Máy Chủ Đang Gặp Lỗi (Mã ${status}), Vui Lòng Thử Lại`;
    }
    return axErr.message || fallback;
  }
  if (err instanceof Error) return err.message;
  return fallback;
}
export async function APIFetch(path: string, init?: RequestInit): Promise<Response> {
  const headers: Record<string, string> = {};
  if (init?.headers) {
    if (init.headers instanceof Headers) {
      init.headers.forEach((v, k) => {
        headers[k] = v;
      });
    } else if (Array.isArray(init.headers)) {
      init.headers.forEach(([k, v]) => {
        headers[k] = v;
      });
    } else {
      Object.assign(headers, init.headers);
    }
  }
  const config: AxiosRequestConfig<unknown> = {
    url: APIURL(path),
    method: ((init?.method || "GET").toUpperCase()) as Method,
    headers,
    data: init?.body,
    signal: init?.signal ?? undefined,
    responseType: "arraybuffer",
    validateStatus: () => true,
  };
  const res = await APIClient.request<ArrayBuffer>(config);
  if (res.status === 403 && typeof window !== "undefined" && res.data) {
    try {
      const parsed = JSON.parse(new TextDecoder().decode(res.data)) as { code?: string; detail?: string };
      if (parsed?.code === "licenseRequired") {
        window.dispatchEvent(new CustomEvent("zalo:licenseRequired", { detail: { reason: parsed.detail || "" } }));
      }
    } catch {
    }
  }
  const resHeaders = new Headers();
  Object.entries(res.headers || {}).forEach(([k, v]) => {
    if (Array.isArray(v)) {
      v.forEach((item) => resHeaders.append(k, String(item)));
    } else if (v !== undefined) {
      resHeaders.set(k, String(v));
    }
  });
  const body = res.status === 204 || res.status === 205 || res.status === 304 ? null : res.data;
  return new Response(body, {
    status: res.status,
    statusText: res.statusText || "",
    headers: resHeaders,
  });
}