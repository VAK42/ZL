from client.modules.groupManagement.chatMembers import chatMembers, cleanMemberName, mentionPatterns
from client.modules.groupManagement.friendAutomation import inspectMemberProfile
from client.modules.groupManagement.memberDOM import memberRows, memberDOM
from client.automation.spintax import personalizeText
from playwright.async_api import Page
import asyncio
import random
import re
class GroupScrapeMixin:
  async def collectChatCandidates(self, page, probeMentions=False, accountID=None):
    candidates = {}
    def remember(member):
      name = cleanMemberName(member.get("name", ""))
      if not name or name.casefold() in {"bạn", "tôi", "you", "me", "@all", "báo cho cả nhóm"}:
        return
      key = "uid:" + str(member["userID"]) if member.get("userID") else "name:" + name
      candidates.setdefault(key, {**member, "name": name, "profileResolved": False})
    await chatMembers(page, "reset")
    await asyncio.sleep(0.3)
    quiet = 0
    for _ in range(20):
      before = len(candidates)
      step = await chatMembers(page)
      for member in step.get("members", []):
        remember(member)
      quiet = quiet + 1 if len(candidates) == before else 0
      if quiet >= 2 and step.get("bottom"):
        break
      await asyncio.sleep(0.4)
    if probeMentions:
      editor = page.locator('#richInput, .chat-input, [contenteditable="true"]').first
      if await editor.is_visible():
        draft = await editor.evaluate("el => ['INPUT','TEXTAREA'].includes(el.tagName) ? el.value : el.innerText")
        if draft.strip():
          await self.log("info", "Giữ Nguyên Bản Nháp Hiện Có; Bỏ Qua Dò Gợi Ý Nhắc Tên.", accountID=accountID)
        else:
          try:
            await editor.click(timeout=2000)
            if not await editor.isEditable():
              await self.log("info", "Ô Nhập Zalo Hiện Ko Cho Chỉnh Sửa; Tiếp Tục Dùng Dữ Liệu Lịch Sử Chat.", accountID=accountID)
              return list(candidates.values())
            for prefix in ["a", "b", "c", "d", "h", "k", "l", "m", "n", "p", "q", "t", "v"]:
              if not await editor.isEditable():
                break
              await editor.fill("@" + prefix)
              await asyncio.sleep(0.45)
              for member in await page.evaluate(mentionPatterns):
                remember(member)
          except Exception:
            await self.log("info", "Dừng Dò Gợi Ý Nhắc Tên; Giữ Các Hồ Sơ Đã Đọc Được.", accountID=accountID)
          finally:
            clearEmpty = "el => { if (['INPUT','TEXTAREA'].includes(el.tagName)) el.value=''; else el.textContent=''; el.dispatchEvent(new Event('input',{bubbles:true})); }"
            try:
              await page.keyboard.press("Escape")
              if await editor.isEditable():
                await editor.fill("")
              else:
                await editor.evaluate(clearEmpty)
            except Exception:
              try:
                await editor.evaluate(clearEmpty)
              except Exception:
                pass
    return list(candidates.values())
  async def resolveChatMemberProfiles(self, page, candidates):
    available = {}
    try:
      await self.openGroupMembersPanel(page)
      await memberDOM(page, "reset")
      await asyncio.sleep(0.8)
      quiet = 0
      for _ in range(350):
        step = await memberDOM(page)
        before = len(available)
        for member in step.get("members", []):
          key = member.get("userID") or cleanMemberName(member["name"])
          available[key] = member
        quiet = quiet + 1 if len(available) == before else 0
        if step.get("missing") or (quiet >= 8 and step.get("bottom")):
          break
        await asyncio.sleep(0.65 if len(available) > before else 0.85)
    except Exception:
      pass
    byUID = {m["userID"]: m for m in available.values() if m.get("userID")}
    byName = {}
    for member in available.values():
      byName.setdefault(cleanMemberName(member["name"]), []).append(member)
    resolved = {}
    for candidate in candidates:
      candidate = {**candidate, "name": cleanMemberName(candidate["name"])}
      UID = candidate.get("userID") or ""
      match = byUID.get(UID) if UID else None
      names = byName.get(candidate["name"], [])
      if not UID and len(names) == 1:
        match = names[0]
      if match:
        candidate.update({**match, "source": candidate["source"], "profileResolved": True, "profilePath": "memberList"})
      elif candidate.get("profilePath") == "chat":
        candidate.update(await inspectMemberProfile(page, candidate))
      else:
        candidate.update(profileResolved=False, resolutionDetail="Chưa Đối Chiếu Được Hồ Sơ Từ Gợi Ý Nhắc Tên")
      key = "uid:" + candidate["userID"] if candidate.get("userID") else "name:" + candidate["name"]
      previous = resolved.get(key)
      if not previous or (candidate.get("profileResolved") and not previous.get("profileResolved")):
        resolved[key] = candidate
    return list(resolved.values())
  async def listJoinedGroupsDetailed(self, page: Page, accountID: str = None) -> list:
    groups = []
    seen = set()
    try:
      await self.log("info", "Đang Quét Danh Sách Các Nhóm Zalo Đã Tham Gia...", accountID=accountID)
      if "chat.zalo.me" not in (page.url or ""):
        await page.goto("https://chat.zalo.me/", wait_until="domcontentloaded", timeout=45000)
      try:
        await page.keyboard.press("Escape")
      except Exception:
        pass
      contactTab = page.locator('[data-id="div_Main_TabContacts"], .fa-Contact_28_Line, [title="Danh bạ"]').first
      try:
        await contactTab.wait_for(state="visible", timeout=15000)
      except Exception:
        pass
      if not await contactTab.is_visible():
        raise ValueError("Ko Mở Được Danh Bạ Zalo. Vui Lòng Đăng Nhập Lại Tài Khoản.")
      await contactTab.click()
      groupMenu = page.locator(
        'div.menu-item:has-text("Danh sách nhóm và cộng đồng"), '
        'div.menu-item:has-text("Danh sách nhóm")'
      ).first
      try:
        await groupMenu.wait_for(state="visible", timeout=5000)
      except Exception:
        pass
      if not await groupMenu.is_visible():
        raise ValueError("Ko Mở Được Mục Danh Sách Nhóm & Cộng Đồng Trong Danh Bạ.")
      await groupMenu.click()
      listContainer = page.locator('.contact-tab-v2__list-custom').first
      try:
        await listContainer.wait_for(state="visible", timeout=8000)
      except Exception:
        pass
      if not await listContainer.is_visible():
        raise ValueError("Ko Tìm Thấy Danh Sách Nhóm (.contact-tab-v2__list-custom).")
      await asyncio.sleep(0.35)
      targetCount = 0
      try:
        titleText = await page.locator('.card-list-title').first.inner_text(timeout=1500)
        mCount = re.search(r"\((\d+)\)", titleText or "")
        if mCount:
          targetCount = int(mCount.group(1))
          await self.log("info", f"Tổng Số Nhóm Trên Tài Khoản: {targetCount}", accountID=accountID)
      except Exception:
        pass
      await listContainer.evaluate(
        "el => { const sc = (getComputedStyle(el).overflowY === 'scroll' || getComputedStyle(el).overflowY === 'auto') ? el : (el.parentElement || el); sc.scrollTop = 0; }"
      )
      await asyncio.sleep(0.1)
      samePosCount = 0
      maxSteps = max(100, targetCount + 20)
      for _ in range(maxSteps):
        items = await listContainer.evaluate(
          """el => Array.from(el.querySelectorAll('.contact-item-v2-wrapper')).map(card => {
            const name = (card.querySelector('.detail-info .name')?.innerText || '').replace(/\\s+/g, ' ').trim();
            const members = (card.querySelector('.detail-info .members')?.innerText || '').replace(/\\s+/g, ' ').trim();
            const singleImg = card.querySelector('.zavatar-single img.a-child');
            const avatar = (singleImg && singleImg.src && singleImg.src.startsWith('http')) ? singleImg.src : '';
            return { name, members, avatar };
          }).filter(item => item.name)"""
        )
        for item in items:
          if item["name"] not in seen:
            seen.add(item["name"])
            groups.append(item)
        if targetCount > 0 and len(groups) >= targetCount:
          break
        reachedEnd = await listContainer.evaluate(
          """el => {
            const sc = (getComputedStyle(el).overflowY === 'scroll' || getComputedStyle(el).overflowY === 'auto') ? el : (el.parentElement || el);
            const prev = sc.scrollTop;
            sc.scrollTop += 700;
            return sc.scrollTop === prev;
          }"""
        )
        await asyncio.sleep(0.15)
        if reachedEnd:
          samePosCount += 1
          if samePosCount >= 3:
            break
        else:
          samePosCount = 0
      msgTab = page.locator('[data-id="div_Main_TabMessage"], .fa-Message_28_Line, [title="Tin nhắn"]').first
      if await msgTab.is_visible(timeout=2000):
        await msgTab.click()
        await asyncio.sleep(1)
      await self.log("success", f"Đã Lấy Được {len(groups)} Nhóm Zalo Đang Tham Gia!", accountID=accountID)
    except Exception as e:
      await self.log("error", f"Lỗi Khi Lấy Danh Sách Nhóm: {e}", accountID=accountID)
    return groups
  async def listJoinedGroups(self, page: Page, accountID: str = None) -> list:
    items = await self.listJoinedGroupsDetailed(page, accountID=accountID)
    return [item["name"] for item in items]
  def getLastScrapeError(self, accountID: str, groupName: str) -> str:
    store = getattr(self, "_last_scrape_errors", None)
    if not store:
      return ""
    return store.get((accountID, (groupName or "").strip()), "")
  async def openGroupMembersPanel(self, page: Page, refresh: bool = False):
    rows = page.locator(f':is({memberRows}):visible')
    if not refresh and await rows.count():
      await asyncio.sleep(0.25)
      if await rows.count():
        return
    headerMembers = page.locator(
      '.subtitle__groupmember__content:visible, '
      '[data-id="lbl_Grp_MemCount"]:visible, '
      '.header-subtitle:has-text("thành viên"):visible'
    ).first
    if await headerMembers.count():
      try:
        await headerMembers.click(timeout=5000)
        await rows.first.wait_for(state="visible", timeout=6000)
        await asyncio.sleep(0.8)
        return
      except Exception:
        pass
    sidebarSel = '#chat-info:visible, #chatInfo:visible, .chat-info:visible, .chat-info-v2:visible, [data-id="chat-info-view"]:visible, .right-sidebar:visible, .group-info-drawer:visible'
    sidebar = page.locator(sidebarSel).first
    if not await sidebar.count():
      info = page.locator('[data-id="btn_Grp_Menu"]:visible, .chat-info-btn:visible, [title*="Thông tin hội thoại"]:visible, [title*="Thông tin nhóm"]:visible, [title*="Thông tin cộng đồng"]:visible, i[class*="RightSidebar"]:visible').first
      await info.click(timeout=5000)
      await sidebar.wait_for(state="visible", timeout=4000)
    memberTriggers = [
      sidebar.locator('[data-id*="Mem"], [data-id*="member"]').filter(has_text=re.compile(r'thành viên|xem tất cả', re.I)).first,
      sidebar.locator('.chat-info-general__item').filter(has_text=re.compile(r'\d+\s*thành viên|thành viên', re.I)).first,
      sidebar.getByText(re.compile(r'\d+\s*thành viên|Thành viên\s*\(|Thành viên cộng đồng|Xem danh sách thành viên', re.I)).first,
      sidebar.getByText("Xem tất cả", exact=True).first,
    ]
    clickedTrigger = False
    for trigger in memberTriggers:
      try:
        if await trigger.count() and await trigger.is_visible():
          await trigger.click(timeout=4000)
          clickedTrigger = True
          break
      except Exception:
        continue
    if not clickedTrigger:
      try:
        await rows.first.wait_for(state="visible", timeout=3000)
        await asyncio.sleep(0.8)
        return
      except Exception:
        raise ValueError("Ko Tìm Thấy Nút Mở Danh Sách Thành Viên Trong Thông Tin Nhóm.")
    await rows.first.wait_for(state="visible", timeout=8000)
    await asyncio.sleep(0.8)
  async def _scrollReadMemberDOM(self, page: Page, addMemberFn, countFn=None) -> int:
    expectedCount = 0
    for passIdx, stepRatio in enumerate((0.5, 0.32)):
      if passIdx > 0:
        current = countFn() if countFn else 0
        if not expectedCount or current >= expectedCount:
          break
        await asyncio.sleep(1.0)
      await memberDOM(page, "reset")
      await asyncio.sleep(0.8)
      noNewRounds = 0
      for _ in range(420):
        step = await memberDOM(page, stepRatio=stepRatio)
        if step.get("expectedCount", 0) > expectedCount:
          expectedCount = step["expectedCount"]
        added = 0
        for member in step.get("members", []):
          if addMemberFn(
            member["name"],
            member.get("role", ""),
            userID=member.get("userID", ""),
            isSelf=member.get("isSelf", False),
            friendState=member.get("friendState", "unknown"),
          ):
            added += 1
        if step.get("hasViewMore"):
          try:
            more = page.locator('[zpMemMore="1"]').first
            if await more.is_visible(timeout=1000):
              await more.click(timeout=2000)
              noNewRounds = 0
              await asyncio.sleep(1.0)
              continue
          except Exception:
            pass
        if not step.get("scrollMoved") and step.get("box") and not step.get("missing") and not added and noNewRounds < 3:
          try:
            box = step["box"]
            await page.mouse.move(box["x"], box["y"])
            await page.mouse.wheel(0, 260)
          except Exception:
            pass
        noNewRounds = 0 if added else noNewRounds + 1
        if step.get("missing") or (noNewRounds >= 8 and step.get("bottom")):
          break
        await asyncio.sleep(0.65 if (added or passIdx == 0) else 0.85)
    return expectedCount
  async def scrapeGroupMembers(self, page: Page, groupName: str = None, accountID: str = None, scanMode: str = "auto", strict: bool = False, notifyComplete: bool = True) -> list:
    membersMap = {}
    noiseKeywords = {
      "bạn", "(bạn)", "tôi", "(tôi)", "thành viên", "trưởng nhóm", "phó nhóm", "chủ phòng",
      "quản trị viên", "kết bạn", "đã gửi lời mời", "nhắn tin", "thêm bạn", "rời nhóm",
      "chặn", "xóa", "tìm kiếm", "tìm kiếm thành viên", "tất cả", "xem tất cả", "xem thêm",
      "thông tin hội thoại", "bảng tin nhóm", "ảnh, link, file", "cài đặt nhóm",
      "danh sách thành viên", "thành viên nhóm", "trực tuyến", "offline", "vừa mới truy cập",
      "hoạt động", "hôm nay", "hôm qua", "tin nhắn", "cuộc gọi", "chia sẻ", "sao chép",
      "link tham gia nhóm", "duyệt thành viên", "chuyển quyền", "xóa khỏi nhóm", "mời vào nhóm",
      "chỉ trưởng/phó nhóm", "trưởng nhóm đã ẩn danh sách thành viên"
    }
    isExplicitlyHidden = False
    def _addMember(name: str, role: str = "Thành viên", source: str = "Danh sách Thành viên", userID: str = "", **metadata):
      cleanName = cleanMemberName(name)
      cleanName = re.sub(r'\s*\((?:Bạn|Tôi)\)\s*$', '', cleanName, flags=re.I).strip()
      if not cleanName or cleanName.lower() in noiseKeywords:
        return False
      if source != "Danh sách Thành viên" and not userID and (len(cleanName) < 2 or cleanName.isdigit() or re.match(r'^[A-Z]{1,2}$', cleanName)):
        return False
      key = "uid:" + str(userID) if userID else "name:" + cleanName
      if key not in membersMap:
        membersMap[key] = {"name": cleanName, "role": role, "source": source, "userID": str(userID or ""), **metadata}
        return True
      return False
    if not hasattr(self, "_last_scrape_errors"):
      self._lastScrapeErrors = {}
    errKey = (accountID, (groupName or "").strip())
    self._lastScrapeErrors.pop(errKey, None)
    try:
      await self.log("info", f"Bắt Đầu Trích Xuất Thành Viên Nhóm: '{groupName or 'Nhóm Đang Mở'}' (Chế Độ: {scanMode})...", accountID=accountID)
      if groupName:
        opened = await self._openGroupByName(page, groupName, accountID=accountID, exact=strict)
        if not opened:
          return []
        await asyncio.sleep(1.8)
      if scanMode in ("auto", "sidebarOnly"):
        try:
          await self.openGroupMembersPanel(page, refresh=bool(groupName))
        except Exception as panelExc:
          self._lastScrapeErrors[errKey] = f"Ko Mở Được Danh Sách Thành Viên ({panelExc})"
          await self.log("warning", f"Ko Mở Được Danh Sách Thành Viên Công Khai Của '{groupName or 'Nhóm'}': {panelExc}", accountID=accountID)
          if scanMode == "sidebarOnly":
            raise
          isExplicitlyHidden = True
        if not isExplicitlyHidden:
          expectedTotal = await self._scrollReadMemberDOM(page, _addMember, countFn=lambda: len(membersMap))
          if len(membersMap) == 0:
            await asyncio.sleep(1.0)
            await self.openGroupMembersPanel(page, refresh=True)
            expectedTotal = max(expectedTotal, await self._scrollReadMemberDOM(page, _addMember, countFn=lambda: len(membersMap)))
          if expectedTotal > 0 and len(membersMap) < expectedTotal:
            await self.log("info", f"Nhóm '{groupName or 'Đang Mở'}' Hiển Thị {expectedTotal} Thành Viên, Đọc Được {len(membersMap)} Mục (Có Thể Do Trùng Tên Hiển Thị Ko Có UID Hoặc Tài Khoản Bị Hạn Chế Hiển Thị).", accountID=accountID)
      isHiddenGroup = len(membersMap) <= 2 or isExplicitlyHidden
      if scanMode == "hiddenDeep" or (scanMode == "auto" and isHiddenGroup):
        candidates = await self.collectChatCandidates(page, probeMentions=scanMode == "hiddenDeep", accountID=accountID)
        for candidate in candidates:
          metadata = {k: v for k, v in candidate.items() if k not in {"name", "role", "source", "userID"}}
          _addMember(candidate["name"], candidate.get("role", ""), candidate["source"], candidate.get("userID", ""), **metadata)
        resolved = await self.resolveChatMemberProfiles(page, list(membersMap.values()))
        membersMap = {str(index): member for index, member in enumerate(resolved)}
      members = list(membersMap.values())
      if not members and errKey not in self._lastScrapeErrors:
        self._lastScrapeErrors[errKey] = "Đã Mở Panel Nhưng DOM Ko Trả Về Dòng Thành Viên Nào (Nhóm Ẩn Danh Sách Hoặc Selector Khác)."
      if notifyComplete:
        await self.log("success", f"Hoàn Tất! Đã Trích Xuất Tổng Cộng {len(members)} Thành Viên Nhóm (Đã Lọc Sạch & Loại Bỏ Trùng Lặp).", accountID=accountID)
      else:
        await self.log("info", f"Đã Đọc {len(members)} Thành Viên Nhóm '{groupName or 'Đang Mở'}'; Đang Đối Chiếu Hồ Sơ & Trạng Thái Kết Bạn...", accountID=accountID)
    except Exception as e:
      self._lastScrapeErrors.setdefault(errKey, f"Lỗi Khi Quét Nhóm: {e}")
      await self.log("error", f"Lỗi Trích Xuất Thành Viên Nhóm: {e}", accountID=accountID)
      members = list(membersMap.values())
    return members
  async def careGroupMembers(
    self,
    page: Page,
    groupName: str = None,
    messageTemplate: str = "",
    maxCount: int = 15,
    delayMin: int = 15,
    delayMax: int = 30,
    autoAddFriend: bool = True,
    sendMessage: bool = False,
    accountID: str = None
  ) -> dict:
    processed = 0
    visitedNames = set()
    try:
      await self.log("info", f"Bắt Đầu Chiến Dịch Chăm Sóc / Kết Bạn Thành Viên Nhóm '{groupName or 'Nhóm Đang Mở'}' (Tối Đa: {maxCount} Người)...", accountID=accountID)
      if groupName:
        opened = await self._openGroupByName(page, groupName, accountID=accountID)
        if not opened:
          return {"processed": 0, "status": "failed"}
      infoBtn = page.locator('[data-id="btn_Grp_Menu"], .chat-info-btn, [title*="Thông tin hội thoại"], [title*="Thông tin nhóm"], .right-sidebar-btn').first
      memberTab = page.locator('.chat-info-general__item, div[data-id*="group-members"], div[class*="item"]').filter(has_text=re.compile(r'\d+\s*thành viên|Thành viên\s*\(', re.I)).first
      modalOpen = await page.locator('input[placeholder*="Tìm kiếm thành viên"], .modal-container:has-text("Thành viên"), [role="dialog"]:has-text("Thành viên")').first.is_visible()
      if not modalOpen:
        sidebar = page.locator('#chat-info, .chat-info, [data-id="chat-info-view"], .right-sidebar, [class*="chat-info"]').first
        if not await sidebar.is_visible():
          if await infoBtn.is_visible(timeout=3000):
            await infoBtn.click()
            await asyncio.sleep(1.5)
        seeAll = page.locator('div:has-text("Xem tất cả"), span:has-text("Xem tất cả"), a:has-text("Xem tất cả"), button:has-text("Xem tất cả")').first
        if await seeAll.is_visible(timeout=2000):
          await seeAll.click()
          await asyncio.sleep(1.5)
        else:
          if await memberTab.is_visible(timeout=2000):
            await memberTab.click()
            await asyncio.sleep(1.5)
      for roundIdx in range(25):
        if processed >= maxCount:
          break
        if autoAddFriend and not sendMessage:
          directAddBtns = page.locator('.member-item button:has-text("Kết bạn"), .chat-info-member-item div:has-text("Kết bạn"), [data-id*="member-item"] [title*="Kết bạn"]')
          dCnt = await directAddBtns.count()
          for i in range(dCnt):
            if processed >= maxCount:
              break
            btn = directAddBtns.nth(i)
            if await btn.is_visible():
              await btn.click()
              await asyncio.sleep(1.5)
              if messageTemplate:
                greeting = personalizeText(messageTemplate, name="bạn")
                reqInput = page.locator('textarea, input[placeholder*="lời chào"]').first
                if await reqInput.is_visible(timeout=2000):
                  await reqInput.fill(greeting[:150])
                  await asyncio.sleep(0.5)
              confirmBtn = page.locator('div[data-id="btn_AddFrd_Add"], button:has-text("Kết bạn"), div.z--btn:has-text("Kết bạn")').last
              if await confirmBtn.is_visible(timeout=2000):
                await confirmBtn.click()
              processed += 1
              await self.log("success", f"[{processed}/{maxCount}] Đã Gửi Lời Mời Kết Bạn Thành Viên Trong Nhóm.", accountID=accountID)
              dLo = max(3, min(delayMin, delayMax))
              dHi = max(5, dLo, delayMax)
              waitS = random.randint(dLo, dHi)
              await asyncio.sleep(waitS)
        memberItems = page.locator('.member-item, .chat-info-member-item, [data-id*="member-item"]')
        mCnt = await memberItems.count()
        useChatAvatars = mCnt <= 2
        if useChatAvatars:
          memberItems = page.locator('.chat-message .avatar, .card-sender-avatar, [data-id*="msg"] .rel.avatar')
          mCnt = await memberItems.count()
        for i in range(mCnt):
          if processed >= maxCount:
            break
          try:
            item = memberItems.nth(i)
            if not await item.is_visible():
              continue
            itemText = ""
            if not useChatAvatars:
              itemText = (await item.inner_text()).strip().split("\n")[0].strip()
              if not itemText or itemText in visitedNames or itemText == "Bạn":
                continue
              visitedNames.add(itemText)
            await item.click()
            await asyncio.sleep(1.5)
            profNameEl = page.locator('.pi-mini-info-section__name, .profile-name, .zl-modal h3').first
            targetName = itemText or "bạn"
            if await profNameEl.is_visible(timeout=1500):
              targetName = (await profNameEl.inner_text()).strip() or targetName
            if targetName in visitedNames and useChatAvatars:
              await page.keyboard.press("Escape")
              continue
            visitedNames.add(targetName)
            didAction = False
            if autoAddFriend:
              addBtn = page.locator('[data-translate-inner="STR_FRIEND_REQ_SEND"], [data-translate-inner*="FRIEND"], div:has-text("Gửi kết bạn"), button:has-text("Gửi kết bạn"), div:has-text("Kết bạn"), button:has-text("Kết bạn"), .pi-actions button:has-text("Kết bạn")').first
              if await addBtn.is_visible(timeout=2000):
                await addBtn.click()
                await asyncio.sleep(1.2)
                if messageTemplate:
                  greeting = personalizeText(messageTemplate, name=targetName)
                  reqInput = page.locator('textarea, input[placeholder*="lời chào"]').first
                  if await reqInput.is_visible(timeout=2000):
                    await reqInput.fill(greeting[:150])
                    await asyncio.sleep(0.5)
                confirmBtn = page.locator('div[data-id="btn_AddFrd_Add"], button:has-text("Kết bạn"), div.z--btn:has-text("Kết bạn")').last
                if await confirmBtn.is_visible(timeout=2000):
                  await confirmBtn.click()
                  await asyncio.sleep(1)
                didAction = True
                await self.log("success", f"Đã Gửi Kết Bạn Tới Thành Viên '{targetName}'", accountID=accountID)
            if sendMessage and messageTemplate:
              msgBtn = page.locator('div[data-translate-inner*="Nhắn tin"], button:has-text("Nhắn tin"), .pi-actions button:has-text("Nhắn tin")').first
              if await msgBtn.is_visible(timeout=2000):
                await msgBtn.click()
                await asyncio.sleep(1.5)
                chatInput = page.locator('#richInput, .chat-input, [contenteditable="true"]').first
                if await chatInput.is_visible(timeout=3000):
                  content = personalizeText(messageTemplate, name=targetName)
                  await chatInput.click()
                  await page.keyboard.insert_text(content)
                  await asyncio.sleep(0.8)
                  await page.keyboard.press("Enter")
                  didAction = True
                  await self.log("success", f"Đã Nhắn Tin Riêng Cho Thành Viên '{targetName}'", accountID=accountID)
                if groupName:
                  await self._openGroupByName(page, groupName, accountID=accountID)
                  if await infoBtn.is_visible(timeout=2000):
                    await infoBtn.click()
                    await asyncio.sleep(1)
                  if await memberTab.is_visible(timeout=2000):
                    await memberTab.click()
                    await asyncio.sleep(1.5)
            await page.keyboard.press("Escape")
            await asyncio.sleep(0.5)
            if didAction:
              processed += 1
              if processed < maxCount:
                dLo = max(3, min(delayMin, delayMax))
                dHi = max(5, dLo, delayMax)
                waitS = random.randint(dLo, dHi)
                await self.log("info", f"[{processed}/{maxCount}] Nghỉ {waitS}s Trước Khi Xử Lý Thành Viên Tiếp Theo...", accountID=accountID)
                await asyncio.sleep(waitS)
          except Exception:
            await page.keyboard.press("Escape")
        await page.mouse.wheel(0, -700 if useChatAvatars else 650)
        await asyncio.sleep(1)
      await self.log("success", f"Hoàn Tất Chăm Sóc Thành Viên Nhóm! Đã Xử Lý {processed}/{maxCount} Người.", accountID=accountID)
    except Exception as e:
      await self.log("error", f"Lỗi Chăm Sóc Thành Viên Nhóm: {e}", accountID=accountID)
    return {"processed": processed, "status": "success"}