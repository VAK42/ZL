from client.automation.spintax import personalizeText
from client.core.database import getLocalDB
from playwright.async_api import Page
import mimetypes
import asyncio
import base64
import random
import os
class FriendsCareMixin:
  async def acceptPendingFriends(
    self,
    page: Page,
    maxCount: int = 20,
    delaySec: int = 3,
    welcomeMessage: str = "",
    accountID: str = None
  ) -> int:
    accepted = 0
    try:
      await self.log("info", f"Bắt Đầu Quét Danh Sách Lời Mời Kết Bạn Đang Chờ Duyệt (Tối Đa: {maxCount})...", accountID=accountID)
      await self._waitForZaloReady(page, timeout=25, accountID=accountID)
      try:
        takeoverBtn = page.locator(
          '.zl-modal__dialog button:has-text("Tiếp tục"), '
          '.zl-modal__dialog .z--btn--v2:has-text("Tiếp tục"), '
          'button:has-text("Sử dụng tại đây")'
        ).first
        if await takeoverBtn.is_visible():
          await takeoverBtn.click(force=True)
          await asyncio.sleep(1.0)
      except Exception:
        pass
      opened = await self._openFriendRequestsPanel(page, accountID=accountID)
      if not opened:
        await self.log("error", "Ko Thể Mở Mục 'Lời Mời Kết Bạn' Trên Zalo Web. Dừng Tiến Trình Duyệt Kết Bạn", accountID=accountID)
        return 0
      try:
        clickedMore = await page.evaluate("""() => {
          const norm = (s) => (s || '').replace(/\\u00a0/g, ' ').trim().toLowerCase();
          let suggestTop = Infinity;
          for (const h of document.querySelectorAll('div, span, p, h3, h4')) {
            const t = norm(h.innerText);
            if (t.startsWith('gợi ý kết bạn') && h.children.length <= 3) {
              const r = h.getBoundingClientRect();
              if (r && r.height > 0 && r.height < 60 && r.top > 80) {
                suggestTop = Math.min(suggestTop, r.top);
              }
            }
          }
          const cands = document.querySelectorAll('button, div.z--btn, div.z--btn--v2, [role="button"], span, div');
          for (const el of cands) {
            if (el.closest('.zl-modal__dialog, [role="dialog"]')) continue;
            if (norm(el.innerText) !== 'xem thêm') continue;
            const childSame = Array.from(el.children).some(c => norm(c.innerText) === 'xem thêm');
            if (childSame) continue;
            const style = window.getComputedStyle(el);
            if (!style || style.display === 'none' || style.visibility === 'hidden' || parseFloat(style.opacity || '1') === 0) continue;
            const rect = el.getBoundingClientRect();
            if (!rect || rect.width < 40 || rect.width > 260 || rect.height < 18 || rect.height > 56 || rect.left < 260) continue;
            if (rect.top >= suggestTop) continue;
            el.click();
            return true;
          }
          return false;
        }""")
        if clickedMore:
          await asyncio.sleep(0.8)
      except Exception:
        pass
      async def _confirmFriendOptionsModal(maxWaitSec: float = 6.0) -> str:
        modalFriendName = ""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + maxWaitSec
        clickAttempts = 0
        async def _scanConfirmModal():
          return await page.evaluate("""() => {
            document.querySelectorAll('[zpConfirmFriend="1"]').forEach(el => el.removeAttribute('zpConfirmFriend'));
            const norm = (s) => (s || '').replace(/\\u00a0/g, ' ').trim();
            const skipLines = new Set([
              'tùy chọn bạn bè', 'vừa kết bạn', 'xác nhận', 'xong', 'hoàn tất', 'đóng', 'hủy',
              'confirm', 'done', 'cancel', 'close', 'friend options',
              'chặn người này xem nhật ký của tôi', 'ẩn nhật ký của người này'
            ]);
            const btns = document.querySelectorAll(
              '.zl-modal__dialog button, .zl-modal__dialog div.z--btn, .zl-modal__dialog div.z--btn--v2, ' +
              '[role="dialog"] button, [role="dialog"] div.z--btn--v2, [role="dialog"] div.z--btn, ' +
              'button, div.z--btn--v2, div.z--btn, [role="button"]'
            );
            for (const b of btns) {
              const style = window.getComputedStyle(b);
              if (!style || style.display === 'none' || style.visibility === 'hidden' || parseFloat(style.opacity || '1') === 0) continue;
              const rect = b.getBoundingClientRect();
              if (!rect || rect.width < 36 || rect.height < 20) continue;
              const bTxt = norm(b.innerText).toLowerCase();
              if (bTxt !== 'xác nhận' && bTxt !== 'xong' && bTxt !== 'hoàn tất' && bTxt !== 'confirm' && bTxt !== 'done') continue;
              let dlg = b.closest('.zl-modal__dialog, [role="dialog"], [class*="modal"], [class*="popup"]');
              if (!dlg) {
                let cur = b.parentElement;
                for (let d = 0; d < 12 && cur; d++, cur = cur.parentElement) {
                  const t = norm(cur.innerText).toLowerCase();
                  if (t.includes('tùy chọn bạn bè') || t.includes('vừa kết bạn') || t.includes('nhật ký của tôi') || t.includes('friend options')) {
                    dlg = cur;
                    break;
                  }
                }
              }
              if (!dlg) continue;
              let extractedName = '';
              const lines = (dlg.innerText || '').split('\\n').map(norm).filter(Boolean);
              for (const ln of lines) {
                if (!skipLines.has(ln.toLowerCase()) && ln.length >= 2 && ln.length <= 60) {
                  extractedName = ln;
                  break;
                }
              }
              b.setAttribute('zpConfirmFriend', '1');
              return { found: true, name: extractedName };
            }
            return { found: false, name: '' };
          }""")
        while loop.time() < deadline:
          try:
            res = await _scanConfirmModal()
            if res and res.get("found"):
              if res.get("name"):
                modalFriendName = res["name"]
              clickAttempts += 1
              await asyncio.sleep(0.15)
              confirmBtn = page.locator('[zpConfirmFriend="1"]').first
              try:
                if clickAttempts == 1:
                  await confirmBtn.click(timeout=1500)
                elif clickAttempts == 2:
                  await confirmBtn.click(force=True, timeout=1500)
                else:
                  await page.evaluate("""() => {
                    const el = document.querySelector('[zpConfirmFriend="1"]');
                    if (el) el.click();
                  }""")
              except Exception:
                try:
                  await confirmBtn.click(force=True, timeout=1500)
                except Exception:
                  pass
              await asyncio.sleep(0.45)
              stillOpen = await _scanConfirmModal()
              if not (stillOpen and stillOpen.get("found")):
                return modalFriendName
              if clickAttempts >= 4:
                return modalFriendName
              continue
          except Exception:
            pass
          await asyncio.sleep(0.25)
        return modalFriendName
      async def _dismissProfileModalIfOpen():
        try:
          closed = await page.evaluate("""() => {
            const dlgs = document.querySelectorAll('.zl-modal__dialog, [role="dialog"]');
            for (const d of dlgs) {
              const t = (d.innerText || '').toLowerCase();
              if (t.includes('thông tin tài khoản') || t.includes('thông tin cá nhân')) {
                const closeBtn = d.querySelector('[data-id*="close"], .zl-modal__dialog__header i, .fa-close, [class*="close"]');
                if (closeBtn) { closeBtn.click(); return true; }
                return 'escape';
              }
            }
            return false;
          }""")
          if closed == "escape":
            await page.keyboard.press("Escape")
          if closed:
            await asyncio.sleep(0.4)
        except Exception:
          pass
      async def _findNextAcceptBtn() -> dict:
        return await page.evaluate("""() => {
          document.querySelectorAll('[zpAccept="1"]').forEach(el => el.removeAttribute('zpAccept'));
          const norm = (s) => (s || '').replace(/\\u00a0/g, ' ').trim().toLowerCase();
          const acceptLabels = new Set(['đồng ý', 'chấp nhận', 'accept']);
          const skipWords = new Set(['đồng ý', 'chấp nhận', 'accept', 'từ chối', 'bỏ qua', 'nhắn tin', 'xem thêm', 'lời mời kết bạn']);
          const isVisibleBtn = (el) => {
            if (!el || el.closest('.zl-modal__dialog, [role="dialog"]')) return false;
            const style = window.getComputedStyle(el);
            if (!style || style.display === 'none' || style.visibility === 'hidden' || parseFloat(style.opacity || '1') === 0) return false;
            const rect = el.getBoundingClientRect();
            return !!(rect && rect.width >= 36 && rect.width <= 240 && rect.height >= 20 && rect.height <= 64 && rect.left >= 260);
          };
          for (const card of document.querySelectorAll('.card-wrapper.received--friend, [data-id="div_TabCT_FrdReqItem"]')) {
            const btns = card.querySelectorAll('.card-cta .z--btn--v2, [data-id="btn_TabCT_FrdReqItemAccept"], button, div.z--btn--v2');
            for (const b of btns) {
              if (!isVisibleBtn(b)) continue;
              const txt = norm(b.innerText);
              const hasKey = !!b.querySelector('[data-translate-inner="STR_CONFIRM_DIALOG_ACCEPT"]');
              const isDataAccept = (b.getAttribute('data-id') || '') === 'btn_TabCT_FrdReqItemAccept';
              if (acceptLabels.has(txt) || hasKey || isDataAccept) {
                const nameEl = card.querySelector('.card-name .name, .fr-title .truncate');
                const fname = (nameEl && (nameEl.textContent || '').trim()) || 'bạn';
                b.setAttribute('zpAccept', '1');
                return { found: true, name: fname };
              }
            }
          }
          let suggestTop = Infinity;
          for (const h of document.querySelectorAll('div, span, p, h3, h4')) {
            const t = norm(h.innerText);
            if (t.startsWith('gợi ý kết bạn') && h.children.length <= 3) {
              const r = h.getBoundingClientRect();
              if (r && r.height > 0 && r.height < 60 && r.top > 80) {
                suggestTop = Math.min(suggestTop, r.top);
              }
            }
          }
          const cands = Array.from(document.querySelectorAll('button, div.z--btn, div.z--btn--v2, [data-id*="btn_Accept"], [role="button"]'));
          for (const el of cands) {
            if (!isVisibleBtn(el)) continue;
            const rect = el.getBoundingClientRect();
            if (rect.top >= suggestTop) continue;
            const txt = norm(el.innerText);
            const dataId = (el.getAttribute('data-id') || '').toLowerCase();
            const isAcceptText = acceptLabels.has(txt);
            const isAcceptDataId = dataId.includes('accept') && (!txt || isAcceptText);
            if (!isAcceptText && !isAcceptDataId) continue;
            const innerBtn = el.querySelector('button, div.z--btn, div.z--btn--v2, [role="button"]');
            if (innerBtn && innerBtn !== el && acceptLabels.has(norm(innerBtn.innerText))) continue;
            let fname = 'bạn';
            let card = el.closest('[class*="friend-center-item"], [class*="request-item"], [class*="card-item"], [class*="friend-item"], [class*="card-wrapper"]');
            if (!card) {
              let cur = el.parentElement;
              for (let d = 0; d < 6 && cur; d++, cur = cur.parentElement) {
                const r = cur.getBoundingClientRect();
                if (r && r.width >= 180 && r.height >= 65 && r.height <= 360) {
                  card = cur;
                  break;
                }
              }
            }
            if (card && card.innerText) {
              const lines = card.innerText.split('\\n').map(s => s.replace(/\\u00a0/g, ' ').trim()).filter(Boolean);
              for (const ln of lines) {
                if (!skipWords.has(norm(ln)) && ln.length >= 2 && ln.length <= 60) {
                  fname = ln;
                  break;
                }
              }
            }
            el.setAttribute('zpAccept', '1');
            return { found: true, name: fname };
          }
          return { found: false, name: '' };
        }""")
      await _dismissProfileModalIfOpen()
      await asyncio.sleep(0.4)
      await _confirmFriendOptionsModal(maxWaitSec=1.0)
      noMoreScrolls = 0
      for _ in range(maxCount * 3):
        if accepted >= maxCount:
          break
        hit = await _findNextAcceptBtn()
        if not (hit and hit.get("found")):
          await _confirmFriendOptionsModal(maxWaitSec=0.5)
          noMoreScrolls += 1
          if noMoreScrolls > 2:
            break
          await page.mouse.move(720, 420)
          await page.mouse.wheel(0, 650)
          await asyncio.sleep(1.0)
          continue
        noMoreScrolls = 0
        friendName = hit.get("name") or "bạn"
        btn = page.locator('[zpAccept="1"]').first
        try:
          await btn.scroll_into_view_if_needed(timeout=1500)
          await asyncio.sleep(0.2)
        except Exception:
          pass
        try:
          await btn.click(timeout=3500)
        except Exception:
          await page.evaluate("""() => {
            const el = document.querySelector('[zpAccept="1"]');
            if (el) el.click();
          }""")
        modalName = await _confirmFriendOptionsModal(maxWaitSec=3.0 if accepted == 0 else 2.0)
        if (not friendName or friendName == "bạn") and modalName:
          friendName = modalName
        accepted += 1
        await self.log("success", f"[{accepted}/{maxCount}] Đã Chấp Nhận Lời Mời Kết Bạn Của '{friendName}'!", accountID=accountID)
        await asyncio.sleep(0.6)
        if welcomeMessage and welcomeMessage.strip():
          try:
            msgContent = personalizeText(welcomeMessage, name=friendName)
            chatOpened = False
            msgBtn = page.locator('button:has-text("Nhắn tin"), div.z--btn:has-text("Nhắn tin"), div.z--btn--v2:has-text("Nhắn tin")').first
            try:
              await msgBtn.wait_for(state="visible", timeout=2200)
              await msgBtn.click(force=True)
              chatOpened = True
            except Exception:
              chatOpened = False
            if not chatOpened and friendName and friendName != "bạn":
              searchInput = page.locator('#contact-search-input, input[placeholder*="Tìm kiếm"], [data-id="txt_Main_Search"]').first
              if await searchInput.is_visible():
                await searchInput.click(force=True)
                await page.keyboard.press("Control+A")
                await page.keyboard.press("Backspace")
                await page.keyboard.insert_text(friendName)
                await page.keyboard.press("Space")
                await page.keyboard.press("Backspace")
                await asyncio.sleep(1.0)
                safeFn = friendName.replace('"', '\\"')
                hitRes = page.locator(f'.conv-item:has-text("{safeFn}"), .friend-item:has-text("{safeFn}"), .search-item:has-text("{safeFn}")').first
                try:
                  await hitRes.wait_for(state="visible", timeout=2000)
                  await hitRes.click(force=True)
                  chatOpened = True
                except Exception:
                  await page.keyboard.press("Escape")
            if chatOpened:
              chatInput = page.locator('#richInput, .chat-input, [contenteditable="true"]').first
              try:
                await chatInput.wait_for(state="visible", timeout=3000)
                await chatInput.click(force=True)
                await page.keyboard.press("Control+A")
                await page.keyboard.press("Backspace")
                await asyncio.sleep(0.05)
                await page.keyboard.insert_text(msgContent)
                await asyncio.sleep(0.5)
                await page.keyboard.press("Enter")
                await asyncio.sleep(0.3)
                try:
                  rem = await page.evaluate("() => document.querySelector('#richInput')?.innerText?.trim() || ''")
                  if rem:
                    sendBtn = page.locator('.chat-input__send-btn, [data-translate-title="STR_SEND_MESSAGE"], .btn-send').first
                    if await sendBtn.is_visible():
                      await sendBtn.click(force=True)
                except Exception:
                  pass
                await self.log("success", f"Đã Gửi Tin Nhắn Chào Mừng Tới '{friendName}'", accountID=accountID)
              except Exception as ciErr:
                await self.log("warning", f"Ko Thấy Ô Nhập Tin Nhắn Cho '{friendName}': {ciErr}", accountID=accountID)
              await self._openFriendRequestsPanel(page, accountID=accountID)
          except Exception as wErr:
            await self.log("warning", f"Ko Thể Gửi Tin Chào Mừng Cho '{friendName}': {wErr}", accountID=accountID)
        if accepted < maxCount:
          await asyncio.sleep(max(1, delaySec))
      if accepted == 0:
        await self.log("info", "Hiện Ko Có Lời Mời Kết Bạn Nào Đang Chờ Duyệt", accountID=accountID)
      else:
        await self.log("success", f"Hoàn Thành: Đã Chấp Nhận Tổng Cộng {accepted} Lời Mời Kết Bạn", accountID=accountID)
    except Exception as e:
      await self.log("error", f"Lỗi Khi Duyệt Lời Mời Kết Bạn: {e}", accountID=accountID)
    return accepted
  async def careFriendsList(
    self,
    page: Page,
    messageTemplate: str,
    imagePaths: list = None,
    keywordFilter: str = "",
    exactNameMatch: bool = False,
    zaloTagFilter: str = "",
    selectedFriendNames: list = None,
    sendMode: str = "direct",
    maxCount: int = 20,
    delayMin: int = 15,
    delayMax: int = 35,
    accountID: str = None
  ) -> dict:
    sentCount = 0
    visitedFriends = set()
    kwList = [k.strip().lower() for k in (keywordFilter or "").split(",") if k.strip()]
    tagFilter = (zaloTagFilter or "").strip()
    noiseNames = {
      "Danh sách bạn bè", "Lời mời kết bạn", "Danh sách nhóm", "Danh bạ",
      "Bạn bè", "Tất cả", "Phân loại", "Cloud của tôi", "My Documents",
      "Tài liệu của tôi", "Truyền File", "File Transfer", "Zalo", "Zalo Official Account"
    }
    def _matchesKw(nameStr: str) -> bool:
      if not kwList:
        return True
      low = (nameStr or "").strip().lower()
      if exactNameMatch:
        return any(low == k for k in kwList)
      return any(k in low for k in kwList)
    try:
      await self.log(
        "info",
        f"Bắt Đầu Chiến Dịch Chăm Sóc Bạn Bè (Tối Đa: {maxCount}, Lọc Thẻ Zalo: '{tagFilter or 'Tất Cả'}', Lọc Tên: '{keywordFilter or 'Tất Cả'}')...",
        accountID=accountID
      )
      await self._waitForZaloReady(page, timeout=25, accountID=accountID)
      try:
        takeoverBtn = page.locator(
          '.zl-modal__dialog button:has-text("Tiếp tục"), '
          '.zl-modal__dialog .z--btn--v2:has-text("Tiếp tục"), '
          'button:has-text("Sử dụng tại đây")'
        ).first
        if await takeoverBtn.is_visible(timeout=800):
          await takeoverBtn.click(force=True)
          await asyncio.sleep(1.0)
      except Exception:
        pass
      maxLimit = max(1, int(maxCount or 20))
      friendNames = []
      explicitList = [str(n).strip() for n in (selectedFriendNames or []) if str(n).strip()]
      if explicitList:
        for fn in explicitList:
          if len(friendNames) >= maxLimit:
            break
          if fn not in visitedFriends:
            visitedFriends.add(fn)
            friendNames.append(fn)
        await self.log("info", f"Đã Chọn Đích Danh {len(friendNames)} Bạn Bè Từ Danh Bạ (Giới Hạn Tối Đa: {maxLimit})", accountID=accountID)
      if tagFilter and len(friendNames) < maxLimit:
        tagList = [t.strip() for t in tagFilter.split(",") if t.strip()]
        WPMatchedAnyTag = False
        try:
          WPRes = await page.evaluate("""async (targetTags) => {
            let req = window.__zaloProWpRequire;
            if (!req && window.webpackJsonp) {
              try {
                const id = '__zp_label_' + Date.now();
                window.webpackJsonp.push([[id], { [id]: function(m, e, r) { req = r; } }, [[id]]]);
                window.__zaloProWpRequire = req;
              } catch (e) {}
            }
            if (!req || !req.c) return { ok: false, reason: 'no_req' };
            const norm = (s) => (s || '').replace(/\\u00a0/g, ' ').trim().toLowerCase();
            const targets = (targetTags || []).map(norm).filter(Boolean);
            const matchedLabels = [];
            const convIdSet = new Set();
            const extractFromLabels = (labels) => {
              if (!labels) return false;
              const arr = Array.isArray(labels) ? labels : Object.values(labels);
              let hit = false;
              for (const lb of arr) {
                if (!lb || typeof lb !== 'object') continue;
                const lbName = norm(lb.text || lb.name || lb.labelName || lb.title || '');
                if (lbName && targets.some(t => lbName === t || lbName.includes(t))) {
                  const convs = lb.conversations || lb.convIds || lb.conversationIds || lb.uids || [];
                  if (Array.isArray(convs)) {
                    matchedLabels.push(lb.text || lb.name || lb.labelName || '');
                    for (const x of convs) {
                      const cid = String(typeof x === 'object' ? (x.id || x.userId || x.convId || '') : x).trim();
                      if (cid) convIdSet.add(cid);
                    }
                    hit = true;
                  }
                }
              }
              return hit;
            };
            let storeFound = false;
            let serverConfirmedEmpty = false;
            const xs = req('XS0u')?.default;
            const fBUP = req('fBUP')?.default || req('fBUP')?.a;
            const z0WU = req('z0WU')?.default || req('z0WU')?.a;
            const labelMgr = req('yLpj')?._label || req('2oRo')?._label || req('Qo9l')?._label;
            if (fBUP && typeof fBUP.getConversationLabel === 'function') {
              try {
                const raw = await Promise.race([
                  Promise.resolve(fBUP.getConversationLabel()),
                  new Promise(r => setTimeout(() => r(null), 3500))
                ]);
                let dec = null;
                if (raw && raw.data && typeof raw.data.data === 'string' && z0WU && typeof z0WU.decodeAES === 'function') {
                  const s = z0WU.decodeAES(raw.data.data);
                  dec = typeof s === 'string' ? JSON.parse(s) : s;
                } else if (raw && raw.data) {
                  dec = raw.data;
                }
                const payload = dec?.data || dec;
                if (payload && payload.labelData !== undefined) {
                  let parsedList = [];
                  if (labelMgr && typeof labelMgr.convertData === 'function') {
                    parsedList = labelMgr.convertData(payload.labelData) || [];
                  } else {
                    let rawData = payload.labelData;
                    if (typeof rawData === 'string') {
                      try { rawData = JSON.parse(rawData); } catch (e) { rawData = []; }
                    }
                    parsedList = Array.isArray(rawData) ? rawData : (rawData && typeof rawData === 'object' ? Object.values(rawData) : []);
                  }
                  if (Array.isArray(parsedList) && parsedList.length === 0) {
                    serverConfirmedEmpty = true;
                    try {
                      if (xs && typeof xs.clearAllLabels === 'function') await xs.clearAllLabels();
                      if (xs && typeof xs.updateConvLabels === 'function') xs.updateConvLabels([]);
                    } catch (e) {}
                  } else if (Array.isArray(parsedList) && parsedList.length > 0) {
                    extractFromLabels(parsedList);
                    storeFound = true;
                  }
                }
              } catch (e) {}
            }
            if (!storeFound && !serverConfirmedEmpty) {
              try {
                if (xs && typeof xs.getChatLabels === 'function') {
                  const labels = (await xs.getChatLabels()) || [];
                  if (extractFromLabels(labels)) storeFound = true;
                }
              } catch (e) {}
            }
            if (!storeFound && !serverConfirmedEmpty && req.c) {
              for (const id of Object.keys(req.c)) {
                if (storeFound) break;
                const ex = req.c[id]?.exports;
                if (!ex) continue;
                const cands = [ex, ex.default, ex.a, ex.instance, ex.default?.instance, ex.a?.instance].filter(Boolean);
                for (const o of cands) {
                  if (storeFound) break;
                  if (typeof o !== 'object' && typeof o !== 'function') continue;
                  for (const fnName of ['getChatLabels', 'getLabels', 'getAllLabels', 'getLabelList', 'getLabelsSync']) {
                    try {
                      if (typeof o[fnName] === 'function') {
                        const r = await Promise.resolve(o[fnName]());
                        if (extractFromLabels(r)) { storeFound = true; break; }
                      }
                    } catch (e) {}
                  }
                }
              }
            }
            if (!matchedLabels.length) return { ok: false, reason: 'label_notFound' };
            const infoMap = {};
            try {
              const zl = await new Promise(ok => {
                const r = indexedDB.open('zlocalstorage');
                r.onsuccess = () => ok(r.result);
                r.onerror = () => ok(null);
              });
              if (zl) {
                const q = zl.transaction('info-cache', 'readonly').objectStore('info-cache').getAll();
                const items = await new Promise(r => { q.onsuccess = () => r(q.result || []); q.onerror = () => r([]); });
                for (const it of items) infoMap[it.key] = it.val;
                zl.close();
              }
            } catch (e) {}
            const resolved = [];
            for (const cid of Array.from(convIdSet)) {
              if (cid.startsWith('g')) continue;
              let name = '';
              const raw = infoMap['0_' + cid] || localStorage.getItem('0_' + cid);
              if (raw) {
                try {
                  const obj = JSON.parse(raw);
                  name = obj.zName || obj.dName || obj.displayName || '';
                } catch (e) {}
              }
              resolved.push({ uid: cid, name: String(name || '').trim() });
            }
            return { ok: true, labels: matchedLabels, items: resolved };
          }""", tagList)
          if isinstance(WPRes, dict) and WPRes.get("ok"):
            WPMatchedAnyTag = True
            items = WPRes.get("items") or []
            DBNameMap = {}
            if accountID and items:
              try:
                conn = getLocalDB()
                c = conn.cursor()
                c.execute("SELECT userID, name FROM accountFriends WHERE accountID = ?", (accountID,))
                for r in c.fetchall():
                  if r["userID"] and r["name"]:
                    DBNameMap[str(r["userID"])] = str(r["name"]).strip()
                c.execute("SELECT convID, name FROM accountConversations WHERE accountID = ?", (accountID,))
                for r in c.fetchall():
                  if r["convID"] and r["name"] and str(r["convID"]) not in DBNameMap:
                    DBNameMap[str(r["convID"])] = str(r["name"]).strip()
                conn.close()
              except Exception:
                pass
            for it in items:
              UID = str(it.get("UID") or "").strip()
              cname = (it.get("name") or DBNameMap.get(UID) or "").strip()
              if not cname or cname in noiseNames or cname in visitedFriends:
                continue
              if not _matchesKw(cname):
                continue
              visitedFriends.add(cname)
              friendNames.append(cname)
              if len(friendNames) >= maxCount:
                break
            matchedStr = ", ".join(WPRes.get("labels") or tagList)
            await self.log("info", f"Đã Lọc Thẻ Phân Loại '{matchedStr}' Từ Zalo Store: Tìm Thấy {len(friendNames)} Bạn Bè", accountID=accountID)
        except Exception:
          pass
        if not WPMatchedAnyTag:
          msgTab = page.locator('[data-id="div_Main_TabMessage"], .fa-Message_28_Line, [title="Tin nhắn"]').first
          if await msgTab.is_visible(timeout=2500):
            await msgTab.click(force=True)
            await asyncio.sleep(0.8)
          anyTagApplied = False
          for singleTag in tagList:
            if len(friendNames) >= maxCount:
              break
            tagFilterApplied = False
            filterBtn = page.locator(
              '[data-id="div_Main_FilterTag"], [data-id*="filter-tag"], .conv-filter-tag, '
              'span:text-is("Phân loại"), div:text-is("Phân loại")'
            ).first
            if await filterBtn.is_visible(timeout=2500):
              await filterBtn.click(force=True)
              await asyncio.sleep(0.8)
              safeTag = singleTag.replace('"', '\\"')
              tagOpt = page.locator(
                f'.zmenu-item:has-text("{safeTag}"), '
                f'div[role="menuitem"]:has-text("{safeTag}"), '
                f'.popover-v2 :text-is("{safeTag}"), '
                f'.zmenu-body :text-is("{safeTag}")'
              ).first
              if await tagOpt.is_visible(timeout=2000):
                await tagOpt.click(force=True)
                await asyncio.sleep(1.1)
                tagFilterApplied = True
                anyTagApplied = True
                await self.log("info", f"Đã Bật Bộ Lọc Thẻ Phân Loại Zalo: '{singleTag}'", accountID=accountID)
              else:
                await page.keyboard.press("Escape")
            if not tagFilterApplied:
              continue
            for _ in range(15):
              if len(friendNames) >= maxCount:
                break
              convTitles = page.locator('.conv-item-title__name, [data-id*="conv"] .truncate')
              cCnt = await convTitles.count()
              for i in range(cCnt):
                try:
                  cname = (await convTitles.nth(i).inner_text()).strip().split("\n")[0].strip()
                  if cname and cname not in noiseNames and cname not in visitedFriends:
                    if not _matchesKw(cname):
                      continue
                    visitedFriends.add(cname)
                    friendNames.append(cname)
                    if len(friendNames) >= maxCount:
                      break
                except Exception:
                  pass
              await page.mouse.wheel(0, 650)
              await asyncio.sleep(0.7)
          if not anyTagApplied:
            if len(friendNames) > 0:
              await self.log(
                "info",
                f"Tài Khoản Ko Có Thẻ '{tagFilter}', Tiếp Tục Gửi Cho {len(friendNames)} Bạn Bè Đã Chọn Đích Danh",
                accountID=accountID
              )
            else:
              await self.log(
                "warning",
                f"Tài Khoản Ko Có Thẻ Phân Loại Nào Khớp '{tagFilter}' Trên Zalo Web. Bỏ Qua Tài Khoản Này Để Tránh Gửi Nhầm Sang Người Chưa Gắn Thẻ!",
                accountID=accountID
              )
              return {"sent": 0, "total": 0}
      useRecentInShareModal = bool(sendMode == "shareForward" and not explicitList and not tagFilter)
      if not explicitList and not tagFilter:
        try:
          liveRecent = await page.evaluate("""async () => {
            const out = [];
            const skip = new Set([
              'my documents', 'cloud của tôi', 'tài liệu của tôi', 'truyền file', 'file transfer',
              'zalo', 'danh sách bạn bè', 'lời mời kết bạn', 'tất cả', 'chưa đọc', 'phân loại'
            ]);
            const norm = (s) => String(s || '').normalize('NFC').replace(/\\u00a0/g, ' ').trim();
            const groupNames = new Set();
            try {
              let req = window.__zaloProWpRequire;
              if (!req && window.webpackJsonp) {
                const id = '__zp_recent_grp_' + Date.now();
                window.webpackJsonp.push([[id], { [id]: function(m, e, r) { req = r; } }, [[id]]]);
                window.__zaloProWpRequire = req;
              }
              const gStore = req && req('Gm1y')?.default;
              if (gStore && typeof gStore.getGroupsListSync === 'function') {
                for (const g of (gStore.getGroupsListSync() || [])) {
                  const gn = norm(g?.displayName || g?.name || '').toLowerCase();
                  if (gn) groupNames.add(gn);
                }
              }
            } catch (e) {}
            const items = document.querySelectorAll('.conv-item');
            for (const it of items) {
              if (it.querySelector('.fa-Group_16_Filled, .fa-Community_16_Filled, [class*="group-avatar"], .zavatar-group, .zavatar-multi, .zavatar-4, [class*="community"]')) continue;
              if (it.querySelectorAll('img').length >= 2) continue;
              const titleEl = it.querySelector('.conv-item-title__name, .conv-item-title, .truncate') || it;
              const name = norm((titleEl.innerText || '').split('\\n')[0]);
              const low = name.toLowerCase();
              if (!name || skip.has(low) || groupNames.has(low)) continue;
              out.push(name);
            }
            return out;
          }""") or []
          for rname in liveRecent:
            fname = str(rname or "").strip()
            if not fname or fname in noiseNames or fname in visitedFriends:
              continue
            if not _matchesKw(fname):
              continue
            visitedFriends.add(fname)
            friendNames.append(fname)
            if len(friendNames) >= maxCount:
              break
        except Exception:
          pass
      if not explicitList and not tagFilter and len(friendNames) < maxCount and accountID:
        try:
          conn = getLocalDB()
          c = conn.cursor()
          c.execute(
            """
            SELECT name FROM accountConversations
            WHERE accountID = ? AND COALESCE(isGroup, 0) = 0 AND COALESCE(lastTime, 0) > 0
            ORDER BY lastTime DESC
            """,
            (accountID,)
          )
          convRows = c.fetchall()
          for r in convRows:
            fname = (r["name"] or "").strip()
            if not fname or fname in noiseNames or fname in visitedFriends:
              continue
            if not _matchesKw(fname):
              continue
            visitedFriends.add(fname)
            friendNames.append(fname)
            if len(friendNames) >= maxCount:
              break
          if len(friendNames) < maxCount:
            c.execute("SELECT name FROM accountFriends WHERE accountID = ?", (accountID,))
            for r in c.fetchall():
              fname = (r["name"] or "").strip()
              if not fname or fname in noiseNames or fname in visitedFriends:
                continue
              if not _matchesKw(fname):
                continue
              visitedFriends.add(fname)
              friendNames.append(fname)
              if len(friendNames) >= maxCount:
                break
          conn.close()
        except Exception:
          pass
      if not explicitList and not tagFilter and len(friendNames) == 0:
        contactTab = page.locator('[data-id="div_Main_TabContacts"], .fa-Contact_28_Line, .nav-item[data-tab="contact"], [title*="Danh bạ"]').first
        if await contactTab.is_visible(timeout=3000):
          await contactTab.click()
          await asyncio.sleep(1.5)
        friendsMenu = page.locator('div:has-text("Danh sách bạn bè"), [data-id*="friend-list"]').first
        if await friendsMenu.is_visible(timeout=3000):
          await friendsMenu.click()
          await asyncio.sleep(2)
        for _ in range(18):
          if len(friendNames) >= maxCount:
            break
          items = page.locator('.friend-item, .contact-item, [data-id*="friend-item"], .conv-item-title__name, .card-info-title')
          cnt = await items.count()
          for i in range(cnt):
            try:
              txt = (await items.nth(i).inner_text()).strip()
              if not txt:
                continue
              firstLine = txt.split("\n")[0].strip()
              if (
                firstLine
                and len(firstLine) > 1
                and firstLine not in noiseNames
                and not firstLine.isdigit()
                and firstLine not in visitedFriends
              ):
                if not _matchesKw(firstLine):
                  continue
                visitedFriends.add(firstLine)
                friendNames.append(firstLine)
                if len(friendNames) >= maxCount:
                  break
            except Exception:
              pass
          await page.mouse.move(250, 420)
          await page.mouse.wheel(0, 700)
          await asyncio.sleep(0.7)
      friendNames = friendNames[:maxLimit]
      await self.log("info", f"Đã Lấy Được {len(friendNames)} Bạn Bè Thỏa Điều Kiện. Bắt Đầu Gửi Tin Chăm Sóc (Chế Độ: {sendMode})...", accountID=accountID)
      if sendMode == "shareForward":
        return await self.sendSharedMessageBulk(
          page=page,
          targetNames=friendNames,
          messageTemplate=messageTemplate,
          imagePaths=imagePaths,
          batchSize=45,
          delayMin=delayMin,
          delayMax=delayMax,
          useRecentDirectly=useRecentInShareModal,
          maxCount=maxCount,
          accountID=accountID
        )
      validFiles = [p for p in (imagePaths or []) if p and os.path.exists(p)]
      dMin = max(3, min(int(delayMin or 15), int(delayMax or 35)))
      dMax = max(dMin, int(delayMax or 35))
      fnameToUID = {}
      if accountID:
        try:
          conn = getLocalDB()
          c = conn.cursor()
          c.execute("SELECT userID, name FROM accountFriends WHERE accountID = ?", (accountID,))
          for r in c.fetchall():
            if r["name"] and r["userID"]:
              fnameToUID[str(r["name"]).strip().lower()] = str(r["userID"]).strip()
          conn.close()
        except Exception:
          pass
      for idx, fname in enumerate(friendNames, start=1):
        try:
          targetAliases = [fname]
          fUID = fnameToUID.get(fname.strip().lower(), "")
          if fUID:
            try:
              aliasInfo = await page.evaluate("""async (uid) => {
                const res = [];
                try {
                  let req = window.__zaloProWpRequire;
                  if (!req && window.webpackJsonp) {
                    const id = '__zp_mini_' + Date.now();
                    window.webpackJsonp.push([[id], { [id]: function(m, e, r) { req = r; } }, [[id]]]);
                    window.__zaloProWpRequire = req;
                  }
                  const mini = req && req('UiPd')?.default?.getMiniInfo ? req('UiPd').default.getMiniInfo(String(uid)) : null;
                  if (mini) {
                    if (mini.dName) res.push(String(mini.dName).trim());
                    if (mini.zName) res.push(String(mini.zName).trim());
                  }
                } catch (e) {}
                const parseRaw = (raw) => {
                  if (!raw) return;
                  try {
                    const o = JSON.parse(raw);
                    if (o.dName) res.push(String(o.dName).trim());
                    if (o.zName) res.push(String(o.zName).trim());
                    if (o.displayName) res.push(String(o.displayName).trim());
                  } catch (e) {}
                };
                parseRaw(localStorage.getItem('0_' + uid));
                return Array.from(new Set(res.filter(Boolean)));
              }""", fUID)
              for al in (aliasInfo or []):
                if al and al not in targetAliases:
                  targetAliases.append(al)
            except Exception:
              pass
          searchQuery = targetAliases[1] if len(targetAliases) > 1 else fname
          async def _openChatByUIDWP(UIDStr: str) -> bool:
            if not UIDStr:
              return False
            try:
              return bool(await page.evaluate("""async (uid) => {
                let req = window.__zaloProWpRequire;
                if (!req && window.webpackJsonp) {
                  try {
                    const id = '__zp_open_uid_' + Date.now();
                    window.webpackJsonp.push([[id], { [id]: function(m, e, r) { req = r; } }, [[id]]]);
                    window.__zaloProWpRequire = req;
                  } catch (e) {}
                }
                if (!req) return false;
                const checkOpened = () => {
                  try {
                    const mgr = req('k+R1')?.default;
                    const wins = mgr?.wins ? Object.values(mgr.wins) : [];
                    return wins.some(w => String(w?.controller?.convId || '') === String(uid));
                  } catch (e) { return false; }
                };
                if (checkOpened()) return true;
                try {
                  let mc = req('jDHv')?.ModuleContainer;
                  let ccMod = req('WQAo');
                  if ((!mc || !ccMod?.ConversationController) && req.c) {
                    for (const id of Object.keys(req.c)) {
                      const ex = req.c[id]?.exports;
                      if (!ex) continue;
                      if (!mc && ex.ModuleContainer && typeof ex.ModuleContainer.resolve === 'function') mc = ex.ModuleContainer;
                      if (!ccMod?.ConversationController && ex.ConversationController && ex.openConvParam) ccMod = ex;
                      if (mc && ccMod?.ConversationController) break;
                    }
                  }
                  if (mc && ccMod && ccMod.ConversationController && ccMod.openConvParam) {
                    const convCtrl = mc.resolve(ccMod.ConversationController);
                    if (convCtrl && typeof convCtrl.openConversation === 'function') {
                      await convCtrl.openConversation(String(uid), ccMod.openConvParam.fromActionUtils());
                      for (let i = 0; i < 12; i++) {
                        await new Promise(r => setTimeout(r, 120));
                        if (checkOpened() && document.querySelector('#richInput')) return true;
                      }
                      return checkOpened();
                    }
                  }
                } catch (e) {}
                return checkOpened();
              }""", UIDStr))
            except Exception:
              return False
          async def _markExactItem(aliasesList: list) -> bool:
            return await page.evaluate("""(aliases) => {
              document.querySelectorAll('[zpCareTarget="1"]').forEach(el => el.removeAttribute('zpCareTarget'));
              const norm = (s) => (s || '').replace(/\\u00a0/g, ' ').replace(/\\s+/g, ' ').trim().toLowerCase();
              const targets = (aliases || []).map(norm).filter(Boolean);
              const matchExactLine = (raw) => {
                const lines = (raw || '').split('\\n').map(norm).filter(Boolean);
                if (!lines.length) return false;
                const first = lines[0];
                for (const t of targets) {
                  if (first === t) return true;
                  if (first.endsWith('...') && t.startsWith(first.slice(0, -3).trim())) return true;
                  if (lines.some(l => l === t || (l.includes('tên zalo') && l.includes(t)) || (l.includes('zalo name') && l.includes(t)))) return true;
                }
                return false;
              };
              const isGroupRow = (el) => {
                try {
                  if (el.querySelector('.fa-Group_16_Filled, .fa-Group_24_Line, [class*="group-avatar"], .conv-item-avatar--group')) return true;
                  const txt = norm(el.innerText);
                  if (txt.includes('thành viên') || txt.includes('members')) return true;
                } catch (e) {}
                return false;
              };
              const items = document.querySelectorAll('.conv-item, .search-item, .friend-item, [class*="conv-item"], [class*="search-item"], [class*="friend-item"]');
              for (const it of items) {
                const rect = it.getBoundingClientRect();
                if (!rect || rect.width < 80 || rect.height < 32 || rect.height > 130 || rect.left > 460 || rect.top < 60) continue;
                if (isGroupRow(it)) continue;
                const titleEl = it.querySelector('.conv-item-title__name, .conv-item-title, .truncate, .friend-name, [class*="name"], [class*="title"]') || it;
                if (matchExactLine(titleEl.innerText) || matchExactLine(it.innerText)) {
                  it.setAttribute('zpCareTarget', '1');
                  return true;
                }
              }
              const leaves = document.querySelectorAll('span, div');
              for (const el of leaves) {
                if (el.children.length > 4) continue;
                const rect = el.getBoundingClientRect();
                if (!rect || rect.width <= 0 || rect.height <= 0 || rect.left > 440 || rect.top < 75 || rect.height > 80) continue;
                if (matchExactLine(el.innerText)) {
                  const row = el.closest('.conv-item, .friend-item, .search-item, [class*="conv-item"], [class*="friend-item"], [class*="search-item"]') || el;
                  if (isGroupRow(row)) continue;
                  const r2 = row.getBoundingClientRect();
                  if (r2 && r2.height <= 130) {
                    row.setAttribute('zpCareTarget', '1');
                    return true;
                  }
                  el.setAttribute('zpCareTarget', '1');
                  return true;
                }
              }
              return false;
            }""", aliasesList)
          async def _checkActiveChatMatches() -> dict:
            return await page.evaluate("""({ aliases, expectedUid }) => {
              const norm = (s) => (s || '').replace(/\\u00a0/g, ' ').trim().toLowerCase();
              const targets = (aliases || []).map(norm).filter(Boolean);
              let activeConvId = '';
              try {
                const req = window.__zaloProWpRequire;
                if (req) {
                  const mgr = req('k+R1')?.default;
                  const wins = mgr?.wins ? Object.values(mgr.wins) : [];
                  const w = wins.find(x => x?.controller?.convId) || wins[0];
                  activeConvId = String(w?.controller?.convId || '').trim();
                }
              } catch (e) {}
              if (expectedUid && activeConvId && activeConvId === String(expectedUid)) {
                return { ok: true, activeConvId, headerText: '' };
              }
              const hdrs = Array.from(document.querySelectorAll('.header-title, .chat-title, [class*="header__title"], [class*="chat-box__header"] .truncate'));
              let headerText = '';
              for (const h of hdrs) {
                const r = h.getBoundingClientRect();
                if (r && r.width > 0 && r.height > 0 && r.left > 320 && r.top < 120 && h.innerText && h.innerText.trim()) {
                  headerText = h.innerText.split('\\n')[0].trim();
                  break;
                }
              }
              if (!headerText) return { ok: !!activeConvId && (!expectedUid || activeConvId === String(expectedUid)), activeConvId, headerText: '' };
              const first = norm(headerText);
              const matched = targets.some(t => first === t || (first.endsWith('...') && t.startsWith(first.slice(0, -3).trim())));
              return { ok: matched, activeConvId, headerText };
            }""", {"aliases": targetAliases, "expectedUid": fUID})
          alreadyOpen = await _checkActiveChatMatches()
          if not (alreadyOpen and alreadyOpen.get("ok")) and fUID:
            if await _openChatByUIDWP(fUID):
              alreadyOpen = await _checkActiveChatMatches()
          exactFound = bool(alreadyOpen and alreadyOpen.get("ok"))
          if not exactFound:
            exactFound = await _markExactItem(targetAliases)
          if not exactFound:
            searchInput = page.locator('#contact-search-input, input[placeholder*="Tìm kiếm"], [data-id="txt_Main_Search"]').first
            if not await searchInput.is_visible(timeout=2000):
              msgTab = page.locator('[data-id="div_Main_TabMessage"], .fa-Message_28_Line, [title="Tin nhắn"]').first
              if await msgTab.is_visible(timeout=1500):
                await msgTab.click(force=True)
                await asyncio.sleep(0.8)
            if await searchInput.is_visible(timeout=3000):
              await searchInput.click(force=True)
              await page.keyboard.press("Control+A")
              await page.keyboard.press("Backspace")
              await asyncio.sleep(0.1)
              await page.keyboard.insert_text(searchQuery)
              await page.keyboard.press("Space")
              await page.keyboard.press("Backspace")
              for _ in range(16):
                await asyncio.sleep(0.15)
                exactFound = await _markExactItem(targetAliases)
                if exactFound:
                  break
          if not exactFound:
            await self.log("warning", f"Ko Tìm Thấy Kết Quả Khớp Chính Xác Tên '{fname}' Trong Zalo Web, Bỏ Qua Để Tránh Gửi Nhầm!", accountID=accountID)
            try:
              await page.keyboard.press("Escape")
            except Exception:
              pass
            continue
          if not (alreadyOpen and alreadyOpen.get("ok")):
            await page.locator('[zpCareTarget="1"]').first.click(force=True)
            await asyncio.sleep(0.9)
          chatInput = page.locator('#richInput, .chat-input, [contenteditable="true"]').first
          chatReady = False
          try:
            await chatInput.wait_for(state="visible", timeout=2500)
            chatReady = True
          except Exception:
            chatReady = False
          headerChk = await _checkActiveChatMatches()
          if not chatReady or not (headerChk and headerChk.get("ok")):
            for qTry in ([searchQuery, fname] if searchQuery != fname else [fname]):
              try:
                searchInput = page.locator('#contact-search-input, input[placeholder*="Tìm kiếm"], [data-id="txt_Main_Search"]').first
                if await searchInput.is_visible():
                  await searchInput.click(force=True)
                  await page.keyboard.press("Control+A")
                  await page.keyboard.press("Backspace")
                  await page.keyboard.insert_text(qTry)
                  await page.keyboard.press("Space")
                  await page.keyboard.press("Backspace")
                  for _ in range(14):
                    await asyncio.sleep(0.15)
                    if await _markExactItem(targetAliases):
                      await page.locator('[zpCareTarget="1"]').first.click(force=True)
                      await asyncio.sleep(0.9)
                      break
                  await chatInput.wait_for(state="visible", timeout=2500)
                  chatReady = True
                  headerChk = await _checkActiveChatMatches()
                  if headerChk and headerChk.get("ok"):
                    break
              except Exception:
                pass
          if not chatReady:
            await self.log("warning", f"Ko Mở Được Khung Chat Với '{fname}' (Ko Thấy Ô Nhập Tin Nhắn #richInput), Bỏ Qua!", accountID=accountID)
            continue
          if not (headerChk and headerChk.get("ok")):
            actualH = (headerChk or {}).get("headerText") or ""
            actualCID = (headerChk or {}).get("activeConvId") or ""
            await self.log("warning", f"Khung Chat Vừa Mở ('{actualH}' / convId={actualCID}) Ko Khớp '{fname}', Bỏ Qua Để Tránh Gửi Nhầm!", accountID=accountID)
            continue
          sentSomething = False
          if validFiles:
            try:
              imgUploaded = False
              photoBtnLoc = page.locator(
                'i.fa-Photo_24_Line, .fa-Photo_24_Line, [icon="Photo_24_Line"], [icon="chatbar-photo"], '
                '[data-translate-title="STR_SEND_PHOTO"], [data-translate-title="STR_SEND_SINGLE_PHOTO"], '
                '[title="Gửi hình ảnh"], [title*="Gửi hình ảnh"], [title="Send photos"], [data-id="btn_SendPhoto"]'
              ).first
              try:
                if await photoBtnLoc.is_visible():
                  async with page.expect_file_chooser(timeout=4000) as fcInfo:
                    await photoBtnLoc.click(force=True)
                  fc = await fcInfo.value
                  await fc.set_files(validFiles)
                  imgUploaded = True
              except Exception:
                imgUploaded = False
              if not imgUploaded:
                imgPayloads = []
                for ipath in validFiles:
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
                  resPaste = await page.evaluate("""(items) => {
                    try {
                      let WPRequire = window.__zaloProWpRequire;
                      if (!WPRequire && window.webpackJsonp) {
                        const id = '__zp_care_img_' + Date.now();
                        window.webpackJsonp.push([[id], { [id]: function(m, e, r) { WPRequire = r; } }, [[id]]]);
                        window.__zaloProWpRequire = WPRequire;
                      }
                      const dt = new DataTransfer();
                      for (const item of items) {
                        const bin = atob(item.b64);
                        const bytes = new Uint8Array(bin.length);
                        for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
                        dt.items.add(new File([bytes], item.name, { type: item.mime, lastModified: Date.now() }));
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
                          return "ctrl";
                        }
                      }
                      const target = document.querySelector('#richInput, .chat-input, [contenteditable="true"]') || document.body;
                      target.focus();
                      const pasteEvt = new ClipboardEvent('paste', { bubbles: true, cancelable: true });
                      Object.defineProperty(pasteEvt, 'clipboardData', { value: dt });
                      target.dispatchEvent(pasteEvt);
                      return "pasted";
                    } catch (e) { return false; }
                  }""", imgPayloads)
                  if resPaste:
                    imgUploaded = True
              if imgUploaded:
                await asyncio.sleep(1.5)
                try:
                  await page.evaluate("""() => {
                    try {
                      const WPRequire = window.__zaloProWpRequire;
                      if (!WPRequire) return;
                      const mgr = WPRequire("k+R1")?.default;
                      const wins = mgr?.wins ? Object.values(mgr.wins) : [];
                      const activeWin = wins.find(w => w?.controller?.convId) || wins[0];
                      const chatCtrl = activeWin?.controller;
                      if (chatCtrl && chatCtrl._hasPreviewImage && chatCtrl._hasPreviewImage() && chatCtrl._sendTextMessage) {
                        chatCtrl._sendTextMessage(true);
                      }
                    } catch(e) {}
                  }""")
                except Exception:
                  pass
                sendBtn = page.locator(
                  '.preview-modal div[data-id="btn_Send"], .preview-modal button:has-text("Gửi"), '
                  'div[data-id="btn_Send"], i.fa-Sent-msg_24_Line'
                ).first
                if await sendBtn.is_visible():
                  await sendBtn.click(force=True)
                else:
                  await chatInput.click(force=True)
                  await page.keyboard.press("Enter")
                await asyncio.sleep(1.2)
                sentSomething = True
              else:
                await self.log("warning", f"Ko Thể Tải Hình Ảnh Lên Zalo Web Cho '{fname}'", accountID=accountID)
            except Exception as imgE:
              await self.log("warning", f"Lỗi Gửi Ảnh Cho '{fname}': {imgE}", accountID=accountID)
          if messageTemplate and messageTemplate.strip():
            content = personalizeText(messageTemplate, name=fname)
            await chatInput.click(force=True)
            await page.keyboard.press("Control+A")
            await page.keyboard.press("Backspace")
            await asyncio.sleep(0.05)
            await page.keyboard.insert_text(content)
            await asyncio.sleep(0.5)
            await page.keyboard.press("Enter")
            await asyncio.sleep(0.3)
            try:
              rem = await page.evaluate("() => document.querySelector('#richInput')?.innerText?.trim() || ''")
              if rem:
                sendBtn = page.locator('.chat-input__send-btn, [data-translate-title="STR_SEND_MESSAGE"], .btn-send').first
                if await sendBtn.is_visible():
                  await sendBtn.click(force=True)
            except Exception:
              pass
            sentSomething = True
          if sentSomething:
            sentCount += 1
            await self.log("success", f"[{sentCount}/{len(friendNames)}] Đã Gửi Tin Chăm Sóc Cho Bạn Bè '{fname}'!", accountID=accountID)
            if idx < len(friendNames):
              waitS = random.randint(dMin, dMax)
              await self.log("info", f"Nghỉ {waitS} Giây Trước Khi Nhắn Người Tiếp Theo...", accountID=accountID)
              await asyncio.sleep(waitS)
        except Exception as itemE:
          await self.log("warning", f"Lỗi Khi Nhắn Cho '{fname}': {itemE}", accountID=accountID)
      await self.log("success", f"Hoàn Tất Chiến Dịch Chăm Sóc Bạn Bè! Đã Gửi Thành Công {sentCount}/{len(friendNames)} Người", accountID=accountID)
    except Exception as e:
      await self.log("error", f"Lỗi Chiến Dịch Chăm Sóc Bạn Bè: {e}", accountID=accountID)
    return {"sent": sentCount, "total": len(visitedFriends)}
  async def sendBirthdayWishes(
    self,
    page: Page,
    wishTemplate: str,
    maxCount: int = 15,
    delaySec: int = 8,
    accountID: str = None
  ) -> dict:
    import datetime as _dt
    sent = 0
    try:
      nowLocal = _dt.datetime.now()
      todayDay = nowLocal.day
      todayMonth = nowLocal.month
      await self.log("info", f"Bắt Đầu Quét Danh Sách Bạn Bè Có Sinh Nhật Hôm Nay ({todayDay:02d}/{todayMonth:02d})...", accountID=accountID)
      await self._waitForZaloReady(page, timeout=25, accountID=accountID)
      try:
        takeoverBtn = page.locator(
          '.zl-modal__dialog button:has-text("Tiếp tục"), '
          '.zl-modal__dialog .z--btn--v2:has-text("Tiếp tục"), '
          'button:has-text("Sử dụng tại đây")'
        ).first
        if await takeoverBtn.is_visible():
          await takeoverBtn.click(force=True)
          await asyncio.sleep(1.0)
      except Exception:
        pass
      bdayFriends = []
      for _attempt in range(4):
        scanRes = await page.evaluate(r"""async ({ todayDay, todayMonth }) => {
          let req = window.__zaloProWpRequire;
          if (!req && window.webpackJsonp) {
            try {
              const id = '__zp_bday_' + Date.now();
              window.webpackJsonp.push([[id], { [id]: function(m, e, r) { req = r; } }, [[id]]]);
              window.__zaloProWpRequire = req;
            } catch (e) {}
          }
          let myUid = '';
          try { myUid = (JSON.parse(localStorage.getItem('sh_userIDs') || '[]')[0]) || localStorage.getItem('sh_z_recentuid') || ''; } catch (e) {}
          if (!myUid) return { totalScanned: 0, matches: [] };
          const openDb = n => new Promise(ok => { const r = indexedDB.open(n); r.onsuccess = () => ok(r.result); r.onerror = () => ok(null); });
          const getAll = (db, s) => new Promise(ok => {
            try { const q = db.transaction(s, 'readonly').objectStore(s).getAll(); q.onsuccess = () => ok(q.result || []); q.onerror = () => ok([]); }
            catch (e) { ok([]); }
          });
          const isBirthdayToday = (f) => {
            if (!f || typeof f !== 'object') return false;
            const sdob = String(f.sdob || f.birthday || '').trim();
            if (sdob) {
              const m1 = sdob.match(/^(\d{1,2})[\/\-](\d{1,2})(?:[\/\-]\d{2,4})?$/);
              if (m1 && parseInt(m1[1], 10) === todayDay && parseInt(m1[2], 10) === todayMonth) return true;
              const m2 = sdob.match(/^(\d{4})[\/\-](\d{1,2})[\/\-](\d{1,2})$/);
              if (m2 && parseInt(m2[3], 10) === todayDay && parseInt(m2[2], 10) === todayMonth) return true;
            }
            const dobNum = Number(f.dob || 0);
            if (dobNum && !Number.isNaN(dobNum) && dobNum > 100000) {
              const ms = dobNum > 1e11 ? dobNum : dobNum * 1000;
              const dt = new Date(ms);
              if (!Number.isNaN(dt.getTime()) && dt.getDate() === todayDay && (dt.getMonth() + 1) === todayMonth) {
                return true;
              }
            }
            return false;
          };
          const seen = new Set();
          const results = [];
          let totalScanned = 0;
          const miniStore = req ? req('UiPd')?.default : null;
          const infoMap = {};
          try {
            const zl = await openDb('zlocalstorage');
            if (zl) {
              for (const it of await getAll(zl, 'info-cache')) infoMap[it.key] = it.val;
              zl.close();
            }
          } catch (e) {}
          const resolveName = (uid, f) => {
            try {
              if (miniStore && typeof miniStore.getMiniInfo === 'function') {
                const m = miniStore.getMiniInfo(String(uid));
                if (m && (m.dName || m.zName)) return String(m.dName || m.zName).trim();
              }
            } catch (e) {}
            const raw = infoMap['0_' + uid] || localStorage.getItem('0_' + uid);
            if (raw) {
              try {
                const o = JSON.parse(raw);
                if (o.dName || o.zName) return String(o.dName || o.zName).trim();
              } catch (e) {}
            }
            return String(f.displayName || f.zaloName || f.dName || 'bạn').trim();
          };
          const db = await openDb('zdb_' + myUid);
          if (db) {
            for (const storeName of ['friend', 'friends_info']) {
              if (!db.objectStoreNames.contains(storeName)) continue;
              const rows = await getAll(db, storeName);
              totalScanned += rows.length;
              for (const f of rows) {
                const uid = String(f?.userId || f?.uid || f?.id || '').trim();
                if (!uid || uid === String(myUid) || seen.has(uid)) continue;
                if (f.isFr !== undefined && f.isFr != 1) continue;
                if (isBirthdayToday(f)) {
                  seen.add(uid);
                  results.push({ uid, name: resolveName(uid, f) });
                }
              }
            }
            db.close();
          }
          return { totalScanned, matches: results };
        }""", {"todayDay": todayDay, "todayMonth": todayMonth}) or {}
        bdayFriends = scanRes.get("matches") or []
        if scanRes.get("totalScanned", 0) > 0:
          break
        await asyncio.sleep(1.0)
      if not bdayFriends:
        await self.log("info", f"Hôm Nay ({todayDay:02d}/{todayMonth:02d}) Ko Có Bạn Bè Nào Có Sinh Nhật Trên Tài Khoản Này", accountID=accountID)
        return {"sent": 0, "total": 0}
      targets = bdayFriends[:max(1, int(maxCount or 15))]
      await self.log("info", f"Tìm Thấy {len(bdayFriends)} Bạn Bè Có Sinh Nhật Hôm Nay ({todayDay:02d}/{todayMonth:02d}). Bắt Đầu Gửi Lời Chúc Tới {len(targets)} Người...", accountID=accountID)
      for idx, item in enumerate(targets, start=1):
        bUID = str(item.get("UID") or "").strip()
        bName = str(item.get("name") or "bạn").strip()
        if not bUID:
          continue
        try:
          opened = await page.evaluate("""async (uid) => {
            let req = window.__zaloProWpRequire;
            if (!req && window.webpackJsonp) {
              try {
                const id = '__zp_bday_open_' + Date.now();
                window.webpackJsonp.push([[id], { [id]: function(m, e, r) { req = r; } }, [[id]]]);
                window.__zaloProWpRequire = req;
              } catch (e) {}
            }
            if (!req) return false;
            const checkOpened = () => {
              try {
                const mgr = req('k+R1')?.default;
                const wins = mgr?.wins ? Object.values(mgr.wins) : [];
                return wins.some(w => String(w?.controller?.convId || '') === String(uid));
              } catch (e) { return false; }
            };
            if (checkOpened()) return true;
            try {
              let mc = req('jDHv')?.ModuleContainer;
              let ccMod = req('WQAo');
              if ((!mc || !ccMod?.ConversationController) && req.c) {
                for (const id of Object.keys(req.c)) {
                  const ex = req.c[id]?.exports;
                  if (!ex) continue;
                  if (!mc && ex.ModuleContainer && typeof ex.ModuleContainer.resolve === 'function') mc = ex.ModuleContainer;
                  if (!ccMod?.ConversationController && ex.ConversationController && ex.openConvParam) ccMod = ex;
                  if (mc && ccMod?.ConversationController) break;
                }
              }
              if (mc && ccMod && ccMod.ConversationController && ccMod.openConvParam) {
                const convCtrl = mc.resolve(ccMod.ConversationController);
                if (convCtrl && typeof convCtrl.openConversation === 'function') {
                  await convCtrl.openConversation(String(uid), ccMod.openConvParam.fromActionUtils());
                  for (let i = 0; i < 12; i++) {
                    await new Promise(r => setTimeout(r, 120));
                    if (checkOpened() && document.querySelector('#richInput')) return true;
                  }
                  return checkOpened();
                }
              }
            } catch (e) {}
            return checkOpened();
          }""", bUID)
          if not opened:
            await self.log("warning", f"Ko Thể Mở Khung Chat Với '{bName}' (UID: {bUID}), Bỏ Qua!", accountID=accountID)
            continue
          chatInput = page.locator('#richInput, .chat-input, [contenteditable="true"]').first
          await chatInput.wait_for(state="visible", timeout=3000)
          msg = personalizeText(wishTemplate, name=bName)
          await chatInput.click(force=True)
          await page.keyboard.press("Control+A")
          await page.keyboard.press("Backspace")
          await asyncio.sleep(0.05)
          await page.keyboard.insert_text(msg)
          await asyncio.sleep(0.5)
          await page.keyboard.press("Enter")
          await asyncio.sleep(0.3)
          try:
            rem = await page.evaluate("() => document.querySelector('#richInput')?.innerText?.trim() || ''")
            if rem:
              sendBtn = page.locator('.chat-input__send-btn, [data-translate-title="STR_SEND_MESSAGE"], .btn-send').first
              if await sendBtn.is_visible():
                await sendBtn.click(force=True)
          except Exception:
            pass
          sent += 1
          await self.log("success", f"[{sent}/{len(targets)}] Đã Gửi Lời Chúc Mừng Sinh Nhật Tới '{bName}'!", accountID=accountID)
          if idx < len(targets):
            await asyncio.sleep(max(2, int(delaySec or 8)))
        except Exception as bErr:
          await self.log("warning", f"Lỗi Gửi Chúc Mừng Sinh Nhật Tới '{bName}': {bErr}", accountID=accountID)
      await self.log("success", f"Hoàn Tất! Đã Gửi Lời Chúc Sinh Nhật Cho {sent}/{len(targets)} Người Bạn", accountID=accountID)
    except Exception as e:
      await self.log("error", f"Lỗi Khi Gửi Chúc Mừng Sinh Nhật: {e}", accountID=accountID)
    return {"sent": sent}