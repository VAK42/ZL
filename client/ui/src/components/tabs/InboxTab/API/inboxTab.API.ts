import { ContactCardPayload, FriendContact, InboxAccount, InboxAIBotConfig, InboxAIBotStatus, InboxConversation, InboxMessage } from "@/types/zalo";
import { APIClient } from "@/API/axios";
export const inboxTabAPI = {
  async getAccounts(): Promise<InboxAccount[]> {
    const { data } = await APIClient.get<{ accounts?: InboxAccount[] }>("/api/inbox/accounts");
    return data.accounts || [];
  },
  async getConversations(accountID: string, sync: boolean, limit = 300): Promise<InboxConversation[]> {
    const { data } = await APIClient.get<{ conversations?: InboxConversation[] }>(
      `/api/inbox/${accountID}/conversations`,
      { params: { sync: sync ? "1" : "0", limit } }
    );
    return data.conversations || [];
  },
  async getMessages(
    accountID: string,
    convID: string,
    sync: boolean,
    limit: number,
    markRead = false
  ): Promise<InboxMessage[]> {
    const { data } = await APIClient.get<{ messages?: InboxMessage[] }>(
      `/api/inbox/${accountID}/conversations/${convID}/messages`,
      { params: { sync: sync ? "1" : "0", limit, markRead: markRead ? "1" : "0" } }
    );
    return data.messages || [];
  },
  async uploadMedia(file: File): Promise<{ file?: { filename: string; path: string; type: "image" | "video" | "file"; previewURL?: string } }> {
    const { data } = await APIClient.post(
      `/api/campaigns/uploadMedia?filename=${encodeURIComponent(file.name)}`,
      file,
      { headers: { "Content-Type": "application/octet-stream" } }
    );
    return data;
  },
  async getAccountContacts(accountID: string): Promise<FriendContact[]> {
    const { data } = await APIClient.get<{ friends?: FriendContact[] }>(
      `/api/accounts/${accountID}/contacts`
    );
    return data.friends || [];
  },
  async getAccountContactsAndGroups(accountID: string): Promise<{
    friends: FriendContact[];
    groups: Array<{ groupID: string; name: string; avatar?: string; totalMembers?: number }>;
  }> {
    const { data } = await APIClient.get<{
      friends?: FriendContact[];
      groups?: Array<{ groupID: string; name: string; avatar?: string; totalMembers?: number }>;
    }>(`/api/accounts/${accountID}/contacts`);
    return {
      friends: data.friends || [],
      groups: data.groups || [],
    };
  },
  async sendMessage(
    accountID: string,
    convID: string,
    payload: {
      text: string;
      convName: string;
      mediaPaths: string[];
      contactCard: ContactCardPayload | null;
      sticker: string | null;
      stickerURL?: string;
      priority: string;
    }
  ): Promise<{ detail?: string; data?: unknown }> {
    const { data } = await APIClient.post<{ detail?: string; data?: unknown }>(
      `/api/inbox/${accountID}/conversations/${convID}/send`,
      payload
    );
    return data;
  },
  async getAIBotConfig(): Promise<InboxAIBotStatus> {
    const { data } = await APIClient.get<InboxAIBotStatus>("/api/inbox/AIBot/config");
    return data;
  },
  async saveAIBotConfig(
    payload: Partial<InboxAIBotConfig> & { geminiAPIKey?: string }
  ): Promise<InboxAIBotStatus> {
    const { data } = await APIClient.post<InboxAIBotStatus>("/api/inbox/AIBot/config", payload);
    return data;
  },
  async clearAIBotKey(): Promise<InboxAIBotStatus> {
    const { data } = await APIClient.delete<InboxAIBotStatus>("/api/inbox/AIBot/APIKey");
    return data;
  },
  async startAIBot(
    payload?: Partial<InboxAIBotConfig> & { geminiAPIKey?: string }
  ): Promise<InboxAIBotStatus> {
    const { data } = await APIClient.post<InboxAIBotStatus>("/api/inbox/AIBot/start", payload || {});
    return data;
  },
  async stopAIBot(): Promise<InboxAIBotStatus> {
    const { data } = await APIClient.post<InboxAIBotStatus>("/api/inbox/AIBot/stop");
    return data;
  },
  async testAIBot(payload: {
    message: string;
    systemPrompt?: string;
    customerName?: string;
    geminiAPIKey?: string;
  }): Promise<{ reply: string; model: string }> {
    const { data } = await APIClient.post<{ reply: string; model: string }>(
      "/api/inbox/AIBot/test",
      payload
    );
    return data;
  },
  async suggestAIReply(payload: {
    accountID: string;
    convID: string;
    convName?: string;
  }): Promise<{ reply: string; model: string }> {
    const { data } = await APIClient.post<{ reply: string; model: string }>(
      "/api/inbox/AIBot/suggest",
      payload
    );
    return data;
  },
  async pauseAIConversation(accountID: string, convID: string): Promise<{ pausedConversations: string[] }> {
    const { data } = await APIClient.post<{ pausedConversations: string[] }>(
      `/api/inbox/AIBot/conversations/${accountID}/${convID}/pause`
    );
    return data;
  },
  async resumeAIConversation(accountID: string, convID: string): Promise<{ pausedConversations: string[] }> {
    const { data } = await APIClient.post<{ pausedConversations: string[] }>(
      `/api/inbox/AIBot/conversations/${accountID}/${convID}/resume`
    );
    return data;
  },
};