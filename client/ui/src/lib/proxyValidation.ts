export type ProxyProtocol = "http" | "socks5" | "socks4";
export interface ParsedProxyData {
  host: string;
  port: number;
  username: string;
  password: string;
  proxyType: ProxyProtocol;
}
export type ParseProxyResult =
  | { ok: true; data: ParsedProxyData }
  | { ok: false; error: string };
export interface ProxyFormFields {
  name?: string;
  proxyType: string;
  host: string;
  port: string;
  username?: string;
  password?: string;
}
export interface ProxyFormErrors {
  name?: string;
  proxyType?: string;
  host?: string;
  port?: string;
  username?: string;
  password?: string;
}
export interface ProxyFormValidationResult {
  valid: boolean;
  errors: ProxyFormErrors;
  warnings: string[];
  normalized: {
    name: string;
    proxyType: ProxyProtocol;
    host: string;
    port: number;
    username: string;
    password: string;
  };
}
const hostLabelRE = /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$/;
const TLDRE = /^(?:[A-Za-z]{2,63}|xn--[A-Za-z0-9](?:[A-Za-z0-9-]{0,57}[A-Za-z0-9])?)$/i;
const IPV4RE = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/;
const schemeRE = /^([A-Za-z][A-Za-z0-9+.-]*):\/\//;
const supportedSchemes: Record<string, ProxyProtocol> = {
  http: "http",
  https: "http",
  socks5: "socks5",
  socks5h: "socks5",
  socks4: "socks4",
  socks4a: "socks4",
};
const poolMetaRE = /(?:https?connectionpool|sockshttps?connectionpool)\([^)]*\)|host\s*=\s*['"][^'"]*['"]|port\s*=\s*\d+/gi;
export function hasControlChars(value: string): boolean {
  for (let i = 0; i < value.length; i++) {
    const code = value.charCodeAt(i);
    if (code < 32 || code === 127) return true;
  }
  return false;
}
export function stripControlChars(value: string, maxLen?: number): string {
  const cleaned = (value || "").replace(/[\x00-\x1F\x7F]+/g, "");
  return typeof maxLen === "number" ? cleaned.slice(0, maxLen) : cleaned;
}
export function sanitizeProxyPortInput(value: string, prevValue = ""): string {
  const digits = (value || "").replace(/[^0-9]/g, "").replace(/^0+/, "");
  if (!digits) return "";
  if (digits.length <= 5 && Number(digits) <= 65535) return digits;
  return prevValue;
}
export function sanitizeProxyHostInput(value: string, prevValue = ""): string {
  const cleaned = (value || "").replace(/[^A-Za-z0-9.:\[\]\-/]/g, "").slice(0, 100);
  if (prevValue && isValidIPv4(prevValue) && cleaned.startsWith(prevValue)) {
    const appended = cleaned.slice(prevValue.length);
    if (/[A-Za-z]/.test(appended)) {
      return prevValue;
    }
  }
  const m = schemeRE.exec(cleaned);
  const hostBody = m ? cleaned.slice(m[0].length) : cleaned;
  if (!hostBody.includes(":") && hostBody.split(".").some((lbl) => lbl.length > 63)) {
    return prevValue;
  }
  return cleaned;
}
export function findDuplicateProxy<
  T extends {
    id: string;
    name?: string;
    host: string;
    port: number | string;
    username?: string | null;
    proxyType?: string | null;
  },
>(
  fields: { proxyType: string; host: string; port: string | number; username?: string },
  existingProxies: T[],
  excludeProxyID?: string | null
): T | null {
  const ptype = normalizeProxyType(fields.proxyType);
  const cleanHost = stripHostDecorations(fields.host || "").toLowerCase();
  const portStr = String(fields.port ?? "").trim();
  const portNum = /^\d+$/.test(portStr) ? Number(portStr) : NaN;
  const cleanUser = (fields.username || "").trim();
  if (!ptype || !cleanHost || !Number.isInteger(portNum) || portNum < 1 || portNum > 65535) {
    return null;
  }
  for (const p of existingProxies) {
    if (excludeProxyID && p.id === excludeProxyID) continue;
    const pTypeNorm = normalizeProxyType(p.proxyType || "http") || "http";
    const pHostNorm = stripHostDecorations(p.host || "").toLowerCase();
    const pPort = Number(p.port);
    const pUser = (p.username || "").trim();
    if (pTypeNorm === ptype && pHostNorm === cleanHost && pPort === portNum && pUser === cleanUser) {
      return p;
    }
  }
  return null;
}
export function findDuplicateProxyName<
  T extends {
    id: string;
    name?: string | null;
  },
