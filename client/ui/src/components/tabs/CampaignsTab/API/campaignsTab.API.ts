import { CreateCampaignPayload, CreateCampaignResponse, UploadMediaResponse } from "../types/campaignsTab.types";
import { APIClient } from "@/API/axios";
export const campaignsTabAPI = {
  async testSpintax(template: string): Promise<{ result: string }> {
    const { data } = await APIClient.post<{ result: string }>("/api/tools/spintaxTest", {
      template,
    });
    return data;
  },
  async uploadMedia(file: File): Promise<UploadMediaResponse> {
    const { data } = await APIClient.post<UploadMediaResponse>(
      `/api/campaigns/uploadMedia?filename=${encodeURIComponent(file.name)}`,
      file,
      { headers: { "Content-Type": "application/octet-stream" } }
    );
    return data;
  },
  async createCampaign(payload: CreateCampaignPayload): Promise<CreateCampaignResponse> {
    const { data } = await APIClient.post<CreateCampaignResponse>("/api/campaigns", payload);
    return data;
  },
};