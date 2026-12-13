"use client";
import React from "react";
import { SWRConfig } from "swr";
import { SWRFetcher } from "@/API/SWR";
export function SWRProvider({ children }: { children: React.ReactNode }) {
  return (
    <SWRConfig
      value={{
        fetcher: SWRFetcher,
        revalidateOnFocus: true,
        revalidateOnReconnect: true,
        keepPreviousData: true,
        dedupingInterval: 3000,
        focusThrottleInterval: 10000,
        errorRetryCount: 2,
      }}
    >
      {children}
    </SWRConfig>
  );
}