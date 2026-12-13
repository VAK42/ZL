import { mutate } from "swr";
import { APIClient } from "./axios";
import { APIEndpoints } from "./endpoints";
export async function SWRFetcher<T = unknown>(url: string): Promise<T> {
  const { data } = await APIClient.get<T>(url);
  return data;
}
export function createMutationFetcher<TData, TArg>(
  fn: (arg: TArg) => Promise<TData>
) {
  return async (_key: string, { arg }: { arg: TArg }): Promise<TData> => fn(arg);
}
export function invalidateJoinedGroups(accountID?: string) {
  return mutate(
    (key) => {
      if (!Array.isArray(key) || key[0] !== APIEndpoints.groups.list) return false;
      if (!accountID) return true;
      if (key[1] === "multi" && typeof key[2] === "string") {
        return key[2].split(",").includes(accountID);
      }
      return key[1] === accountID;
    },
    undefined,
    { revalidate: true }
  );
}
export function invalidateGroupQuotas(accountID?: string) {
  return mutate(
    (key) => {
      if (!Array.isArray(key) || typeof key[0] !== "string") return false;
      const isQuota =
        key[0].includes("/api/tools/groupFriends/quota/") ||
        key[0].includes("/api/tools/groupMessages/quota/");
      if (!isQuota) return false;
      return !accountID || key[1] === accountID;
    },
    undefined,
    { revalidate: true }
  );
}