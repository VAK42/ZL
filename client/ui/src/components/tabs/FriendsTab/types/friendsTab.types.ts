export interface CareZaloTagItem {
  name: string;
  color: string;
  accounts: string[];
  accountIDs: string[];
  accountCount: number;
  totalAccounts: number;
  friendCount: number;
}
export interface CarePickerFriend {
  uid: string;
  name: string;
  avatar: string;
}
export interface CarePickerAccount {
  accountID: string;
  accountName: string;
  phone: string;
  avatarURL: string;
  friends: CarePickerFriend[];
}