from client.modules.groupManagement.actionsEngine import GroupActionsMixin
from client.modules.groupManagement.scrapeEngine import GroupScrapeMixin
from client.modules.friendCare.growthEngine import FriendsGrowthMixin
from client.modules.friendCare.careEngine import FriendsCareMixin
from client.modules.warmupChatbot.warmupEngine import WarmupMixin
from client.automation.browserManager import AccountLoggedOutError, browserManager
from client.automation.spintax import personalizeText
from client.core.database import localDBSession
from client.core.license import licenseManager
from playwright.async_api import Page
import datetime
import asyncio
import random
import json
import os
def resolveCampaignWorkerCount(rawThreads, accountCount: int) -> int:
  if accountCount <= 0:
    return 0
  if rawThreads is None:
    threadsConfig = 1
  else:
    try:
      threadsConfig = int(rawThreads)
    except (TypeError, ValueError):
      threadsConfig = 1
  if threadsConfig <= 0:
    return accountCount
  return max(1, min(threadsConfig, accountCount))
import re
class ZaloEngine(
  GroupScrapeMixin,
  GroupActionsMixin,
  FriendsCareMixin,
  FriendsGrowthMixin,
  WarmupMixin,
):
  def __init__(self, logCallback=None):
    self.logCallback = logCallback or self._defaultLog
    self.isRunning = False
    self.isPaused = False
    self.autoReplyRunning = False
    self.warmupRunning = False
    self._mainLoop = None
    self.activeCampaignAccounts = []
  def _defaultLog(self, level: str, message: str, accountID: str = None, campaignID: str = None):
    now = datetime.datetime.now().strftime("%H:%M:%S")
    prefix = f"[{now}]"
    if accountID:
      prefix += f" [Tài Khoản {accountID[:6]}]"
    try:
      print(f"{prefix} {message}")
    except Exception:
      pass
  async def log(self, level: str, message: str, accountID: str = None, campaignID: str = None, event: str = None):
    self._defaultLog(level, message, accountID, campaignID)
    if self.logCallback:
      try:
        payload = {
          "timestamp": datetime.datetime.now().strftime("%H:%M:%S"),
          "level": level,
          "message": message,
          "accountID": accountID,
          "campaignID": campaignID
        }
        if event:
          payload["event"] = event
        await self.logCallback(payload)
      except Exception:
        pass
  async def _assignZaloTag(self, page: Page, tagName: str, accountID: str = None) -> bool:
    tname = (tagName or "").strip()
    if not tname:
      return False
    try:
      tagBtn = page.locator(
        '[title*="Thẻ phân loại"], [data-id*="tag"], i.fa-Tag_24_Line, i.fa-tag, div:has-text("Thẻ phân loại")'
      ).first
      if await tagBtn.is_visible(timeout=2000):
        await tagBtn.click()
        await asyncio.sleep(0.8)
        tagItem = page.locator(
          f'.zmenu-item:has-text("{tname}"), [class*="tag-item"]:has-text("{tname}"), div[role="menuitem"]:has-text("{tname}"), span:has-text("{tname}")'
        ).first
        if await tagItem.is_visible(timeout=2000):
          await tagItem.click()
          await asyncio.sleep(0.5)
          await page.keyboard.press("Escape")
          await self.log("info", f"Đã Gắn Thẻ Phân Loại Zalo: '{tname}'", accountID=accountID)
          return True
        await page.keyboard.press("Escape")
    except Exception as e:
      await self.log("warning", f"Ko Thể Gắn Thẻ Phân Loại '{tname}': {e}", accountID=accountID)
    return False
  async def _waitForZaloReady(self, page: Page, timeout: int = 25, accountID: str = None) -> bool:
    notLoggedHits = 0
    for _ in range(timeout):
      try:
        if page.is_closed():
          return False
        ready = await page.evaluate("""
          () => {
            const search = document.querySelector('#contact-search-input')
              || document.querySelector('input[placeholder*="Tìm kiếm"]')
                || document.querySelector('[data-id="txt_Main_Search"]')
                  || document.querySelector('input[type="search"]')
                  || document.querySelector('.search-box input');
            const msgTab = document.querySelector('[data-id="div_Main_TabMessage"]')
              || document.querySelector('.fa-Message_28_Line')
                || document.querySelector('#main-tab');
            const convList = document.querySelector('.conv-item, [data-id*="conv"]');
            return !!(search || (msgTab && convList));
          }
        """)
        if ready:
          if accountID:
            try:
              await browserManager.saveStorageState(accountID)
            except Exception:
              pass
          return True
        if await self._isPageLoggedOut(page):
          notLoggedHits += 1
          if notLoggedHits >= 4:
            if accountID:
              await browserManager.handleAccountLoggedOut(accountID, closeBrowser=False)
            return False
        else:
          notLoggedHits = 0
      except Exception:
        pass
      await asyncio.sleep(1)
    return False
  @staticmethod
  def _normPhone(raw: str) -> str:
    digits = re.sub(r"[\s.\-()]+", "", (raw or "").strip())
    if digits.startswith("+84"):
      digits = "0" + digits[3:]
    elif digits.startswith("84") and len(digits) == 11:
      digits = "0" + digits[2:]
    return digits
  async def _isPageLoggedOut(self, page: Page) -> bool:
    if not page or page.is_closed():
      return False
    try:
      st = await asyncio.wait_for(page.evaluate(browserManager._pageStatusProbeJS), timeout=4.0)
      return st == "notLoggedIn"
    except Exception:
      return False
  async def sendMessageToPhone(
    self,
    page: Page,
    phone: str,
    messageTemplate: str,
    targetName: str = "",
    autoAddFriend: bool = True,
    friendMessage: str = "",
    autoRename: bool = True,
    autoTag: str = "",
    imagePath: str = "",
    accountID: str = None
  ) -> dict:
    try:
      if accountID:
        senderPhone = ""
        try:
          with localDBSession() as c:
            c.execute("SELECT phone FROM accounts WHERE id = ?", (accountID,))
            accRow = c.fetchone()
            if accRow and accRow["phone"]:
              senderPhone = accRow["phone"]
        except Exception:
          senderPhone = ""
        normTarget = self._normPhone(phone)
        normSender = self._normPhone(senderPhone)
        if normTarget and normSender and normTarget == normSender:
          await self.log("warning", f"Bỏ Qua SĐT {phone}: Trùng Với SĐT Của Chính Tài Khoản Đang Gửi!", accountID=accountID)
          return {"status": "failed", "message": "Trùng SĐT Tài Khoản Gửi (Ko Thể Tự Gửi Cho Chính Mình)", "realZaloName": ""}
      await self.log("info", f"Bắt Đầu Tìm Kiếm SĐT: {phone}...", accountID=accountID)
      if await self._isPageLoggedOut(page):
        await self.log("warning", "Tài Khoản Zalo Này Đã Bị Đăng Xuất (Phiên Hết Hạn / Hiện Mã QR)!", accountID=accountID)
        return {"status": "accountNotLoggedIn", "message": "Tài Khoản Đã Bị Đăng Xuất Zalo Web"}
      searchInput = page.locator('#contact-search-input, input[placeholder*="Tìm kiếm"], [data-id="txt_Main_Search"], input[type="search"], .search-box input').first
      try:
        await searchInput.wait_for(state="visible", timeout=20000)
      except Exception:
        pass
      if not await searchInput.is_visible():
        if await self._isPageLoggedOut(page):
          await self.log("warning", "Tài Khoản Zalo Này Chưa Đăng Nhập (Đang Hiện Mã QR)!", accountID=accountID)
          return {"status": "accountNotLoggedIn", "message": "Tài Khoản Chưa Đăng Nhập Zalo Web"}
        else:
          await self.log("warning", "Zalo Web Nạp Chậm Hoặc Ko Tìm Thấy Thanh Tìm Kiếm!", accountID=accountID)
          return {"status": "timeout", "message": "Zalo Web Tải Chậm"}
      if await self._isPageLoggedOut(page):
        await self.log("warning", "Tài Khoản Zalo Này Đã Bị Đăng Xuất!", accountID=accountID)
        return {"status": "accountNotLoggedIn", "message": "Tài Khoản Đã Bị Đăng Xuất Zalo Web"}
      try:
        await searchInput.click(timeout=5000)
      except Exception:
        if await self._isPageLoggedOut(page):
          await self.log("warning", "Tài Khoản Zalo Này Đã Bị Đăng Xuất (Có Modal Hết Phiên Che Màn Hình)!", accountID=accountID)
          return {"status": "accountNotLoggedIn", "message": "Tài Khoản Đã Bị Đăng Xuất Zalo Web"}
        try:
          await page.keyboard.press("Escape")
        except Exception:
          pass
        await asyncio.sleep(0.4)
        await searchInput.click(timeout=5000)
      await searchInput.fill("")
      await page.keyboard.type(phone, delay=random.randint(45, 85))
      await page.keyboard.press("Enter")
      await asyncio.sleep(2.2)
      searchCheck = await page.evaluate("""
        () => {
          const text = document.body.innerText || "";
          if (
            text.includes("tìm kiếm quá nhiều lần") ||
            text.includes("thao tác quá nhanh") ||
            text.includes("vui lòng thử lại sau") ||
            text.includes("bị giới hạn tìm kiếm")
          ) {
            return "rateLimited";
          }
          if (
            text.includes("Không tìm thấy kết quả") ||
            text.includes("Số điện thoại chưa đăng ký") ||
            text.includes("chặn tìm kiếm") ||
            text.includes("chưa kích hoạt")
          ) {
            return "noZalo";
          }
          return "OK";
        }
      """)
      if searchCheck == "rateLimited":
        await self.log("warning", f"Tài Khoản {accountID[:6] if accountID else ''} Bị Zalo Giới Hạn Tìm Kiếm SĐT Tạm Thời! Tự Động Chuyển Sang Tài Khoản Khác...", accountID=accountID)
        return {"status": "accountRateLimited", "message": "Tài Khoản Bị Giới Hạn Lượt Tìm Kiếm SĐT"}
      if searchCheck == "noZalo":
        await self.log("warning", f"SĐT {phone} Ko Có Zalo Hoặc Chặn Tìm Kiếm", accountID=accountID)
        return {"status": "noZalo", "message": "SĐT Ko Tồn Tại Hoặc Chặn Tìm Kiếm", "realZaloName": ""}
      matchRes = await page.evaluate('''(targetPhone) => {
        document.querySelectorAll('[data-zp-phone-match]').forEach(el => el.removeAttribute('data-zp-phone-match'));
        const isVisible = (el) => {
          if (!el) return false;
          const r = el.getBoundingClientRect();
          if (r.width <= 0 || r.height <= 0) return false;
          const s = window.getComputedStyle(el);
          return s.display !== 'none' && s.visibility !== 'hidden' && s.opacity !== '0';
        };
        const norm = (s) => (s || '').replace(/[\\u200b-\\u200d\\ufeff\\u00a0]/g, ' ').normalize('NFC').replace(/\\s+/g, ' ').trim();
        const digits = String(targetPhone || '').replace(/\\D/g, '');
        const tail9 = digits.length >= 9 ? digits.slice(-9) : digits;
        const containerSel = '#searchResultList, [data-id="div_Search_Result"], [class*="search-result"], [class*="global-search"], #global-search-result, .global-search-result-list';
        const roots = Array.from(document.querySelectorAll(containerSel)).filter(el => isVisible(el) && !el.closest('#conversationList'));
        const rowSel = '.search-result-item, .search-item, .conv-item, .friend-item, [data-id*="SearchResult"], [data-id*="FriendItem"], [data-id*="conv"]';
        const titleSel = '.conv-item-title__name .truncate, .conv-item-title__name, .search-result-item-title, .detail-info .name, .item-title-name, .friend-item__name, .conv-item-title, .title, div.truncate, .truncate';
        const usingSearchRoots = roots.length > 0;
        let rawRows = usingSearchRoots
          ? roots.flatMap(root => Array.from(root.querySelectorAll(rowSel))).filter(isVisible)
          : Array.from(document.querySelectorAll(rowSel)).filter(el => {
              if (!isVisible(el)) return false;
              const r = el.getBoundingClientRect();
              return r.left < 500 && r.width > 40;
            });
        rawRows = rawRows.filter((el, idx, arr) => arr.indexOf(el) === idx && !arr.some(other => other !== el && other.contains(el)));
        if (!rawRows.length) return { found: false, name: "" };
        let bestEl = null;
        let bestScore = -1;
        let bestName = "";
        const getSectionHeading = (row) => {
          let cur = row;
          for (let depth = 0; depth < 6 && cur && cur !== document.body; depth++) {
            let prev = cur.previousElementSibling;
            while (prev) {
              if (!prev.matches(rowSel) && !prev.querySelector(rowSel)) {
                const txt = norm(prev.innerText || '').toLowerCase();
                if (txt && txt.length <= 80) return txt;
              }
              prev = prev.previousElementSibling;
            }
            cur = cur.parentElement;
          }
          return '';
        };
        for (const row of rawRows) {
          const did = String(row.getAttribute('data-id') || '').toLowerCase();
          if (did.includes('grp') || row.querySelector('[data-id*="Grp"], .group-avatar, .zavatar--group, .community-icon')) continue;
          const rowTextRaw = norm(row.innerText || '');
          const rowText = rowTextRaw.toLowerCase();
          if (!rowText || rowText.includes('thành viên') || rowText.includes('nhóm chung') || rowText.includes('cloud của tôi') || rowText.includes('my documents')) continue;
          const sec = getSectionHeading(row);
          if (sec && (sec.includes('nhóm') || sec.includes('tin nhắn') || sec.includes('khám phá'))) continue;
          const rowDigits = rowTextRaw.replace(/\\D/g, '');
          const hasPhone = Boolean((digits && rowDigits.includes(digits)) || (tail9 && tail9.length >= 7 && rowDigits.includes(tail9)));
          const isFriendSec = Boolean(sec && (sec.includes('tìm bạn qua số điện thoại') || sec.includes('số điện thoại') || sec.includes('liên hệ') || sec.includes('bạn bè')));
          if (!usingSearchRoots && !hasPhone && !isFriendSec) continue;
          let score = 1;
          if (hasPhone && isFriendSec) score = 100;
          else if (hasPhone) score = 80;
          else if (isFriendSec) score = 50;
          const titleEl = row.querySelector(titleSel);
          const candName = norm(titleEl ? (titleEl.getAttribute('title') || titleEl.innerText) : '') || rowTextRaw.split('\\n')[0] || '';
          if (score > bestScore) {
            bestScore = score;
            bestEl = row;
            bestName = candName;
          }
        }
        if (!bestEl) return { found: false, name: "" };
        bestEl.setAttribute('data-zp-phone-match', '1');
        return { found: true, name: bestName };
      }''', phone)
      searchName = (matchRes or {}).get("name", "") if isinstance(matchRes, dict) else ""
      firstContact = page.locator('[data-zp-phone-match="1"]').first
      if (matchRes or {}).get("found") and await firstContact.is_visible(timeout=3000):
        await firstContact.click()
        await page.evaluate("() => document.querySelectorAll('[data-zp-phone-match]').forEach(el => el.removeAttribute('data-zp-phone-match'))")
        await asyncio.sleep(1.5)
      else:
        await page.evaluate("() => document.querySelectorAll('[data-zp-phone-match]').forEach(el => el.removeAttribute('data-zp-phone-match'))")
        try:
          await page.keyboard.press("Escape")
        except Exception:
          pass
        await self.log("warning", f"Ko Tìm Thấy Tài Khoản Cá Nhân Khớp SĐT {phone}", accountID=accountID)
        return {"status": "noZalo", "message": "Ko Tìm Thấy Tài Khoản Cá Nhân Khớp SĐT", "realZaloName": ""}
      headerZaloName = await page.evaluate('''() => {
        const h = document.querySelector('#header-title, .header-title, .chat-title, [data-id="lbl_Chat_Title"], .header-title-inner');
        return h ? (h.innerText || '').trim() : '';
      }''')
      isGroupOrCloud = await page.evaluate('''(hName) => {
        const lowName = (hName || '').trim().toLowerCase();
        if (lowName === 'cloud của tôi' || lowName === 'my documents') return true;
        const header = document.querySelector('#header, .chat-box-header, #chatView .header-info');
        if (!header) return false;
        if (header.querySelector('[data-id*="GroupMember"], [data-id*="Grp"], [data-translate-inner*="MEMBER"], .header-subtitle .fa-user-o')) {
          return true;
        }
        const hText = (header.innerText || '').toLowerCase();
        return /\\b\\d+\\s*(thành viên|members?)\\b/i.test(hText);
      }''', headerZaloName)
      if isGroupOrCloud:
        await self.log("warning", f"Phát Hiện Mở Nhầm Nhóm/Cloud ('{headerZaloName}') Khi Tìm SĐT {phone} — Hủy Gửi!", accountID=accountID)
        return {"status": "failed", "message": f"Nhận Diện Nhầm Nhóm/Cloud ({headerZaloName}), Đã Hủy Gửi", "realZaloName": ""}
      realZaloName = headerZaloName if (headerZaloName and headerZaloName != "Tìm kiếm") else searchName
      effectiveName = targetName or realZaloName or "Quý Khách"
      if realZaloName:
        await self.log("info", f"Nhận Diện Tên Zalo: '{realZaloName}' (SĐT: {phone})", accountID=accountID)
      friendRequested = False
      if autoAddFriend:
        try:
          await asyncio.sleep(1.2)
          isAlreadyFriend = await page.evaluate('''() => {
            const chatArea = document.querySelector('#chatView, .chat-view, .z-banner, .chat-stranger-banner') || document.body;
            const t = (chatArea.innerText || "").toLowerCase();
            return t.includes("đã gửi lời mời") || t.includes("chờ đồng ý") || t.includes("hủy lời mời");
          }''')
          if isAlreadyFriend:
            await self.log("info", f"SĐT {phone} ({effectiveName}) Đã Được Gửi Lời Mời Kết Bạn Trước Đó", accountID=accountID)
          else:
            clickedAdd = False
            exactFriendSels = [
              '[data-translate-inner="STR_FRIEND_REQ_SEND"]',
              '.z-banner__action:has-text("Gửi kết bạn")',
              '.z-banner__action:has-text("Kết bạn")',
              '.z--btn--v2:has-text("Gửi kết bạn")',
              'button:has-text("Gửi kết bạn")',
              'span:text-is("Gửi kết bạn")',
              'div:text-is("Gửi kết bạn")',
              'span:text-is("Kết bạn")',
              'button:text-is("Kết bạn")'
            ]
            for sel in exactFriendSels:
              try:
                btn = page.locator(sel).first
                if await btn.is_visible(timeout=400):
                  await btn.click(timeout=1500)
                  clickedAdd = True
                  break
              except Exception:
                continue
            if not clickedAdd:
              clickedAdd = await page.evaluate('''() => {
                const trEl = document.querySelector('[data-translate-inner="STR_FRIEND_REQ_SEND"], [data-translate-inner*="FRIEND_REQ_SEND"], [data-id="btn_Chat_AddFrd"], .chat-stranger-banner [data-id*="AddFrd"]');
                if (trEl && trEl.offsetParent !== null) {
                  const btn = trEl.closest('button') || trEl.closest('.z-banner__action') || trEl.closest('.z--btn--v2') || trEl.closest('.z--btn') || trEl;
                  btn.click();
                  return true;
                }
                const bannerActions = document.querySelectorAll('.z-banner__action, .chat-stranger-banner button, .stranger-banner button, .z-banner button');
                for (const b of bannerActions) {
                  const txt = (b.innerText || '').trim().toLowerCase();
                  if ((txt.includes('kết bạn') || txt.includes('thêm bạn') || txt.includes('gửi')) && b.offsetParent !== null) {
                    b.click();
                    return true;
                  }
                }
                const chatScope = document.querySelector('#chatView, .chat-view, #messageView') || document.body;
                const allNodes = chatScope.querySelectorAll('span, button, a, div');
                for (const el of allNodes) {
                  if (el.children.length > 2 || el.offsetParent === null) continue;
                  const t = (el.innerText || '').trim().toLowerCase();
                  if (t === 'gửi kết bạn' || t === 'kết bạn' || t === 'thêm bạn') {
                    const clickable = el.closest('button') || el.closest('.z-banner__action') || el.closest('.z--btn--v2') || el.closest('.z--btn') || el;
                    clickable.click();
                    return true;
                  }
                }
                return false;
              }''')
            await asyncio.sleep(0.9)
            modalCheck = await page.locator('.zl-modal textarea, .modal-body textarea, textarea[placeholder*="lời nhắn"], textarea[placeholder*="Xin chào"], div[data-id="btn_AddFrd_Add"], .zl-modal').first.is_visible(timeout=800)
            if not modalCheck:
              avaLoc = page.locator('#ava_chat_box_view, .chat-box-header .zavatar, #header .zavatar, .header-avatar, .chat-header img').first
              if await avaLoc.is_visible(timeout=800):
                try:
                  await avaLoc.click(timeout=1500)
                  await asyncio.sleep(1.0)
                  profAddBtn = page.locator(
                    '.zl-modal [data-translate-inner="STR_PROFILE_ADD_FRIEND"], .zl-modal [data-translate-inner="STR_FRIEND_REQ_SEND"], .zl-modal [data-id*="AddFrd"], .zl-modal span:text-is("Kết bạn"), .zl-modal div:text-is("Kết bạn"), .zl-modal button:has-text("Kết bạn")'
                  ).first
                  if await profAddBtn.is_visible(timeout=1200):
                    await profAddBtn.click(timeout=1500)
                    clickedAdd = True
                    await asyncio.sleep(0.9)
                  else:
                    await page.keyboard.press("Escape")
                except Exception:
                  pass
            if clickedAdd:
              if friendMessage and friendMessage.strip():
                friendNote = personalizeText(friendMessage, name=effectiveName, phone=phone, zaloName=realZaloName)
                try:
                  noteInput = page.locator(
                    '.zl-modal textarea, .modal-body textarea, textarea[placeholder*="lời nhắn"], textarea[placeholder*="Xin chào"], textarea.fr-note, textarea[data-id*="note"], textarea'
                  ).first
                  if await noteInput.is_visible(timeout=2000):
                    await noteInput.click()
                    await page.keyboard.press("Control+A")
                    await page.keyboard.press("Backspace")
                    await noteInput.fill(friendNote)
                    await asyncio.sleep(0.4)
                    await self.log("info", f"Đã Nhập Lời Chào Kết Bạn: '{friendNote}'", accountID=accountID)
                except Exception:
                  pass
              confirmedModal = False
              confirmSels = [
                'div[data-id="btn_AddFrd_Add"]',
                '.zl-modal [data-translate-inner="STR_FRIEND_REQ_SEND"]',
                '.zl-modal .z--btn--primary',
                '.modal-footer .z--btn--primary',
                '.zl-modal button:has-text("Kết bạn")',
                '.zl-modal span:text-is("Kết bạn")',
                '.zl-modal div:text-is("Kết bạn")',
                '.zl-modal span:text-is("Gửi yêu cầu")',
                '.zl-modal span:text-is("Xác nhận")'
              ]
              for csel in confirmSels:
                try:
                  cbtn = page.locator(csel).last
                  if await cbtn.is_visible(timeout=400):
                    await cbtn.click(timeout=1500)
                    confirmedModal = True
                    break
                except Exception:
                  continue
              if not confirmedModal:
                await page.evaluate('''() => {
                  const modal = document.querySelector('.zl-modal, .zl-modal__dialog, .modal-dialog, .modal-container');
                  if (!modal) return false;
                  const byId = modal.querySelector('[data-id="btn_AddFrd_Add"], [data-translate-inner="STR_FRIEND_REQ_SEND"], .z--btn--primary');
                  if (byId && byId.offsetParent !== null) {
                    (byId.closest('button') || byId.closest('.z--btn--v2') || byId.closest('.z--btn') || byId).click();
                    return true;
                  }
                  return false;
                }''')
              await asyncio.sleep(1.0)
              stillOpen = await page.locator('.zl-modal, .zl-modal__dialog').first.is_visible(timeout=600)
              if stillOpen:
                await page.keyboard.press("Escape")
                await asyncio.sleep(0.4)
              friendRequested = True
              await self.log("success", f"Đã Gửi Lời Mời Kết Bạn Thành Công Cho {effectiveName} ({phone})!", accountID=accountID)
            else:
              await self.log("info", f"SĐT {phone} ({effectiveName}) Đã Là Bạn Bè Hoặc Ko Hiện Nút Kết Bạn", accountID=accountID)
        except Exception as fe:
          await self.log("warning", f"Ko Thể Gửi Kết Bạn Cho {phone}: {fe}", accountID=accountID)
      if autoRename:
        try:
          aliasLabel = f"{effectiveName} - {phone}"
          openedRenameModal = False
          headerEl = page.locator('#header-title, .header-title, .chat-title, [data-id="lbl_Chat_Title"]').first
          if await headerEl.is_visible(timeout=1500):
            try:
              await headerEl.hover()
              await asyncio.sleep(0.4)
            except Exception:
              pass
          JSClicked = await page.evaluate('''
            () => {
              const btn = document.querySelector('[title*="gợi nhớ"], [data-id*="alias"], [data-id="btn_Chat_EditAlias"], .header-title-edit, i.fa-Edit_Line, i.fa-pencil, [title*="Đổi tên"]');
              if (btn) {
                (btn.closest('div') || btn.closest('button') || btn).click();
                return true;
              }
              return false;
            }
          ''')
          if JSClicked:
            await asyncio.sleep(0.8)
            openedRenameModal = await page.locator('input[placeholder*="tên gợi nhớ"], input[placeholder*="gợi nhớ"], .modal-body input, input[data-id*="alias"]').first.is_visible()
          if not openedRenameModal:
            pencilBtn = page.locator('[title*="gợi nhớ"], [data-id*="alias"], [data-id="btn_Chat_EditAlias"], .header-title-edit, i.fa-Edit_Line, [title*="Đổi tên"]').first
            if await pencilBtn.is_visible(timeout=1500):
              await pencilBtn.click()
              await asyncio.sleep(0.8)
              openedRenameModal = True
          if not openedRenameModal:
            activeConv = page.locator('.conv-item.active, [data-id*="conv"].active, .conv-item').first
            if await activeConv.is_visible(timeout=1500):
              await activeConv.click(button="right")
              await asyncio.sleep(0.6)
              menuRename = page.locator('div:has-text("Đổi tên gợi nhớ"), span:has-text("Đổi tên gợi nhớ")').first
              if await menuRename.is_visible(timeout=1500):
                await menuRename.click()
                await asyncio.sleep(0.8)
                openedRenameModal = True
          if openedRenameModal:
            aliasInput = page.locator(
              'input[placeholder*="tên gợi nhớ"], input[placeholder*="gợi nhớ"], .modal-body input, .zl-modal input, input[data-id*="alias"]'
            ).first
            if await aliasInput.is_visible(timeout=2500):
              await aliasInput.click()
              await page.keyboard.press("Control+A")
              await page.keyboard.press("Backspace")
              await aliasInput.fill(aliasLabel)
              await asyncio.sleep(0.4)
              await page.keyboard.press("Enter")
              confirmRename = page.locator(
                'div[data-id*="btn_Confirm"], div.z--btn--primary, button:has-text("Xác nhận"), div:has-text("Xác nhận"), div:has-text("Lưu")'
              ).last
              if await confirmRename.is_visible(timeout=1500):
                await confirmRename.click()
              await asyncio.sleep(0.6)
              await self.log("info", f"Đã Tự Động Đổi Tên Gợi Nhớ Thành '{aliasLabel}' Cho {phone}", accountID=accountID)
            else:
              await page.keyboard.press("Escape")
        except Exception as reErr:
          await self.log("warning", f"Ko Thể Đổi Tên Gợi Nhớ Cho {phone}: {reErr}", accountID=accountID)
          try:
            await page.keyboard.press("Escape")
          except Exception:
            pass
      if autoTag and autoTag.strip():
        await self._assignZaloTag(page, autoTag, accountID=accountID)
      chatInput = page.locator('#richInput, .chat-input, [contenteditable="true"], div[data-id="richInput"]').first
      try:
        await chatInput.wait_for(state="visible", timeout=8000)
      except Exception:
        pass
      content = personalizeText(messageTemplate, name=effectiveName, phone=phone, zaloName=realZaloName)
      await self.log("info", f"Nội Dung Gửi: {content[:40]}...", accountID=accountID)
      if not await chatInput.is_visible():
        if friendRequested:
          await self.log("warning", f"SĐT {phone} ({effectiveName}) Chặn Tin Nhắn Từ Người Lạ (Ko Có Khung Chat, Nhưng Đã Gửi Kết Bạn Thành Công)", accountID=accountID)
          return {"status": "strangerBlocked", "message": "Người Nhận Chặn Tin Nhắn Từ Người Lạ (Đã Gửi Kết Bạn)", "realZaloName": effectiveName}
        await self.log("error", f"Ko Tìm Thấy Ô Nhập Tin Nhắn Cho {phone} ({effectiveName})", accountID=accountID)
        return {"status": "failed", "message": "Ko Tìm Thấy Ô Chat", "realZaloName": effectiveName}
      await chatInput.click()
      await page.keyboard.insert_text(content)
      await asyncio.sleep(random.uniform(0.8, 1.3))
      await page.keyboard.press("Enter")
      await asyncio.sleep(2.0)
      deliveryStatus = await page.evaluate('''() => {
        const bodyText = (document.body.innerText || "").toLowerCase();
        const chatView = document.querySelector('#chatView, .chat-view, .chat-content, #messageView') || document.body;
        const chatText = (chatView.innerText || "").toLowerCase();
        if (
          chatText.includes("không nhận tin nhắn từ người lạ") ||
          chatText.includes("chặn tin nhắn từ người lạ") ||
          chatText.includes("chưa thể gửi tin nhắn cho người này") ||
          chatText.includes("cài đặt chặn tin nhắn") ||
          bodyText.includes("không nhận tin nhắn từ người lạ") ||
          bodyText.includes("chặn tin nhắn từ người lạ")
        ) {
          return { status: "strangerBlocked", message: "Người Nhận Chặn Tin Nhắn Từ Người Lạ" };
        }
        if (
          chatText.includes("tạm thời bị giới hạn") ||
          chatText.includes("bị giới hạn nhắn tin") ||
          chatText.includes("thao tác quá nhanh") ||
          bodyText.includes("tạm thời bị giới hạn") ||
          bodyText.includes("bị giới hạn nhắn tin")
        ) {
          return { status: "rateLimited", message: "Tài Khoản Bị Zalo Giới Hạn Gửi Tin Cho Người Lạ" };
        }
        const errorBubble = document.querySelector('.msg-error, .chat-message-error, .msg-failed, i.fa-exclamation, [data-id*="error"]');
        if (errorBubble) {
          return { status: "failed", message: "Tin Nhắn Ko Gửi Được (Báo Lỗi Chấm Than Đỏ)" };
        }
        return { status: "sent", message: "Gửi Tin Nhắn Thành Công" };
      }''')
      if deliveryStatus["status"] == "strangerBlocked":
        await self.log("warning", f"SĐT {phone} ({effectiveName}) Chặn Tin Nhắn Từ Người Lạ! (Đã Tự Động Gửi Lời Mời Kết Bạn)", accountID=accountID)
        return {"status": "strangerBlocked", "message": "Người Nhận Chặn Tin Nhắn Từ Người Lạ (Đã Gửi Kết Bạn)", "realZaloName": effectiveName}
      elif deliveryStatus["status"] == "rateLimited":
        await self.log("warning", f"Tài Khoản {accountID[:6] if accountID else ''} Bị Zalo Giới Hạn Gửi Tin Nhắn Cho Người Lạ!", accountID=accountID)
        return {"status": "rateLimited", "message": "Tài Khoản Bị Zalo Giới Hạn Nhắn Tin Người Lạ", "realZaloName": effectiveName}
      elif deliveryStatus["status"] == "failed":
        await self.log("error", f"Tin Nhắn Gửi Cho {phone} ({effectiveName}) Bị Lỗi Chấm Than Đỏ!", accountID=accountID)
        return {"status": "failed", "message": deliveryStatus["message"], "realZaloName": effectiveName}
      await self.log("success", f"Đã Gửi Nội Dung Tin Nhắn Cho {effectiveName} ({phone})!", accountID=accountID)
      if imagePath:
        try:
          rawPaths = json.loads(imagePath) if imagePath.strip().startswith("[") else [imagePath]
        except Exception:
          rawPaths = [imagePath]
        validFiles = []
        for p in rawPaths:
          if p and os.path.exists(p):
            lowP = p.lower()
            if lowP.endswith(".video"):
              MP4Path = p[:-6] + ".mp4"
              if not os.path.exists(MP4Path):
                try:
                  import shutil
                  shutil.copy2(p, MP4Path)
                except Exception:
                  MP4Path = p
              validFiles.append(MP4Path)
            elif lowP.endswith((".webp", ".bmp")):
              JPGPath = os.path.splitext(p)[0] + "Converted.jpg"
              if not os.path.exists(JPGPath):
                try:
                  from PIL import Image
                  with Image.open(p) as im:
                    im.convert("RGB").save(JPGPath, "JPEG", quality=92)
                  validFiles.append(JPGPath)
                except Exception:
                  validFiles.append(p)
              else:
                validFiles.append(JPGPath)
            else:
              validFiles.append(p)
        if validFiles:
          imageFiles = [p for p in validFiles if p.lower().endswith(('.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp'))]
          videoFiles = [p for p in validFiles if p.lower().endswith(('.mp4', '.mov', '.avi', '.mkv', '.webm', '.m4v', '.flv', '.wmv', '.3gp', '.video'))]
          otherFiles = [p for p in validFiles if p not in imageFiles and p not in videoFiles]
          if imageFiles:
            await asyncio.sleep(1.5)
            await self.log("info", f"Đang Gửi {len(imageFiles)} Hình Ảnh Hiển Thị Trực Tiếp Cho {phone}...", accountID=accountID)
            imgSentCount = 0
            try:
              try:
                await page.mouse.move(10, 10)
              except Exception:
                pass
              await page.evaluate(
                """() => {
                  try {
                    if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
                    let WPRequire = window.__zaloProWPRequire;
                    if (!WPRequire && window.webpackJsonp) {
                      window.webpackJsonp.push([
                        ["__zaloProWP"],
                        { "__zaloProWP": function(m, e, r) { WPRequire = r; } },
                        [["__zaloProWP"]]
                      ]);
                      window.__zaloProWPRequire = WPRequire;
                    }
                    if (WPRequire) {
                      const mgr = WPRequire("k+R1")?.default;
                      if (mgr && mgr.wins) {
                        for (const w of Object.values(mgr.wins)) {
                          if (w?.controller) w.controller.mouseOverChatInput = false;
                        }
                      }
                    }
                  } catch (e) {}
                }"""
              )
              await asyncio.sleep(0.25)
              batchOk = False
              try:
                photoBtnLoc = page.locator(
                  'i.fa-Photo_24_Line, .fa-Photo_24_Line, [icon="Photo_24_Line"], [icon="chatbar-photo"], '
                    '[data-translate-title="STR_SEND_PHOTO"], [data-translate-title="STR_SEND_SINGLE_PHOTO"], '
                    '[title="Gửi hình ảnh"], [title*="Gửi hình ảnh"], [title="Send photos"], [data-id="btn_SendPhoto"]'
                ).first
                if await photoBtnLoc.is_visible(timeout=2000):
                  async with page.expect_file_chooser(timeout=4500) as fcInfo:
                    await photoBtnLoc.click()
                  fc = await fcInfo.value
                  await fc.set_files(imageFiles)
                  imgSentCount = len(imageFiles)
                  batchOk = True
              except Exception:
                batchOk = False
              if not batchOk:
                import mimetypes
                import base64
                imgPayloads = []
                for ipath in imageFiles:
                  try:
                    with open(ipath, "rb") as imf:
                      IB64 = base64.b64encode(imf.read()).decode("ascii")
                    iname = os.path.basename(ipath)
                    imime, _ = mimetypes.guess_type(ipath)
                    if not imime or not imime.startswith("image/"):
                      imime = "image/jpeg"
                    imgPayloads.append({"b64": IB64, "name": iname, "mime": imime})
                  except Exception:
                    pass
                if imgPayloads:
                  uploadedViaCtrl = await page.evaluate(
                    """(items) => {
                      try {
                        let WPRequire = window.__zaloProWPRequire;
                        if (!WPRequire && window.webpackJsonp) {
                          window.webpackJsonp.push([
                            ["__zaloProWP"],
                            { "__zaloProWP": function(m, e, r) { WPRequire = r; } },
                            [["__zaloProWP"]]
                          ]);
                          window.__zaloProWPRequire = WPRequire;
                        }
                        const dt = new DataTransfer();
                        for (const item of items) {
                          const bin = atob(item.b64);
                          const bytes = new Uint8Array(bin.length);
                          for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
                          const f = new File([bytes], item.name, { type: item.mime, lastModified: Date.now() });
                          dt.items.add(f);
                        }
                        if (WPRequire) {
                          const mgr = WPRequire("k+R1")?.default;
                          const wins = mgr?.wins ? Object.values(mgr.wins) : [];
                          const activeWin = wins.find(w => w?.controller?.convId && w?.controller?._uploadImg) || wins[0];
                          const chatCtrl = activeWin?.controller;
                          if (chatCtrl && chatCtrl._uploadImg) {
                            chatCtrl.mouseOverChatInput = false;
                            const conv = chatCtrl._getConversationInfo ? chatCtrl._getConversationInfo() : { userId: chatCtrl.convId };
                            chatCtrl._uploadImg({ target: { files: dt.files, value: "" } }, conv, 301);
                            return true;
                          }
                        }
                        const target = document.querySelector('#richInput, .chat-input, [contenteditable="true"]') || document.body;
                        target.focus();
                        const pasteEvt = new ClipboardEvent('paste', { bubbles: true, cancelable: true });
                        Object.defineProperty(pasteEvt, 'clipboardData', { value: dt });
                        target.dispatchEvent(pasteEvt);
                        return "pasted";
                      } catch (e) {
                        return false;
                      }
                    }""",
                    imgPayloads
                  )
                  if uploadedViaCtrl:
                    imgSentCount = len(imgPayloads)
                    if uploadedViaCtrl == "pasted":
                      await asyncio.sleep(1.5)
                      if await chatInput.is_visible():
                        await chatInput.click()
                        await page.keyboard.press("Enter")
              if imgSentCount > 0:
                await asyncio.sleep(1.8)
                flushedPreview = await page.evaluate(
                  """() => {
                    try {
                      const WPRequire = window.__zaloProWPRequire;
                      if (!WPRequire) return false;
                      const mgr = WPRequire("k+R1")?.default;
                      const wins = mgr?.wins ? Object.values(mgr.wins) : [];
                      const activeWin = wins.find(w => w?.controller?.convId) || wins[0];
                      const chatCtrl = activeWin?.controller;
                      if (chatCtrl && chatCtrl._hasPreviewImage && chatCtrl._hasPreviewImage()) {
                        if (chatCtrl._sendTextMessage) {
                          chatCtrl._sendTextMessage(true);
                          return "sentViaCtrl";
                        }
                        return "needsEnter";
                      }
                    } catch (e) {}
                    return false;
                  }"""
                )
                if flushedPreview == "needsEnter" and await chatInput.is_visible():
                  await chatInput.click()
                  await page.keyboard.press("Enter")
                sendBtn = page.locator(
                  '.preview-modal div[data-id="btn_Send"], .preview-modal button:has-text("Gửi"), '
                    'div[data-id="btn_Send"], i.fa-Sent-msg_24_Line'
                ).first
                if await sendBtn.is_visible(timeout=1200):
                  await sendBtn.click()
                await asyncio.sleep(2.2)
                await self.log("success", f"Đã Gửi Thành Công {imgSentCount} Hình Ảnh Hiển Thị Trực Tiếp Cho {phone}!", accountID=accountID)
            except Exception as imgErr:
              await self.log("warning", f"Lỗi Khi Gửi Hình Ảnh Cho {phone}: {imgErr}", accountID=accountID)
          fallbackFiles = list(otherFiles)
          if videoFiles:
            await asyncio.sleep(1.5)
            await self.log("info", f"Đang Gửi {len(videoFiles)} Video Hiển Thị Trực Tiếp Cho {phone}...", accountID=accountID)
            vidInlineCount = 0
            import base64
            for vpath in videoFiles:
              try:
                with open(vpath, "rb") as vf:
                  VB64 = base64.b64encode(vf.read()).decode("ascii")
                vname = os.path.basename(vpath)
                inlineRes = await page.evaluate(
                  """async ({b64, name}) => {
                    let newClientId = null;
                    let targetConvID = null;
                    let WPRequire = window.__zaloProWPRequire;
                    try {
                      if (!WPRequire && window.webpackJsonp) {
                        window.webpackJsonp.push([
                          ["__zaloProWP"],
                          { "__zaloProWP": function(m, e, r) { WPRequire = r; } },
                          [["__zaloProWP"]]
                        ]);
                        window.__zaloProWPRequire = WPRequire;
                      }
                      if (!WPRequire) return { ok: false, err: "noWPRequire" };
                      const bin = atob(b64);
                      const bytes = new Uint8Array(bin.length);
                      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
                      const videoBlob = new Blob([bytes], { type: "video/mp4" });
                      const meta = await new Promise((resolve) => {
                        const vid = document.createElement("video");
                        vid.preload = "auto";
                        vid.muted = true;
                        vid.playsInline = true;
                        const objURL = URL.createObjectURL(videoBlob);
                        let settled = false;
                        const finish = (res) => {
                          if (settled) return;
                          settled = true;
                          try {
                            vid.pause();
                            vid.removeAttribute("src");
                            vid.load();
                            URL.revokeObjectURL(objURL);
                          } catch (e) {}
                          resolve(res);
                        };
                        const makeFallbackThumb = (w, h, dur) => {
                          const c = document.createElement("canvas");
                          c.width = w || 720;
                          c.height = h || 1280;
                          const ctx = c.getContext("2d");
                          ctx.fillStyle = "#181b20";
                          ctx.fillRect(0, 0, c.width, c.height);
                          c.toBlob((tb) => finish({
                            width: c.width,
                            height: c.height,
                            durationMs: dur || 5000,
                            thumbBlob: tb || new Blob([new Uint8Array([255, 216, 255, 217])], { type: "image/jpeg" })
                          }), "image/jpeg", 0.85);
                        };
                        const timer = setTimeout(() => makeFallbackThumb(720, 1280, 5000), 6000);
                        vid.onloadedmetadata = () => {
                          try {
                            const targetTime = Math.min(1.0, Math.max(0.15, (vid.duration || 1) * 0.2));
                            vid.currentTime = targetTime;
                          } catch (e) {}
                        };
                        vid.onseeked = () => {
                          setTimeout(() => {
                            clearTimeout(timer);
                            try {
                              const w = vid.videoWidth || 720;
                              const h = vid.videoHeight || 1280;
                              const durMs = Math.max(1000, Math.round((vid.duration || 5) * 1000));
                              const canvas = document.createElement("canvas");
                              canvas.width = w;
                              canvas.height = h;
                              const ctx = canvas.getContext("2d");
                              ctx.drawImage(vid, 0, 0, w, h);
                              canvas.toBlob((tb) => {
                                if (tb) finish({ width: w, height: h, durationMs: durMs, thumbBlob: tb });
                                else makeFallbackThumb(w, h, durMs);
                              }, "image/jpeg", 0.85);
                            } catch (err) {
                              makeFallbackThumb(720, 1280, 5000);
                            }
                          }, 150);
                        };
                        vid.onerror = () => {
                          clearTimeout(timer);
                          makeFallbackThumb(720, 1280, 5000);
                        };
                        vid.src = objURL;
                      });
                      window.__zaloProBlobMap = window.__zaloProBlobMap || new Map();
                      const UID = Date.now() + "_" + Math.random().toString(36).slice(2, 8);
                      const fakeVideoURL = "https://chat.zalo.me/video" + uid + ".mp4";
                      const fakeThumbURL = "https://chat.zalo.me/thumb" + uid + ".jpg";
                      window.__zaloProBlobMap.set(fakeVideoURL, videoBlob);
                      window.__zaloProBlobMap.set(fakeThumbURL, meta.thumbBlob);
                      const patchDownloader = (DClass) => {
                        if (DClass && DClass.prototype && !DClass.prototype.__zaloProPatchedV2) {
                          const origDownload = DClass.prototype.downloadBlob;
                          DClass.prototype.downloadBlob = function(arg0) {
                            const targetURL = (this && (this.url || this._url || this.fileUrl)) || (typeof arg0 === "string" ? arg0 : "");
                            if (targetURL && window.__zaloProBlobMap && window.__zaloProBlobMap.has(targetURL)) {
                              const b = window.__zaloProBlobMap.get(targetURL);
                              return Promise.resolve(b);
                            }
                            return origDownload.apply(this, arguments);
                          };
                          DClass.prototype.__zaloProPatchedV2 = true;
                        }
                      };
                      patchDownloader(WPRequire("9Pyw")?.a);
                      patchDownloader(WPRequire("cTY6")?.a);
                      const mgr = WPRequire("k+R1")?.default;
                      const wins = mgr?.wins ? Object.values(mgr.wins) : [];
                      const activeWin = wins.find(w => w?.controller?.convId && w?.controller?._getConversationInfo) || wins[0];
                      const chatCtrl = activeWin?.controller;
                      if (!chatCtrl) return { ok: false, err: "noChatCtrl" };
                      const targetConv = chatCtrl._getConversationInfo ? chatCtrl._getConversationInfo() : { userId: chatCtrl.convId, isGroup: !!chatCtrl.isGroup };
                      targetConvID = targetConv.userId || targetConv.groupId || chatCtrl.convId;
                      const ForwardController = WPRequire("Eyfw")?.a;
                      const s = WPRequire("1pet");
                      const L = WPRequire("NMlV");
                      const i = WPRequire("PoHQ");
                      if (!ForwardController || !s) return { ok: false, err: "noForwardController" };
                      newClientId = (L && L.a && typeof L.a.next === "function")
                        ? L.a.next()
                        : ((L && typeof L.getNewClientId === "function") ? L.getNewClientId() : Date.now());
                      const myUid = (i && i.o && typeof i.o.getSessionUserId === "function")
                        ? i.o.getSessionUserId()
                        : ((i && i.default && typeof i.default.getUid === "function") ? i.default.getUid() : "");
                      const paramsObj = {
                        video_width: meta.width,
                        video_height: meta.height,
                        thumb_width: meta.width,
                        thumb_height: meta.height,
                        duration: meta.durationMs,
                        fileSize: bytes.byteLength,
                        clientFileId: newClientId
                      };
                      const fakeVideoMsg = {
                        clientId: newClientId,
                        msgId: String(newClientId),
                        cliMsgId: String(newClientId),
                        msgType: s.MSG_VIDEO,
                        uidFrom: myUid,
                        idTo: targetConvID,
                        isGroup: !!targetConv.isGroup,
                        status: s.STATUS_SENDING || 1,
                        message: {
                          title: "",
                          oriUrl: fakeVideoURL,
                          thumbUrl: fakeThumbURL,
                          duration: meta.durationMs,
                          params: JSON.stringify(paramsObj),
                          properties: {
                            color: -1,
                            size: bytes.byteLength,
                            type: -1,
                            subType: 0,
                            ext: JSON.stringify({
                              sSrcType: 1,
                              sSrcStr: "",
                              msg_warning_type: 0,
                              duration: Math.round(meta.durationMs / 1000),
                              fileSize: bytes.byteLength
                            })
                          }
                        }
                      };
                      await ForwardController.forward(newClientId, fakeVideoMsg, targetConv, {});
                      try {
                        window.__zaloProBlobMap.delete(fakeVideoURL);
                        window.__zaloProBlobMap.delete(fakeThumbURL);
                      } catch (e) {}
                      return { ok: true };
                    } catch (err) {
                      try {
                        if (WPRequire && newClientId && targetConvID) {
                          const ForwardController = WPRequire("Eyfw")?.a;
                          if (ForwardController && ForwardController.cancelForward) {
                            ForwardController.cancelForward(newClientId, targetConvID);
                          }
                          const uiCtrl = WPRequire("3+/x")?.a?.instance;
                          if (uiCtrl && uiCtrl.handleCancelForward) {
                            uiCtrl.handleCancelForward(targetConvID, String(newClientId));
                          }
                        }
                      } catch (cleanupErr) {}
                      return { ok: false, err: String(err && (err.stack || err.message || JSON.stringify(err) || err)) };
                    }
                  }""",
                  {"b64": VB64, "name": vname}
                )
                if isinstance(inlineRes, dict) and inlineRes.get("ok"):
                  vidInlineCount += 1
                  await asyncio.sleep(2.5)
                else:
                  errDetail = inlineRes.get("err") if isinstance(inlineRes, dict) else str(inlineRes)
                  await self.log("warning", f"Ko Thể Gửi Video Hiển Thị Trực Tiếp ({vname}): {errDetail}. Chuyển Sang Gửi Dạng Tệp.", accountID=accountID)
                  fallbackFiles.append(vpath)
              except Exception as vidExc:
                await self.log("warning", f"Lỗi Xử Lý Video ({os.path.basename(vpath)}): {vidExc}", accountID=accountID)
                fallbackFiles.append(vpath)
            if vidInlineCount > 0:
              await asyncio.sleep(2.0)
              await self.log("success", f"Đã Gửi Thành Công {vidInlineCount} Video Hiển Thị Trực Tiếp Cho {phone}!", accountID=accountID)
          filesToSendAsFiles = fallbackFiles
          if filesToSendAsFiles:
            await asyncio.sleep(1.5)
            await self.log("info", f"Đang Gửi {len(filesToSendAsFiles)} Tệp Đính Kèm Cho {phone}...", accountID=accountID)
            vidSentCount = 0
            try:
              remainingVids = list(filesToSendAsFiles)
              while remainingVids:
                batchHandled = False
                try:
                  paperclipLoc = page.locator(
                    '[data-id="btn_SendFile"], [data-translate-title="STR_SEND_FILE"], [title*="Đính kèm"], [title*="Gửi File"], [title*="Gửi file"], [title*="Gửi tệp"], i.fa-Attach_24_Line, i.fa-outline-paperclip'
                  ).first
                  if await paperclipLoc.is_visible(timeout=1500):
                    async with page.expect_file_chooser(timeout=5000) as fcInfo:
                      await paperclipLoc.click()
                      await asyncio.sleep(0.5)
                      chooseFileLoc = page.locator(
                        '[data-translate-inner="STR_SEND_FILE"], [data-id*="SendFile_File"], .zmenu-item:has-text("Chọn File"), .zmenu-item:has-text("Gửi File"), [role="menuitem"]:has-text("Chọn File"), span:text-is("Chọn File"), div:text-is("Chọn File")'
                      ).first
                      if await chooseFileLoc.is_visible(timeout=1200):
                        await chooseFileLoc.click()
                    fc = await fcInfo.value
                    if fc.isMultiple() or len(remainingVids) == 1:
                      await fc.set_files(remainingVids)
                      vidSentCount += len(remainingVids)
                      remainingVids = []
                    else:
                      firstV = remainingVids.pop(0)
                      await fc.set_files(firstV)
                      vidSentCount += 1
                      await asyncio.sleep(1.5)
                    batchHandled = True
                except Exception:
                  batchHandled = False
                if not batchHandled:
                  import base64
                  for vpath in list(remainingVids):
                    try:
                      with open(vpath, "rb") as vf:
                        VB64 = base64.b64encode(vf.read()).decode("ascii")
                      vname = os.path.basename(vpath)
                      pasted = await page.evaluate(
                        """({b64, name}) => {
                          try {
                            const bin = atob(b64);
                            const bytes = new Uint8Array(bin.length);
                            for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
                            const file = new File([bytes], name, { type: 'video/mp4', lastModified: Date.now() });
                            const dt = new DataTransfer();
                            dt.items.add(file);
                            const target = document.querySelector('#richInput, .chat-input, [contenteditable="true"], #messageView, #chatView') || document.body;
                            target.focus();
                            const pasteEvt = new ClipboardEvent('paste', { bubbles: true, cancelable: true });
                            Object.defineProperty(pasteEvt, 'clipboardData', { value: dt });
                            target.dispatchEvent(pasteEvt);
                            const dropZone = document.querySelector('#messageView, #chatView, .chat-view') || target;
                            const dropEvt = new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: dt });
                            dropZone.dispatchEvent(dropEvt);
                            return true;
                          } catch (e) {
                            return false;
                          }
                        }""",
                        {"b64": VB64, "name": vname}
                      )
                      if pasted:
                        vidSentCount += 1
                        await asyncio.sleep(1.8)
                    except Exception:
                      pass
                  remainingVids = []
                  break
              if vidSentCount > 0:
                await asyncio.sleep(3.0)
                sendBtn = page.locator('.preview-modal div[data-id="btn_Send"], .preview-modal button:has-text("Gửi"), div.modal-footer .z--btn--primary, div[data-id="btn_Send"]').first
                if await sendBtn.is_visible(timeout=1800):
                  await sendBtn.click()
                await asyncio.sleep(2.0)
                await self.log("success", f"Đã Gửi Thành Công {vidSentCount} Tệp Đính Kèm Cho {phone}!", accountID=accountID)
            except Exception as vidErr:
              await self.log("warning", f"Lỗi Khi Gửi Video Cho {phone}: {vidErr}", accountID=accountID)
      return {"status": "sent", "message": "Gửi Tin Nhắn Thành Công", "realZaloName": effectiveName}
    except Exception as e:
      if await self._isPageLoggedOut(page):
        await self.log("warning", f"Tài Khoản Bị Đăng Xuất Khi Đang Gửi Cho {phone}!", accountID=accountID)
        return {"status": "accountNotLoggedIn", "message": "Tài Khoản Đã Bị Đăng Xuất Zalo Web"}
      await self.log("error", f"Lỗi Khi Gửi Cho {phone}: {str(e)}", accountID=accountID)
      return {"status": "failed", "message": str(e), "realZaloName": targetName}
  async def _openFriendRequestsPanel(self, page: Page, accountID: str = None) -> bool:
    try:
      if "chat.zalo.me" not in (page.url or ""):
        await page.goto("https://chat.zalo.me", wait_until="domcontentloaded", timeout=15000)
        await asyncio.sleep(2)
    except Exception:
      pass
    contactSelectors = [
      '[data-translate-title="STR_TAB_CONTACT"]',
      'div.leftbar-tab[title="Danh bạ"]',
      '[data-id="div_Main_TabContacts"]',
      '.fa-Contact_28_Line',
      '.nav-item[data-tab="contact"]',
      '[title*="Danh bạ"]',
    ]
    clickedContact = False
    for sel in contactSelectors:
      loc = page.locator(sel).first
      try:
        await loc.wait_for(state="visible", timeout=2500)
        await loc.click()
        clickedContact = True
        await self.log("info", f"[Bước 1/4] Đã Mở Tab Danh Bạ (Selector: {sel}).", accountID=accountID)
        await asyncio.sleep(1.5)
        break
      except Exception:
        continue
    if not clickedContact:
      await self.log("error", "[Bước 1/4] Ko Tìm Thấy Nút Tab 'Danh Bạ' Trên Zalo Web (Có Thể Tài Khoản Chưa Đăng Nhập Hoặc Giao Diện Chưa Tải Xong).", accountID=accountID)
      return False
    clickedReq = False
    try:
      clickedReq = await page.evaluate("""() => {
        const norm = (s) => (s || '').replace(/\\u00a0/g, ' ').trim().toLowerCase();
        const targets = new Set(['lời mời kết bạn', 'friend requests']);
        const menuItems = document.querySelectorAll(
          '.menu-contact .menu-item, [data-id="div_TabCT_FrdReq"], .contact-list-item, div, span, p'
        );
        for (const el of menuItems) {
          if (el.closest('.zl-modal__dialog, [role="dialog"]')) continue;
          const r = el.getBoundingClientRect();
          if (!r || r.left < 40 || r.left > 270 || r.width < 40 || r.width > 300 || r.height < 16 || r.height > 80) continue;
          const t = norm(el.innerText);
          const dataId = el.getAttribute('data-id') || '';
          if (dataId === 'div_TabCT_FrdReq' || targets.has(t)) {
            const row = el.closest('.menu-item, .contact-list-item') || el;
            row.click();
            return true;
          }
        }
        return false;
      }""")
      if clickedReq:
        await self.log("info", "[Bước 2/4] Đã Mở Mục 'Lời Mời Kết Bạn'.", accountID=accountID)
        await asyncio.sleep(1.8)
    except Exception:
      clickedReq = False
    if not clickedReq:
      fallbackLocators = [
        page.locator('.menu-contact .menu-item:has-text("Lời mời kết bạn")').first,
        page.locator('[data-id="div_TabCT_FrdReq"]').first,
      ]
      for loc in fallbackLocators:
        try:
          await loc.wait_for(state="visible", timeout=2500)
          await loc.click()
          clickedReq = True
          await self.log("info", "[Bước 2/4] Đã Mở Mục 'Lời Mời Kết Bạn'.", accountID=accountID)
          await asyncio.sleep(1.8)
          break
        except Exception:
          continue
    if not clickedReq:
      await self.log("error", "[Bước 2/4] Đã Vào Danh Bạ Nhưng Ko Tìm Thấy Mục 'Lời Mời Kết Bạn'.", accountID=accountID)
      return False
    return True
  async def _openGroupByName(self, page: Page, groupName: str = None, accountID: str = None, exact: bool = False) -> bool:
    if not groupName or not groupName.strip():
      return True
    gname = " ".join(groupName.split())
    def _setErr(msg: str):
      if hasattr(self, "_last_scrape_errors") and accountID:
        self._lastScrapeErrors[(accountID, groupName.strip())] = msg
    if "chat.zalo.me" not in page.url:
      try:
        await page.goto("https://chat.zalo.me/", wait_until="domcontentloaded", timeout=45000)
        await asyncio.sleep(2)
      except Exception:
        pass
    try:
      await page.keyboard.press("Escape")
    except Exception:
      pass
    headerCheckJS = """(targetName) => {
      const norm = s => (s || '').replace(/[\\u200b-\\u200d\\ufeff\\u00a0]/g, ' ').normalize('NFC').replace(/\\s+/g, ' ').trim();
      const target = norm(targetName);
      const chatView = document.querySelector('#chatView, .chat-view');
      if (!chatView || chatView.getClientRects().length === 0) return false;
      const hdrs = document.querySelectorAll('#header-title, .header-title, .chat-title, [data-id="lbl_Chat_Title"], .header-title-inner');
      for (const h of hdrs) {
        if (!h.getClientRects().length) continue;
        const firstLine = norm((h.innerText || '').split('\\n')[0]);
        if (firstLine === target) return true;
      }
      return false;
    }"""
    if await page.evaluate(headerCheckJS, gname):
      return True
    try:
      rightPanel = page.locator('#chat-info:visible, #chatInfo:visible, .chat-info:visible, .chat-info-v2:visible, [data-id="chat-info-view"]:visible, .right-sidebar:visible').first
      if await rightPanel.count():
        infoBtn = page.locator('[data-id="btn_Grp_Menu"]:visible, .chat-info-btn:visible, [title*="Thông tin hội thoại"]:visible, [title*="Thông tin nhóm"]:visible, [title*="Thông tin cộng đồng"]:visible').first
        if await infoBtn.count():
          await infoBtn.click(timeout=2000)
          await asyncio.sleep(0.35)
    except Exception:
      pass
    try:
      if await page.locator('.contact-tab-v2__list-custom:visible').count():
        msgTab = page.locator('[data-id="div_Main_TabMessage"], .fa-Message_28_Line, [title="Tin nhắn"]').first
        if await msgTab.is_visible(timeout=1500):
          await msgTab.click()
          await asyncio.sleep(0.6)
    except Exception:
      pass
    searchInput = page.locator('#contact-search-input').first
    try:
      await searchInput.wait_for(state="visible", timeout=8000)
    except Exception:
      searchInput = page.locator('[data-id="txt_Main_Search"], input[placeholder="Tìm kiếm"]').first
      try:
        await searchInput.wait_for(state="visible", timeout=4000)
      except Exception:
        pass
    if not await searchInput.is_visible():
      isQR = await page.locator('.qrcode-img, .banner-login, [data-id*="login"]').first.is_visible(timeout=2000)
      _setErr("Tài Khoản Zalo Chưa Đăng Nhập." if isQR else "Ko Tìm Thấy Ô Tìm Kiếm Trên Zalo Web.")
      if isQR:
        await self.log("error", "Tài Khoản Zalo Chưa Đăng Nhập! Vui Lòng Vào 'Quản Lý Tài Khoản Zalo' -> Bấm 'Mở Trình Duyệt' Để Quét Mã QR Trước", accountID=accountID)
      else:
        await self.log("error", "Ko Tìm Thấy Giao Diện Chat Zalo. Hãy Kiểm Tra Kết Nối Mạng Hoặc Thử Lại", accountID=accountID)
      return False
    clearBtn = page.locator('#contact-search-input ~ .fa-close, [data-id="btn_Main_ClearSearch"], [data-id="btn_Main_CloseSearch"], .search-box .fa-filter-icon-clear').first
    searchPickJS = """({targetName, exact}) => {
      const norm = s => (s || '').replace(/[\\u200b-\\u200d\\ufeff\\u00a0]/g, ' ').normalize('NFC').replace(/\\s+/g, ' ').trim();
      const target = norm(targetName);
      const visible = el => !!el && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden';
      document.querySelectorAll('[data-zp-group-target="1"]').forEach(el => el.removeAttribute('data-zp-group-target'));
      const rowSel = '.conv-item, .search-item, .search-result-item, .friend-item, [data-id*="GrpItem"], [data-id*="SearchResult"]';
      const searchRoots = Array.from(document.querySelectorAll('#searchResultList, [data-id="div_Search_Result"], [class*="search-result"], [class*="global-search"]')).filter(visible);
      let raw = searchRoots.flatMap(root => Array.from(root.querySelectorAll(rowSel))).filter(visible);
      if (!raw.length) {
        raw = Array.from(document.querySelectorAll(rowSel)).filter(el => {
          if (!visible(el)) return false;
          const r = el.getBoundingClientRect();
          return r.left < 500 && r.width > 40;
        });
      }
      const rows = raw.filter((el, idx, arr) => arr.indexOf(el) === idx && !arr.some(other => other !== el && other.contains(el)));
      const titleSels = [
        '.conv-item-title__name .truncate',
        '.conv-item-title__name',
        '.search-result-item-title',
        '.detail-info .name',
        '.item-title-name',
        '.friend-item__name',
        '.conv-item-title',
        '.truncate',
        '.title'
      ];
      const getTitle = row => {
        for (const sel of titleSels) {
          const el = row.querySelector(sel);
          if (el && visible(el)) {
            const rawText = el.getAttribute('title') || (el.innerText || el.textContent || '').split('\\n')[0];
            const cleaned = norm(rawText);
            if (cleaned) return cleaned;
          }
        }
        return norm(row.getAttribute('title') || (row.innerText || '').split('\\n')[0]);
      };
      const getIdentity = row => {
        const UID = row.querySelector('[data-uid], [data-gid], [data-ava-uid]')?.getAttribute('data-gid')
          || row.querySelector('[data-uid], [data-ava-uid]')?.getAttribute('data-uid')
          || '';
        const imgs = Array.from(row.querySelectorAll('img[src^="http"]')).map(i => i.getAttribute('src')).filter(Boolean).sort().join('|');
        const idAttr = row.getAttribute('data-id') || row.getAttribute('id') || '';
        return UID || imgs || (idAttr && !/search|conv/i.test(idAttr) ? idAttr : '');
      };
      const isGroupRow = row => !!(row.querySelector('.zavatar-group, [class*="group"], .fa-Group')
        || /nhóm|thành viên|cộng đồng/i.test(row.innerText || '')
        || /group/i.test(row.getAttribute('data-id') || ''));
      const matchesTitle = row => {
        const title = getTitle(row);
        return title === target || (title.endsWith('...') && target.startsWith(title.slice(0, -3).trim()));
      };
      const exactMatches = rows.filter(matchesTitle);
      if (exact) {
        if (!exactMatches.length) return {status: 'empty', visibleRows: rows.length};
        let pool = exactMatches;
        const grpPool = pool.filter(isGroupRow);
        if (grpPool.length) pool = grpPool;
        const uniqueIds = new Set(pool.map(getIdentity).filter(Boolean));
        if (pool.length === 1 || uniqueIds.size <= 1) {
          pool[0].setAttribute('data-zp-group-target', '1');
          return {status: 'ok'};
        }
        return {status: 'ambiguous', count: uniqueIds.size};
      }
      const fuzzy = exactMatches.length ? exactMatches : rows.filter(r => getTitle(r).includes(target));
      if (!fuzzy.length) return {status: 'empty', visibleRows: rows.length};
      const grp = fuzzy.find(isGroupRow) || fuzzy[0];
      grp.setAttribute('data-zp-group-target', '1');
      return {status: 'ok'};
    }"""
    picked = None
    for searchPass in range(2):
      if searchPass > 0:
        await asyncio.sleep(0.8)
      try:
        if await clearBtn.is_visible():
          await clearBtn.click(timeout=1500)
          await asyncio.sleep(0.3)
      except Exception:
        pass
      await searchInput.click()
      await page.keyboard.press("Control+A")
      await page.keyboard.press("Backspace")
      await asyncio.sleep(0.35)
      await searchInput.press_sequentially(gname, delay=35)
      for attempt in range(10):
        await asyncio.sleep(0.45)
        picked = await page.evaluate(searchPickJS, {"targetName": gname, "exact": exact})
        if picked.get("status") == "ok" or picked.get("status") == "ambiguous":
          break
        if attempt == 4:
          try:
            await page.keyboard.press("Enter")
          except Exception:
            pass
      if picked and picked.get("status") in ("ok", "ambiguous"):
        break
    if picked and picked.get("status") == "ok":
      targetEl = page.locator('[data-zp-group-target="1"]').first
      if await targetEl.is_visible(timeout=3000):
        await targetEl.click()
        for _ in range(10):
          await asyncio.sleep(0.35)
          if await page.evaluate(headerCheckJS, gname):
            break
        if not await page.evaluate(headerCheckJS, gname):
          try:
            await page.evaluate("""() => document.querySelector('[data-zp-group-target="1"]')?.click()""")
            await asyncio.sleep(1.0)
          except Exception:
            pass
        try:
          if await clearBtn.is_visible():
            await clearBtn.click(timeout=1000)
            await asyncio.sleep(0.2)
        except Exception:
          pass
        await self.log("success", f"Đã Mở Hội Thoại Nhóm: '{gname}'", accountID=accountID)
        return True
    if exact and picked and picked.get("status") == "ambiguous":
      msg = f"Có {picked.get('count', 0)} Nhóm Khác Nhau Cùng Tên '{gname}'."
      _setErr(msg)
      await self.log("warning", f"Ko Xác Định Được Duy Nhất 1 Nhóm Đúng Tên '{gname}' ({msg}).", accountID=accountID)
    else:
      _setErr(f"Ko Tìm Thấy Nhóm '{gname}' Trong Kết Quả Tìm Kiếm Zalo.")
      await self.log("warning", f"Ko Tìm Thấy Nhóm '{gname}' Trong Danh Sách Hội Thoại Zalo", accountID=accountID)
    return False
  async def sendSharedMessageBulk(
    self,
    page: Page,
    targetNames: list,
    messageTemplate: str,
    imagePaths: list = None,
    batchSize: int = 45,
    delayMin: int = 15,
    delayMax: int = 35,
    useRecentDirectly: bool = False,
    maxCount: int = 0,
    accountID: str = None
  ) -> dict:
    sharedTotal = 0
    cleanTargets = [t.strip() for t in (targetNames or []) if t and t.strip()]
    totalGoal = int(maxCount) if (useRecentDirectly and int(maxCount or 0) > 0) else len(cleanTargets)
    if totalGoal <= 0:
      return {"sent": 0, "total": 0}
    try:
      await self.log("info", f"Bắt Đầu Chế Độ Gửi Dạng Chia Sẻ (Forward) Cho {totalGoal} Mục Tiêu...", accountID=accountID)
      openedCloud = False
      try:
        cloudState = await page.evaluate("""() => {
          const norm = (s) => (s || '').replace(/\\u00a0/g, ' ').trim().toLowerCase();
          const isCloudName = (s) => s === 'my documents' || s === 'cloud của tôi' || s === 'tài liệu của tôi';
          const hdrs = Array.from(document.querySelectorAll('.header-title, .chat-title, [class*="header__title"]'));
          for (const h of hdrs) {
            const r = h.getBoundingClientRect();
            if (r && r.width > 0 && r.height > 0 && r.left > 320 && r.top < 120) {
              const first = norm((h.innerText || '').split('\\n')[0]);
              if (isCloudName(first) && document.querySelector('#richInput')) return 'alreadyOpen';
            }
          }
          document.querySelectorAll('[data-zp-cloud-target="1"]').forEach(el => el.removeAttribute('data-zp-cloud-target'));
          const items = document.querySelectorAll('.conv-item');
          for (const it of items) {
            const titleEl = it.querySelector('.conv-item-title__name, .conv-item-title, .truncate') || it;
            const first = norm((titleEl.innerText || '').split('\\n')[0]);
            if (isCloudName(first)) {
              it.setAttribute('data-zp-cloud-target', '1');
              return 'inSidebar';
            }
          }
          return 'notFound';
        }""")
        if cloudState == "alreadyOpen":
          openedCloud = True
        elif cloudState == "inSidebar":
          await page.locator('[data-zp-cloud-target="1"]').first.click(force=True)
          await asyncio.sleep(0.6)
          openedCloud = True
      except Exception:
        openedCloud = False
      if not openedCloud:
        openedCloud = await self._openGroupByName(page, "My Documents", accountID=accountID)
      if not openedCloud:
        openedCloud = await self._openGroupByName(page, "Cloud của tôi", accountID=accountID)
      chatInput = page.locator('#richInput, .chat-input, [contenteditable="true"]').first
      try:
        await chatInput.wait_for(state="visible", timeout=4000)
      except Exception:
        await self.log("error", "Ko Mở Được Ô Nhập Tin Trong 'Cloud Của Tôi / My Documents' Để Tạo Tin Nhắn Gốc", accountID=accountID)
        return {"sent": 0, "total": len(cleanTargets)}
      validFiles = [p for p in (imagePaths or []) if p and os.path.exists(p)]
      if validFiles:
        imgOk = False
        try:
          photoBtn = page.locator(
            'i.fa-Photo_24_Line, .fa-Photo_24_Line, [data-translate-title="STR_SEND_PHOTO"], '
              '[title*="Gửi hình ảnh"], [data-id="btn_SendPhoto"]'
          ).first
          if await photoBtn.is_visible():
            async with page.expect_file_chooser(timeout=4000) as fcInfo:
              await photoBtn.click(force=True)
            fc = await fcInfo.value
            await fc.set_files(validFiles)
            imgOk = True
        except Exception:
          imgOk = False
        if not imgOk:
          fileInput = page.locator('input[type="file"][accept*="image"], input[type="file"]').first
          if await fileInput.count() > 0:
            await fileInput.set_input_files(validFiles)
            imgOk = True
        if imgOk:
          await asyncio.sleep(1.8)
          sendImgBtn = page.locator('.preview-modal div[data-id="btn_Send"], div[data-id="btn_Send"], i.fa-Sent-msg_24_Line').first
          if await sendImgBtn.is_visible():
            await sendImgBtn.click(force=True)
          else:
            await chatInput.click(force=True)
            await page.keyboard.press("Enter")
          await asyncio.sleep(1.5)
      if messageTemplate and messageTemplate.strip():
        content = personalizeText(messageTemplate, name="bạn")
        await chatInput.click(force=True)
        await page.keyboard.press("Control+A")
        await page.keyboard.press("Backspace")
        await asyncio.sleep(0.05)
        await page.keyboard.insert_text(content)
        await asyncio.sleep(0.5)
        await page.keyboard.press("Enter")
        await asyncio.sleep(1.2)
      fnameToUID = {}
      DBGroupNames = set()
      if accountID:
        try:
          with localDBSession() as c:
            c.execute("SELECT userID, name FROM accountFriends WHERE accountID = ?", (accountID,))
            for r in c.fetchall():
              if r["name"] and r["userID"]:
                fnameToUID[str(r["name"]).strip().lower()] = str(r["userID"]).strip()
            c.execute("SELECT name FROM accountGroups WHERE accountID = ?", (accountID,))
            for r in c.fetchall():
              if r["name"]:
                DBGroupNames.add(str(r["name"]).strip().lower())
            c.execute("SELECT name FROM accountConversations WHERE accountID = ? AND COALESCE(isGroup, 0) = 1", (accountID,))
            for r in c.fetchall():
              if r["name"]:
                DBGroupNames.add(str(r["name"]).strip().lower())
        except Exception:
          pass
      step = max(1, min(45, batchSize))
      alreadyPickedRecent = set()
      loopItems = list(range(0, totalGoal, step))
      for bStart in loopItems:
        batchQuota = min(step, totalGoal - bStart)
        batch = cleanTargets[bStart:bStart + step] if not useRecentDirectly else []
        shareModalOpened = False
        lastBubble = page.locator('[id^="bb_msgID_"], .card--text, .card--photo, .chat-item .card').last
        try:
          await lastBubble.wait_for(state="visible", timeout=3000)
          await lastBubble.scroll_into_view_if_needed(timeout=1500)
          await lastBubble.click(button="right", force=True)
          await asyncio.sleep(0.5)
          shareMenuItem = page.locator('.zmenu-item:has-text("Chia sẻ"), div[role="menuitem"]:has-text("Chia sẻ")').first
          try:
            await shareMenuItem.wait_for(state="visible", timeout=2000)
            await shareMenuItem.click(force=True)
            shareModalOpened = True
          except Exception:
            await page.keyboard.press("Escape")
        except Exception:
          pass
        if not shareModalOpened:
          try:
            await lastBubble.hover(force=True)
            await asyncio.sleep(0.5)
            hoverShare = page.locator('[data-translate-title="STR_SHARE"], [title="Chia sẻ"], .fa-Share_24_Line, [data-id*="btn_Share"]').last
            await hoverShare.wait_for(state="visible", timeout=2000)
            await hoverShare.click(force=True)
            shareModalOpened = True
          except Exception:
            pass
        if not shareModalOpened:
          await self.log("warning", "Ko Mở Được Hộp Thoại 'Chia Sẻ' Từ Tin Nhắn Gốc Trong My Documents", accountID=accountID)
          break
        modalSearch = page.locator('.zl-modal__dialog input[type="text"], .zl-modal__dialog input[placeholder*="Tìm"]').first
        try:
          await modalSearch.wait_for(state="visible", timeout=3000)
          await asyncio.sleep(0.7)
        except Exception:
          await self.log("warning", "Ko Thấy Ô Tìm Kiếm Trong Hộp Thoại 'Chia Sẻ'", accountID=accountID)
          await page.keyboard.press("Escape")
          break
        pickedInBatch = 0
        pickedNames = []
        if useRecentDirectly:
          noNewScrolls = 0
          while pickedInBatch < batchQuota and noNewScrolls < 5:
            nextRecent = await page.evaluate("""({ pickedSoFar, dbGroups }) => {
              document.querySelectorAll('[data-zp-share-row="1"]').forEach(el => el.removeAttribute('data-zp-share-row'));
              const modals = Array.from(document.querySelectorAll('.zl-modal__dialog, [role="dialog"]')).filter(m => {
                const r = m.getBoundingClientRect();
                return r && r.width > 200 && r.height > 200;
              });
              const modal = modals[modals.length - 1];
              if (!modal) return null;
              const mRect = modal.getBoundingClientRect();
              const searchEl = modal.querySelector('input[type="text"], input[placeholder*="Tìm"]');
              const minTop = searchEl ? searchEl.getBoundingClientRect().bottom + 4 : mRect.top + 55;
              const maxBottom = mRect.bottom - 50;
              const norm = (s) => String(s || '').normalize('NFC').replace(/\\u00a0/g, ' ').replace(/\\s+/g, ' ').trim();
              const pickedSet = new Set((pickedSoFar || []).map(s => norm(s).toLowerCase()));
              const groupNameSet = new Set((dbGroups || []).map(s => norm(s).toLowerCase()).filter(Boolean));
              try {
                let req = window.__zaloProWPRequire;
                if (!req && window.webpackJsonp) {
                  const id = '__ZPShareGrp' + Date.now();
                  window.webpackJsonp.push([[id], { [id]: function(m, e, r) { req = r; } }, [[id]]]);
                  window.__zaloProWPRequire = req;
                }
                const gStore = req && req('Gm1y')?.default;
                if (gStore && typeof gStore.getGroupsListSync === 'function') {
                  for (const g of (gStore.getGroupsListSync() || [])) {
                    const gn = norm(g?.displayName || g?.name || '').toLowerCase();
                    if (gn) groupNameSet.add(gn);
                  }
                }
              } catch (e) {}
              const skipNames = new Set([
                'my documents', 'cloud của tôi', 'tài liệu của tôi', 'truyền file', 'file transfer',
                'trò chuyện gần đây', 'bạn bè', 'nhóm', 'tất cả', 'đã chọn', 'chia sẻ', 'zalo', 'zalo official account'
              ]);
              const isGroupName = (nameLow) => {
                if (!nameLow) return true;
                if (groupNameSet.has(nameLow)) return true;
                if (nameLow.endsWith('...')) {
                  const pfx = nameLow.slice(0, -3).trim();
                  if (pfx.length >= 4) {
                    for (const g of groupNameSet) {
                      if (g.startsWith(pfx)) return true;
                    }
                  }
                }
                return false;
              };
              const isGroupRow = (el) => {
                const txt = norm(el.innerText).toLowerCase();
                if (txt.includes('thành viên') || txt.includes('members')) return true;
                if (el.querySelector(
                  '.fa-Group_16_Filled, .fa-Community_16_Filled, [class*="group-avatar"], ' +
                  '.zavatar-group, .zavatar-multi, .zavatar-4, [class*="community"], ' +
                  '.group-icon, .community-icon'
                )) return true;
                const imgs = el.querySelectorAll('img');
                if (imgs.length >= 2) return true;
                return false;
              };
              let cands = modal.querySelectorAll('.share-msg__conv-item');
              if (cands.length === 0) {
                cands = modal.querySelectorAll('.create-group__item, [data-id="div_CT_CTItem"], [class*="share-item"]');
              }
              const rows = [];
              if (cands.length > 0) {
                for (const r of cands) rows.push(r);
              } else {
                const chks = modal.querySelectorAll('input[type="checkbox"], [class*="checkbox"], .z-checkbox, [role="checkbox"]');
                for (const c of chks) {
                  let cur = c.parentElement;
                  for (let d = 0; d < 5 && cur && cur !== modal; d++, cur = cur.parentElement) {
                    const cr = cur.getBoundingClientRect();
                    if (cr && cr.width >= 150 && cr.height >= 28 && cr.height <= 95) {
                      rows.push(cur);
                      break;
                    }
                  }
                }
              }
              rows.sort((a, b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top);
              for (const r of rows) {
                const rect = r.getBoundingClientRect();
                if (!rect || rect.width < 120 || rect.height < 26 || rect.height > 105 || rect.top < minTop || rect.bottom > maxBottom) continue;
                if (isGroupRow(r)) continue;
                const lines = (r.innerText || '').split('\\n').map(norm).filter(Boolean);
                if (!lines.length) continue;
                const name = lines[0];
                const low = name.toLowerCase();
                if (!name || skipNames.has(low) || pickedSet.has(low) || isGroupName(low)) continue;
                r.setAttribute('data-zp-share-row', '1');
                return { name, cx: Math.round(rect.left + rect.width / 2), cy: Math.round(rect.top + rect.height / 2) };
              }
              return null;
            }""", {"pickedSoFar": list(alreadyPickedRecent), "dbGroups": list(DBGroupNames)})
            if nextRecent and nextRecent.get("name"):
              rname = nextRecent["name"]
              await page.locator('[data-zp-share-row="1"]').first.click(force=True)
              alreadyPickedRecent.add(rname.lower())
              pickedInBatch += 1
              pickedNames.append(rname)
              await self.log(
                "info",
                f"[{sharedTotal + pickedInBatch}/{totalGoal}] Đã Tích Chọn Người Gần Nhất: '{rname}' Trong Hộp Thoại Chia Sẻ",
                accountID=accountID
              )
              noNewScrolls = 0
              await asyncio.sleep(0.25)
            else:
              noNewScrolls += 1
              try:
                mBox = await page.locator('.zl-modal__dialog, [role="dialog"]').last.bounding_box()
                if mBox:
                  await page.mouse.move(mBox["x"] + mBox["width"] * 0.35, mBox["y"] + mBox["height"] * 0.55)
                  await page.mouse.wheel(0, 360)
                  await asyncio.sleep(0.45)
              except Exception:
                break
        else:
          for idxInBatch, tname in enumerate(batch, start=1):
            try:
              aliases = [tname]
              tUID = fnameToUID.get(tname.strip().lower(), "")
              if tUID:
                try:
                  miniNames = await page.evaluate("""(UID) => {
                    let req = window.__zaloProWPRequire;
                    if (!req && window.webpackJsonp) {
                      try {
                        const id = '__ZPShareMini' + Date.now();
                        window.webpackJsonp.push([[id], { [id]: function(m, e, r) { req = r; } }, [[id]]]);
                        window.__zaloProWPRequire = req;
                      } catch (e) {}
                    }
                    const out = [];
                    const m = req && req('UiPd')?.default?.getMiniInfo ? req('UiPd').default.getMiniInfo(String(UID)) : null;
                    if (m?.dName) out.push(String(m.dName).trim());
                    if (m?.zName) out.push(String(m.zName).trim());
                    try {
                      const raw = localStorage.getItem('0_' + UID);
                      if (raw) {
                        const o = JSON.parse(raw);
                        if (o?.dName) out.push(String(o.dName).trim());
                        if (o?.zName) out.push(String(o.zName).trim());
                      }
                    } catch (e) {}
                    return Array.from(new Set(out.filter(Boolean)));
                  }""", tUID) or []
                  for mn in miniNames:
                    if mn not in aliases:
                      aliases.append(mn)
                except Exception:
                  pass
              searchCandidates = list(dict.fromkeys(([aliases[1]] if len(aliases) > 1 else []) + aliases))
              foundRow = False
              for qName in searchCandidates:
                await modalSearch.click(force=True)
                try:
                  await modalSearch.fill("")
                except Exception:
                  pass
                await page.keyboard.press("Control+A")
                await page.keyboard.press("Backspace")
                await asyncio.sleep(0.08)
                await page.keyboard.insert_text(qName)
                await page.keyboard.press("Space")
                await page.keyboard.press("Backspace")
                for _ in range(12):
                  await asyncio.sleep(0.15)
                  foundRow = await page.evaluate("""(aliasesList) => {
                    document.querySelectorAll('[data-zp-share-row="1"]').forEach(el => el.removeAttribute('data-zp-share-row'));
                    const modals = Array.from(document.querySelectorAll('.zl-modal__dialog, [role="dialog"]')).filter(m => {
                      const r = m.getBoundingClientRect();
                      return r && r.width > 200 && r.height > 200;
                    });
                    const modal = modals[modals.length - 1];
                    if (!modal) return false;
                    const mRect = modal.getBoundingClientRect();
                    const searchEl = modal.querySelector('input[type="text"], input[placeholder*="Tìm"]');
                    const minTop = searchEl ? searchEl.getBoundingClientRect().bottom - 2 : mRect.top + 50;
                    const maxBottom = mRect.bottom - 45;
                    const norm = (s) => String(s || '').normalize('NFC').replace(/\\u00a0/g, ' ').replace(/\\s+/g, ' ').trim().toLowerCase();
                    const targets = (aliasesList || []).map(norm).filter(Boolean);
                    const isMatch = (raw) => {
                      const lines = (raw || '').split('\\n').map(norm).filter(Boolean);
                      if (!lines.length) return false;
                      const first = lines[0];
                      if (first === 'my documents' || first === 'cloud của tôi' || first === 'tài liệu của tôi' || first === 'truyền file') return false;
                      return targets.some(t => first === t || (first.endsWith('...') && t.startsWith(first.slice(0, -3).trim())) || lines.some(l => l === t || (l.includes('tên zalo') && l.includes(t))));
                    };
                    const isGroupRow = (el) => {
                      const txt = norm(el.innerText);
                      if (txt.includes('thành viên') || txt.includes('members')) return true;
                      if (el.querySelector('.fa-Group_16_Filled, [class*="group-avatar"], .zavatar-group')) return true;
                      return false;
                    };
                    const rows = modal.querySelectorAll('.share-msg__conv-item, .create-group__item, [data-id="div_CT_CTItem"], [class*="conv-item"], [class*="share-item"], [class*="list-item"], [class*="item"]');
                    for (const r of rows) {
                      const rect = r.getBoundingClientRect();
                      if (!rect || rect.width < 100 || rect.height < 26 || rect.height > 110 || rect.top < minTop || rect.bottom > maxBottom) continue;
                      if (isGroupRow(r)) continue;
                      if (isMatch(r.innerText)) {
                        r.setAttribute('data-zp-share-row', '1');
                        return true;
                      }
                    }
                    const leaves = modal.querySelectorAll('span, div');
                    for (const el of leaves) {
                      if (el.children.length > 3) continue;
                      const rect = el.getBoundingClientRect();
                      if (!rect || rect.width <= 0 || rect.height <= 0 || rect.top < minTop || rect.bottom > maxBottom || rect.height > 65) continue;
                      if (isMatch(el.innerText)) {
                        let row = el;
                        let cur = el.parentElement;
                        while (cur && cur !== modal) {
                          const cr = cur.getBoundingClientRect();
                          if (cr && cr.width >= 150 && cr.height >= 28 && cr.height <= 100) {
                            row = cur;
                            if (cur.querySelector('input[type="checkbox"], [class*="checkbox"], .z-checkbox, i.fa-Check')) break;
                          }
                          cur = cur.parentElement;
                        }
                        if (isGroupRow(row)) continue;
                        row.setAttribute('data-zp-share-row', '1');
                        return true;
                      }
                    }
                    return false;
                  }""", aliases)
                  if foundRow:
                    break
                if foundRow:
                  break
              if foundRow:
                await page.locator('[data-zp-share-row="1"]').first.click(force=True)
                pickedInBatch += 1
                pickedNames.append(tname)
                await self.log("info", f"[{bStart + idxInBatch}/{totalGoal}] Đã Tích Chọn Người Nhận '{tname}' Trong Hộp Thoại Chia Sẻ", accountID=accountID)
                await asyncio.sleep(0.3)
              else:
                await self.log("warning", f"[{bStart + idxInBatch}/{totalGoal}] Ko Tìm Thấy '{tname}' Trong Hộp Thoại Chia Sẻ, Bỏ Qua", accountID=accountID)
            except Exception:
              pass
        confirmShare = page.locator(
          '.zl-modal__dialog [data-id="btn_Share"], '
            '.zl-modal__dialog .z--btn--v2:has-text("Chia sẻ"), '
            '.zl-modal__dialog button:has-text("Chia sẻ"), '
            '.zl-modal__dialog .z--btn--v2.btn-primary'
        ).last
        if pickedInBatch > 0 and await confirmShare.is_visible():
          await confirmShare.click(force=True)
          sharedTotal += pickedInBatch
          namesPreview = ", ".join(pickedNames[:10]) + ("..." if len(pickedNames) > 10 else "")
          await self.log("success", f"Đã Chia Sẻ (Forward) Gộp 1 Lượt Thành Công Cho {pickedInBatch} Bạn Bè ({namesPreview})!", accountID=accountID)
          await asyncio.sleep(2.5)
          if bStart + step < totalGoal:
            dMin = max(3, min(int(delayMin or 15), int(delayMax or 35)))
            dMax = max(dMin, int(delayMax or 35))
            waitS = random.randint(dMin, dMax)
            await self.log("info", f"Nghỉ {waitS} Giây Trước Khi Chia Sẻ Lô Tiếp Theo...", accountID=accountID)
            await asyncio.sleep(waitS)
        else:
          await self.log("warning", f"Lượt Chia Sẻ Này Chọn Được {pickedInBatch}/{batchQuota} Bạn Bè, Đóng Hộp Thoại", accountID=accountID)
          await page.keyboard.press("Escape")
          await asyncio.sleep(0.5)
      await self.log("success", f"Hoàn Tất Gửi Dạng Chia Sẻ (Forward): Đã Gửi Tới {sharedTotal}/{totalGoal} Mục Tiêu", accountID=accountID)
    except Exception as e:
      await self.log("error", f"Lỗi Khi Gửi Tin Dạng Chia Sẻ: {e}", accountID=accountID)
    return {"sent": sharedTotal, "total": totalGoal}
  async def closeCampaignBrowsers(self):
    accIDs = list(self.activeCampaignAccounts)
    for accountID in accIDs:
      try:
        await browserManager.closeAccount(accountID)
      except Exception:
        pass
  async def runCampaign(self, campaignID: str):
    self._mainLoop = asyncio.get_running_loop()
    with localDBSession() as c:
      c.execute("SELECT * FROM campaigns WHERE id = ?", (campaignID,))
      campRaw = c.fetchone()
      if not campRaw:
        return
      camp = dict(campRaw)
      c.execute("SELECT COUNT(*) FROM campaignTargets WHERE campaignID = ? AND status = 'pending'", (campaignID,))
      pendingCount = c.fetchone()[0]
    try:
      rawAccountIDs = json.loads(camp["selectedAccounts"])
    except Exception:
      rawAccountIDs = []
    accountIDs = []
    skippedLoggedOut = []
    if rawAccountIDs:
      with localDBSession() as c:
        placeholders = ",".join("?" for _ in rawAccountIDs)
        c.execute(f"SELECT id, name, phone, status FROM accounts WHERE id IN ({placeholders})", rawAccountIDs)
        rowMap = {str(r["id"]): dict(r) for r in c.fetchall()}
      for accountID in rawAccountIDs:
        r = rowMap.get(str(accountID))
        if r and (r.get("status") or "") == "loggedIn":
          accountIDs.append(str(accountID))
        else:
          label = ((r.get("name") or r.get("phone")) if r else str(accountID)[:6]) or str(accountID)[:6]
          skippedLoggedOut.append(str(label).strip())
    if skippedLoggedOut:
      await self.log(
        "warning",
        f"Bỏ Qua {len(skippedLoggedOut)} Tài Khoản Chưa Đăng Nhập Trong Chiến Dịch '{camp['name']}': {', '.join(skippedLoggedOut)}",
        campaignID=campaignID
      )
    if not accountIDs or pendingCount == 0:
      await self.log("warning", "Chiến Dịch Ko Có Tài Khoản Đã Đăng Nhập Hoặc Ko Còn Data Chưa Gửi", campaignID=campaignID)
      return
    self.isRunning = True
    self.isPaused = False
    self.activeCampaignAccounts = list(accountIDs)
    with localDBSession(commit=True) as c:
      c.execute("UPDATE campaigns SET status = 'running' WHERE id = ?", (campaignID,))
    numWorkers = resolveCampaignWorkerCount(camp.get("threads"), len(accountIDs))
    dailyLimit = int(camp.get("dailyLimit") or 0)
    delayMin = int(camp.get("delayMin") or 25)
    delayMax = int(camp.get("delayMax") or 50)
    isHeadless = bool(camp.get("isHeadless", 0))
    splitMode = (camp.get("dataSplitMode") or "split").strip().lower()
    imagePath = camp.get("imagePath") or ""
    friendMessage = camp.get("friendMessage", "")
    autoAddFriend = bool(camp.get("autoAddFriend", 1))
    autoRename = bool(camp.get("autoRename", 1))
    autoTag = camp.get("autoTag", "")
    spintaxContent = camp.get("spintaxContent", "")
    await self.log(
      "info",
      f"Khởi Động Chiến Dịch '{camp['name']}' Với {pendingCount} SĐT, {len(accountIDs)} Tài Khoản Zalo, Chạy Song Song {numWorkers} Luồng...",
      campaignID=campaignID
    )
    DBLock = asyncio.Lock()
    workerAccountsMap = {w: [] for w in range(numWorkers)}
    for idx, accID in enumerate(accountIDs):
      workerAccountsMap[idx % numWorkers].append(accID)
    async def workerTask(workerID: int, assignedAccs: list):
      accCursor = 0
      currentPage = None
      currentAccID = None
      disabledForWorker = set()
      try:
        while self.isRunning:
          if not licenseManager.isValid:
            await self.log("error", "Bản Quyền Ko Hợp Lệ Hoặc Đã Hết Hạn. Dừng Chiến Dịch!", campaignID=campaignID)
            self.isRunning = False
            break
          while self.isPaused and self.isRunning:
            await asyncio.sleep(2)
          if not self.isRunning:
            break
          availableAccs = [accountID for accountID in assignedAccs if accountID not in disabledForWorker]
          if not availableAccs:
            await self.log("warning", f"[Luồng {workerID + 1}] Ko Còn Tài Khoản Khả Dụng Nào Cho Luồng Này", campaignID=campaignID)
            break
          todayPrefix = datetime.datetime.now().strftime("%Y-%m-%d")
          if currentAccID is None or currentAccID in disabledForWorker:
            currentAccID = availableAccs[accCursor % len(availableAccs)]
            accCursor += 1
          if dailyLimit > 0:
            async with DBLock:
              with localDBSession() as c:
                c.execute(
                  "SELECT COUNT(*) FROM campaignTargets WHERE assignedAccountID = ? AND status = 'sent' AND sentAt LIKE ?",
                  (currentAccID, f"{todayPrefix}%")
                )
                sentToday = c.fetchone()[0]
            if sentToday >= dailyLimit:
              await self.log("info", f"[Luồng {workerID + 1}] Tài Khoản {currentAccID[:6]} Đã Đạt Giới Hạn {dailyLimit} Tin/Ngày. Chuyển Tài Khoản Tiếp Theo...", campaignID=campaignID)
              disabledForWorker.add(currentAccID)
              if currentPage:
                try:
                  await browserManager.closeAccount(currentAccID)
                except Exception:
                  pass
                currentPage = None
              currentAccID = None
              continue
          target = None
          async with DBLock:
            with localDBSession(commit=True) as c:
              c.execute(
                "SELECT * FROM campaignTargets WHERE campaignID = ? AND status = 'pending' AND (assignedAccountID IS NULL OR assignedAccountID = ?) ORDER BY id ASC LIMIT 1",
                (campaignID, currentAccID)
              )
              row = c.fetchone()
              if row:
                target = dict(row)
                c.execute("UPDATE campaignTargets SET status = 'processing', assignedAccountID = ? WHERE id = ?", (currentAccID, target["id"]))
          if not target:
            break
          if currentPage is None or currentPage.is_closed():
            currentPage = None
            async with DBLock:
              with localDBSession() as c:
                c.execute("SELECT p.* FROM accounts a LEFT JOIN proxies p ON a.proxyID = p.id WHERE a.id = ?", (currentAccID,))
                proxyRow = c.fetchone()
            proxyDict = dict(proxyRow) if proxyRow and proxyRow["host"] else None
            try:
              currentPage = await browserManager.launchAccount(currentAccID, proxy=proxyDict, headless=isHeadless)
              if "chat.zalo.me" not in currentPage.url:
                await currentPage.goto("https://chat.zalo.me/", wait_until="domcontentloaded")
              await browserManager.ensurePageLoggedIn(currentPage, currentAccID)
              isReady = await self._waitForZaloReady(currentPage, timeout=30, accountID=currentAccID)
              if not isReady:
                loggedOutNow = await self._isPageLoggedOut(currentPage)
                await self.log("warning", f"[Luồng {workerID + 1}] Tài Khoản {currentAccID[:6]} Chưa Sẵn Sàng Zalo Web (Chưa Đăng Nhập Hoặc Mạng Chậm)!", accountID=currentAccID)
                failedAccID = currentAccID
                disabledForWorker.add(failedAccID)
                async with DBLock:
                  with localDBSession(commit=True) as c:
                    if splitMode == "all":
                      c.execute("UPDATE campaignTargets SET status = 'pending' WHERE id = ?", (target["id"],))
                    else:
                      c.execute("UPDATE campaignTargets SET status = 'pending', assignedAccountID = NULL WHERE id = ?", (target["id"],))
                if loggedOutNow:
                  await browserManager.handleAccountLoggedOut(failedAccID, closeBrowser=True)
                else:
                  try:
                    await browserManager.closeAccount(failedAccID)
                  except Exception:
                    pass
                currentPage = None
                currentAccID = None
                continue
            except AccountLoggedOutError as loErr:
              failedAccID = currentAccID
              disabledForWorker.add(failedAccID)
              async with DBLock:
                with localDBSession(commit=True) as c:
                  if splitMode == "all":
                    c.execute("UPDATE campaignTargets SET status = 'pending' WHERE id = ?", (target["id"],))
                  else:
                    c.execute("UPDATE campaignTargets SET status = 'pending', assignedAccountID = NULL WHERE id = ?", (target["id"],))
              await self.log("warning", f"[Luồng {workerID + 1}] {loErr} Trả SĐT {target['targetPhone']} Về Hàng Đợi...", accountID=failedAccID, campaignID=campaignID)
              currentPage = None
              currentAccID = None
              continue
            except Exception as launchErr:
              await self.log("error", f"[Luồng {workerID + 1}] Lỗi Mở Trình Duyệt Cho Tài Khoản {currentAccID[:6]}: {launchErr}", accountID=currentAccID)
              disabledForWorker.add(currentAccID)
              async with DBLock:
                with localDBSession(commit=True) as c:
                  if splitMode == "all":
                    c.execute("UPDATE campaignTargets SET status = 'pending' WHERE id = ?", (target["id"],))
                  else:
                    c.execute("UPDATE campaignTargets SET status = 'pending', assignedAccountID = NULL WHERE id = ?", (target["id"],))
              currentPage = None
              currentAccID = None
              continue
          try:
            await browserManager.checkPageStillLoggedIn(currentPage, currentAccID)
            res = await self.sendMessageToPhone(
              page=currentPage,
              phone=target["targetPhone"],
              messageTemplate=spintaxContent,
              targetName=target["targetName"] or "",
              autoAddFriend=autoAddFriend,
              friendMessage=friendMessage,
              autoRename=autoRename,
              autoTag=autoTag,
              imagePath=imagePath,
              accountID=currentAccID
            )
          except AccountLoggedOutError as loErr:
            res = {"status": "accountNotLoggedIn", "message": str(loErr), "alreadyHandled": True}
          if res["status"] in ("accountNotLoggedIn", "accountRateLimited", "rateLimited", "timeout"):
            failedAccID = currentAccID
            disabledForWorker.add(failedAccID)
            currentPage = None
            currentAccID = None
            async with DBLock:
              with localDBSession(commit=True) as c:
                if splitMode == "all":
                  c.execute(
                    "UPDATE campaignTargets SET status = 'pending', resultMessage = ? WHERE id = ?",
                    (res.get("message") or "", target["id"])
                  )
                else:
                  c.execute(
                    "UPDATE campaignTargets SET status = 'pending', assignedAccountID = NULL, resultMessage = ? WHERE id = ?",
                    (res.get("message") or "", target["id"])
                  )
            if res["status"] == "accountNotLoggedIn" and failedAccID:
              if not res.get("alreadyHandled"):
                await browserManager.handleAccountLoggedOut(failedAccID, closeBrowser=True)
              await self.log(
                "warning",
                f"[Luồng {workerID + 1}] Tài Khoản {failedAccID[:6]} Đã Bị Đăng Xuất Giữa Chừng! Trả SĐT {target['targetPhone']} Về Hàng Đợi...",
                accountID=failedAccID,
                campaignID=campaignID,
              )
            else:
              try:
                await browserManager.closeAccount(failedAccID)
              except Exception:
                pass
            continue
          nowStr = datetime.datetime.now().isoformat()
          updatedName = res.get("realZaloName") or target["targetName"] or ""
          async with DBLock:
            with localDBSession(commit=True) as c:
              c.execute(
                "UPDATE campaignTargets SET targetName = ?, status = ?, resultMessage = ?, sentAt = ?, assignedAccountID = ? WHERE id = ?",
                (updatedName, res["status"], res["message"], nowStr, currentAccID or target.get("assignedAccountID"), target["id"])
              )
              c.execute("SELECT COUNT(*) FROM campaignTargets WHERE campaignID = ? AND status IN ('sent', 'strangerBlocked', 'noZalo', 'failed')", (campaignID,))
              doneCount = c.fetchone()[0]
              c.execute("SELECT COUNT(*) FROM campaignTargets WHERE campaignID = ?", (campaignID,))
              totalCount = c.fetchone()[0]
              nextAccs = [accountID for accountID in assignedAccs if accountID not in disabledForWorker]
              hasMoreForWorker = False
              if nextAccs:
                placeholders = ",".join("?" for _ in nextAccs)
                c.execute(
                  f"SELECT COUNT(*) FROM campaign_targets WHERE campaign_id = ? AND status = 'pending' AND (assigned_account_id IS NULL OR assigned_account_id IN ({placeholders}))",
                  (campaignID, *nextAccs)
                )
                hasMoreForWorker = c.fetchone()[0] > 0
          await self.log(
            "info",
            f"[Luồng {workerID + 1}] Tiến Độ Chiến Dịch '{camp['name']}': Đã Xử Lý {doneCount}/{totalCount} SĐT",
            accountID=currentAccID,
            campaignID=campaignID,
            event="campaignProgress"
          )
          if not hasMoreForWorker:
            break
          if self.isRunning:
            dLo = max(1, min(delayMin, delayMax))
            dHi = max(dLo, delayMax)
            delay = random.randint(dLo, dHi)
            await self.log("info", f"[Luồng {workerID + 1}] Nghỉ {delay}S Trước Khi Gửi Số Tiếp Theo...", accountID=currentAccID)
            for _ in range(delay):
              if not self.isRunning:
                break
              await asyncio.sleep(1)
      finally:
        if currentAccID:
          try:
            await browserManager.closeAccount(currentAccID)
          except Exception:
            pass
    try:
      tasks = [
        asyncio.create_task(workerTask(w, workerAccountsMap[w]))
        for w in range(numWorkers)
      ]
      await asyncio.gather(*tasks, return_exceptions=True)
    finally:
      remaining = 0
      try:
        with localDBSession(commit=True) as c:
          if splitMode == "all":
            c.execute("UPDATE campaignTargets SET status = 'pending' WHERE campaignID = ? AND status = 'processing'", (campaignID,))
          else:
            c.execute("UPDATE campaignTargets SET status = 'pending', assignedAccountID = NULL WHERE campaignID = ? AND status = 'processing'", (campaignID,))
          c.execute("SELECT COUNT(*) FROM campaignTargets WHERE campaignID = ? AND status = 'pending'", (campaignID,))
          remaining = c.fetchone()[0]
          if remaining == 0:
            c.execute("UPDATE campaigns SET status = 'completed' WHERE id = ?", (campaignID,))
          else:
            c.execute("UPDATE campaigns SET status = 'paused' WHERE id = ?", (campaignID,))
      except Exception:
        pass
      if remaining == 0:
        await self.log("success", f"Chiến Dịch '{camp['name']}' Đã Hoàn Thành 100% Mục Tiêu!", campaignID=campaignID, event="campaignProgress")
      else:
        await self.log("info", f"Chiến Dịch '{camp['name']}' Đã Tạm Dừng. Còn {remaining} SĐT Chưa Gửi", campaignID=campaignID, event="campaignProgress")
      self.isRunning = False
      self.isPaused = False
      try:
        await self.closeCampaignBrowsers()
      except Exception:
        pass
      self.activeCampaignAccounts = []
  def stopCampaign(self):
    self.isRunning = False
    self.isPaused = False
    try:
      runningLoop = asyncio.get_running_loop()
      runningLoop.create_task(self.closeCampaignBrowsers())
      return
    except RuntimeError:
      pass
    if self._mainLoop and self._mainLoop.isRunning():
      try:
        asyncio.run_coroutine_threadsafe(self.closeCampaignBrowsers(), self._mainLoop)
      except Exception:
        pass
  def pauseCampaign(self):
    self.isPaused = True
  def resumeCampaign(self):
    self.isPaused = False
zaloEngine = ZaloEngine()