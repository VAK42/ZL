"use client";
import { JoinGroupLinksTab } from "./components/JoinGroupLinksTab";
import { InviteGroupTab } from "./components/InviteGroupTab";
import { ScrapeGroupTab } from "./components/ScrapeGroupTab";
import { SendGroupTab } from "./components/SendGroupTab";
import { GroupsTabProps } from "./types/groupTab.types";
import React from "react";
export function GroupsTab({
  subTab,
  accounts,
  onSwitchToTerminal,
  onAddLog,
  onGroupFriendJobChange,
  onGroupMessageJobChange,
}: GroupsTabProps) {
  return (
    <section className="space-y-6">
      <div className={subTab === "scrape" ? "" : "hidden"}>
        <ScrapeGroupTab
          accounts={accounts}
          onSwitchToTerminal={onSwitchToTerminal}
          onAddLog={onAddLog}
          onJobChange={onGroupFriendJobChange}
        />
      </div>
      <div className={subTab === "send" ? "" : "hidden"}>
        <SendGroupTab
          accounts={accounts}
          onSwitchToTerminal={onSwitchToTerminal}
          onAddLog={onAddLog}
          onJobChange={onGroupMessageJobChange}
        />
      </div>
      {subTab === "invite" && (
        <InviteGroupTab
          accounts={accounts}
          onSwitchToTerminal={onSwitchToTerminal}
        />
      )}
      {subTab === "join" && (
        <JoinGroupLinksTab
          accounts={accounts}
          onSwitchToTerminal={onSwitchToTerminal}
        />
      )}
    </section>
  );
}