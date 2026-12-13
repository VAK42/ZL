import { ZaloAccount } from "@/types/zalo";
export interface WarmupTabProps {
  accounts: ZaloAccount[];
  warmupRunning: boolean;
  onRefreshStatus: () => Promise<void>;
  onSwitchToTerminal: () => void;
}
export interface StartWarmupPayload {
  accountIDs: string[];
  rounds: number;
  delayMin: number;
  delayMax: number;
  customScriptsText: string;
  threads?: number | string;
  isHeadless?: boolean;
}