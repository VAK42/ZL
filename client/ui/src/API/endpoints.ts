export const APIEndpoints = {
  groups: {
    list: "/api/tools/listGroups",
    scrape: "/api/tools/scrapeGroup",
    careMembers: "/api/tools/careGroupMembers",
    send: "/api/tools/sendGroup",
    invite: "/api/tools/inviteToGroup",
    joinLinks: "/api/tools/joinGroupsLinks",
    groupFriendsScan: "/api/tools/groupFriends/scan",
    groupFriendsStart: "/api/tools/groupFriends/start",
    groupFriendsJob: (jobID: string) =>
      `/api/tools/groupFriends/jobs/${encodeURIComponent(jobID)}`,
    groupFriendsStop: (jobID: string) =>
      `/api/tools/groupFriends/jobs/${encodeURIComponent(jobID)}/stop`,
    groupFriendsQuota: (accountID: string) =>
      `/api/tools/groupFriends/quota/${encodeURIComponent(accountID)}`,
    groupMessagesStart: "/api/tools/groupMessages/start",
    groupMessagesJob: (jobID: string) =>
      `/api/tools/groupMessages/jobs/${encodeURIComponent(jobID)}`,
    groupMessagesStop: (jobID: string) =>
      `/api/tools/groupMessages/jobs/${encodeURIComponent(jobID)}/stop`,
    groupMessagesQuota: (accountID: string) =>
      `/api/tools/groupMessages/quota/${encodeURIComponent(accountID)}`,
  },
  accounts: {
    list: "/api/accounts",
    open: (id: string) => `/api/accounts/${id}/open`,
    check: (id: string) => `/api/accounts/${id}/check`,
    delete: (id: string) => `/api/accounts/${id}`,
    contacts: (id: string) => `/api/accounts/${id}/contacts`,
    syncContacts: (id: string) => `/api/accounts/${id}/syncContacts`,
  },
  campaigns: {
    list: "/api/campaigns",
    start: (id: string) => `/api/campaigns/${id}/start`,
    stop: (id: string) => `/api/campaigns/${id}/stop`,
  },
  license: {
    status: "/api/license",
    verify: "/api/license/login",
    logout: "/api/license/logout",
  },
} as const;