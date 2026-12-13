from client.automation.browserManager import browserManager
from client.automation.spintax import personalizeText
from client.core.database import getLocalDB
import asyncio
import random
import re
def buildRoundPairs(accounts: list) -> list:
  n = len(accounts)
  if n < 2:
    return []
  order = list(accounts)
  random.shuffle(order)
  pairs = [(order[i], order[i + 1]) for i in range(0, n - 1, 2)]
  if n % 2 == 1:
    pairs.append((order[-1], order[0]))
  return pairs
def parseDialogueScripts(rawText: str) -> list:
  scripts = []
  for block in (rawText or "").replace("\r\n", "\n").split("\n\n"):
    lines = [l.strip() for l in block.split("\n") if l.strip()]
    if not lines:
      continue
    turns = []
    for idx, line in enumerate(lines):
      head = line[:2].upper()
      if head in ("A:", "B:"):
        turns.append((head[0], line[2:].strip()))
      else:
        turns.append(("A" if idx % 2 == 0 else "B", line))
    turns = [(w, t) for w, t in turns if t]
    if turns:
      scripts.append(turns)
  return scripts
_varGroup = re.compile(r"\{([^{}]+)\}")
def fillScriptLine(template: str, name: str, phone: str = "") -> str:
  values = {"name": name, "zaloName": name, "phone": phone}
  def repl(m):
    opts = m.group(1).split("|")
    hit = False
    for i, o in enumerate(opts):
      key = o.strip().lower()
      if key in values:
        opts[i] = values[key]
        hit = True
    if not hit:
      return m.group(0)
    return opts[0] if len(opts) == 1 else "{" + "|".join(opts) + "}"
  return personalizeText(_varGroup.sub(repl, template), name=name, phone=phone)
def _pairKey(IDA: str, IDB: str) -> str:
  return "|".join(sorted([IDA, IDB]))
