export type TabID =
  | "dashboard"
  | "accounts"
  | "inbox"
  | "proxies"
  | "campaigns"
  | "groups"
  | "friends"
  | "warmup"
  | "terminal";
export type CampaignSubTab = "create" | "list";
export type GroupSubTab = "scrape" | "send" | "invite" | "join";
export type FriendSubTab = "care" | "accept" | "suggest" | "cancel" | "bday";
export interface ZaloAccount {
  id: string;
  zaloUID?: string;
  name?: string;
  phone?: string;
  avatarURL?: string;
  proxyID?: string | null;
  proxyHost?: string | null;
  proxyPort?: number | null;
  proxyType?: string | null;
  proxyName?: string | null;
  status: string;
  friendsCount?: number;
  groupsCount?: number;
  sentToday?: number;
}
export interface ProxyAccountRef {
  id: string;
  name: string;
}
export interface ProxyItem {
  id: string;
  name: string;
  host: string;
  port: number;
  username?: string;
  password?: string;
  proxyType?: string;
  status?: string;
  lastIP?: string;
  lastLocation?: string;
  lastLatencyMS?: number;
  lastError?: string;
  lastCheckedAt?: string;
  assignedAccounts?: ProxyAccountRef[];
}
export interface ProxyCheckStatus {
  status: "checking" | "live" | "die";
  latencyMS?: number;
  ip?: string;
  location?: string;
  error?: string;
  checkedAt?: string;
}
export interface CampaignItem {
  id: string;
  name: string;
  campaignType?: string;
  spintaxContent: string;
  selectedAccounts: string;
  delayMin: number;
  delayMax: number;
  dailyLimit: number;
  threads?: number;
  autoAddFriend: number | boolean;
  friendMessage?: string;
  autoRename: number | boolean;
  autoTag?: string;
  imagePath?: string;
  dataSplitMode?: string;
  scheduledAt?: string;
  isHeadless?: number | boolean;
  status: string;
  totalTargets: number;
  sentCount: number;
  strangerBlockedCount?: number;
  noZaloCount?: number;
  failedCount?: number;
}
export interface CampaignTarget {
  id: string;
  campaignID: string;
  targetPhone: string;
  targetName?: string;
  status: string;
  resultMessage?: string;
}
export interface MediaAttachment {
  filename: string;
  path: string;
  type: "image" | "video" | "file" | string;
  sizeMB?: number;
  sizeBytes?: number;
  previewURL?: string;
}
export interface Base64ImageItem {
  filename: string;
  base64: string;
}
export interface LicenseInfo {
  isValid: boolean;
  revokedReason?: string;
  HWID: string;
  deviceName?: string;
  maxZaloAccounts: number;
  expireDate?: string | null;
  serverURL?: string;
  session?: {
    email?: string;
    fullName?: string;
    serverURL?: string;
  };
  notices?: LicenseNotice[];
}
export interface LicenseNotice {
  id: string;
  title: string;
  message: string;
  level?: "info" | "warning" | "success" | string;
}
export interface UpdateInfo {
  hasUpdate: boolean;
  installedVersion?: string;
  latestVersion?: string;
  downloadURL?: string;
  SHA256?: string;
  changelog?: string;
  isMandatory?: boolean;
  error?: string;
}
export interface LogItem {
  timestamp: string;
  level: string;
  message: string;
  accountID?: string;
  campaignID?: string;
  event?: string;
  convID?: string;
  convName?: string;
  isGroup?: number | boolean;
  isMuted?: number | boolean;
  msg?: InboxMessage;
  data?: InboxMessage;
}
export interface FriendContact {
  userID: string;
  name: string;
  avatar?: string;
}
export interface GroupContact {
  groupID: string;
  name: string;
  avatar?: string;
  totalMember?: number;
}
export interface InboxAccount {
  id: string;
  name?: string;
  phone?: string;
  avatarURL?: string;
  status: string;
  unreadCount?: number;
}
export interface InboxConversation {
  accountID?: string;
  convID: string;
  name?: string;
  avatar?: string;
  isGroup?: number | boolean;
  isMuted?: number | boolean;
  unread?: number;
  totalMsg?: number;
  lastMsg?: string;
  lastTime?: number;
}
export interface InboxMessage {
  msgID: string;
  convID?: string;
  senderName?: string;
  isMe: number;
  message: string;
  timestamp?: number;
}
export interface ContactCardPayload {
  userID?: string;
  name: string;
  phone?: string;
  avatar?: string;
}
export interface InboxAIBotConfig {
  accountIDs: string[];
  systemPrompt: string;
  pollInterval: number;
  replyDelayMin: number;
  replyDelayMax: number;
  skipGroups: boolean;
  autoPauseOnManualReply: boolean;
  maxHistoryMessages: number;
}
export interface InboxAIBotStatus {
  running: boolean;
  hasAPIKey: boolean;
  maskedKey: string;
  config: InboxAIBotConfig;
  pausedConversations: string[];
  stats: {
    repliedCount: number;
    lastReplyAt: string;
    lastModel: string;
    lastError: string;
  };
}
export interface ScrapedMember {
  key?: string;
  name: string;
  userID?: string;
  groupName?: string;
  role?: string;
  source?: string;
  profilePath?: string;
  profileResolved?: boolean;
  friendState?: string;
  isSelf?: boolean;
  previouslyRequested?: boolean;
  canRetry?: boolean;
  status?: string;
  detail?: string;
  resolutionDetail?: string;
}