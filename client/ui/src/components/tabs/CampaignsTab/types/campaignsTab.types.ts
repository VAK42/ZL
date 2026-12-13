import { CampaignItem, CampaignSubTab, MediaAttachment, ZaloAccount } from "@/types/zalo";
export interface CampaignsTabProps {
  subTab: CampaignSubTab;
  onSubTabChange: (sub: CampaignSubTab) => void;
  accounts: ZaloAccount[];
  campaigns: CampaignItem[];
  onRefreshCampaigns: () => Promise<void>;
  onStartCampaign: (id: string) => Promise<void>;
  onStopCampaign: (id: string) => Promise<void>;
  onDeleteCampaign: (id: string) => Promise<void>;
  onOpenEditCampaign: (id: string) => void;
  onOpenAppendModal: (id: string) => void;
  onOpenCloneModal: (id: string) => void;
  onOpenTargetsModal: (id: string) => void;
}
export interface CreateCampaignPayload {
  name: string;
  spintaxContent: string;
  phonesData: string;
  delayMin: number;
  delayMax: number;
  dailyLimit: number;
  threads: number;
  autoAddFriend: boolean;
  friendMessage: string;
  autoRename: boolean;
  autoTag: string;
  dataSplitMode: string;
  scheduledAt: string;
  isHeadless: boolean;
  selectedAccounts: string[];
  mediaPaths: string[];
}
export interface CreateCampaignResponse {
  totalTargets: number;
  duplicatesSkipped: number;
}
export interface UploadMediaResponse {
  status?: string;
  files?: MediaAttachment[];
}