class WarmupMixin:
  @staticmethod
  async def _humanPause(lo: float, hi: float):
    await asyncio.sleep(random.uniform(lo, hi))
  @staticmethod
  def _readingTime(text: str) -> float:
    return min(26.0, max(6.0, len(text) / 11.0 + random.uniform(3.5, 9.0)))
  def _loadPairState(self, pairKey: str) -> dict:
    st = getattr(self, "_warmupPairState", {}).get(pairKey)
    if not st:
      return {"scriptIdx": -1, "turnIdx": 0, "used": []}
    return {"scriptIdx": st["scriptIdx"], "turnIdx": st["turnIdx"], "used": list(st["used"])}
  def _savePairState(self, pairKey: str, scriptIdx: int, turnIdx: int, used: list):
    if not hasattr(self, "_warmupPairState"):
      self._warmupPairState = {}
    self._warmupPairState[pairKey] = {
      "scriptIdx": scriptIdx, "turnIdx": turnIdx, "used": list(used),
    }
  def _pickScript(self, pairKey: str, total: int) -> tuple:
    st = self._loadPairState(pairKey)
    if st["turnIdx"] > 0 and 0 <= st["scriptIdx"] < total:
      return st["scriptIdx"], st["turnIdx"], st["used"]
    used = [u for u in st["used"] if 0 <= u < total]
    remain = [i for i in range(total) if i not in used]
    if not remain:
      used, remain = [], list(range(total))
    return random.choice(remain), 0, used
  async def _ensureReady(self, acc: dict, headless: bool = False) -> object:
    proxyDict = None
    if acc.get("proxyHost"):
      proxyDict = {
        "host": acc["proxyHost"],
        "port": acc["proxyPort"],
        "username": acc.get("proxyUser") or "",
        "password": acc.get("proxyPass") or "",
        "proxyType": acc.get("proxyType") or "HTTP",
      }
    page = await browserManager.launchAccount(acc["id"], proxy=proxyDict, headless=headless)
    try:
      await browserManager.ensurePageLoggedIn(page, acc["id"])
    except Exception:
      return None
    if not await self._waitForZaloReady(page, timeout=30, accountID=acc["id"]):
      await browserManager.handleAccountLoggedOut(acc["id"], closeBrowser=True)
      return None
    return page
  chatInputSel = '#richInput, .chat-input, [contenteditable="true"]'
  _chatStateJS = """(inputSel) => {
    const sels = [
      '#header-title', '[data-id="lbl_Chat_Title"]', '.header-title',
      '.chat-title', '.header-title-inner',
    ];
    let title = '';
    for (const s of sels) {
      const h = document.querySelector(s);
      const t = h ? (h.innerText || '').trim() : '';
      if (t) { title = t; break; }
    }
    const a = document.activeElement;
    const box = document.querySelector(inputSel);
    return {
      title,
      focused: !!(a && a.matches && a.matches(inputSel)),
      text: box ? (box.innerText || '') : null,
    };
  }"""
  async def _chatState(self, page) -> dict:
    try:
      return await page.evaluate(self._chatStateJS, self.chatInputSel)
    except Exception:
      return {"title": "", "focused": False, "text": None}
  @staticmethod
  def _sameText(boxText, typed: str) -> bool:
    norm = lambda t: (t or "").replace("\xa0", " ").strip()
    return boxText is not None and norm(boxText) == norm(typed)
  def _stillOnTarget(self, st: dict, title: str, typed: str) -> bool:
    if title and st["title"] != title:
      return False
    return self._sameText(st["text"], typed)
  async def _bubbleVisible(self, page, text: str, timeout: int = 8000) -> bool:
    probe = (text or "").strip()[:28].replace("\\", "\\\\").replace('"', '\\"')
    if not probe:
      return True
    try:
      await page.locator(
        f'.chat-message:has-text("{probe}"), [data-id*="msg"]:has-text("{probe}")'
      ).last.wait_for(state="visible", timeout=timeout)
      return True
    except Exception:
      return False
  searchInputSel = '#contact-search-input, [data-id="txt_Main_Search"], input[placeholder*="Tìm kiếm"]'
  _markItemJS = r"""({expected, scope, preview, phone}) => {
    const norm = s => (s || '').replace(/\u00a0/g, ' ').trim().toLowerCase();
    document.querySelectorAll('[zpWarmupTarget]').forEach(x => x.removeAttribute('zpWarmupTarget'));
    const visible = el => { const r = el.getBoundingClientRect(); return r.width > 20 && r.height > 15; };
    const titleOf = el => {
      const t = el.querySelector('.conv-item-title__name, .conv-item-title, .truncate, .friend-item__name') || el;
      return norm((t.innerText || '').split('\n')[0]);
    };
    const ITEM = '.conv-item, .search-result-item, .friend-item';
    const SEARCH_BOX = '#searchResultList, [data-id="div_Search_Result"]';
    let items = [];
    if (scope === 'search') {
      document.querySelectorAll(SEARCH_BOX).forEach(c => items.push(...c.querySelectorAll(ITEM)));
      if (!items.length) {
        items = Array.from(document.querySelectorAll('[class*="search"] ' + ITEM))
          .filter(el => !el.closest('#recent-search-list'));
      }
    } else {
      items = Array.from(document.querySelectorAll(ITEM))
        .filter(el => !el.closest(SEARCH_BOX) && !el.closest('#recent-search-list'));
    }
    items = items.filter(visible);
    if (!items.length) return false;
    let pick = null;
    if (preview) pick = items.find(el => norm(el.innerText).includes(norm(preview))) || null;
    if (!pick && expected) pick = items.find(el => titleOf(el) === norm(expected)) || null;
    if (!pick && scope === 'search') {
      const digits = s => (s || '').replace(/\D/g, '');
      const ph = digits(phone).slice(-9);
      pick = (ph && items.find(el => digits(el.innerText).includes(ph))) || items[0];
    }
    if (!pick) return false;
    pick.setAttribute('zpWarmupTarget', '1');
    return true;
  }"""
  _searchBoxTextJS = r"""() => {
    const boxes = document.querySelectorAll('#searchResultList, [data-id="div_Search_Result"]');
    return Array.from(boxes).map(b => b.innerText || '').join('|');
  }"""
  async def _clickMarked(self, page):
    loc = page.locator('[zpWarmupTarget="1"]').first
    try:
      await loc.click(force=True, timeout=3000)
    except Exception:
      await page.evaluate(
        "() => { const el = document.querySelector('[zpWarmupTarget=\"1\"]'); if (el) el.click(); }")
  async def _dismissInterruptions(self, page):
    for _ in range(2):
      try:
        await page.keyboard.press("Escape")
      except Exception:
        pass
      await asyncio.sleep(0.25)
    search = page.locator(self.searchInputSel).first
    try:
      if await search.is_visible():
        return
    except Exception:
      pass
    try:
      tab = page.locator('[data-id="div_Main_TabMessage"], .fa-Message_28_Line, [title="Tin nhắn"]').first
      if await tab.is_visible():
        await tab.click(force=True, timeout=3000)
        await asyncio.sleep(1.0)
    except Exception:
      pass
    try:
      if await search.is_visible():
        return
    except Exception:
      pass
    await self._waitForZaloReady(page, timeout=30)
  async def _openChatWith(self, page, peer: dict, expected: str = "", expectMsg: str = "") -> str:
    chatInput = page.locator(self.chatInputSel).first
    async def landed() -> str:
      try:
        await chatInput.wait_for(state="visible", timeout=8000)
      except Exception:
        return ""
      await asyncio.sleep(0.3)
      title = (await self._chatState(page))["title"]
      if not title or title == "Tìm kiếm":
        return ""
      if expectMsg:
        if not await self._bubbleVisible(page, expectMsg, timeout=6000):
          return ""
        return title
      if expected and title != expected:
        return ""
      return title
    preview = (expectMsg or "").strip()[:20]
    args = {"expected": expected, "preview": preview, "phone": peer.get("phone") or ""}
    if (preview or expected) and await page.evaluate(self._markItemJS, {**args, "scope": "list"}):
      await self._clickMarked(page)
      await asyncio.sleep(0.8)
      title = await landed()
      if title:
        return title
    search = page.locator(self.searchInputSel).first
    await search.wait_for(state="visible", timeout=10000)
    await search.click(force=True, timeout=5000)
    await search.fill("")
    await asyncio.sleep(0.6)
    stale = await page.evaluate(self._searchBoxTextJS)
    peerPhone = (peer.get("phone") or "").strip()
    if not peerPhone or not await self._typeIntoFocused(page, self.searchInputSel, peerPhone):
      return ""
    if (await search.inputValue()).strip() != peerPhone:
      return ""
    if not await self._isFocused(page, self.searchInputSel):
      return ""
    await page.keyboard.press("Enter")
    marked, prev, waited = False, None, 0.0
    while waited < 8.0 and self.warmupRunning:
      await asyncio.sleep(0.5)
      waited += 0.5
      box = await page.evaluate(self._searchBoxTextJS)
      fresh = (box != stale) or waited >= 3.0
      settled = box == prev
      prev = box
      if not (fresh and settled):
        continue
      if await page.evaluate(self._markItemJS, {**args, "scope": "search"}):
        marked = True
        break
    if not marked:
      await page.keyboard.press("Escape")
      return ""
    await self._clickMarked(page)
    await self._humanPause(1.0, 1.9)
    return await landed()
  _focusedJS = """(sel) => { const a = document.activeElement;
                return !!(a && a.matches && a.matches(sel)); }"""
  async def _isFocused(self, page, sel: str) -> bool:
    try:
      return await page.evaluate(self._focusedJS, sel)
    except Exception:
      return False
  async def _typeIntoFocused(self, page, sel: str, text: str) -> bool:
    for ch in text:
      if not self.warmupRunning or not await self._isFocused(page, sel):
        return False
      await page.keyboard.type(ch)
      await asyncio.sleep(random.uniform(0.05, 0.11))
    return True
  async def _returnToChat(
    self, session: dict, me: dict, peer: dict, tries: int = 3, expectMsg: str = ""
  ) -> bool:
    for k in range(tries):
      if not self.warmupRunning:
        return False
      try:
        page = session.get("page")
        if page is None or page.is_closed():
          page = await self._ensureReady(me, headless=getattr(self, "_warmupHeadless", False))
          if page is None:
            return False
          session["page"] = page
        await self._dismissInterruptions(page)
        title = await self._openChatWith(
          page, peer, expected=session.get("title") or "", expectMsg=expectMsg
        )
        if title:
          session["title"] = title
          return True
      except Exception:
        pass
      await asyncio.sleep(1.5 + k)
    return False
  async def _typeGuarded(self, page, text: str, title: str) -> bool:
    typed = ""
    for ch in text:
      if not self.warmupRunning:
        return False
      if not await self._verifyTarget(page, title, typed):
        await self._undoStrayChar(page, title, typed[-1:] if typed else "")
        return False
      await page.keyboard.type(ch)
      typed += ch
      await asyncio.sleep(random.uniform(0.045, 0.11))
      if ch == " " and random.random() < 0.12:
        await asyncio.sleep(random.uniform(0.3, 1.1))
    if not await self._verifyTarget(page, title, typed):
      await self._undoStrayChar(page, title, typed[-1:])
      return False
    return True
  async def _undoStrayChar(self, page, title: str, ch: str):
    if not ch.strip():
      return
    st = await self._chatState(page)
    if st["focused"] and st["title"] != title and self._sameText(st["text"], ch):
      await page.keyboard.press("Backspace")
  async def _verifyTarget(self, page, title: str, typed: str) -> bool:
    st = await self._chatState(page)
    if not self._stillOnTarget(st, title, typed):
      await asyncio.sleep(0.25)
      st = await self._chatState(page)
      if not self._stillOnTarget(st, title, typed):
        return False
    if not st["focused"]:
      await asyncio.sleep(0.5)
      st = await self._chatState(page)
      if not self._stillOnTarget(st, title, typed):
        return False
      await page.locator(self.chatInputSel).first.click(timeout=3000)
      await page.keyboard.press("End")
    return True
  async def _clearInput(self, page):
    box = page.locator(self.chatInputSel).first
    await box.click(timeout=5000)
    if (await box.inner_text()).strip():
      await box.press("Control+A")
      await box.press("Backspace")
  @staticmethod
  def _retryWait(attempt: int) -> float:
    return min(15.0, 1.0 + 1.5 * attempt)
  async def _sendTurn(self, session: dict, me: dict, peer: dict, text: str,
            expectMsg: str = "") -> bool:
    attempt = -1
    while self.warmupRunning:
      attempt += 1
      if attempt > 1:
        await asyncio.sleep(self._retryWait(attempt - 1))
        if not self.warmupRunning:
          return False
      try:
        page = session.get("page")
        offTarget = (
          page is None or page.is_closed()
          or (await self._chatState(page))["title"] != session.get("title")
          or (
            attempt == 0 and expectMsg
            and not await self._bubbleVisible(page, expectMsg, timeout=6000)
          )
        )
        if attempt > 0 or offTarget:
          await self.log(
            "warning",
            f"[Nuôi Tài Khoản] '{me['name']}' Bị Gián Đoạn — Quay Lại Hội Thoại Với "
            f"'{peer['name']}' & Gõ Lại Từ Đầu (Lần Thử {attempt + 1}).",
            accountID=me["id"]
          )
          if not await self._returnToChat(session, me, peer, expectMsg=expectMsg):
            continue
          page = session["page"]
        await self._clearInput(page)
        if not await self._typeGuarded(page, text, session["title"]):
          continue
        await self._humanPause(0.4, 1.2)
        if not self.warmupRunning:
          return False
        if not await self._verifyTarget(page, session["title"], text):
          continue
        await page.keyboard.press("Enter")
      except Exception:
        continue
      if await self._bubbleVisible(page, text):
        await self._humanPause(0.6, 1.5)
        return True
      if await self._returnToChat(session, me, peer) and \
          await self._bubbleVisible(session["page"], text, timeout=4000):
        return True
      return False
    return False
  async def _runPairDialogue(self, accA: dict, accB: dict, scripts: list) -> int:
    pk = _pairKey(accA["id"], accB["id"])
    sIdx, startTurn, used = self._pickScript(pk, len(scripts))
    script = scripts[sIdx]
    await self.log(
      "info",
      f"[Nuôi Tài Khoản] Cặp '{accA['name']}' ↔ '{accB['name']}' — Kịch Bản #{sIdx + 1} "
      f"({len(script)} Lượt){', Diễn Tiếp Từ Lượt ' + str(startTurn + 1) if startTurn else ''}",
      accountID=accA["id"]
    )
    who = {"A": accA, "B": accB}
    sessions = {}
    lastMsg = {}
    sent = 0
    for tIdx in range(startTurn, len(script)):
      if not self.warmupRunning:
        self._savePairState(pk, sIdx, tIdx, used)
        return sent
      speaker, template = script[tIdx]
      me, peer = who[speaker], who["B" if speaker == "A" else "A"]
      try:
        if me["id"] not in sessions:
          page = await self._ensureReady(me, headless=getattr(self, "_warmupHeadless", False))
          if page is None:
            await self.log(
              "warning",
              f"[Nuôi Tài Khoản] Tài Khoản '{me['name']}' Chưa Vào Được Khung Chat "
              f"(Có Thể Đang Ở Màn Hình Quét QR). Dừng Hội Thoại Này.",
              accountID=me["id"]
            )
            self._savePairState(pk, sIdx, tIdx, used)
            return sent
          sessions[me["id"]] = {"page": page, "title": ""}
          tries = 0
          while not await self._returnToChat(
            sessions[me["id"]], me, peer, expectMsg=lastMsg.get(peer["id"], "")
          ):
            if not self.warmupRunning:
              self._savePairState(pk, sIdx, tIdx, used)
              return sent
            tries += 1
            await self.log(
              "warning",
              f"[Nuôi Tài Khoản] '{me['name']}' Chưa Mở Được Hội Thoại Với '{peer['name']}' "
              f"(SĐT {peer.get('phone')}), Thử Lại (Lần {tries + 1}).",
              accountID=me["id"]
            )
            await asyncio.sleep(self._retryWait(tries))
        await browserManager.checkPageStillLoggedIn(sessions[me["id"]]["page"], me["id"])
        msg = fillScriptLine(
          template, name=peer.get("name") or "bạn", phone=peer.get("phone") or ""
        )
        OK = await self._sendTurn(
          sessions[me["id"]], me, peer, msg, expectMsg=lastMsg.get(peer["id"], "")
        )
        if OK:
          sent += 1
          lastMsg[me["id"]] = msg
          await self.log(
            "success",
            f"[Nuôi Tài Khoản] ({tIdx + 1}/{len(script)}) '{me['name']}' → '{peer['name']}': {msg}",
            accountID=me["id"]
          )
        else:
          if not self.warmupRunning:
            self._savePairState(pk, sIdx, tIdx, used)
            return sent
          await self.log(
            "warning",
            f"[Nuôi Tài Khoản] Đã Nhấn Gửi Lượt {tIdx + 1} ('{me['name']}' → '{peer['name']}') "
            f"Nhưng Ko Thấy Tin Hiện Lên. Có Thể Zalo Đang Chặn. Dừng Hội Thoại Này.",
            accountID=me["id"]
          )
          self._savePairState(pk, sIdx, tIdx, used)
          return sent
        if tIdx < len(script) - 1:
          await asyncio.sleep(self._readingTime(msg))
      except Exception as turnE:
        await self.log(
          "warning",
          f"[Nuôi Tài Khoản] Lỗi Ở Lượt {tIdx + 1} ('{me['name']}' → '{peer['name']}'): {turnE}",
          accountID=me["id"]
        )
        self._savePairState(pk, sIdx, tIdx, used)
        return sent
    self._savePairState(pk, sIdx, 0, used + [sIdx])
    return sent
  def _notifyStatus(self):
    cb = getattr(self, "statusCallback", None)
    if callable(cb):
      try:
        cb()
      except Exception:
        pass
  async def runWarmupAccounts(
    self,
    accountIDs: list,
    rounds: int = 3,
    delayMin: int = 10,
    delayMax: int = 25,
    customScripts: list = None,
    threads=2,
    isHeadless: bool = False,
  ):
    if not accountIDs or getattr(self, "warmupRunning", False):
      return
    self.warmupRunning = True
    self._warmupHeadless = bool(isHeadless)
    self._notifyStatus()
    self._warmupPairState = {}
    raw = "\n".join(customScripts) if isinstance(customScripts, list) else (customScripts or "")
    scripts = parseDialogueScripts(raw)
    if not scripts:
      await self.log("error", "[Nuôi Tài Khoản] Chưa Có Kịch Bản Hội Thoại Nào. Nhập Hoặc Chọn Kịch Bản Rồi Chạy Lại.")
      self.warmupRunning = False
      self._notifyStatus()
      return
    try:
      conn = getLocalDB()
      c = conn.cursor()
      placeholders = ",".join(["?"] * len(accountIDs))
      c.execute(
        f"SELECT a.*, p.host as proxyHost, p.port as proxyPort, p.username as proxyUser, "
        f"p.password as proxyPass, p.proxyType as proxyType "
        f"FROM accounts a LEFT JOIN proxies p ON a.proxy_id = p.id WHERE a.id IN ({placeholders})",
        tuple(accountIDs)
      )
      rows = {r["id"]: dict(r) for r in c.fetchall()}
      conn.close()
      accounts = [rows[i] for i in accountIDs if i in rows and (rows[i].get("status") or "") == "loggedIn"]
      noPhone = [a for a in accounts if not (a.get("phone") or "").strip()]
      for a in noPhone:
        await self.log(
          "warning",
          f"[Nuôi Tài Khoản] Loại '{a['name']}' Khỏi Lịch: Tài Khoản Này Chưa Có Số Điện Thoại. "
          f"Mở Tài Khoản Đó & Bấm Đồng Bộ Danh Bạ Để Lấy Số.",
          accountID=a["id"]
        )
      accounts = [{**a, "phone": (a.get("phone") or "").strip()} for a in accounts if (a.get("phone") or "").strip()]
      if len(accounts) < 2:
        await self.log("error", "[Nuôi Tài Khoản] Cần Ít Nhất 2 Tài Khoản Đã Đăng Nhập & Có SĐT Mới Ghép Cặp Được.")
        return
      maxPairs = max(1, len(accounts) // 2)
      if isinstance(threads, str):
        tStr = threads.strip().lower()
        if tStr in ("all", "auto", "byAccounts", "0", ""):
          pairConcurrency = maxPairs
        else:
          try:
            parsed = int(tStr)
            pairConcurrency = maxPairs if parsed <= 0 else min(parsed, maxPairs)
          except ValueError:
            pairConcurrency = min(2, maxPairs)
      else:
        parsedInt = int(threads or 2)
        pairConcurrency = maxPairs if parsedInt <= 0 else min(parsedInt, maxPairs)
      pairConcurrency = max(1, pairConcurrency)
      modeTxt = "Chạy Ẩn (Headless)" if self._warmupHeadless else "Hiện Chrome"
      await self.log(
        "info",
        f"[Nuôi Tài Khoản] {len(accounts)} Tài Khoản · {len(scripts)} Kịch Bản · {rounds} Vòng · "
        f"{pairConcurrency} Cặp Song Song ({modeTxt})."
      )
      totalSent = 0
      async def _runAndClosePair(accX, accY):
        try:
          return await self._runPairDialogue(accX, accY, scripts)
        except Exception as pairE:
          await self.log(
            "warning",
            f"[Nuôi Tài Khoản] Lỗi Ở Cặp '{accX['name']}' ↔ '{accY['name']}': {pairE}"
          )
          return 0
        finally:
          for a in (accX, accY):
            try:
              await browserManager.closeAccount(a["id"])
            except Exception:
              pass
      for rIdx in range(1, rounds + 1):
        if not self.warmupRunning:
          break
        pairs = buildRoundPairs(accounts)
        double = ""
        hasOddWrap = len(accounts) % 2 == 1 and len(pairs) > 1
        if len(accounts) % 2 == 1:
          double = f"  ('{pairs[0][0]['name']}' Nhắn 2 Lần)"
        await self.log(
          "info",
          f"[Nuôi Tài Khoản] --- Vòng {rIdx}/{rounds} --- "
          + " · ".join(f"{x['name']} ↔ {y['name']}" for x, y in pairs)
          + double
        )
        parallelPairs = pairs[:-1] if hasOddWrap else pairs
        tailPair = pairs[-1] if hasOddWrap else None
        if pairConcurrency <= 1 or len(parallelPairs) <= 1:
          for pIdx, (accX, accY) in enumerate(pairs):
            if not self.warmupRunning:
              break
            totalSent += await _runAndClosePair(accX, accY)
            if pIdx < len(pairs) - 1 and self.warmupRunning:
              dLo = max(3, min(delayMin, delayMax))
              dHi = max(5, dLo, delayMax)
              gap = random.randint(dLo, dHi)
              await self.log("info", f"[Nuôi Tài Khoản] Nghỉ {gap}S Trước Cặp Tiếp Theo...")
              await asyncio.sleep(gap)
        else:
          sem = asyncio.Semaphore(pairConcurrency)
          async def _semPair(accX, accY):
            if not self.warmupRunning:
              return 0
            async with sem:
              if not self.warmupRunning:
                return 0
              return await _runAndClosePair(accX, accY)
          resList = await asyncio.gather(
            *[_semPair(ax, ay) for ax, ay in parallelPairs],
            return_exceptions=True,
          )
          for val in resList:
            if isinstance(val, int):
              totalSent += val
          if tailPair and self.warmupRunning:
            totalSent += await _runAndClosePair(tailPair[0], tailPair[1])
        if rIdx < rounds and self.warmupRunning:
          dLo = max(5, min(delayMin, delayMax) * 2)
          dHi = max(10, dLo, delayMax * 2)
          gap = random.randint(dLo, dHi)
          await self.log("info", f"[Nuôi Tài Khoản] Hết Vòng {rIdx}, Nghỉ {gap}S...")
          await asyncio.sleep(gap)
      await self.log(
        "success",
        f"[Nuôi Tài Khoản] Hoàn Thành! Đã Gửi {totalSent} Lượt Lời Qua {rounds} Vòng"
      )
    except Exception as e:
      await self.log("error", f"[Nuôi Tài Khoản] Lỗi: {e}")
    finally:
      self.warmupRunning = False
      self._notifyStatus()
  def stopWarmup(self):
    self.warmupRunning = False
    self._notifyStatus()