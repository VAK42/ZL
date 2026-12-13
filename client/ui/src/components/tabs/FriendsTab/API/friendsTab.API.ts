import { CarePickerAccount, CareZaloTagItem } from "../types/friendsTab.types";
import { APIClient } from "@/API/axios";
export const friendsTabAPI = {
  async getFriendGrowthStatus(): Promise<{ jobs?: Record<string, unknown> }> {
    const { data } = await APIClient.get<{ jobs?: Record<string, unknown> }>(
      "/api/tools/friendGrowth/status"
    );
    return data;
  },
  async postToolAction(
    url: string,
    payload: Record<string, unknown>
  ): Promise<{ jobs?: Record<string, unknown>; message?: string }> {
    const { data } = await APIClient.post<{ jobs?: Record<string, unknown>; message?: string }>(
      url,
      payload
    );
    return data;
  },
  async getCareBatchStatus(): Promise<{ jobs?: Record<string, unknown> }> {
    const { data } = await APIClient.get<{ jobs?: Record<string, unknown> }>(
      "/api/tools/careStatus"
    );
    return data;
  },
  async stopCareBatch(tool: "accept" | "care" | "bday"): Promise<{
    jobs?: Record<string, unknown>;
    message?: string;
  }> {
    const { data } = await APIClient.post<{
      jobs?: Record<string, unknown>;
      message?: string;
    }>("/api/tools/careStop", { tool });
    return data;
  },
  async getCareTags(accountIDs: string[]): Promise<{
    tags?: CareZaloTagItem[];
    notLoggedInAccounts?: string[];
  }> {
    const { data } = await APIClient.post<{
      tags?: CareZaloTagItem[];
      notLoggedInAccounts?: string[];
    }>("/api/tools/careFriends/tags", { accountIDs: accountIDs });
    return data;
  },
  async getCareFriends(accountIDs: string[]): Promise<{ accounts?: CarePickerAccount[] }> {
    const { data } = await APIClient.post<{ accounts?: CarePickerAccount[] }>(
      "/api/tools/careFriends/friends",
      { accountIDs: accountIDs }
    );
    return data;
  },
  async startGrowthTool(
    url: string,
    payload: Record<string, unknown>
  ): Promise<{ jobs?: Record<string, unknown> }> {
    const { data } = await APIClient.post<{ jobs?: Record<string, unknown> }>(url, payload);
    return data;
  },
  async stopGrowthTool(tool: string): Promise<{ jobs?: Record<string, unknown> }> {
    const { data } = await APIClient.post<{ jobs?: Record<string, unknown> }>(
      "/api/tools/friendGrowth/stop",
      { tool }
    );
    return data;
  },
  async clearGrowthProgress(tool: string): Promise<{ jobs?: Record<string, unknown> }> {
    const { data } = await APIClient.post<{ jobs?: Record<string, unknown> }>(
      "/api/tools/friendGrowth/clear",
      { tool }
    );
    return data;
  },
};