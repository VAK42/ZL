from client.automation.spintax import personalizeText
from playwright.async_api import Page
from typing import Callable, Optional
import asyncio
import re
cancelTextRE = re.compile(r'^\s*(Thu hồi lời mời|Thu hồi|Hủy lời mời)\s*$', re.IGNORECASE)
cancelLimitRE = re.compile(
  r'(thu hồi quá số lần|quá số lần cho phép|quá nhiều lần|vượt quá giới hạn|tạm thời bị hạn chế|không thể thu hồi|thao tác quá nhanh|thử lại sau)',
  re.IGNORECASE,
)
suggestLimitRE = re.compile(
  r'(quá nhiều lời mời|quá số lần cho phép|quá nhiều lần|danh sách lời mời.*đầy|vượt quá giới hạn|không thể gửi lời mời|tạm thời bị hạn chế|thao tác quá nhanh|thử lại sau)',
  re.IGNORECASE,
)
async def _detectZaloLimitToast(page: Page, pattern: re.Pattern) -> str:
  try:
    texts = await page.evaluate("""() => {
      const sels = '[role="alert"], .toast, .toast-content, .zl-toast, .z-notification, .zl-mini-notification, .z-noti, [class*="toast"]';
      const out = [];
      for (const el of document.querySelectorAll(sels)) {
        const rect = el.getBoundingClientRect();
        if (!rect || rect.width <= 0 || rect.height <= 0) continue;
        const txt = (el.innerText || '').replace(/\\s+/g, ' ').trim();
        if (txt) out.push(txt);
      }
      return out;
    }""")
    for txt in texts or []:
      if pattern.search(txt):
        return txt[:180]
  except Exception:
    pass
  try:
    warnLoc = page.getByText(pattern).first
    if await warnLoc.count() > 0 and await warnLoc.is_visible():
      txt = re.sub(r'\s+', ' ', (await warnLoc.inner_text() or '')).strip()
      if txt:
        return txt[:180]
  except Exception:
    pass
  return ""
def _emitProgress(onProgress: Optional[Callable[[int, str], None]], count: int, message: str):
  if onProgress is not None:
    try:
      onProgress(count, message)
    except Exception:
      pass
async def _sleepInterruptible(seconds: float, stopEvent: Optional[asyncio.Event]) -> bool:
  if stopEvent is None:
    await asyncio.sleep(seconds)
    return False
  if stopEvent.is_set():
    return True
  try:
    await asyncio.wait_for(stopEvent.wait(), timeout=seconds)
    return True
  except asyncio.TimeoutError:
    return False
