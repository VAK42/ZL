"use client";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { APIClient, getAPIErrorMessage } from "@/API/axios";
import React, { useEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Activity, AlertTriangle, CheckCircle2, Loader2, XCircle, Zap } from "lucide-react";
import { ProxyCheckStatus, ProxyItem } from "@/types/zalo";
import {
  findDuplicateProxy,
  findDuplicateProxyName,
  formatProxyErrorDisplay,
  isValidProxyHost,
  normalizeProxyType,
  parseProxyString,
  ProxyFormErrors,
  sanitizeProxyHostInput,
  sanitizeProxyPortInput,
  stripControlChars,
  validateProxyForm,
} from "@/lib/proxyValidation";
import { toast } from "sonner";
interface ProxyModalProps {
  open: boolean;
  editingProxy: ProxyItem | null;
  proxies?: ProxyItem[];
  onClose: () => void;
  onSuccess: (savedProxyID?: string) => Promise<void>;
}
export function ProxyModal({
  open,
  editingProxy,
  proxies = [],
  onClose,
  onSuccess,
}: ProxyModalProps) {
  const [quickPaste, setQuickPaste] = useState("");
  const [quickPasteError, setQuickPasteError] = useState("");
  const [name, setName] = useState("");
  const [proxyType, setProxyType] = useState("http");
  const [host, setHost] = useState("");
  const [port, setPort] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [touched, setTouched] = useState<Partial<Record<keyof ProxyFormErrors, boolean>>>({});
  const [submitted, setSubmitted] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<ProxyCheckStatus | null>(null);
  const testReqIDRef = useRef(0);
  const invalidateTest = () => {
    testReqIDRef.current += 1;
    setTestResult(null);
    setTesting(false);
  };
  useEffect(() => {
    if (!open) {
      testReqIDRef.current += 1;
      return;
    }
    const t = setTimeout(() => {
      testReqIDRef.current += 1;
      setSubmitting(false);
      setTesting(false);
      setTestResult(null);
      setQuickPaste("");
      setQuickPasteError("");
      setTouched(editingProxy ? { name: true, host: true, port: true } : {});
      setSubmitted(false);
      if (editingProxy) {
        setName(editingProxy.name || "");
        setProxyType(normalizeProxyType(editingProxy.proxyType) || "http");
        setHost(editingProxy.host || "");
        setPort(String(editingProxy.port || ""));
        setUsername(editingProxy.username || "");
        setPassword(editingProxy.password || "");
      } else {
        setName("");
        setProxyType("http");
        setHost("");
        setPort("");
        setUsername("");
        setPassword("");
      }
    }, 0);
    return () => clearTimeout(t);
  }, [open, editingProxy]);
  const saveValidation = useMemo(() => {
    return validateProxyForm(
      { name, proxyType, host, port, username, password },
      { requireName: true }
    );
  }, [name, proxyType, host, port, username, password]);
  const testValidation = useMemo(() => {
    return validateProxyForm(
      { name, proxyType, host, port, username, password },
      { requireName: false }
    );
  }, [name, proxyType, host, port, username, password]);
  const duplicateProxy = useMemo(() => {
    return findDuplicateProxy(
      { proxyType, host, port, username },
      proxies,
      editingProxy?.id
    );
  }, [proxyType, host, port, username, proxies, editingProxy]);
  const duplicateNameProxy = useMemo(() => {
    return findDuplicateProxyName(name, proxies, editingProxy?.id);
  }, [name, proxies, editingProxy]);
  const liveWarnings = saveValidation.warnings;
  const visibleErrors: ProxyFormErrors = {
    name: submitted || touched.name ? saveValidation.errors.name : undefined,
    proxyType: submitted || touched.proxyType ? saveValidation.errors.proxyType : undefined,
    host: submitted || touched.host ? saveValidation.errors.host : undefined,
    port:
      submitted || touched.port || (port.trim().length > 0 && Boolean(saveValidation.errors.port))
        ? saveValidation.errors.port
        : undefined,
    username:
      submitted || touched.username || (password.trim().length > 0 && Boolean(saveValidation.errors.username))
        ? saveValidation.errors.username
        : undefined,
    password: submitted || touched.password ? saveValidation.errors.password : undefined,
  };
  const activeErrorMessage =
    visibleErrors.name ||
    (duplicateNameProxy ? "Tên Gợi Nhớ Proxy Này Đã Tồn Tại!" : "") ||
    visibleErrors.proxyType ||
    visibleErrors.host ||
    visibleErrors.port ||
    visibleErrors.username ||
    visibleErrors.password ||
    (duplicateProxy
      ? `Proxy Này Đã Tồn Tại Trong Danh Sách (${duplicateProxy.name || `${duplicateProxy.host}:${duplicateProxy.port}`})!`
      : "");
  if (!open) return null;
  const suggestUniqueProxyName = (parsedHost: string, parsedPort: number) => {
    const base = `Proxy ${parsedHost}:${parsedPort}`.slice(0, 100);
    if (!findDuplicateProxyName(base, proxies, editingProxy?.id)) return base;
    let idx = 2;
    while (true) {
      const suffix = ` (${idx})`;
      const candidate = `${base.slice(0, 100 - suffix.length)}${suffix}`;
      if (!findDuplicateProxyName(candidate, proxies, editingProxy?.id)) return candidate;
      idx += 1;
    }
  };
  const markTouched = (key: keyof ProxyFormErrors) => {
    setTouched((prev) => (prev[key] ? prev : { ...prev, [key]: true }));
  };
  const handleQuickPaste = (val: string) => {
    setQuickPaste(val);
    invalidateTest();
    const trimmed = val.trim();
    if (!trimmed) {
      setQuickPasteError("");
      return;
    }
    const parsed = parseProxyString(trimmed, proxyType);
    if (!parsed.ok) {
      setQuickPasteError(parsed.error);
      return;
    }
    setQuickPasteError("");
    setProxyType(parsed.data.proxyType);
    setHost(parsed.data.host);
    setPort(String(parsed.data.port));
    setUsername(parsed.data.username);
    setPassword(parsed.data.password);
    const autoNamed = !name.trim();
    if (autoNamed) {
      setName(suggestUniqueProxyName(parsed.data.host, parsed.data.port));
    }
    setTouched((prev) => ({
      ...prev,
      host: true,
      port: true,
      ...(autoNamed ? { name: true } : {}),
    }));
  };
  const handleHostPaste = (e: React.ClipboardEvent<HTMLInputElement>) => {
    const pasted = e.clipboardData.getData("text").trim();
    if (!pasted || isValidProxyHost(pasted)) return;
    const parsed = parseProxyString(pasted, proxyType);
    if (!parsed.ok) return;
    e.preventDefault();
    invalidateTest();
    setQuickPasteError("");
    setProxyType(parsed.data.proxyType);
    setHost(parsed.data.host);
    setPort(String(parsed.data.port));
    setUsername(parsed.data.username);
    setPassword(parsed.data.password);
    const autoNamed = !name.trim();
    if (autoNamed) {
      setName(suggestUniqueProxyName(parsed.data.host, parsed.data.port));
    }
    setTouched((prev) => ({
      ...prev,
      host: true,
      port: true,
      ...(autoNamed ? { name: true } : {}),
      ...(parsed.data.username ? { username: true } : {}),
      ...(parsed.data.password ? { password: true } : {}),
    }));
  };
  const handleTestConnection = async () => {
    if (testing || submitting) return;
    if (!testValidation.valid) {
      setTouched((prev) => ({ ...prev, host: true, port: true, username: true, password: true }));
      toast.warning("Vui Lòng Kiểm Tra Lại Thông Tin Proxy Trước Khi Test");
      return;
    }
    const reqID = ++testReqIDRef.current;
    setTesting(true);
    setTestResult({ status: "checking" });
    try {
      const { data } = await APIClient.post<ProxyCheckStatus>("/api/proxies/test", {
        host: testValidation.normalized.host,
        port: testValidation.normalized.port,
        username: testValidation.normalized.username,
        password: testValidation.normalized.password,
        proxyType: testValidation.normalized.proxyType,
      });
      if (testReqIDRef.current !== reqID) return;
      setTestResult(data);
    } catch (err) {
      if (testReqIDRef.current !== reqID) return;
      setTestResult({
        status: "die",
        error: getAPIErrorMessage(err, "Ko Thể Kiểm Tra Kết Nối Proxy"),
      });
    } finally {
      if (testReqIDRef.current === reqID) {
        setTesting(false);
      }
    }
  };
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting || testing) return;
    if (!saveValidation.valid || duplicateProxy || duplicateNameProxy) {
      setSubmitted(true);
      const firstErr =
        Object.values(saveValidation.errors)[0] ||
        (duplicateNameProxy ? "Tên Gợi Nhớ Proxy Này Đã Tồn Tại!" : "") ||
        (duplicateProxy ? "Proxy Này Đã Tồn Tại Trong Danh Sách!" : "");
      if (firstErr) toast.warning(firstErr);
      return;
    }
    setSubmitting(true);
    try {
      const payload = {
        name: saveValidation.normalized.name,
        host: saveValidation.normalized.host,
        port: saveValidation.normalized.port,
        username: saveValidation.normalized.username,
        password: saveValidation.normalized.password,
        proxyType: saveValidation.normalized.proxyType,
      };
      let savedID: string | undefined;
      if (editingProxy) {
        await APIClient.put(`/api/proxies/${editingProxy.id}`, payload);
        savedID = editingProxy.id;
        toast.success("Đã Cập Nhật Proxy Thành Công!");
      } else {
        const { data } = await APIClient.post<{ proxyID?: string }>("/api/proxies", payload);
        savedID = data?.proxyID;
        toast.success("Đã Thêm Proxy Mới Thành Công!");
      }
      onClose();
      await onSuccess(savedID);
    } catch (err) {
      toast.error(getAPIErrorMessage(err, "Ko Thể Lưu Proxy"));
    } finally {
      setSubmitting(false);
    }
  };
  return (
    <Dialog open={open} onOpenChange={(nextOpen) => { if (!nextOpen) onClose(); }}>
      <DialogContent className="glassPanel sm:max-w-md p-0 rounded-2xl border border-border shadow-2xl overflow-hidden">
        <div className="max-h-[90vh] overflow-y-auto p-6">
          <DialogHeader className="text-left mb-2">
            <DialogTitle className="text-base font-semibold">
              {editingProxy ? "Chỉnh Sửa Proxy" : "Thêm Proxy Mới"}
            </DialogTitle>
            <DialogDescription className="text-xs text-muted-foreground">
              Hỗ Trợ Dán Nhanh Định Dạng{" "}
              <span className="text-primary font-mono">IP:Port:User:Pass</span> Hoặc Nhập Chi Tiết
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSubmit} noValidate className="space-y-3.5">
            <div className="p-3 rounded-xl bg-primary-soft/70 ">
              <label className="flex items-center gap-1.5 text-xs font-semibold text-primary-soft-foreground mb-1.5">
                <Zap className="w-3.5 h-3.5 shrink-0" />
                <span>Dán Nhanh Proxy</span>
              </label>
              <input
                type="text"
                maxLength={512}
                value={quickPaste}
                onChange={(e) => handleQuickPaste(e.target.value)}
                placeholder="Dán Vào Đây: 103.123.45.67:8080:User:Pass"
                className={`w-full px-3 py-2 rounded bg-card border text-foreground text-xs font-mono focus:outline-none ${
                  quickPasteError ? "border-destructive focus:border-destructive" : "border-border/60 focus:border-primary"
                }`}
              />
              {quickPasteError && (
                <p className="mt-1.5 text-[11px] text-destructive font-medium">{quickPasteError}</p>
              )}
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <div className="col-span-2">
                <label className="block text-xs font-semibold text-foreground mb-1">
                  Tên Gợi Nhớ
                </label>
                <input
                  type="text"
                  maxLength={100}
                  value={name}
                  onChange={(e) => setName(stripControlChars(e.target.value, 100))}
                  onBlur={() => markTouched("name")}
                  placeholder="Proxy VN Tĩnh 1"
                  title={visibleErrors.name || (duplicateNameProxy ? "Tên Gợi Nhớ Proxy Này Đã Tồn Tại!" : undefined)}
                  aria-invalid={Boolean(visibleErrors.name || duplicateNameProxy)}
                  className={`w-full px-4 py-2.5 rounded bg-muted border text-foreground text-sm focus:outline-none ${
                    visibleErrors.name || duplicateNameProxy ? "border-destructive focus:border-destructive" : "border-border focus:border-primary"
                  }`}
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-foreground mb-1">Giao Thức</label>
                <Select
                  value={proxyType}
                  onValueChange={(v) => {
                    setProxyType(v ?? "http");
                    invalidateTest();
                    markTouched("proxyType");
                  }}
                >
                  <SelectTrigger className="w-full h-10 !rounded bg-muted border-border text-sm cursor-pointer">
                    <SelectValue placeholder="HTTP / HTTPS" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="http" className="cursor-pointer">HTTP / HTTPS</SelectItem>
                    <SelectItem value="socks5" className="cursor-pointer">SOCKS5</SelectItem>
                    <SelectItem value="socks4" className="cursor-pointer">SOCKS4</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <div className="col-span-2">
                <label className="block text-xs font-semibold text-foreground mb-1">Host / IP</label>
                <input
                  type="text"
                  maxLength={100}
                  value={host}
                  onPaste={handleHostPaste}
                  onChange={(e) => {
                    setHost((prev) => sanitizeProxyHostInput(e.target.value, prev));
                    invalidateTest();
                  }}
                  onBlur={() => markTouched("host")}
                  placeholder="103.123.45.67"
                  title={visibleErrors.host || undefined}
                  aria-invalid={Boolean(visibleErrors.host)}
                  className={`w-full px-4 py-2.5 rounded bg-muted border text-foreground text-sm focus:outline-none ${
                    visibleErrors.host ? "border-destructive focus:border-destructive" : "border-border focus:border-primary"
                  }`}
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-foreground mb-1">Port</label>
                <input
                  type="text"
                  inputMode="numeric"
                  maxLength={5}
                  value={port}
                  onChange={(e) => {
                    setPort((prev) => sanitizeProxyPortInput(e.target.value, prev));
                    invalidateTest();
                  }}
                  onBlur={() => markTouched("port")}
                  placeholder="8080"
                  title={visibleErrors.port || undefined}
                  aria-invalid={Boolean(visibleErrors.port)}
                  className={`w-full px-4 py-2.5 rounded bg-muted border text-foreground text-sm focus:outline-none ${
                    visibleErrors.port ? "border-destructive focus:border-destructive" : "border-border focus:border-primary"
                  }`}
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-xs font-semibold text-foreground mb-1">
                  Username
                </label>
                <input
                  type="text"
                  maxLength={255}
                  value={username}
                  onChange={(e) => {
                    setUsername(stripControlChars(e.target.value, 255));
                    invalidateTest();
                  }}
                  onBlur={() => markTouched("username")}
                  placeholder="User"
                  title={visibleErrors.username || undefined}
                  aria-invalid={Boolean(visibleErrors.username)}
                  className={`w-full px-4 py-2.5 rounded bg-muted border text-foreground text-sm focus:outline-none ${
                    visibleErrors.username ? "border-destructive focus:border-destructive" : "border-border/50 focus:border-primary"
                  }`}
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-foreground mb-1">
                  Password
                </label>
                <input
                  type="text"
                  maxLength={255}
                  value={password}
                  onChange={(e) => {
                    setPassword(stripControlChars(e.target.value, 255));
                    invalidateTest();
                  }}
                  onBlur={() => markTouched("password")}
                  placeholder="Pass"
                  title={visibleErrors.password || undefined}
                  aria-invalid={Boolean(visibleErrors.password)}
                  className={`w-full px-4 py-2.5 rounded bg-muted border text-foreground text-sm focus:outline-none ${
                    visibleErrors.password ? "border-destructive focus:border-destructive" : "border-border/50 focus:border-primary"
                  }`}
                />
              </div>
            </div>
            {liveWarnings.length > 0 && (
              <div className="flex items-start gap-2 p-2.5 rounded-lg bg-warning-soft  border border-warning/60  text-warning-soft-foreground  text-[11px] leading-relaxed">
                <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                <span>{liveWarnings[0]}</span>
              </div>
            )}
            {testResult && testResult.status !== "checking" && (
              <div
                className={`flex items-start gap-2 p-2.5 rounded-lg border text-xs ${
                  testResult.status === "live"
                    ? "bg-success-soft  border-success/60  text-success-soft-foreground "
                    : "bg-destructive-soft  border-destructive/60  text-destructive-soft-foreground "
                }`}
              >
                {testResult.status === "live" ? (
                  <>
                    <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
                    <div>
                      <span className="font-semibold">
                        LIVE{testResult.latencyMS ? ` • ${testResult.latencyMS}ms` : ""}
                      </span>
                      {testResult.ip && (
                        <div className="font-mono text-[11px] opacity-90">
                          IP: {testResult.ip}
                          {testResult.location ? ` (${testResult.location})` : ""}
                        </div>
                      )}
                    </div>
                  </>
                ) : (
                  <>
                    <XCircle className="w-4 h-4 shrink-0 mt-0.5" />
                    <div>
                      <span className="font-semibold">DIE / LỖI KẾT NỐI</span>
                      {testResult.error && (
                        <div className="text-[11px] opacity-90 break-all">{formatProxyErrorDisplay(testResult.error)}</div>
                      )}
                    </div>
                  </>
                )}
              </div>
            )}
            {activeErrorMessage && (
              <div className="flex items-start gap-2 p-2.5 rounded-lg bg-destructive-soft border border-destructive/60 text-destructive-soft-foreground text-[11px] leading-relaxed">
                <XCircle className="w-4 h-4 shrink-0 mt-0.5" />
                <span>{activeErrorMessage}</span>
              </div>
            )}
            <div className="grid grid-cols-5 gap-2 pt-1">
              <Button
                variant="ghost"
                type="button"
                disabled={testing || submitting || !testValidation.valid}
                onClick={handleTestConnection}
                className="col-span-2 h-auto py-3 !rounded-sm !bg-muted hover:!bg-muted/80 text-foreground !border border-border font-semibold text-xs transition cursor-pointer disabled:pointer-events-auto disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-1.5"
              >
                {testing ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    <span>Đang Test...</span>
                  </>
                ) : (
                  <>
                    <Activity className="w-3.5 h-3.5" />
                    <span>Test Kết Nối</span>
                  </>
                )}
              </Button>
              <Button
                variant="default"
                type="submit"
                disabled={submitting || testing || !saveValidation.valid || Boolean(duplicateProxy) || Boolean(duplicateNameProxy)}
                className="col-span-3 capitalize h-auto w-full py-3 !rounded-sm !bg-blue-100 hover:!bg-blue-200/80 !text-blue-950 dark:!bg-blue-900/60 dark:hover:!bg-blue-800/80 dark:!text-blue-100 !border-0 font-semibold text-sm transition shadow-sm cursor-pointer disabled:pointer-events-auto disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {submitting ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin mr-1.5 inline" />
                    Đang Lưu...
                  </>
                ) : editingProxy ? (
                  "Cập Nhật Proxy"
                ) : (
                  "Lưu Proxy"
                )}
              </Button>
            </div>
          </form>
        </div>
      </DialogContent>
    </Dialog>
  );
}