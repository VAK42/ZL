"use client";
import React, { createContext, useCallback, useContext, useRef, useState } from "react";
import { ConfirmDialog } from "@/components/modals/ConfirmDialog";
export interface ConfirmOptions {
  title: string;
  description: React.ReactNode;
  confirmLabel?: string;
  cancelLabel?: string;
  variant?: "destructive" | "default";
  onConfirm?: () => void | Promise<void>;
}
type ConfirmFn = (options: ConfirmOptions) => Promise<boolean>;
const ConfirmContext = createContext<ConfirmFn | null>(null);
export function ConfirmProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<ConfirmOptions | null>(null);
  const [loading, setLoading] = useState(false);
  const loadingRef = useRef(false);
  const resolverRef = useRef<((value: boolean) => void) | null>(null);
  const confirm = useCallback<ConfirmFn>((options) => {
    return new Promise<boolean>((resolve) => {
      if (resolverRef.current) resolverRef.current(false);
      resolverRef.current = resolve;
      setState(options);
    });
  }, []);
  const handleCancel = useCallback(() => {
    if (loadingRef.current) return;
    setState(null);
    const resolve = resolverRef.current;
    resolverRef.current = null;
    resolve?.(false);
  }, []);
  const handleConfirm = useCallback(async () => {
    if (!state || loadingRef.current) return;
    const resolve = resolverRef.current;
    if (state.onConfirm) {
      loadingRef.current = true;
      setLoading(true);
      try {
        await state.onConfirm();
        resolverRef.current = null;
        setState(null);
        resolve?.(true);
      } catch {
        resolverRef.current = null;
        setState(null);
        resolve?.(false);
      } finally {
        loadingRef.current = false;
        setLoading(false);
      }
      return;
    }
    resolverRef.current = null;
    setState(null);
    resolve?.(true);
  }, [state]);
  return (
    <ConfirmContext.Provider value={confirm}>
      {children}
      <ConfirmDialog
        open={Boolean(state)}
        title={state?.title || ""}
        description={state?.description || ""}
        confirmLabel={state?.confirmLabel}
        cancelLabel={state?.cancelLabel}
        variant={state?.variant}
        loading={loading}
        onConfirm={handleConfirm}
        onCancel={handleCancel}
      />
    </ConfirmContext.Provider>
  );
}
export function useConfirm(): ConfirmFn {
  const ctx = useContext(ConfirmContext);
  if (!ctx) {
    throw new Error("useConfirm must be used within ConfirmProvider");
  }
  return ctx;
}