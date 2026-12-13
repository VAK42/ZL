import { StartWarmupPayload } from "../types/warmupTab.types";
import { APIClient } from "@/API/axios";
export const warmupTabAPI = {
  async startWarmup(payload: StartWarmupPayload): Promise<void> {
    await APIClient.post("/api/tools/warmup/start", payload);
  },
  async stopWarmup(): Promise<void> {
    await APIClient.post("/api/tools/warmup/stop");
  },
};