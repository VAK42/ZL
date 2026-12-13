from client.automation.spintax import personalizeText
from playwright.async_api import Page
import asyncio
import random
import os
class GroupActionsMixin:
  async def sendMessageToGroup(self, page: Page, groupName: str, messageTemplate: str, accountID: str = None, imagePaths: list = None) -> bool:
    try:
      await self.log("info", f"Đang Tìm Kiếm Nhóm: {groupName}...", accountID=accountID)
      opened = await self._openGroupByName(page, groupName, accountID=accountID)
      if not opened:
        return False
      chatInput = page.locator('#richInput, .chat-input, [contenteditable="true"]').first
      if not await chatInput.is_visible(timeout=4000):
        await self.log("warning", f"Nhóm '{groupName}' Đang Khóa Quyền Nhắn Tin (Chỉ Trưởng/Phó Nhóm Được Gửi Tin)", accountID=accountID)
        return False
      validFiles = [p for p in (imagePaths or []) if p and os.path.exists(p)]
      if validFiles:
        try:
          fileInput = page.locator('input[type="file"][accept*="image"], input[type="file"]').first
          if await fileInput.count() > 0:
            await fileInput.set_input_files(validFiles)
            await asyncio.sleep(2.5)
            await page.keyboard.press("Enter")
            await asyncio.sleep(1.5)
            await self.log("info", f"Đã Gửi {len(validFiles)} Hình Ảnh Vào Nhóm '{groupName}'", accountID=accountID)
        except Exception as imgErr:
          await self.log("warning", f"Ko Thể Đính Kèm Ảnh Vào Nhóm '{groupName}': {imgErr}", accountID=accountID)
      if messageTemplate and messageTemplate.strip():
        content = personalizeText(messageTemplate, name=groupName)
        await chatInput.click()
        await page.keyboard.insert_text(content)
        await asyncio.sleep(1)
        await page.keyboard.press("Enter")
      await self.log("success", f"Đã Gửi Tin Nhắn Vào Nhóm '{groupName}' Thành Công!", accountID=accountID)
      return True
    except Exception as e:
      await self.log("error", f"Lỗi Gửi Tin Vào Nhóm '{groupName}': {e}", accountID=accountID)
    return False
  async def inviteFriendsToGroup(
    self,
    page: Page,
    groupName: str,
    friendKeywords: list = None,
    maxCount: int = 20,
    accountID: str = None,
    exactNames: bool = False,
    UIDTargets: list = None,
  ) -> dict:
    invited = 0
    unverifiedUids = []
    try:
      await self.log("info", f"Bắt Đầu Mời Khách Hàng / Bạn Bè Vào Nhóm '{groupName or 'Nhóm Đang Mở'}' (Tối Đa: {maxCount})...", accountID=accountID)
      if groupName:
        opened = await self._openGroupByName(page, groupName, accountID=accountID)
        if not opened:
          return {"invited": 0, "status": "failed"}
      addMemBtn = page.locator(
        '[data-id*="btn_Grp_AddMem"], [title*="Thêm bạn vào nhóm"], [title*="Thêm thành viên"], .fa-AddMember_24_Line'
      ).first
      if not await addMemBtn.is_visible(timeout=3000):
        infoBtn = page.locator('.chat-info-btn, [title*="Thông tin hội thoại"], .right-sidebar-btn').first
        if await infoBtn.is_visible(timeout=2000):
          await infoBtn.click()
          await asyncio.sleep(1.2)
      if await addMemBtn.is_visible(timeout=3000):
        await addMemBtn.click()
        await asyncio.sleep(1.8)
      else:
        await self.log("warning", "Ko Tìm Thấy Nút 'Thêm Thành Viên' Trong Nhóm Này", accountID=accountID)
        return {"invited": 0, "status": "failed"}
      cleanList = [k.strip() for k in (friendKeywords or []) if k and k.strip()]
      modalSearch = page.locator(
        'input[data-id="txt_NewGrp_Search"], .zl-modal input[type="text"], input[placeholder*="Nhập tên, số điện thoại"]'
      ).first
      selectableRowSel = (
        '.zl-modal [data-id="div_AddMem_FrdItem"][aria-disabled="false"], '
        '.zl-modal .create-group_item:not(.i-disabled)'
      )
      selectedNames = set()
      if UIDTargets:
        for target in UIDTargets:
          if invited >= maxCount:
            break
          UID, name = str(target.get("UID") or "").strip(), str(target.get("name") or "").strip()
          if not UID or not name:
            unverifiedUids.append(UID or "Ko Có UID")
            await self.log("warning", "Bỏ Qua Bạn Bè Thiếu UID Hoặc Tên.", accountID=accountID)
            continue
          try:
            if not await modalSearch.is_visible(timeout=3500):
              unverifiedUids.append(UID)
              await self.log("warning", f"Không Tìm Thấy Ô Tìm Kiếm Cho UID {UID}.", accountID=accountID)
              continue
            await modalSearch.click()
            await page.keyboard.press("Control+A")
            await page.keyboard.press("Backspace")
            await modalSearch.press_sequentially(name, delay=30)
            await asyncio.sleep(1.5)
            matched = await page.evaluate("""async ({uid}) => {
              const modal = document.querySelector('.zl-modal');
              if (!modal) return false;
              const rows = Array.from(modal.querySelectorAll('[data-id="div_AddMem_FrdItem"][aria-disabled="false"], .create-group_item:not(.i-disabled)'));
              const matches = rows.filter(row => [row, ...row.querySelectorAll('[data-ava-uid], [data-uid], [data-user-id]')].some(el => ['data-ava-uid','data-uid','data-user-id'].some(attr => el.getAttribute(attr) === uid)));
              if (matches.length !== 1) return false;
              matches[0].click();
              return true;
            }""", {"UID": UID})
            if matched:
              invited += 1
              await self.log("info", f"Đã Chọn Bạn Bè UID {UID}.", accountID=accountID)
            else:
              unverifiedUids.append(UID)
              await self.log("warning", f"Không Xác Minh Được UID {UID} Trong Danh Sách Zalo; Đã Bỏ Qua.", accountID=accountID)
          except Exception as targetError:
            unverifiedUids.append(UID)
            await self.log("warning", f"Không Thể Chọn UID {UID}: {targetError}", accountID=accountID)
      elif cleanList:
        try:
          await modalSearch.wait_for(state="visible", timeout=5000)
        except Exception:
          await self.log("warning", "Ko Thấy Ô Tìm Kiếm Thành Viên Trong Hộp Thoại Thêm Bạn", accountID=accountID)
        for kw in cleanList:
          if invited >= maxCount:
            break
          remaining = maxCount - invited
          try:
            if await modalSearch.is_visible():
              clearIcon = page.locator('.zl-modal .fa-filter-icon-clear').first
              if await clearIcon.is_visible():
                await clearIcon.click()
                await asyncio.sleep(0.15)
              await modalSearch.click()
              await page.keyboard.press("Control+A")
              await page.keyboard.press("Backspace")
              await modalSearch.press_sequentially(kw, delay=30)
              isPhone = not exactNames and kw.lstrip("+").replace(" ", "").isdigit()
              pickedNames = []
              if isPhone:
                clickedName = None
                for _ in range(8):
                  await asyncio.sleep(0.4)
                  clickedName = await page.evaluate(
                    """({ kw, selectedList }) => {
                      const modal = document.querySelector('.zl-modal');
                      if (!modal) return null;
                      const selected = new Set(selectedList);
                      const norm = s => (s || '').replace(/\\s+/g, ' ').trim();
                      const kwLow = norm(kw).toLowerCase();
                      const phoneItems = Array.from(modal.querySelectorAll('.cgp-item[aria-disabled="false"]'));
                      const target = phoneItems.find(el => {
                        const phoneText = norm(el.querySelector('.cgp-phone')?.innerText || '');
                        const fullText = norm(el.innerText);
                        return (!phoneText || phoneText.includes(kwLow) || fullText.includes(kwLow)) && !selected.has(fullText);
                      }) || phoneItems[0] || null;
                      if (!target) return null;
                      const finalName = norm(
                        target.querySelector('.create-group_item__name')?.innerText
                        || target.innerText
                      );
                      if (selected.has(finalName)) return null;
                      target.click();
                      return finalName;
                    }""",
                    {"kw": kw, "selectedList": list(selectedNames)},
                  )
                  if clickedName:
                    pickedNames.append(clickedName)
                    break
              else:
                hasMatch = False
                for _ in range(5):
                  await asyncio.sleep(0.4)
                  hasMatch = await page.evaluate(
                    """({ kw, exact }) => {
                      const modal = document.querySelector('.zl-modal');
                      if (!modal) return false;
                      const norm = s => (s || '').replace(/\\s+/g, ' ').trim();
                      const kwLow = norm(kw).toLowerCase();
                      const items = Array.from(modal.querySelectorAll('[data-id="div_AddMem_FrdItem"][aria-disabled="false"], .create-group_item:not(.i-disabled)'));
                      return items.some(el => {
                        const name = norm(el.querySelector('.create-group_item__name')?.innerText || el.innerText);
                        return name && (exact ? name.toLowerCase() === kwLow : name.toLowerCase().includes(kwLow));
                      });
                    }""",
                    {"kw": kw, "exact": exactNames},
                  )
                  if hasMatch:
                    break
                if hasMatch:
                  pickedNames = await page.evaluate(
                    """async ({ kw, remaining, selectedList, exact }) => {
                      const modal = document.querySelector('.zl-modal');
                      if (!modal) return [];
                      const norm = s => (s || '').replace(/\\s+/g, ' ').trim();
                      const kwLow = norm(kw).toLowerCase();
                      const selected = new Set(selectedList);
                      const picked = [];
                      const sleep = ms => new Promise(r => setTimeout(r, ms));
                      const scroller = Array.from(modal.querySelectorAll('*')).find(el => {
                        const st = getComputedStyle(el);
                        return (st.overflowY === 'scroll' || st.overflowY === 'auto') && el.scrollHeight > el.clientHeight + 10;
                      }) || modal.querySelector('.ReactVirtualized__Grid, .ReactVirtualized__List');
                      let lastTop = -1;
                      for (let step = 0; step < 30 && picked.length < remaining; step++) {
                        const items = Array.from(modal.querySelectorAll('[data-id="div_AddMem_FrdItem"][aria-disabled="false"], .create-group_item:not(.i-disabled)'));
                        for (const el of items) {
                          if (picked.length >= remaining) break;
                          const name = norm(el.querySelector('.create-group_item__name')?.innerText || el.innerText);
                          if (!name || selected.has(name) || !(exact ? name.toLowerCase() === kwLow : name.toLowerCase().includes(kwLow))) continue;
                          el.click();
                          selected.add(name);
                          picked.push(name);
                          await sleep(120);
                        }
                        if (picked.length >= remaining || !scroller) break;
                        if (scroller.scrollTop === lastTop || scroller.scrollTop + scroller.clientHeight >= scroller.scrollHeight - 2) break;
                        lastTop = scroller.scrollTop;
                        scroller.scrollTop += 260;
                        await sleep(220);
                      }
                      return picked;
                    }""",
                    {"kw": kw, "remaining": remaining, "selectedList": list(selectedNames), "exact": exactNames},
                  )
              if pickedNames:
                selectedNames.update(pickedNames)
                invited += len(pickedNames)
                preview = ", ".join(pickedNames[:5]) + ("..." if len(pickedNames) > 5 else "")
                await self.log(
                  "info",
                  f"Đã Chọn {len(pickedNames)} Người Cho Từ Khóa '{kw}' ({preview}). Tổng Đã Chọn: {invited}/{maxCount}.",
                  accountID=accountID,
                )
                await asyncio.sleep(0.4)
              else:
                await self.log("warning", f"Ko Tìm Thấy Người Hợp Lệ/Chưa Vào Nhóm Cho '{kw}'.", accountID=accountID)
          except Exception as kwErr:
            await self.log("warning", f"Lỗi Khi Tìm '{kw}': {kwErr}", accountID=accountID)
      else:
        picked = await page.evaluate(
          """async (maxCount) => {
            const sleep = ms => new Promise(r => setTimeout(r, ms));
            const modal = document.querySelector('.zl-modal');
            if (!modal) return [];
            const scroller = Array.from(modal.querySelectorAll('*')).find(el => {
              const oy = getComputedStyle(el).overflowY;
              return (oy === 'scroll' || oy === 'auto') && el.scrollHeight > el.clientHeight;
            });
            if (scroller) {
              scroller.scrollTop = 0;
              await sleep(200);
            }
            const selected = new Set();
            const pickedNames = [];
            let samePosCount = 0;
            const maxSteps = Math.max(30, maxCount * 2);
            for (let step = 0; step < maxSteps && pickedNames.length < maxCount; step++) {
              const rows = Array.from(modal.querySelectorAll('[data-id="div_AddMem_FrdItem"][aria-disabled="false"], .create-group_item:not(.i-disabled)'));
              for (const row of rows) {
                if (pickedNames.length >= maxCount) break;
                const name = (row.querySelector('.create-group_item__name')?.innerText || row.innerText || '').replace(/\\s+/g, ' ').trim();
                if (!name || selected.has(name)) continue;
                row.click();
                selected.add(name);
                pickedNames.push(name);
                await sleep(100);
              }
              if (pickedNames.length >= maxCount || !scroller) break;
              const prev = scroller.scrollTop;
              scroller.scrollTop += 260;
              await sleep(300);
              if (scroller.scrollTop === prev) {
                samePosCount++;
                if (samePosCount >= 2) break;
              } else {
                samePosCount = 0;
              }
            }
            return pickedNames;
          }""",
          maxCount,
        )
        for name in picked or []:
          selectedNames.add(name)
          invited += 1
        if invited > 0:
          await self.log("info", f"Đã Tự Động Tích Chọn {invited} Bạn Bè Từ Danh Sách Gợi Ý", accountID=accountID)
      confirmBtn = page.locator(
        '.zl-modal [data-id="btn_AddMem_Finish"], '
        '.zl-modal div.z--btn--v2:has-text("Xác nhận"), '
        '.zl-modal button:has-text("Xác nhận"), .zl-modal div.z--btn:has-text("Xác nhận")'
      ).last
      if await confirmBtn.is_visible(timeout=2500) and invited > 0:
        isDisabled = (await confirmBtn.get_attribute("data-disabled")) == "disabled"
        if isDisabled:
          await page.keyboard.press("Escape")
          await self.log("warning", "Nút 'Xác Nhận' Vẫn Đang Bị Khóa (Chưa Chọn Được Thành Viên Hợp Lệ)", accountID=accountID)
          return {"invited": 0, "selected": invited, "status": "failed"}
        else:
          await confirmBtn.click()
          await asyncio.sleep(2)
          stillOpen = await confirmBtn.is_visible(timeout=1000)
          if stillOpen:
            await self.log("warning", f"Đã Bấm Xác Nhận Cho {invited} Người Nhưng Hộp Thoại Chưa Đóng (Có Thể Cần Duyệt Hoặc Bị Giới Hạn)", accountID=accountID)
            await page.keyboard.press("Escape")
            return {"invited": 0, "selected": invited, "status": "unconfirmed"}
          else:
            await self.log("success", f"Đã Gửi Xác Nhận Mời {invited} Người Vào Nhóm '{groupName or 'Nhóm Đang Mở'}'; Cần Kiểm Tra Trạng Thái Thành Viên Trên Zalo.", accountID=accountID)
            return {"invited": invited, "status": "partial" if unverifiedUids else "success", "unverifiedUIDs": unverifiedUids}
      else:
        await page.keyboard.press("Escape")
        await self.log("warning", "Ko Có Người Nào Hợp Lệ Để Xác Nhận Mời Vào Nhóm", accountID=accountID)
        return {"invited": 0, "selected": invited, "status": "failed"}
    except Exception as e:
      await self.log("error", f"Lỗi Khi Mời Bạn Bè Vào Nhóm: {e}", accountID=accountID)
      return {"invited": 0, "selected": invited, "status": "failed"}
  async def sendMessageToGroupsBulk(
    self,
    page: Page,
    groupNames: list,
    messageTemplate: str,
    imagePaths: list = None,
    sendMode: str = "direct",
    delayMin: int = 15,
    delayMax: int = 35,
    accountID: str = None
  ) -> dict:
    cleanGroups = [g.strip() for g in (groupNames or []) if g and g.strip()]
    if sendMode == "shareForward":
      res = await self.sendSharedMessageBulk(
        page=page,
        targetNames=cleanGroups,
        messageTemplate=messageTemplate,
        imagePaths=imagePaths,
        batchSize=45,
        delayMin=delayMin,
        delayMax=delayMax,
        accountID=accountID
      )
      return {"sent": res["sent"], "failed": max(0, len(cleanGroups) - res["sent"]), "total": len(cleanGroups)}
    sentCount = 0
    failedCount = 0
    total = len(cleanGroups)
    await self.log("info", f"Bắt Đầu Gửi Tin Hàng Loạt Vào {total} Nhóm Zalo...", accountID=accountID)
    for idx, gname in enumerate(cleanGroups, start=1):
      OK = await self.sendMessageToGroup(page, gname, messageTemplate, accountID=accountID, imagePaths=imagePaths)
      if OK:
        sentCount += 1
      else:
        failedCount += 1
      if idx < total:
        dLo = max(3, min(delayMin, delayMax))
        dHi = max(5, dLo, delayMax)
        waitS = random.randint(dLo, dHi)
        await self.log("info", f"[{idx}/{total}] Nghỉ {waitS} Giây Trước Khi Gửi Nhóm Tiếp Theo...", accountID=accountID)
        await asyncio.sleep(waitS)
    await self.log(
      "success",
      f"Hoàn Thành Gửi Tin Nhóm Hàng Loạt: Thành Công {sentCount}/{total} Nhóm (Thất Bại/Khóa Chat: {failedCount}).",
      accountID=accountID
    )
    return {"sent": sentCount, "failed": failedCount, "total": total}
  async def _isCloudChatActive(self, page: Page) -> bool:
    headerEl = page.locator(
      '#header-title, .header-title, .chat-title, [data-id="lbl_Chat_Title"], .header-title-inner'
    ).first
    try:
      if await headerEl.is_visible(timeout=800):
        title = " ".join(((await headerEl.inner_text()) or "").split()).lower()
        return "cloud của tôi" in title or "my documents" in title
    except Exception:
      pass
    return False
  async def _ensureCloudChat(self, page: Page, accountID: str = None) -> bool:
    if await self._isCloudChatActive(page):
      return True
    if await self._openGroupByName(page, "My Documents", accountID=accountID):
      if await self._isCloudChatActive(page):
        return True
    return False
  async def joinGroupsByLinks(
    self,
    page: Page,
    groupLinks: list,
    joinNote: str = "",
    delayMin: int = 10,
    delayMax: int = 25,
    accountID: str = None
  ) -> dict:
    joined = 0
    cleanLinks = [lnk.strip() for lnk in (groupLinks or []) if lnk and "zalo.me/g/" in lnk]
    total = len(cleanLinks)
    if total == 0:
      await self.log("warning", "Ko Tìm Thấy Link Nhóm Hợp Lệ (https://zalo.me/g/...)", accountID=accountID)
      return {"joined": 0, "total": 0}
    try:
      await self.log("info", f"Bắt Đầu Tiến Trình Tham Gia {total} Nhóm Zalo Qua Link...", accountID=accountID)
      if not await self._ensureCloudChat(page, accountID=accountID):
        await self.log("error", "Ko Thể Mở 'Cloud Của Tôi' / 'My Documents'. Dừng Để Tránh Gửi Nhầm Nhóm", accountID=accountID)
        return {"joined": 0, "total": total}
      for idx, link in enumerate(cleanLinks, start=1):
        try:
          if not await self._ensureCloudChat(page, accountID=accountID):
            break
          chatInput = page.locator('#richInput, [contenteditable="true"]').first
          if await chatInput.is_visible(timeout=3500):
            await chatInput.click()
            await chatInput.fill("")
            await page.keyboard.insert_text(link)
            await asyncio.sleep(0.8)
            await page.keyboard.press("Enter")
            await asyncio.sleep(2.5)
            groupCode = link.rstrip("/").split("/")[-1]
            if groupCode:
              linkCard = page.locator(f'a.text-is-link[data-content*="{groupCode}"], a[href*="{groupCode}"]').last
              if await linkCard.is_visible(timeout=2500):
                await linkCard.click()
                await asyncio.sleep(2)
            if joinNote and joinNote.strip():
              reasonInp = page.locator('.zl-modal textarea, .zl-modal input[type="text"], textarea[placeholder*="lý do"]').first
              if await reasonInp.is_visible(timeout=1800):
                await reasonInp.fill(personalizeText(joinNote))
                await asyncio.sleep(0.5)
            joinBtn = page.locator(
              '.zl-modal div.z--btn--v2:has([data-translate-inner="STR_JOIN_GROUP_LOBBY"]), '
              '.zl-modal div.z--btn--v2:has-text("Tham gia nhóm"), .zl-modal div.z--btn--v2:has-text("Tham gia"), '
              'button:has-text("Tham gia nhóm"), div.z--btn:has-text("Tham gia nhóm"), button:has-text("Tham gia"), div.z--btn:has-text("Tham gia")'
            ).last
            if await joinBtn.is_visible(timeout=2500):
              await joinBtn.click()
              await asyncio.sleep(1.5)
              joined += 1
              await self.log("success", f"[{idx}/{total}] Đã Gửi Yêu Cầu / Tham Gia Nhóm Thành Công: {link}", accountID=accountID)
            else:
              await self.log("info", f"[{idx}/{total}] Đã Mở Link Nhóm (Có Thể Đã Là Thành Viên): {link}", accountID=accountID)
              joined += 1
            await page.keyboard.press("Escape")
            await asyncio.sleep(0.8)
            if idx < total:
              dLo = max(3, min(delayMin, delayMax))
              dHi = max(5, dLo, delayMax)
              waitS = random.randint(dLo, dHi)
              await self.log("info", f"Nghỉ {waitS}S Trước Khi Tham Gia Link Nhóm Tiếp Theo...", accountID=accountID)
              await asyncio.sleep(waitS)
        except Exception as lErr:
          await self.log("warning", f"Lỗi Khi Tham Gia Link {link}: {lErr}", accountID=accountID)
      await self.log("success", f"Hoàn Tất! Đã Xử Lý Tham Gia {joined}/{total} Link Nhóm Zalo", accountID=accountID)
    except Exception as e:
      await self.log("error", f"Lỗi Tiến Trình Tham Gia Nhóm Bằng Link: {e}", accountID=accountID)
    return {"joined": joined, "total": total}