>(rawName: string, existingProxies: T[], excludeProxyID?: string | null): T | null {
  const cleanName = (rawName || "").trim().toLowerCase();
  if (!cleanName) return null;
  for (const p of existingProxies) {
    if (excludeProxyID && p.id === excludeProxyID) continue;
    if ((p.name || "").trim().toLowerCase() === cleanName) {
      return p;
    }
  }
  return null;
}
export function normalizeProxyType(rawType?: string): ProxyProtocol | null {
  const t = (rawType || "").trim().toLowerCase();
  if (!t || t === "http" || t === "https") return "http";
  if (t === "socks5" || t === "socks5h") return "socks5";
  if (t === "socks4" || t === "socks4a") return "socks4";
  return null;
}
function isValidIPv4(candidate: string): boolean {
  const m = IPV4RE.exec(candidate);
  if (!m) return false;
  for (let i = 1; i <= 4; i++) {
    if (m[i].length > 1 && m[i].startsWith("0")) return false;
    const octet = Number(m[i]);
    if (octet < 0 || octet > 255) return false;
  }
  return true;
}
function parseIPv6Half(part: string, allowEmbeddedIpv4: boolean): number | null {
  if (part === "") return 0;
  const tokens = part.split(":");
  if (tokens.some((t) => t === "")) return null;
  if (allowEmbeddedIpv4 && tokens[tokens.length - 1].includes(".")) {
    const last = tokens[tokens.length - 1];
    if (!isValidIPv4(last)) return null;
    for (let i = 0; i < tokens.length - 1; i++) {
      if (!/^[0-9A-Fa-f]{1,4}$/.test(tokens[i])) return null;
    }
    return tokens.length - 1 + 2;
  }
  if (!tokens.every((t) => /^[0-9A-Fa-f]{1,4}$/.test(t))) return null;
  return tokens.length;
}
function isValidIPv6(candidate: string): boolean {
  if (!candidate.includes(":")) return false;
  if (!/^[0-9A-Fa-f:.]+$/.test(candidate)) return false;
  const halves = candidate.split("::");
  if (halves.length > 2) return false;
  if (halves.length === 1) {
    const count = parseIPv6Half(halves[0], true);
    return count === 8;
  }
  const leftCount = parseIPv6Half(halves[0], false);
  const rightCount = parseIPv6Half(halves[1], true);
  if (leftCount === null || rightCount === null) return false;
  return leftCount + rightCount <= 7;
}
export function stripHostDecorations(rawHost: string): string {
  let h = (rawHost || "").trim();
  const m = schemeRE.exec(h);
  if (m && supportedSchemes[m[1].toLowerCase()]) {
    h = h.slice(m[0].length);
  }
  h = h.replace(/\/+$/, "");
  if (h.startsWith("[") && h.endsWith("]")) {
    const inner = h.slice(1, -1);
    if (isValidIPv6(inner)) {
      return inner;
    }
  }
  return h;
}
export function isValidProxyHost(rawHost: string): boolean {
  const raw = (rawHost || "").trim();
  if (!raw || hasControlChars(raw)) return false;
  let host = raw;
  const m = schemeRE.exec(host);
  if (m) {
    if (!supportedSchemes[m[1].toLowerCase()]) return false;
    host = host.slice(m[0].length);
  }
  host = host.replace(/\/+$/, "");
  if (!host || host.length > 253) return false;
  if (/\s|[/?#@]/.test(host)) return false;
  if (host.startsWith("[") || host.endsWith("]")) {
    if (!(host.startsWith("[") && host.endsWith("]"))) return false;
    const inner = host.slice(1, -1);
    return Boolean(inner) && isValidIPv6(inner);
  }
  if (isValidIPv4(host)) return true;
  if (isValidIPv6(host)) return true;
  if (host.includes(":")) return false;
  const labels = host.split(".");
  if (labels.some((lbl) => !lbl || lbl.length > 63)) return false;
  if (labels.every((lbl) => /^\d+$/.test(lbl))) return false;
  if (!labels.every((lbl) => hostLabelRE.test(lbl))) return false;
  if (labels.length === 1) {
    return host.toLowerCase() === "localhost";
  }
  if (!TLDRE.test(labels[labels.length - 1])) return false;
  return true;
}
function isStrongProxyHost(host: string): boolean {
  if (!host) return false;
  if (isValidIPv4(host) || isValidIPv6(host)) return true;
  return host.includes(".") || host.toLowerCase() === "localhost";
}
function parsePortToken(portToken: string): { ok: true; port: number } | { ok: false; error: string } {
  const tok = (portToken || "").trim();
  if (!/^\d+$/.test(tok)) {
    return { ok: false, error: "Port Của Proxy Phải Là Số Nguyên Từ 1–65535" };
  }
  const port = Number(tok);
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    return { ok: false, error: "Port Của Proxy Phải Nằm Trong Khoảng 1–65535" };
  }
  return { ok: true, port };
}
function validateAuthPair(
  username: string,
  password: string
): { ok: true; username: string; password: string } | { ok: false; error: string } {
  const cleanUser = (username || "").trim();
  const cleanPass = (password || "").trim();
  if (
    cleanUser.length > 255 ||
    cleanPass.length > 255 ||
    hasControlChars(cleanUser) ||
    hasControlChars(cleanPass)
  ) {
    return { ok: false, error: "Username / Password Proxy Tối Đa 255 Ký Tự Và Ko Chứa Ký Tự Điều Khiển" };
  }
  if (cleanPass && !cleanUser) {
    return { ok: false, error: "Vui Lòng Nhập Username Khi Có Mật Khẩu Proxy" };
  }
  return { ok: true, username: cleanUser, password: cleanPass };
}
function parseColonProxy(s: string): { ok: true; data: Omit<ParsedProxyData, "proxyType"> } | { ok: false; error: string } {
  const text = s.trim();
  let hostToken = "";
  let tail: string[] = [];
  if (text.startsWith("[")) {
    const endIdx = text.indexOf("]");
    if (endIdx === -1) {
      return { ok: false, error: "Định Dạng IPv6 Ko Hợp Lệ. Vui Lòng Dùng [IPv6]:Port" };
    }
    hostToken = text.slice(0, endIdx + 1);
    const rest = text.slice(endIdx + 1);
    if (!rest.startsWith(":")) {
      return { ok: false, error: "Định Dạng Proxy Ko Hợp Lệ. Vui Lòng Nhập [IPv6]:Port" };
    }
    const afterHost = rest.slice(1);
    const c1 = afterHost.indexOf(":");
    if (c1 === -1) {
      tail = [afterHost];
    } else {
      const p1 = afterHost.slice(0, c1);
      const rem1 = afterHost.slice(c1 + 1);
      const c2 = rem1.indexOf(":");
      tail = c2 === -1 ? [p1, rem1] : [p1, rem1.slice(0, c2), rem1.slice(c2 + 1)];
    }
  } else {
    const c1 = text.indexOf(":");
    if (c1 === -1) {
      return {
        ok: false,
        error: "Định Dạng Proxy Ko Hợp Lệ. Hỗ Trợ: IP:Port, IP:Port:User:Pass Hoặc User:Pass@IP:Port",
      };
    }
    hostToken = text.slice(0, c1);
    const rem0 = text.slice(c1 + 1);
    const c2 = rem0.indexOf(":");
    if (c2 === -1) {
      tail = [rem0];
    } else {
      const p1 = rem0.slice(0, c2);
      const rem1 = rem0.slice(c2 + 1);
      const c3 = rem1.indexOf(":");
      tail = c3 === -1 ? [p1, rem1] : [p1, rem1.slice(0, c3), rem1.slice(c3 + 1)];
    }
  }
  const portToken = tail[0] || "";
  let rawUser = "";
  let rawPass = "";
  if (tail.length === 2) {
    rawUser = tail[1];
    if (!rawUser.trim()) {
      return {
        ok: false,
        error: "Định Dạng Proxy Ko Hợp Lệ. Hỗ Trợ: IP:Port, IP:Port:User:Pass Hoặc User:Pass@IP:Port",
      };
    }
  } else if (tail.length >= 3) {
    rawUser = tail[1];
    rawPass = tail[2];
    if (!rawUser.trim() && !rawPass.trim()) {
      return {
        ok: false,
        error: "Định Dạng Proxy Ko Hợp Lệ. Hỗ Trợ: IP:Port, IP:Port:User:Pass Hoặc User:Pass@IP:Port",
      };
    }
  }
  if (!isValidProxyHost(hostToken)) {
    return { ok: false, error: "Địa Chỉ Host / IP Ko Hợp Lệ" };
  }
  const cleanHost = stripHostDecorations(hostToken);
  const portRes = parsePortToken(portToken);
  if (!portRes.ok) return portRes;
  const authRes = validateAuthPair(rawUser, rawPass);
  if (!authRes.ok) return authRes;
  return {
    ok: true,
    data: {
      host: cleanHost,
      port: portRes.port,
      username: authRes.username,
      password: authRes.password,
    },
  };
}
function parseAtProxy(s: string): { ok: true; data: Omit<ParsedProxyData, "proxyType"> } | { ok: false; error: string } {
  const atIdx = s.lastIndexOf("@");
  const authPart = s.slice(0, atIdx);
  const hostPart = s.slice(atIdx + 1);
  if (!authPart.trim()) {
    return { ok: false, error: "Định Dạng Proxy Ko Hợp Lệ. Vui Lòng Nhập User:Pass@IP:Port" };
  }
  let rawUser = "";
  let rawPass = "";
  if (authPart.includes(":")) {
    const colonIdx = authPart.indexOf(":");
    rawUser = authPart.slice(0, colonIdx);
    rawPass = authPart.slice(colonIdx + 1);
  } else {
    rawUser = authPart;
  }
  const hp = hostPart.trim();
  let hostToken = "";
  let portToken = "";
  if (hp.startsWith("[")) {
    const endIdx = hp.indexOf("]");
    if (endIdx === -1) {
      return { ok: false, error: "Định Dạng IPv6 Ko Hợp Lệ. Vui Lòng Dùng [IPv6]:Port" };
    }
    hostToken = hp.slice(0, endIdx + 1);
    const rest = hp.slice(endIdx + 1);
    if (!rest.startsWith(":") || rest.slice(1).includes(":")) {
      return { ok: false, error: "Định Dạng Proxy Ko Hợp Lệ. Vui Lòng Nhập User:Pass@IP:Port" };
    }
    portToken = rest.slice(1);
  } else {
    const hparts = hp.split(":");
    if (hparts.length !== 2) {
      return { ok: false, error: "Định Dạng Proxy Ko Hợp Lệ. Vui Lòng Nhập User:Pass@IP:Port" };
    }
    hostToken = hparts[0];
    portToken = hparts[1];
  }
  if (!isValidProxyHost(hostToken)) {
    return { ok: false, error: "Địa Chỉ Host / IP Ko Hợp Lệ" };
  }
  const cleanHost = stripHostDecorations(hostToken);
  const portRes = parsePortToken(portToken);
  if (!portRes.ok) return portRes;
  const authRes = validateAuthPair(rawUser, rawPass);
  if (!authRes.ok) return authRes;
  return {
    ok: true,
    data: {
      host: cleanHost,
      port: portRes.port,
      username: authRes.username,
      password: authRes.password,
    },
  };
}
export function parseProxyString(rawInput: string, defaultType = "http"): ParseProxyResult {
  let detectedType = normalizeProxyType(defaultType);
  if (!detectedType) {
    return { ok: false, error: "Giao Thức Proxy Ko Hợp Lệ (Chỉ Hỗ Trợ HTTP, SOCKS5, SOCKS4)" };
  }
  let raw = (rawInput || "").trim();
  if (!raw || hasControlChars(raw)) {
    return {
      ok: false,
      error: "Định Dạng Proxy Ko Hợp Lệ. Hỗ Trợ: IP:Port, IP:Port:User:Pass Hoặc User:Pass@IP:Port",
    };
  }
  const m = schemeRE.exec(raw);
  if (m) {
    const mapped = supportedSchemes[m[1].toLowerCase()];
    if (!mapped) {
      return { ok: false, error: "Giao Thức Proxy Ko Hợp Lệ (Chỉ Hỗ Trợ HTTP, SOCKS5, SOCKS4)" };
    }
    detectedType = mapped;
    raw = raw.slice(m[0].length).replace(/\/+$/, "");
    if (!raw) {
      return {
        ok: false,
        error: "Định Dạng Proxy Ko Hợp Lệ. Hỗ Trợ: IP:Port, IP:Port:User:Pass Hoặc User:Pass@IP:Port",
      };
    }
  }
  if (!raw.includes("@")) {
    const colonRes = parseColonProxy(raw);
    if (!colonRes.ok) return colonRes;
    return { ok: true, data: { ...colonRes.data, proxyType: detectedType } };
  }
  const atRes = parseAtProxy(raw);
  const colonRes = parseColonProxy(raw);
  if (atRes.ok && colonRes.ok) {
    const chosen =
      isStrongProxyHost(colonRes.data.host) && !isStrongProxyHost(atRes.data.host)
        ? colonRes.data
        : atRes.data;
    return { ok: true, data: { ...chosen, proxyType: detectedType } };
  }
  if (colonRes.ok) {
    return { ok: true, data: { ...colonRes.data, proxyType: detectedType } };
  }
  if (atRes.ok) {
    return { ok: true, data: { ...atRes.data, proxyType: detectedType } };
  }
  return atRes;
}
export function validateProxyForm(
  fields: ProxyFormFields,
  options: { requireName?: boolean } = {}
): ProxyFormValidationResult {
  const { requireName = true } = options;
  const errors: ProxyFormErrors = {};
  const warnings: string[] = [];
  const cleanName = (fields.name || "").trim();
  if (requireName) {
    if (!cleanName) {
      errors.name = "Vui Lòng Nhập Tên Gợi Nhớ Cho Proxy";
    } else if (cleanName.length > 100 || hasControlChars(cleanName)) {
      errors.name = "Tên Gợi Nhớ Tối Đa 100 Ký Tự Và Ko Chứa Ký Tự Điều Khiển";
    }
  }
  const ptype = normalizeProxyType(fields.proxyType);
  if (!ptype) {
    errors.proxyType = "Giao Thức Proxy Ko Hợp Lệ";
  }
  const rawHost = (fields.host || "").trim();
  const cleanHost = stripHostDecorations(rawHost);
  if (!rawHost) {
    errors.host = "Vui Lòng Nhập Địa Chỉ Host / IP";
  } else if (!isValidProxyHost(rawHost)) {
    errors.host = "Địa Chỉ Host / IP Ko Hợp Lệ (Hỗ Trợ IPv4, IPv6, Domain, Localhost / LAN)";
  }
  const portStr = (fields.port || "").trim();
  const parsedPort = /^\d+$/.test(portStr) ? Number(portStr) : NaN;
  if (!portStr) {
    errors.port = "Vui Lòng Nhập Port";
  } else if (!Number.isInteger(parsedPort) || parsedPort < 1 || parsedPort > 65535) {
    errors.port = "Port Phải Nằm Trong Khoảng 1–65535";
  }
  const cleanUser = (fields.username || "").trim();
  const cleanPass = (fields.password || "").trim();
  if (cleanUser.length > 255 || hasControlChars(cleanUser)) {
    errors.username = "Username Tối Đa 255 Ký Tự Và Ko Chứa Ký Tự Điều Khiển";
  }
  if (cleanPass.length > 255 || hasControlChars(cleanPass)) {
    errors.password = "Password Tối Đa 255 Ký Tự Và Ko Chứa Ký Tự Điều Khiển";
  } else if (cleanPass && !cleanUser) {
    errors.username = "Vui Lòng Nhập Username Khi Có Mật Khẩu";
  }
  if ((ptype === "socks5" || ptype === "socks4") && (cleanUser || cleanPass)) {
    warnings.push(
      "Lưu Ý: Chromium / Playwright Ko Hỗ Trợ Native SOCKS4/SOCKS5 Có Username/Password. Nếu Gán Cho Tài Khoản Zalo Sẽ Ko Kết Nối Được Mạng (Khuyên Dùng HTTP)."
    );
  }
  return {
    valid: Object.keys(errors).length === 0,
    errors,
    warnings,
    normalized: {
      name: cleanName,
      proxyType: ptype || "http",
      host: cleanHost,
      port: Number.isInteger(parsedPort) ? parsedPort : 0,
      username: cleanUser,
      password: cleanPass,
    },
  };
}
export function formatProxyErrorDisplay(raw?: string): string {
  const text = (raw || "").trim();
  if (!text) return "";
  const low = text.toLowerCase();
  const cleanedLow = low.replace(poolMetaRE, " ");
  if (low.includes("missing dependencies for socks")) {
    return "Thiếu Thư Viện PySocks Để Kiểm Tra SOCKS Proxy";
  }
  if (/(?<![:\d=.])407(?![\d.])/.test(cleanedLow) || low.includes("proxy authentication required") || low.includes("authentication failed")) {
    return "Sai Username Hoặc Password Proxy (407)";
  }
  if (/(?<![:\d=.])403(?![\d.])/.test(cleanedLow) || low.includes("forbidden")) {
    return "Proxy Từ Chối Truy Cập (403)";
  }
  if (/(?<![:\d=.])502(?![\d.])/.test(cleanedLow) || low.includes("bad gateway")) {
    return "Máy Chủ Proxy Gặp Lỗi (502)";
  }
  if (/(?<![:\d=.])503(?![\d.])/.test(cleanedLow) || low.includes("service unavailable")) {
    return "Máy Chủ Proxy Quá Tải Hoặc Ngưng Hoạt Động (503)";
  }
  if (low.includes("timed out") || low.includes("timeout")) {
    return "Proxy Quá Thời Gian Phản Hồi (Timeout)";
  }
  if (low.includes("10061") || low.includes("connection refused") || low.includes("actively refused")) {
    return "Proxy Từ Chối Kết Nối (Sai Port Hoặc Proxy Đã Tắt)";
  }
  if (
    low.includes("nameresolutionerror") ||
    low.includes("getaddrinfo failed") ||
    low.includes("failed to resolve") ||
    low.includes("name or service not known")
  ) {
    return "Ko Tìm Thấy Địa Chỉ Host / Domain Proxy";
  }
  if (low.includes("ssl") || low.includes("certificate")) {
    return "Lỗi Chứng Chỉ SSL Khi Đi Qua Proxy";
  }
  if (
    low.includes("wrong_version_number") ||
    low.includes("invalidsocks") ||
    low.includes("remotedisconnected") ||
    low.includes("connectionreseterror") ||
    low.includes("10054")
  ) {
    return "Kết Nối Bị Ngắt Hoặc Sai Giao Thức (Thử Đổi HTTP / SOCKS5)";
  }
  if (
    low.includes("connectionpool") ||
    low.includes("max retries") ||
    low.includes("proxyerror") ||
    low.includes("oserror") ||
    low.includes("winerror") ||
    low.includes("traceback") ||
    low.includes("urllib3")
  ) {
    return "Ko Thể Kết Nối Tới Proxy";
  }
  return text;
}