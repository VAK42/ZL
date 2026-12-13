import { AccountContactsResponse, CareGroupMembersPayload, GroupActionResponse, GroupFriendJobResponse, GroupFriendQuotaResponse, GroupFriendScanPayload, GroupFriendScanResponse, GroupFriendStartPayload, GroupMessageJobResponse, GroupMessageQuotaResponse, GroupMessageStartPayload, InviteGroupPayload, JoinedGroupItem, JoinGroupsLinksPayload, ListJoinedGroupsPayload, ListJoinedGroupsResponse, ScrapeGroupPayload, ScrapeGroupResponse, SendGroupPayload } from "../types/groupTab.types";
import { createMutationFetcher } from "@/API/SWR";
import { APIEndpoints } from "@/API/endpoints";
import useSWRMutation from "swr/mutation";
import { APIClient } from "@/API/axios";
import useSWR from "swr";
export const groupTabAPI = {
  async scrapeGroup(payload: ScrapeGroupPayload): Promise<ScrapeGroupResponse> {
    const { data } = await APIClient.post<ScrapeGroupResponse>(
      APIEndpoints.groups.scrape,
      payload
    );
    return data;
  },
  async careGroupMembers(payload: CareGroupMembersPayload): Promise<GroupActionResponse> {
    const { data } = await APIClient.post<GroupActionResponse>(
      APIEndpoints.groups.careMembers,
      payload
    );
    return data;
  },
  async scanGroupFriends(payload: GroupFriendScanPayload): Promise<GroupFriendScanResponse> {
    const { data } = await APIClient.post<GroupFriendScanResponse>(
      APIEndpoints.groups.groupFriendsScan,
      payload,
      { timeout: 300000 }
    );
    return data;
  },
  async startGroupFriends(payload: GroupFriendStartPayload): Promise<GroupFriendJobResponse> {
    const { data } = await APIClient.post<GroupFriendJobResponse>(
      APIEndpoints.groups.groupFriendsStart,
      payload
    );
    return data;
  },
  async getGroupFriendJob(jobID: string): Promise<GroupFriendJobResponse> {
    const { data } = await APIClient.get<GroupFriendJobResponse>(
      APIEndpoints.groups.groupFriendsJob(jobID)
    );
    return data;
  },
  async stopGroupFriendJob(jobID: string): Promise<GroupFriendJobResponse> {
    const { data } = await APIClient.post<GroupFriendJobResponse>(
      APIEndpoints.groups.groupFriendsStop(jobID),
      {}
    );
    return data;
  },
  async getGroupFriendQuota(accountID: string): Promise<GroupFriendQuotaResponse> {
    const { data } = await APIClient.get<GroupFriendQuotaResponse>(
      APIEndpoints.groups.groupFriendsQuota(accountID)
    );
    return data;
  },
  async getAccountContacts(accountID: string): Promise<AccountContactsResponse> {
    const { data } = await APIClient.get<AccountContactsResponse>(
      APIEndpoints.accounts.contacts(accountID)
    );
    return data;
  },
  async fetchLiveJoinedGroupItems(accountID: string): Promise<JoinedGroupItem[]> {
    const listed = await this.listJoinedGroups({ accountID: accountID });
    const rawItems: JoinedGroupItem[] =
      listed.groupItems && listed.groupItems.length > 0
        ? listed.groupItems.filter((g) => Boolean(g.name))
        : (listed.groups || []).filter(Boolean).map((name) => ({
            name,
            avatar: "",
            members: "",
          }));
    return Array.from(
      rawItems
        .reduce((map, item) => {
          const prev = map.get(item.name);
          if (!prev || (!prev.avatar && item.avatar)) {
            map.set(item.name, item);
          }
          return map;
        }, new Map<string, JoinedGroupItem>())
        .values()
    );
  },
  async fetchJoinedGroupItems(accountID: string): Promise<JoinedGroupItem[]> {
    const listed = await this.listJoinedGroups({
      accountID: accountID,
      refresh: true,
    });
    const items: JoinedGroupItem[] =
      listed.groupItems && listed.groupItems.length > 0
        ? listed.groupItems.filter((g) => Boolean(g.name))
        : (listed.groups || []).filter(Boolean).map((name) => ({
          name,
          avatar: "",
          members: "",
        }));
    return Array.from(
      items
        .reduce((map, item) => {
          const prev = map.get(item.name);
          if (!prev || (!prev.avatar && item.avatar)) {
            map.set(item.name, item);
          }
          return map;
        }, new Map<string, JoinedGroupItem>())
        .values()
    );
  },
  async startGroupMessages(payload: GroupMessageStartPayload): Promise<GroupMessageJobResponse> {
    const { data } = await APIClient.post<GroupMessageJobResponse>(
      APIEndpoints.groups.groupMessagesStart,
      payload
    );
    return data;
  },
  async getGroupMessageJob(jobID: string): Promise<GroupMessageJobResponse> {
    const { data } = await APIClient.get<GroupMessageJobResponse>(
      APIEndpoints.groups.groupMessagesJob(jobID)
    );
    return data;
  },
  async stopGroupMessageJob(jobID: string): Promise<GroupMessageJobResponse> {
    const { data } = await APIClient.post<GroupMessageJobResponse>(
      APIEndpoints.groups.groupMessagesStop(jobID),
      {}
    );
    return data;
  },
  async getGroupMessageQuota(accountID: string): Promise<GroupMessageQuotaResponse> {
    const { data } = await APIClient.get<GroupMessageQuotaResponse>(
      APIEndpoints.groups.groupMessagesQuota(accountID)
    );
    return data;
  },
  async listJoinedGroups(payload: ListJoinedGroupsPayload): Promise<ListJoinedGroupsResponse> {
    const { data } = await APIClient.post<ListJoinedGroupsResponse>(
      APIEndpoints.groups.list,
      payload
    );
    return data;
  },
  async getGroupBatchStatus(): Promise<GroupActionResponse> {
    const { data } = await APIClient.get<GroupActionResponse>("/api/tools/groupBatch/status");
    return data;
  },
  async stopGroupBatch(tool: "invite" | "join" | "forward"): Promise<GroupActionResponse> {
    const { data } = await APIClient.post<GroupActionResponse>("/api/tools/groupBatch/stop", {
      tool,
    });
    return data;
  },
  async sendGroupMessage(payload: SendGroupPayload): Promise<GroupActionResponse> {
    const { data } = await APIClient.post<GroupActionResponse>(
      APIEndpoints.groups.send,
      payload
    );
    return data;
  },
  async inviteFriendsToGroup(payload: InviteGroupPayload): Promise<GroupActionResponse> {
    const { data } = await APIClient.post<GroupActionResponse>(
      APIEndpoints.groups.invite,
      payload
    );
    return data;
  },
  async joinGroupsByLinks(payload: JoinGroupsLinksPayload): Promise<GroupActionResponse> {
    const { data } = await APIClient.post<GroupActionResponse>(
      APIEndpoints.groups.joinLinks,
      payload
    );
    return data;
  },
};
export function useMultiJoinedGroups(accountIDs: string[]) {
  const key = accountIDs.length > 0 ? [...accountIDs].sort().join(",") : "";
  return useSWR<Record<string, JoinedGroupItem[]>>(
    key ? [APIEndpoints.groups.list, "multi", key] : null,
    async () => {
      const results = await Promise.allSettled(
        accountIDs.map(async (accID) => ({
          accID,
          items: await groupTabAPI.fetchJoinedGroupItems(accID),
        }))
      );
      const map: Record<string, JoinedGroupItem[]> = {};
      for (const r of results) {
        if (r.status === "fulfilled") {
          map[r.value.accID] = r.value.items;
        }
      }
      return map;
    },
    {
      revalidateOnFocus: false,
      revalidateOnReconnect: false,
      keepPreviousData: true,
    }
  );
}
export function useInviteFriendsToGroup() {
  return useSWRMutation(
    APIEndpoints.groups.invite,
    createMutationFetcher(groupTabAPI.inviteFriendsToGroup)
  );
}
export function useJoinGroupsByLinks() {
  return useSWRMutation(
    APIEndpoints.groups.joinLinks,
    createMutationFetcher(groupTabAPI.joinGroupsByLinks)
  );
}
export function useGroupFriendQuota(accountID?: string) {
  return useSWR<GroupFriendQuotaResponse>(
    accountID ? [APIEndpoints.groups.groupFriendsQuota(accountID), accountID] : null,
    ([, accID]: [string, string]) => groupTabAPI.getGroupFriendQuota(accID),
    {
      revalidateOnFocus: true,
      revalidateOnReconnect: true,
      refreshInterval: 30000,
      keepPreviousData: true,
    }
  );
}
export function useGroupMessageQuota(accountID?: string) {
  return useSWR<GroupMessageQuotaResponse>(
    accountID ? [APIEndpoints.groups.groupMessagesQuota(accountID), accountID] : null,
    ([, accID]: [string, string]) => groupTabAPI.getGroupMessageQuota(accID),
    {
      revalidateOnFocus: true,
      revalidateOnReconnect: true,
      refreshInterval: 30000,
      keepPreviousData: true,
    }
  );
}