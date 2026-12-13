import { Base64ImageItem, GroupSubTab, LogItem, ScrapedMember, ZaloAccount } from "@/types/zalo";
export interface GroupsTabProps {
  subTab: GroupSubTab;
  accounts: ZaloAccount[];
  onSwitchToTerminal: () => void;
  onAddLog: (item: LogItem) => void;
  onGroupFriendJobChange?: (job: GroupFriendJobResponse | null, stop?: () => void) => void;
  onGroupMessageJobChange?: (job: GroupMessageJobResponse | null, stop?: () => void) => void;
}
export interface ScrapeGroupTabProps {
  accounts: ZaloAccount[];
  onSwitchToTerminal: () => void;
  onAddLog: (item: LogItem) => void;
  onJobChange?: (job: GroupFriendJobResponse | null, stop?: () => void) => void;
}
export interface SendGroupTabProps {
  accounts: ZaloAccount[];
  onSwitchToTerminal: () => void;
  onAddLog: (item: LogItem) => void;
  onJobChange?: (job: GroupMessageJobResponse | null, stop?: () => void) => void;
}
export interface InviteGroupTabProps {
  accounts: ZaloAccount[];
  onSwitchToTerminal: () => void;
}
export interface JoinGroupLinksTabProps {
  accounts: ZaloAccount[];
  onSwitchToTerminal: () => void;
}
export interface ScrapeGroupPayload {
  accountID: string;
  groupName: string;
  scanMode: string;
  headless: boolean;
}
export interface ScrapeGroupResponse {
  status: string;
  members: ScrapedMember[];
}
export interface CareGroupMembersPayload {
  accountID: string;
  groupName: string;
  message: string;
  maxCount: number;
  delayMin: number;
  delayMax: number;
  autoAddFriend: boolean;
  sendMessage: boolean;
}
export interface ListJoinedGroupsPayload {
  accountID: string;
  refresh?: boolean;
}
export interface JoinedGroupItem {
  name: string;
  members: string;
  avatar: string;
}
export interface ListJoinedGroupsResponse {
  status: string;
  groups: string[];
  groupItems?: JoinedGroupItem[];
  count: number;
}
export interface SendGroupAccountItem {
  accountID: string;
  groupNames: string[];
}
export interface SendGroupPayload {
  accountID?: string;
  accountGroups?: SendGroupAccountItem[];
  groupNames?: string[];
  message: string;
  sendMode: string;
  delayMin: number;
  delayMax: number;
  threads?: number | string;
  isHeadless?: boolean;
  headless?: boolean;
  images: Base64ImageItem[];
}
export interface InviteGroupPayload {
  accountID?: string;
  accountIDs?: string[];
  groupName: string;
  accountGroups?: Record<string, string[]>;
  friendsData: string;
  accountFriends?: Record<string, { uid: string; name: string }[]>;
  maxCount: number;
  threads?: number | string;
  isHeadless?: boolean;
}
export interface JoinGroupsLinksPayload {
  accountID?: string;
  accountIDs?: string[];
  linksText: string;
  joinNote: string;
  delayMin: number;
  delayMax: number;
  threads?: number | string;
  isHeadless?: boolean;
}
export interface GroupBatchJobState {
  running: boolean;
  stopping: boolean;
  accountIDs: string[];
  total: number;
  completed: number;
  failed: number;
  skipped: number;
  active: number;
}
export interface GroupActionResponse {
  status: string;
  message?: string;
  jobs?: Record<string, GroupBatchJobState>;
}
export type GroupFriendScanMode = "sidebarOnly" | "auto" | "hiddenDeep";
export interface GroupFriendMember {
  key: string;
  name: string;
  userID?: string;
  groupName: string;
  role?: string;
  source?: string;
  profilePath?: string;
  profileResolved?: boolean;
  friendState?: string;
  isSelf?: boolean;
  previouslyRequested?: boolean;
  canRetry?: boolean;
  retryAfterHistoryID?: string;
  status?: string;
  detail?: string;
  resolutionDetail?: string;
}
export interface GroupFriendMemberRow extends GroupFriendMember {
  accountID: string;
  accountName: string;
  rowKey: string;
}
export interface GroupFriendScanPayload {
  accountID: string;
  groupNames: string[];
  scanMode: GroupFriendScanMode;
  headless: boolean;
}
export interface GroupFriendScanError {
  groupName: string;
  message: string;
}
export interface GroupFriendScanResponse {
  scanID: string;
  members: GroupFriendMember[];
  count: number;
  errors: GroupFriendScanError[];
}
export interface GroupFriendStartPayload {
  accountID: string;
  scanID: string;
  memberKeys: string[];
  message: string;
  maxCount: number;
  hourlyLimit: number;
  dailyLimit: number;
  delayMin: number;
  delayMax: number;
  headless: boolean;
}
export interface GroupFriendQuotaResponse {
  hour: number;
  day: number;
}
export interface GroupFriendJobResponse {
  id: string;
  accountID: string;
  status: string;
  total: number;
  processed: number;
  sent: number;
  skipped: number;
  failed: number;
  unconfirmed: number;
  message: string;
  results: GroupFriendMember[];
  createdAt?: number;
  finishedAt?: number;
  quota?: GroupFriendQuotaResponse;
}
export interface AccountContactsResponse {
  friends: Array<{ userID: string; name: string; avatar?: string }>;
  groups: Array<{
    groupID: string;
    name: string;
    avatar?: string;
    totalMember?: number;
    creatorID?: string;
  }>;
  friendsCount: number;
  groupsCount: number;
  updatedAt?: string | null;
}
export interface GroupMessageStartPayload {
  requestID?: string;
  accountID: string;
  groupNames: string[];
  message: string;
  images: Base64ImageItem[];
  maxCount: number;
  hourlyLimit: number;
  dailyLimit: number;
  delayMin: number;
  delayMax: number;
  headless: boolean;
}
export interface GroupMessageTargetResult {
  groupName: string;
  status: string;
  detail: string;
}
export interface GroupMessageQuotaResponse {
  hour: number;
  day: number;
}
export interface GroupMessageJobResponse {
  id: string;
  accountID: string;
  status: string;
  total: number;
  processed: number;
  sent: number;
  partial: number;
  failed: number;
  unconfirmed: number;
  message: string;
  results: GroupMessageTargetResult[];
  createdAt?: number;
  finishedAt?: number;
  quota?: GroupMessageQuotaResponse;
  imageCount?: number;
}