class FriendsGrowthMixin:
  async def cancelSentRequests(
    self,
    page: Page,
    maxCount: int = 20,
    delaySec: int = 3,
    accountID: str = None,
    stopEvent: Optional[asyncio.Event] = None,
    onProgress: Optional[Callable[[int, str], None]] = None,
  ) -> int:
    cancelled = 0
    try:
      if stopEvent and stopEvent.is_set():
        return 0
      _emitProgress(onProgress, 0, "Đang Mở Danh Sách Lời Mời Đã Gửi...")
      await self.log("info", f"Bắt Đầu Quét Danh Sách Lời Mời Kết Bạn Đã Gửi (Tối Đa: {maxCount})...", accountID=accountID)
      opened = await self._openFriendRequestsPanel(page, accountID=accountID)
      if not opened or (stopEvent and stopEvent.is_set()):
        if not opened:
          _emitProgress(onProgress, 0, "Ko Mở Được Bảng Lời Mời Kết Bạn")
        return 0
      async def scrollRightPanel(deltaY: int = 650):
        try:
          vp = page.viewport_size or {"width": 1280, "height": 800}
          await page.mouse.move(int(vp["width"] * 0.65), int(vp["height"] * 0.5))
          await page.mouse.wheel(0, deltaY)
        except Exception:
          await page.mouse.wheel(0, deltaY)
      sentHeader = page.getByText(re.compile(r'^\s*Lời mời đã gửi(\s*\(\d+\))?\s*$')).first
      foundSentSection = False
      for attempt in range(4):
        if stopEvent and stopEvent.is_set():
          break
        try:
          if await sentHeader.count() > 0:
            await sentHeader.scroll_into_view_if_needed(timeout=2000)
            if await sentHeader.is_visible():
              foundSentSection = True
              headerTxt = (await sentHeader.inner_text()).strip()
              await self.log("info", f"[Bước 3/4] Đã Thấy Mục '{headerTxt}'.", accountID=accountID)
              try:
                if await page.getByText(cancelTextRE).count() == 0:
                  await sentHeader.click(timeout=1500)
                  await _sleepInterruptible(1.0, stopEvent)
              except Exception:
                pass
              break
        except Exception:
          pass
        await scrollRightPanel(600)
        if await _sleepInterruptible(0.8, stopEvent):
          break
      if stopEvent and stopEvent.is_set():
        await self.log("warning", f"Đã Dừng Thu Hồi Lời Mời Theo Yêu Cầu Người Dùng (Tổng Đã Thu Hồi: {cancelled} Lời Mời)", accountID=accountID)
        return cancelled
      if not foundSentSection:
        await self.log("warning", "[Bước 3/4] Ko Thấy Tiêu Đề 'Lời Mời Đã Gửi' Trên Màn Hình, Vẫn Tiếp Tục Quét Nút Thu Hồi...", accountID=accountID)
      moreBtnPattern = re.compile(r'^\s*Xem thêm\s*$')
      try:
        moreBtns = page.getByText(moreBtnPattern)
        if await moreBtns.count() > 0:
          lastMore = moreBtns.last
          await lastMore.scroll_into_view_if_needed(timeout=2000)
          if await lastMore.is_visible():
            await lastMore.click(timeout=2000)
            await self.log("info", "[Bước 3/4] Đã Bấm 'Xem Thêm' Để Mở Rộng Danh Sách.", accountID=accountID)
            await _sleepInterruptible(1.5, stopEvent)
      except Exception:
        pass
      cancelButtons = page.getByText(cancelTextRE)
      initialCount = await cancelButtons.count()
      await self.log("info", f"[Bước 4/4] Số Nút Thu Hồi Tìm Thấy Ban Đầu: {initialCount}.", accountID=accountID)
      async def _findNextCancelTarget() -> dict:
        return await page.evaluate("""() => {
          document.querySelectorAll('[zpCancel="1"]').forEach(el => el.removeAttribute('zpCancel'));
          document.querySelectorAll('[data-zp-cancel-card="1"]').forEach(el => el.removeAttribute('data-zp-cancel-card'));
          const norm = (s) => (s || '').replace(/\\u00a0/g, ' ').replace(/\\s+/g, ' ').trim();
          const btnLabels = new Set(['thu hồi lời mời', 'thu hồi', 'hủy lời mời']);
          const skipLines = new Set([
            'thu hồi lời mời', 'thu hồi', 'hủy lời mời', 'nhắn tin', 'kết bạn',
            'đồng ý', 'từ chối', 'xem thêm', 'lời mời đã gửi', 'lời mời kết bạn',
            'bạn đã gửi lời mời', 'từ số điện thoại', 'từ nhóm chung', 'từ danh thiếp'
          ]);
          const timeRe = /^\\d+\\s*(giây|phút|giờ|ngày|tuần|tháng|năm)(\\s*trước)?$/i;
          const relRe = /^(vừa xong|hôm qua|hôm nay)$/i;
          const dateRe = /^\\d{1,2}\\/\\d{1,2}(\\/\\d{2,4})?$/;
          const isSkip = (line) => {
            const low = norm(line).toLowerCase();
            return !low || skipLines.has(low) || timeRe.test(low) || relRe.test(low) || dateRe.test(low);
          };
          const visibleButtons = [];
          const seenBtns = new Set();
          for (const el of document.querySelectorAll('button, div, span, a, [role="button"]')) {
            if (el.closest('.zl-modal, .zl-modal__dialog, .modal-dialog, .modal-container, [role="dialog"]')) continue;
            const txt = norm(el.innerText).toLowerCase();
            if (!btnLabels.has(txt)) continue;
            const btnEl = el.closest('button, .z--btn, .z--btn--v2, [role="button"]') || el;
            if (seenBtns.has(btnEl)) continue;
            const rect = btnEl.getBoundingClientRect();
            if (!rect || rect.width < 30 || rect.height < 20 || rect.left < 240) continue;
            seenBtns.add(btnEl);
            visibleButtons.push(btnEl);
          }
          if (visibleButtons.length === 0) {
            return { found: false, name: '', totalBtns: 0 };
          }
          const btnEl = visibleButtons[0];
          let cardEl = null;
          let cur = btnEl.parentElement;
          for (let depth = 0; depth < 8 && cur; depth++, cur = cur.parentElement) {
            let btnInside = 0;
            for (const b of visibleButtons) {
              if (cur.contains(b)) btnInside++;
            }
            if (btnInside > 1) break;
            const rect = cur.getBoundingClientRect();
            if (rect && rect.width >= 160 && rect.height >= 75 && rect.height <= 420) {
              const hasAvatar = Boolean(cur.querySelector('img, .zavatar, [class*="avatar"]'));
              const lines = (cur.innerText || '').split('\\n').map(norm).filter(l => !isSkip(l));
              if (hasAvatar || lines.length > 0) {
                cardEl = cur;
                break;
              }
            }
          }
          let extractedName = '';
          if (cardEl) {
            const nameSels = '[class*="name"] .truncate, .card-info-title, [class*="card-title"], [class*="info-title"], [class*="name"], .truncate[title], span[title], div[title]';
            for (const nel of cardEl.querySelectorAll(nameSels)) {
              if (btnEl.contains(nel)) continue;
              const cand = norm(nel.getAttribute('title') || nel.innerText || '');
              if (cand && cand.length <= 80 && !isSkip(cand)) {
                extractedName = cand;
                break;
              }
            }
            if (!extractedName) {
              const lines = (cardEl.innerText || '').split('\\n').map(norm);
              for (const ln of lines) {
                if (ln && ln.length <= 80 && !isSkip(ln)) {
                  extractedName = ln;
                  break;
                }
              }
            }
          }
          btnEl.setAttribute('zpCancel', '1');
          if (cardEl) cardEl.setAttribute('data-zp-cancel-card', '1');
          return { found: true, name: extractedName, totalBtns: visibleButtons.length };
        }""")
      emptyScrolls = 0
      consecutiveFailures = 0
      stoppedByLimit = False
      stoppedByUnresponsive = False
      maxLoops = max(10, maxCount * 3)
      for _ in range(maxLoops):
        if stopEvent and stopEvent.is_set():
          break
        if cancelled >= maxCount:
          break
        hit = await _findNextCancelTarget()
        if not (hit and hit.get("found")):
          emptyScrolls += 1
          if emptyScrolls > 3:
            break
          try:
            moreBtns = page.getByText(moreBtnPattern)
            if await moreBtns.count() > 0 and await moreBtns.last.is_visible():
              await moreBtns.last.click(timeout=1500)
              if await _sleepInterruptible(1.2, stopEvent):
                break
              continue
          except Exception:
            pass
          await scrollRightPanel(700)
          if await _sleepInterruptible(1.0, stopEvent):
            break
          continue
        emptyScrolls = 0
        beforeCount = int(hit.get("totalBtns") or 0)
        targetName = str(hit.get("name") or "").strip()
        if not targetName or cancelTextRE.match(targetName):
          targetName = ""
        btn = page.locator('[zpCancel="1"]').first
        try:
          await btn.scroll_into_view_if_needed(timeout=2500)
        except Exception:
          pass
        if not await btn.is_visible():
          await scrollRightPanel(600)
          if await _sleepInterruptible(0.8, stopEvent):
            break
          continue
        await btn.click(timeout=3000)
        await asyncio.sleep(0.8)
        try:
          modal = page.locator('.zl-modal, .modal-dialog, [role="dialog"]').last
          if await modal.count() > 0 and await modal.is_visible():
            confirmBtn = modal.getByText(re.compile(r'^\s*(Thu hồi lời mời|Thu hồi|Hủy lời mời|Xác nhận|Đồng ý|Có)\s*$', re.IGNORECASE)).last
            if await confirmBtn.count() > 0 and await confirmBtn.is_visible():
              await confirmBtn.click(timeout=2000)
              await asyncio.sleep(0.6)
        except Exception:
          pass
        revoked = False
        limitMsg = ""
        if not (stopEvent and stopEvent.is_set()):
          for _poll in range(7):
            if stopEvent and stopEvent.is_set():
              break
            limitMsg = await _detectZaloLimitToast(page, cancelLimitRE)
            if limitMsg:
              break
            try:
              state = await page.evaluate("""() => {
                const btn = document.querySelector('[zpCancel="1"]');
                const card = document.querySelector('[data-zp-cancel-card="1"]');
                const btnGone = !btn || btn.getBoundingClientRect().width === 0 || btn.getBoundingClientRect().height === 0;
                const cardGone = card ? (card.getBoundingClientRect().width === 0 || card.getBoundingClientRect().height === 0) : false;
                const norm = (s) => (s || '').replace(/\\u00a0/g, ' ').replace(/\\s+/g, ' ').trim().toLowerCase();
                const btnLabels = new Set(['thu hồi lời mời', 'thu hồi', 'hủy lời mời']);
                const seen = new Set();
                let curCount = 0;
                for (const el of document.querySelectorAll('button, div, span, a, [role="button"]')) {
                  if (el.closest('.zl-modal, .zl-modal__dialog, .modal-dialog, .modal-container, [role="dialog"]')) continue;
                  if (!btnLabels.has(norm(el.innerText))) continue;
                  const b = el.closest('button, .z--btn, .z--btn--v2, [role="button"]') || el;
                  if (seen.has(b)) continue;
                  const r = b.getBoundingClientRect();
                  if (!r || r.width < 30 || r.height < 20 || r.left < 240) continue;
                  seen.add(b);
                  curCount++;
                }
                return { btnGone, cardGone, curCount };
              }""")
              if state and (state.get("btnGone") or state.get("cardGone") or int(state.get("curCount", beforeCount)) < beforeCount):
                revoked = True
                break
            except Exception:
              pass
            if await _sleepInterruptible(0.25, stopEvent):
              break
        if stopEvent and stopEvent.is_set():
          break
        if not limitMsg and not revoked:
          limitMsg = await _detectZaloLimitToast(page, cancelLimitRE)
        if limitMsg:
          stoppedByLimit = True
          _emitProgress(onProgress, cancelled, f"Giới Hạn Zalo: {limitMsg}")
          await self.log(
            "warning",
            f"[Bước 4/4] Phát Hiện Cảnh Báo Giới Hạn Từ Zalo: '{limitMsg}'. Dừng Sớm Sau {cancelled} Lời Mời Để Bảo Vệ Tài Khoản!",
            accountID=accountID,
          )
          break
        if not revoked:
          consecutiveFailures += 1
          if consecutiveFailures >= 2:
            stoppedByUnresponsive = True
            _emitProgress(onProgress, cancelled, "Nút Thu Hồi Ko Phản Hồi (Đã Dừng Tránh Spam)")
            await self.log(
              "warning",
              f"[Bước 4/4] Bấm 'Thu Hồi Lời Mời' Nhưng Thẻ Ko Biến Mất (Zalo Có Thể Đang Chặn Tạm Thời). Dừng Sớm Sau {cancelled} Lời Mời Để Bảo Vệ Tài Khoản!",
              accountID=accountID,
            )
            break
          await self.log("warning", "[Bước 4/4] Bấm 'Thu Hồi Lời Mời' Chưa Thấy Thẻ Biến Mất, Thử Lại 1 Lần...", accountID=accountID)
          if await _sleepInterruptible(1.0, stopEvent):
            break
          continue
        consecutiveFailures = 0
        cancelled += 1
        who = f" Tới '{targetName}'" if targetName else ""
        _emitProgress(onProgress, cancelled, f"Đã Thu Hồi Lời Mời{who}")
        await self.log("info", f"[{cancelled}/{maxCount}] Đã Thu Hồi Lời Mời Kết Bạn{who}.", accountID=accountID)
        if cancelled < maxCount:
          if await _sleepInterruptible(max(1, delaySec), stopEvent):
            break
      if stopEvent and stopEvent.is_set():
        _emitProgress(onProgress, cancelled, f"Đã Dừng ({cancelled}/{maxCount})")
        await self.log("warning", f"Đã Dừng Thu Hồi Lời Mời Theo Yêu Cầu Người Dùng (Tổng Đã Thu Hồi: {cancelled} Lời Mời)", accountID=accountID)
      elif stoppedByLimit:
        await self.log("warning", f"Đã Dừng Thu Hồi Lời Mời Do Giới Hạn Zalo (Tổng Đã Thu Hồi: {cancelled} Lời Mời)", accountID=accountID)
      elif stoppedByUnresponsive:
        await self.log("warning", f"Đã Dừng Thu Hồi Lời Mời Do Ko Thể Thu Hồi / Zalo Chặn (Tổng Đã Thu Hồi: {cancelled} Lời Mời)", accountID=accountID)
      elif cancelled == 0:
        _emitProgress(onProgress, 0, "Ko Có Lời Mời Nào Đang Chờ")
        await self.log("warning", "Hoàn Thành: Đã Thu Hồi 0 Lời Mời (Ko Tìm Thấy Nút 'Thu Hồi Lời Mời' Nào Đang Chờ Trên Zalo Web)", accountID=accountID)
      else:
        _emitProgress(onProgress, cancelled, f"Hoàn Thành ({cancelled} Lời Mời)")
        await self.log("success", f"Hoàn Thành: Đã Thu Hồi Tổng Cộng {cancelled} Lời Mời Kết Bạn", accountID=accountID)
    except Exception as e:
      _emitProgress(onProgress, cancelled, f"Lỗi: {e}")
      await self.log("error", f"Lỗi Khi Thu Hồi Lời Mời: {e}", accountID=accountID)
    return cancelled
  async def addSuggestedFriends(
    self,
    page: Page,
    maxCount: int = 15,
    delaySec: int = 5,
    greetingTemplate: str = "",
    accountID: str = None,
    stopEvent: Optional[asyncio.Event] = None,
    onProgress: Optional[Callable[[int, str], None]] = None,
  ) -> int:
    added = 0
    try:
      if stopEvent and stopEvent.is_set():
        return 0
      _emitProgress(onProgress, 0, "Đang Mở Danh Sách Gợi Ý Kết Bạn...")
      await self.log("info", f"Bắt Đầu Quét Danh Sách 'Gợi Ý Kết Bạn' Từ Zalo (Tối Đa: {maxCount} Người)...", accountID=accountID)
      opened = await self._openFriendRequestsPanel(page, accountID=accountID)
      if not opened or (stopEvent and stopEvent.is_set()):
        if not opened:
          _emitProgress(onProgress, 0, "Ko Mở Được Bảng Lời Mời Kết Bạn")
        return 0
      async def scrollRightPanel(deltaY: int = 650):
        try:
          vp = page.viewport_size or {"width": 1280, "height": 800}
          await page.mouse.move(int(vp["width"] * 0.65), int(vp["height"] * 0.5))
          await page.mouse.wheel(0, deltaY)
        except Exception:
          await page.mouse.wheel(0, deltaY)
      async def checkZaloLimitWarning() -> str:
        return await _detectZaloLimitToast(page, suggestLimitRE)
      suggestHeader = page.getByText(
        re.compile(r'^\s*(Gợi ý kết bạn|Có thể bạn quen)(\s*\(\d+\))?\s*$')
      ).first
      foundSuggestSection = False
      for _ in range(6):
        if stopEvent and stopEvent.is_set():
          break
        try:
          if await suggestHeader.count() > 0:
            await suggestHeader.scroll_into_view_if_needed(timeout=2000)
            if await suggestHeader.is_visible():
              foundSuggestSection = True
              headerTxt = (await suggestHeader.inner_text()).strip()
              await self.log("info", f"[Bước 3/4] Đã Thấy Mục '{headerTxt}'.", accountID=accountID)
              await _sleepInterruptible(0.8, stopEvent)
              break
        except Exception:
          pass
        await scrollRightPanel(650)
        if await _sleepInterruptible(0.8, stopEvent):
          break
      if stopEvent and stopEvent.is_set():
        await self.log("warning", f"Đã Dừng Kết Bạn Gợi Ý Theo Yêu Cầu Người Dùng (Tổng Đã Gửi: {added} Lời Mời)", accountID=accountID)
        return added
      if not foundSuggestSection:
        await self.log(
          "warning",
          "[Bước 3/4] Tài Khoản Này Hiện Ko Hiển Thị Mục 'Gợi Ý Kết Bạn' / 'Có Thể Bạn Quen' Trên Zalo Web. Dừng Để Tránh Bấm Nhầm.",
          accountID=accountID
        )
        return 0
      moreBtnPattern = re.compile(r'^\s*Xem thêm\s*$')
      try:
        moreBtns = page.getByText(moreBtnPattern)
        if await moreBtns.count() > 0:
          lastMore = moreBtns.last
          await lastMore.scroll_into_view_if_needed(timeout=2000)
          if await lastMore.is_visible():
            await lastMore.click(timeout=2000)
            await self.log("info", "[Bước 3/4] Đã Bấm 'Xem Thêm' Để Mở Rộng Danh Sách Gợi Ý.", accountID=accountID)
            await _sleepInterruptible(1.2, stopEvent)
      except Exception:
        pass
      addTextRE = re.compile(r'^\s*Kết bạn\s*$')
      async def findNextSuggestButton():
        headerY = 0
        try:
          if await suggestHeader.count() > 0 and await suggestHeader.is_visible():
            hbox = await suggestHeader.bounding_box()
            if hbox:
              headerY = hbox["y"]
        except Exception:
          pass
        candidates = page.locator('[data-id*="btn_Suggest_Add"]')
        if await candidates.count() == 0:
          candidates = page.getByText(addTextRE)
        total = await candidates.count()
        for idx in range(min(total, 30)):
          cand = candidates.nth(idx)
          try:
            if not await cand.is_visible():
              continue
            box = await cand.bounding_box()
            if not box:
              continue
            if box["x"] < 300 or box["y"] < 80:
              continue
            if headerY > 0 and box["y"] < headerY:
              continue
            return cand
          except Exception:
            continue
        return None
      if await findNextSuggestButton() is None and not (stopEvent and stopEvent.is_set()):
        try:
          await suggestHeader.scroll_into_view_if_needed(timeout=2000)
          await suggestHeader.click(timeout=2000)
          await self.log("info", "[Bước 3/4] Mục Gợi Ý Đang Thu Gọn — Đã Bấm Để Mở Rộng Danh Sách.", accountID=accountID)
          await _sleepInterruptible(1.2, stopEvent)
          await scrollRightPanel(350)
          await _sleepInterruptible(0.6, stopEvent)
        except Exception:
          pass
      emptyScrolls = 0
      stoppedByLimit = False
      maxLoops = max(10, maxCount * 3)
      for _ in range(maxLoops):
        if stopEvent and stopEvent.is_set():
          break
        if added >= maxCount:
          break
        btn = await findNextSuggestButton()
        if btn is None:
          emptyScrolls += 1
          if emptyScrolls > 3:
            break
          try:
            moreBtns = page.getByText(moreBtnPattern)
            if await moreBtns.count() > 0 and await moreBtns.last.is_visible():
              await moreBtns.last.click(timeout=1500)
              if await _sleepInterruptible(1.2, stopEvent):
                break
              continue
          except Exception:
            pass
          await scrollRightPanel(700)
          if await _sleepInterruptible(1.0, stopEvent):
            break
          continue
        emptyScrolls = 0
        try:
          await btn.scroll_into_view_if_needed(timeout=2500)
        except Exception:
          pass
        targetName = "bạn"
        await btn.click(timeout=3000)
        await asyncio.sleep(1.0)
        try:
          modal = page.locator('#FRIEND_PROFILE, .zl-modal__dialog, .zl-modal, .modal-dialog, [role="dialog"]').last
          modalOpened = False
          try:
            await modal.wait_for(state="visible", timeout=2500)
            modalOpened = True
          except Exception:
            modalOpened = False
          if modalOpened:
            try:
              nameEl = modal.locator(
                '.pi-info-layout__mini-info-container .pi-mini-info-section__name .truncate, '
                '.pi-mini-info-section__name .truncate'
              ).first
              try:
                await nameEl.wait_for(state="visible", timeout=1500)
              except Exception:
                pass
              if await nameEl.count() > 0:
                titleName = (await nameEl.get_attribute("title") or "").strip()
                textName = (await nameEl.inner_text() or "").strip()
                modalName = titleName or textName
                if modalName:
                  targetName = modalName
            except Exception:
              pass
            if greetingTemplate and greetingTemplate.strip():
              greeting = personalizeText(greetingTemplate, name=targetName)[:150]
              reqInput = modal.locator('[data-id="txt_AddFrd_Msg"], textarea.friend-profile__addfriend__msg, textarea, input[placeholder*="lời chào"]').first
              if await reqInput.count() > 0 and await reqInput.is_visible():
                await reqInput.fill(greeting)
                await asyncio.sleep(0.5)
            confirmBtn = modal.locator('[data-id="btn_AddFrd_Add"], [data-translate-inner="STR_PROFILE_ADD_FRIEND"]').first
            if await confirmBtn.count() == 0 or not await confirmBtn.is_visible():
              confirmBtn = modal.getByText(re.compile(r'^\s*(Kết bạn|Gửi lời mời)\s*$')).last
            if await confirmBtn.count() > 0 and await confirmBtn.is_visible():
              await confirmBtn.click(timeout=2500)
              await asyncio.sleep(0.8)
        except Exception:
          pass
        limitMsg = await checkZaloLimitWarning()
        if limitMsg:
          stoppedByLimit = True
          _emitProgress(onProgress, added, f"Giới Hạn Zalo: {limitMsg}")
          await self.log(
            "warning",
            f"[Bước 4/4] Phát Hiện Cảnh Báo Giới Hạn Từ Zalo: '{limitMsg}'. Dừng Sớm Sau {added} Lời Mời Để Bảo Vệ Tài Khoản!",
            accountID=accountID
          )
          break
        added += 1
        _emitProgress(onProgress, added, f"Đã Gửi Tới '{targetName}'")
        await self.log("success", f"[{added}/{maxCount}] Đã Gửi Kết Bạn Gợi Ý Tới '{targetName}'!", accountID=accountID)
        if added < maxCount:
          if await _sleepInterruptible(max(2, delaySec), stopEvent):
            break
      if stopEvent and stopEvent.is_set():
        _emitProgress(onProgress, added, f"Đã Dừng ({added}/{maxCount})")
        await self.log("warning", f"Đã Dừng Kết Bạn Gợi Ý Theo Yêu Cầu Người Dùng (Tổng Đã Gửi: {added} Lời Mời)", accountID=accountID)
      elif stoppedByLimit:
        await self.log("warning", f"Đã Dừng Kết Bạn Gợi Ý Do Giới Hạn Zalo (Tổng Đã Gửi: {added} Lời Mời)", accountID=accountID)
      elif added == 0:
        _emitProgress(onProgress, 0, "Ko Tìm Thấy Nút Kết Bạn Khả Dụng")
        await self.log("warning", "Hoàn Thành Kết Bạn Gợi Ý: Đã Gửi 0 Lời Mời (Ko Tìm Thấy Nút 'Kết Bạn' Khả Dụng Trong Mục Gợi Ý)", accountID=accountID)
      else:
        _emitProgress(onProgress, added, f"Hoàn Thành ({added} Lời Mời)")
        await self.log("success", f"Hoàn Thành Kết Bạn Gợi Ý Từ Zalo: Đã Gửi {added} Lời Mời", accountID=accountID)
    except Exception as e:
      _emitProgress(onProgress, added, f"Lỗi: {e}")
      await self.log("error", f"Lỗi Khi Kết Bạn Gợi Ý Zalo: {e}", accountID=accountID)
    return added