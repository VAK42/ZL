from playwright.async_api import async_playwright, BrowserContext, Page
from client.core.database import findDuplicateAccount, localDBSession, normalizeAccountPhone
from client.core.paths import profilesDir
from typing import Dict, Optional
import asyncio
import shutil
import socket
import json
import os
import re
class AccountLoggedOutError(RuntimeError):
  def __init__(self, accountID: str, message: str = "Tài Khoản Zalo Đã Bị Đăng Xuất Khỏi Zalo Web!"):
    super().__init__(message)
    self.accountID = accountID
class BrowserManager:
  def __init__(self):
    self.playwright = None
    self.contexts: Dict[str, BrowserContext] = {}
    self.pages: Dict[str, Page] = {}
    self.activeProxySigs: Dict[str, str] = {}
    self.activeHeadless: Dict[str, bool] = {}
    self._accountLocks: Dict[str, asyncio.Lock] = {}
    self._launchLocks: Dict[str, asyncio.Lock] = {}
    self._convSnapshots: Dict[str, Dict[str, tuple]] = {}
    self._emittedRealtimeIDs: set = set()
    self._statusChangeCallback = None
    self._notLoggedInStreaks: Dict[str, int] = {}
    self._navCheckInflight: set = set()
    self._cleanUA: str = self._detectCleanChromeUA()
    try:
      os.makedirs(profilesDir, exist_ok=True)
    except Exception:
      pass
  @staticmethod
  def _detectCleanChromeUA() -> str:
    ver = "134.0.0.0"
    for base in (
      r"C:\Program Files\Google\Chrome\Application",
      r"C:\Program Files (x86)\Google\Chrome\Application",
      os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application"),
    ):
      try:
        if base and os.path.isdir(base):
          vers = [d for d in os.listdir(base) if d and d[0].isdigit() and "." in d]
          if vers:
            major = vers[0].split(".")[0]
            ver = f"{major}.0.0.0"
            break
      except Exception:
        continue
    return (
      f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        f"(KHTML, like Gecko) Chrome/{ver} Safari/537.36"
    )
  def _getLock(self, accountID: str) -> asyncio.Lock:
    if accountID not in self._accountLocks:
      self._accountLocks[accountID] = asyncio.Lock()
    return self._accountLocks[accountID]
  def _getLaunchLock(self, accountID: str) -> asyncio.Lock:
    if accountID not in self._launchLocks:
      self._launchLocks[accountID] = asyncio.Lock()
    return self._launchLocks[accountID]
  def getAccountProxy(self, accountID: str) -> Optional[dict]:
    try:
      from client.core.database import getLocalDB
      conn = getLocalDB()
      c = conn.cursor()
      c.execute(
        "SELECT p.host, p.port, p.username, p.password, p.proxyType "
          "FROM accounts a LEFT JOIN proxies p ON a.proxyID = p.id WHERE a.id = ?",
        (accountID,)
      )
      row = c.fetchone()
      conn.close()
      if row and row["host"] and row["port"]:
        return {
          "host": str(row["host"]).strip(),
          "port": int(row["port"]),
          "username": (row["username"] or "").strip(),
          "password": (row["password"] or "").strip(),
          "proxyType": (row["proxyType"] or "http").strip().lower()
        }
    except Exception as e:
      print(f"[BrowserManager] Get Account Proxy Error For {accountID}: {e}")
    return None
  @staticmethod
  def _buildPlaywrightProxy(proxy: Optional[dict]) -> tuple[Optional[dict], str]:
    if not proxy or not proxy.get("host") or not proxy.get("port"):
      return None, "direct"
    rawHost = str(proxy["host"]).strip()
    for prefix in ("http://", "https://", "socks5://", "socks4://"):
      if rawHost.lower().startswith(prefix):
        rawHost = rawHost[len(prefix):]
    rawHost = rawHost.strip("/")
    port = int(proxy["port"])
    ptype = str(proxy.get("proxyType") or "http").strip().lower()
    if ptype not in ("http", "https", "socks5", "socks4"):
      ptype = "http"
    scheme = "socks5" if ptype == "socks5" else ("socks4" if ptype == "socks4" else "http")
    formattedHost = f"[{rawHost}]" if (":" in rawHost and not rawHost.startswith("[")) else rawHost
    serverStr = f"{scheme}://{formattedHost}:{port}"
    proxyConfig = {"server": serverStr}
    username = str(proxy.get("username") or "").strip()
    password = str(proxy.get("password") or "").strip()
    if username:
      proxyConfig["username"] = username
      proxyConfig["password"] = password
    sig = f"{scheme}://{username}:{password}@{rawHost}:{port}"
    return proxyConfig, sig
  async def ensurePlaywright(self):
    if not self.playwright:
      self.playwright = await async_playwright().start()
  async def saveStorageState(self, accountID: str):
    if accountID in self.contexts:
      try:
        profilePath = os.path.join(profilesDir, accountID)
        os.makedirs(profilePath, exist_ok=True)
        stateFile = os.path.join(profilePath, "storageState.json")
        newState = await self.contexts[accountID].storage_state()
        newHasSession = any(
          c.get("name") == "zpw_sek" and c.get("value")
          for c in newState.get("cookies", [])
        )
        if not newHasSession and os.path.exists(stateFile):
          try:
            with open(stateFile, "r", encoding="utf-8") as f:
              oldState = json.load(f)
            oldHasSession = any(
              c.get("name") == "zpw_sek" and c.get("value")
              for c in oldState.get("cookies", [])
            )
            if oldHasSession:
              return
          except Exception:
            pass
        with open(stateFile, "w", encoding="utf-8") as f:
          json.dump(newState, f, ensure_ascii=False)
      except Exception as e:
        print(f"[BrowserManager] Save Storage State Error For {accountID}: {e}")
  def clearStorageState(self, accountID: str):
    try:
      stateFile = os.path.join(profilesDir, accountID, "storageState.json")
      if os.path.exists(stateFile):
        os.remove(stateFile)
    except Exception:
      pass
  def removeProfileDir(self, accountID: str):
    try:
      pdir = os.path.join(profilesDir, accountID)
      if os.path.isdir(pdir):
        shutil.rmtree(pdir, ignore_errors=True)
    except Exception:
      pass
  async def launchAccount(self, accountID: str, proxy: Optional[dict] = None, headless: bool = False) -> Page:
    async with self._getLaunchLock(accountID):
      return await self._launchAccountLocked(accountID, proxy=proxy, headless=headless)
  async def _launchAccountLocked(self, accountID: str, proxy: Optional[dict] = None, headless: bool = False) -> Page:
    await self.ensurePlaywright()
    effectiveProxy = proxy if (proxy and proxy.get("host") and proxy.get("port")) else self.getAccountProxy(accountID)
    proxyConfig, proxySig = self._buildPlaywrightProxy(effectiveProxy)
    if accountID in self.pages:
      try:
        page = self.pages[accountID]
        sameProxy = (self.activeProxySigs.get(accountID, "direct") == proxySig)
        needShowWindow = (self.activeHeadless.get(accountID, False) and not headless)
        if not page.is_closed() and sameProxy and not needShowWindow:
          return page
      except Exception:
        pass
      await self.closeAccount(accountID)
      await asyncio.sleep(1.2)
    profilePath = os.path.join(profilesDir, accountID)
    os.makedirs(profilePath, exist_ok=True)
    lockFile = os.path.join(profilePath, "lockfile")
    if os.path.exists(lockFile):
      for _ in range(10):
        try:
          with open(lockFile, "a"):
            break
        except OSError:
          await asyncio.sleep(0.3)
    stateFile = os.path.join(profilePath, "storageState.json")
    baseArgs = [
      "--disable-blink-features=AutomationControlled",
      "--disable-infobars",
      "--disable-session-crashed-bubble",
      "--disable-backgrounding-occluded-windows",
      "--disable-renderer-backgrounding",
      "--no-first-run",
      "--no-default-browser-check",
    ]
    if proxyConfig:
      baseArgs.extend([
        "--webrtc-ip-handling-policy=disable_non_proxied_udp",
        "--force-webrtc-ip-handling-policy",
      ])
    if headless:
      baseArgs.append("--window-size=1280,800")
    if not headless:
      try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
          if s.connect_ex(("127.0.0.1", 9223)) != 0:
            baseArgs.append("--remote-debugging-port=9223")
      except Exception:
        pass
    context = None
    channels = ["chrome", "chrome", "msedge", None]
    for idx, ch in enumerate(channels):
      try:
        currentArgs = list(baseArgs)
        if not headless:
          currentArgs.append("--start-maximized")
        kwargs = {
          "user_data_dir": profilePath,
          "headless": headless,
          "user_agent": self._cleanUA,
          "viewport": None if not headless else {"width": 1280, "height": 800},
          "proxy": proxyConfig,
          "args": currentArgs,
          "ignore_default_args": ["--enable-automation", "--disable-background-networking"]
        }
        if ch:
          kwargs["channel"] = ch
        context = await self.playwright.chromium.launch_persistent_context(**kwargs)
        break
      except Exception:
        if idx == 0:
          await asyncio.sleep(0.8)
        continue
    if not context:
      currentArgs = list(baseArgs)
      context = await self.playwright.chromium.launch_persistent_context(
        user_data_dir=profilePath,
        headless=headless,
        user_agent=self._cleanUA,
        viewport={"width": 1280, "height": 800},
        proxy=proxyConfig,
        args=currentArgs,
        ignore_default_args=["--enable-automation", "--disable-background-networking"]
      )
    liveHasSEK = False
    restoredFromBackup = False
    if os.path.exists(stateFile):
      try:
        liveCookies = await context.cookies(["https://chat.zalo.me", "https://zalo.me"])
        liveHasSEK = any(c.get("name") == "zpw_sek" and c.get("value") for c in liveCookies)
        if not liveHasSEK:
          with open(stateFile, "r", encoding="utf-8") as f:
            stateData = json.load(f)
          savedCookies = stateData.get("cookies") or []
          hasValidSEK = any(c.get("name") == "zpw_sek" and c.get("value") for c in savedCookies)
          if savedCookies and hasValidSEK:
            await context.add_cookies(savedCookies)
            restoredFromBackup = True
      except Exception as e:
        print(f"[BrowserManager] Phục Hồi Cookies Dự Phòng Lỗi: {e}")
    else:
      try:
        liveCookies = await context.cookies(["https://chat.zalo.me", "https://zalo.me"])
        liveHasSEK = any(c.get("name") == "zpw_sek" and c.get("value") for c in liveCookies)
      except Exception:
        liveHasSEK = False
    page = context.pages[0] if context.pages else await context.newPage()
    await page.add_init_script("""
      Object.defineProperty(navigator, 'webdriver', {
        get: () => undefined
      });
      (function () {
        try {
          if (location.hostname !== 'chat.zalo.me') return;
          const tries = parseInt(sessionStorage.getItem('__ZPOfflineReloads') || '0', 10);
          if (tries >= 2) return;
          const injectStyle = () => {
            if (document.getElementById('__zp-hide-offline')) return;
            const target = document.head || document.documentElement;
            if (!target) {
              setTimeout(injectStyle, 20);
              return;
            }
            const style = document.createElement('style');
            style.id = '__zp-hide-offline';
            style.textContent = `
              #offline-page img[src*="waning-network"],
              #offline-page .danger,
              #offline-page .loading-sub-title,
              #offline-page #offline-retry {
                display: none !important;
              }
              #offline-page::after {
                content: "Đang Kết Nối Zalo...";
                display: block;
                margin-top: 16px;
                font-size: 14px;
                color: #0068ff;
                font-weight: 500;
              }
            `;
            target.appendChild(style);
          };
          injectStyle();
          let reloaded = false;
          const checkOffline = () => {
            if (reloaded) return;
            injectStyle();
            const el = document.getElementById('offline-page');
            if (el) {
              reloaded = true;
              sessionStorage.setItem('__ZPOfflineReloads', String(tries + 1));
              setTimeout(() => {
                if (document.getElementById('offline-page')) {
                  location.reload();
                }
              }, 2500);
            }
          };
          const obs = new MutationObserver(checkOffline);
          const startObs = () => {
            injectStyle();
            if (document.body) {
              checkOffline();
              obs.observe(document.body, { childList: true, subtree: true });
            } else {
              setTimeout(startObs, 30);
            }
          };
          startObs();
        } catch (e) {}
      })();
    """)
    if restoredFromBackup and os.path.exists(stateFile):
      try:
        with open(stateFile, "r", encoding="utf-8") as f:
          stateData = json.load(f)
        origins = stateData.get("origins", [])
        for item in origins:
          if "zalo.me" in item.get("origin", ""):
            lsDict = {entry["name"]: entry["value"] for entry in item.get("localStorage", [])}
            if lsDict:
              JSInject = f"""
                try {{
                  if (localStorage.length === 0) {{
                    const savedLS = {json.dumps(lsDict)};
                    for (const [k, v] of Object.entries(savedLS)) {{
                      if (!localStorage.getItem(k)) {{
                        localStorage.setItem(k, v);
                      }}
                    }}
                  }}
                }} catch(e) {{}}
              """
              await page.add_init_script(JSInject)
      except Exception as e:
        print(f"[BrowserManager] Inject LocalStorage Dự Phòng Lỗi: {e}")
    def onCloseHandler():
      try:
        asyncio.create_task(self.saveStorageState(accountID))
      except Exception:
        pass
      if self.pages.get(accountID) is page:
        self.pages.pop(accountID, None)
        self.contexts.pop(accountID, None)
        self.activeProxySigs.pop(accountID, None)
        self.activeHeadless.pop(accountID, None)
        self._notLoggedInStreaks.pop(accountID, None)
    def onFrameNavigated(frame):
      try:
        if frame == page.main_frame:
          URL = frame.url or ""
          if "id.zalo.me" in URL and "checksession" not in URL:
            asyncio.create_task(self._handleNavLogoutCheck(accountID, page))
      except Exception:
        pass
    page.on("close", lambda p: onCloseHandler())
    page.on("framenavigated", onFrameNavigated)
    if "chat.zalo.me" not in page.url and "id.zalo.me" not in page.url:
      try:
        await page.goto("https://chat.zalo.me/", wait_until="domcontentloaded", timeout=45000)
        await asyncio.sleep(2)
      except Exception as e:
        print(f"[BrowserManager] Navigate To Zalo Error: {e}")
    self.contexts[accountID] = context
    self.pages[accountID] = page
    self.activeProxySigs[accountID] = proxySig
    self.activeHeadless[accountID] = bool(headless)
    return page
  async def triggerZaloWebSyncMessages(self, page: Page) -> bool:
    try:
      if not page or page.is_closed() or "chat.zalo.me" not in (page.url or ""):
        return False
      clicked = await page.evaluate("""() => {
        const norm = (s) => (s || '').replace(/\\u00a0/g, ' ').trim().toLowerCase();
        const targets = ['đồng bộ ngay', 'đồng bộ', 'sync now'];
        const cands = document.querySelectorAll('a, button, span, div');
        for (const el of cands) {
          if (el.closest('.zl-modal__dialog, [role="dialog"]')) continue;
          const t = norm(el.innerText);
          if (!targets.includes(t)) continue;
          if (Array.from(el.children).some(c => targets.includes(norm(c.innerText)))) continue;
          const style = window.getComputedStyle(el);
          if (!style || style.display === 'none' || style.visibility === 'hidden') continue;
          const r = el.getBoundingClientRect();
          if (!r || r.width < 30 || r.height < 14 || r.left < 50 || r.left > 430) continue;
          el.click();
          return true;
        }
        return false;
      }""")
      if clicked:
        await asyncio.sleep(1.5)
        await page.evaluate("""() => {
          const norm = (s) => (s || '').replace(/\\u00a0/g, ' ').trim().toLowerCase();
          const okLabels = new Set(['đồng bộ ngay', 'đồng bộ', 'xác nhận', 'đồng ý', 'sync now']);
          const dlgs = document.querySelectorAll('.zl-modal__dialog, [role="dialog"]');
          for (const dlg of dlgs) {
            for (const b of dlg.querySelectorAll('button, div.z--btn, div.z--btn--v2, [role="button"]')) {
              if (okLabels.has(norm(b.innerText))) {
                b.click();
                return true;
              }
            }
          }
          return false;
        }""")
      return bool(clicked)
    except Exception:
      return False
  async def _hasZaloDisconnectError(self, page: Page) -> bool:
    try:
      if page.is_closed():
        return False
      return bool(await page.evaluate("""() => {
        const t = (document.body ? document.body.innerText : '') || '';
        const low = t.toLowerCase();
        return (
          low.includes('không thể kết nối tới máy chủ') ||
          low.includes('vui lòng kiểm tra lại đường truyền') ||
          low.includes('cannot connect to server')
        );
      }"""))
    except Exception:
      return False
  async def _prewarmZaloStaticCache(self, page: Page):
    try:
      import urllib.request
      def _fetchChatAssets() -> list[str]:
        req = urllib.request.Request(
          "https://chat.zalo.me/",
          headers={"User-Agent": self._cleanUA}
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
          HTML = resp.read().decode("utf-8", errors="ignore")
        rawURLs = re.findall(r'''(?:src|href)=["']([^"']+\.(?:js|css)(?:\?[^"']*)?)["']''', HTML)
        URLs = []
        seen = set()
        for u in rawURLs:
          if u.startswith("//"):
            u = "https:" + u
          elif u.startswith("/"):
            u = "https://chat.zalo.me" + u
          if not u.startswith("http"):
            continue
          if u not in seen:
            seen.add(u)
            URLs.append(u)
        return URLs[:40]
      assetURLs = await asyncio.to_thread(_fetchChatAssets)
      if not assetURLs or page.is_closed():
        return
      if "id.zalo.me" not in (page.url or ""):
        return
      await page.evaluate("""async (URLs) => {
        const batchSize = 6;
        for (let i = 0; i < URLs.length; i += batchSize) {
          if (!location.hostname.includes('id.zalo.me')) break;
          const chunk = URLs.slice(i, i + batchSize);
          await Promise.allSettled(
            chunk.map(u => fetch(u, { mode: 'no-cors', cache: 'force-cache', credentials: 'omit' }).catch(() => {}))
          );
        }
      }""", assetURLs)
    except Exception:
      pass
  async def openZaloLogin(self, accountID: str, proxy: Optional[dict] = None) -> Page:
    page = await self.launchAccount(accountID, proxy=proxy, headless=False)
    if "chat.zalo.me" not in page.url and "id.zalo.me" not in page.url:
      try:
        await page.goto("https://chat.zalo.me/", wait_until="domcontentloaded", timeout=45000)
      except Exception as e:
        print(f"[BrowserManager] Open Zalo Login Goto Error: {e}")
    try:
      if await self._hasZaloDisconnectError(page):
        await page.reload(wait_until="domcontentloaded", timeout=45000)
    except Exception as e:
      print(f"[BrowserManager] Auto-recover disconnect check error: {e}")
    try:
      await page.bring_to_front()
    except Exception:
      pass
    return page
  _contactsJS = r"""
    async (maxWaitMs) => {
      const sleep = ms => new Promise(r => setTimeout(r, ms));
      let UID = '';
      try { UID = (JSON.parse(localStorage.getItem('sh_user_ids') || '[]')[0]) || localStorage.getItem('sh_z_recentuid') || ''; } catch (e) {}
      const res = { UID, friends: [], groups: [], friendsOk: false, groupsOk: false, error: '' };
      if (!UID) { res.error = 'no uid'; return res; }
      const openDb = n => new Promise((ok, no) => { const r = indexedDB.open(n); r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); });
      const getAll = (db, s) => new Promise(ok => {
        try { const q = db.transaction(s, 'readonly').objectStore(s).getAll(); q.onsuccess = () => ok(q.result || []); q.onerror = () => ok([]); }
        catch (e) { ok([]); }
      });
      let req = window.__zaloProWPRequire;
      if (!req && window.webpackJsonp) {
        try {
          const id = '__ZPContacts' + Date.now();
          window.webpackJsonp.push([[id], { [id]: function (m, e, r) { req = r; } }, [[id]]]);
          window.__zaloProWPRequire = req;
        } catch (e) {}
      }
      const findGroupStore = () => {
        if (!req || !req.c) return null;
        for (const id in req.c) {
          const ex = req.c[id] && req.c[id].exports;
          if (!ex) continue;
          const cands = [ex];
          try { for (const k of Object.keys(ex)) cands.push(ex[k]); } catch (e) {}
          for (const o of cands) {
            try { if (o && typeof o.getGroupsListSync === 'function') return o; } catch (e) {}
          }
        }
        return null;
      };
      const looksEncrypted = s => typeof s === 'string' && /^[A-Za-z0-9+/]{16,}={0,2}$/.test(s) && s.length % 4 === 0;
      const deadline = Date.now() + (maxWaitMs || 20000);
      while (Date.now() < deadline) {
        if (!res.groupsOk) {
          try {
            const st = findGroupStore();
            if (st) {
              let list = st.getGroupsListSync();
              if ((!list || !list.length) && typeof st.getGroupsList === 'function') list = await st.getGroupsList();
              if (list && list.length) {
                res.groups = list.filter(g => g && (g.userId || g.id)).map(g => {
                  const ava = g.fullAvt || g.avatar || '';
                  return {
                    id: String(g.userId || g.id),
                    name: looksEncrypted(g.displayName) ? '' : (g.displayName || g.name || ''),
                    avatar: ava,
                    total: g.totalMember || (Array.isArray(g.memberIds) ? g.memberIds.length : 0),
                    creator: g.creatorId || ''
                  };
                });
                res.groupsOk = true;
              }
            }
          } catch (e) { res.error = 'groups: ' + e; }
        }
        if (!res.friendsOk) {
          try {
            const db = await openDb('zdb_' + UID);
            const fr = (await getAll(db, 'friend')).filter(f => f && f.userId && (f.isFr === undefined || f.isFr == 1));
            db.close();
            if (fr.length) {
              const info = {};
              try {
                const zl = await openDb('zlocalstorage');
                for (const it of await getAll(zl, 'info-cache')) info[it.key] = it.val;
                zl.close();
              } catch (e) {}
              const miniStore = req ? req('UiPd')?.default : null;
              res.friends = fr.filter(f => String(f.userId) !== String(UID)).map(f => {
                let name = '', avatar = '';
                try {
                  if (miniStore && typeof miniStore.getMiniInfo === 'function') {
                    const m = miniStore.getMiniInfo(String(f.userId));
                    if (m) {
                      name = m.dName || m.zName || '';
                      avatar = m.avatar || '';
                    }
                  }
                } catch (e) {}
                if (!name || !avatar) {
                  const raw = info['0_' + f.userId] || localStorage.getItem('0_' + f.userId);
                  if (raw) {
                    try {
                      const o = JSON.parse(raw);
                      if (!name) name = o.dName || o.zName || '';
                      if (!avatar) avatar = o.avatar || '';
                    } catch (e) {}
                  }
                }
                if (!name && !looksEncrypted(f.displayName)) name = f.displayName || '';
                if (!name && !looksEncrypted(f.zaloName)) name = f.zaloName || '';
                if (!avatar && typeof f.avatar === 'string' && f.avatar.startsWith('http')) avatar = f.avatar;
                return { id: String(f.userId), name, avatar };
              });
              res.friendsOk = true;
            }
          } catch (e) { res.error = 'friends: ' + e; }
        }
        if (res.groupsOk && res.friendsOk) break;
        await sleep(1500);
      }
      return res;
    }
  """
  async def fetchContacts(self, page: Page, maxWaitMS: int = 20000) -> dict:
    try:
      if not page or page.is_closed():
        return {"friends": [], "groups": [], "friendsOk": False, "groupsOk": False}
      return await page.evaluate(self._contactsJS, maxWaitMS) or {}
    except Exception as e:
      print(f"[BrowserManager] Fetch Contacts Error: {e}")
      return {"friends": [], "groups": [], "friendsOk": False, "groupsOk": False}
  async def extractAccountPhone(self, page: Page) -> str:
    try:
      if not page or page.is_closed():
        return ""
      av = page.locator('div[idelement="avatar"], .nav__tabs__zalo, .zavatar-container').first
      if not await av.is_visible(timeout=3000):
        return ""
      await av.click()
      await asyncio.sleep(0.8)
      hs = page.locator('div:has-text("Hồ sơ của bạn"), span:has-text("Hồ sơ của bạn"), [data-translate-inner="STR_MENU_USER_PROFILE"]').first
      if not await hs.is_visible(timeout=2500):
        await page.keyboard.press("Escape")
        return ""
      await hs.click()
      await asyncio.sleep(1.2)
      modalLoc = page.locator('.zl-modal, .modal-v2, [class*="modal"]').first
      if await modalLoc.is_visible(timeout=3000):
        text = await modalLoc.inner_text()
      else:
        text = await page.evaluate("() => document.body.innerText")
      phone = ""
      lines = [l.strip() for l in text.splitlines() if l.strip()]
      for i, l in enumerate(lines):
        if any(k in l.lower() for k in ["điện thoại", "phone", "số điện thoại"]):
          if i + 1 < len(lines):
            cand = lines[i + 1]
            clean = re.sub(r"[^\d+]", "", cand)
            if len(clean) >= 9:
              phone = clean
              break
      if not phone:
        m = re.search(r'(?:Điện thoại|Phone)[\s\S]*?([+0-9\s]{9,20})', text)
        if m:
          phone = re.sub(r"[^\d+]", "", m.group(1))
      if phone:
        if phone.startswith("+84"):
          phone = "0" + phone[3:]
        elif phone.startswith("84") and len(phone) >= 11:
          phone = "0" + phone[2:]
      await page.keyboard.press("Escape")
      await asyncio.sleep(0.4)
      return phone
    except Exception as e:
      print(f"[BrowserManager] Extract Account Phone Error: {e}")
      try:
        await page.keyboard.press("Escape")
      except Exception:
        pass
      return ""
  def _saveContacts(self, accountID: str, contacts: dict):
    import datetime as _dt
    from client.core.database import getLocalDB
    now = _dt.datetime.now().isoformat()
    conn = getLocalDB()
    c = conn.cursor()
    try:
      if contacts.get("friendsOk"):
        c.execute("DELETE FROM accountFriends WHERE accountID = ?", (accountID,))
        c.executemany(
          "INSERT INTO accountFriends (accountID, userID, name, avatar, updatedAt) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT (accountID, userID) DO UPDATE SET name = EXCLUDED.name, avatar = EXCLUDED.avatar, updatedAt = EXCLUDED.updatedAt",
          [(accountID, f["id"], f.get("name") or "", f.get("avatar") or "", now) for f in contacts.get("friends", [])]
        )
      if contacts.get("groupsOk"):
        c.execute("DELETE FROM accountGroups WHERE accountID = ?", (accountID,))
        c.executemany(
          "INSERT INTO accountGroups (accountID, groupID, name, avatar, totalMember, creatorID, updatedAt) VALUES (?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (accountID, groupID) DO UPDATE SET name = EXCLUDED.name, avatar = EXCLUDED.avatar, totalMember = EXCLUDED.totalMember, creatorID = EXCLUDED.creatorID, updatedAt = EXCLUDED.updatedAt",
          [(accountID, g["id"], g.get("name") or "", g.get("avatar") or "", int(g.get("total") or 0), g.get("creator") or "", now)
          for g in contacts.get("groups", [])]
        )
      conn.commit()
    finally:
      conn.close()
  _contactCardWPJS = r"""
    async ({ phone, targetConvID, cachedUID, cachedName, cachedAvatar, cachedQR }) => {
      const diag = { step: '', err: '' };
      try {
        let req = window.__zaloProWPRequire;
        if (!req && window.webpackJsonp) {
          try {
            const id = '__ZPCard' + Date.now();
            window.webpackJsonp.push([[id], { [id]: function(m, e, r) { req = r; } }, [[id]]]);
            window.__zaloProWPRequire = req;
          } catch (e) {}
        }
        if (!req) {
          diag.err = 'noWPRequire';
          return { ok: false, diag };
        }
        const fBUP = req('fBUP')?.default || req('fBUP')?.a || req('fBUP');
        const z0WU = req('z0WU')?.default || req('z0WU')?.a || req('z0WU');
        const Ydol = req('Ydol')?.default || req('Ydol');
        const PopupActions = req('97kL')?.PopupActions;
        const msgTypes = req('1pet');
        const rawPhone = String(phone || '').replace(/[^\d+]/g, '');
        const p0 = rawPhone.startsWith('+84')
          ? '0' + rawPhone.slice(3)
          : (rawPhone.startsWith('84') && rawPhone.length >= 10 ? '0' + rawPhone.slice(2) : rawPhone);
        const p84 = p0.startsWith('0') ? '84' + p0.slice(1) : rawPhone.replace(/^\+/, '');
        const displayPhone = p0 || rawPhone;
        const decodeResp = (raw) => {
          if (!raw || !raw.data) return null;
          if (typeof raw.data.data === 'string' && z0WU && typeof z0WU.decodeAES === 'function') {
            const s = z0WU.decodeAES(raw.data.data);
            return typeof s === 'string' ? JSON.parse(s) : s;
          }
          return raw.data;
        };
        const withTimeout = (p, ms = 3500) => Promise.race([
          Promise.resolve(p),
          new Promise((_, rej) => setTimeout(() => rej(new Error('timeout')), ms))
        ]);
        let UID = String(cachedUID || '').trim();
        let name = String(cachedName || '').trim();
        let avatar = String(cachedAvatar || '').trim();
        let QR = String(cachedQR || '').trim();
        if ((!UID || !name || !avatar) && fBUP && typeof fBUP.getUserByPhone === 'function') {
          diag.step = 'getUserByPhone';
          const variants = Array.from(new Set([p84, p0].filter(Boolean)));
          for (const pv of variants) {
            try {
              const raw = await withTimeout(fBUP.getUserByPhone(pv), 3500);
              const dec = decodeResp(raw);
              const d = dec?.data || dec;
              const foundUID = String(d?.uid || d?.userId || '').trim();
              if (/^\d{6,}$/.test(foundUID)) {
                UID = foundUID;
                name = String(d.display_name || d.zalo_name || d.displayName || d.dName || name || displayPhone).trim();
                avatar = String(d.avatar || d.fullAvt || avatar || '').trim();
                break;
              }
            } catch (e) {
              diag.err = 'lookup:' + String(e && e.message || e);
            }
          }
        }
        if (!UID) {
          return { ok: false, UID, name, avatar, QR, phone: displayPhone, diag };
        }
        if (!QR && fBUP && typeof fBUP.getQRProfileUser === 'function') {
          diag.step = 'getQRProfileUser';
          try {
            const QRRaw = await withTimeout(fBUP.getQRProfileUser([uid]), 3000);
            const qrDec = decodeResp(QRRaw);
            const QRMap = qrDec?.data || qrDec || {};
            if (QRMap && typeof QRMap[uid] === 'string' && QRMap[uid].startsWith('http')) {
              QR = QRMap[uid];
            }
          } catch (e) {}
        }
        diag.step = 'dispatchShareContact';
        let activeCtrl = null;
        try {
          const mgr = req('k+R1')?.default;
          const wins = mgr?.wins ? Object.values(mgr.wins) : [];
          const cleanTarget = String(targetConvID || '').replace(/^g/, '');
          const matchedWin = wins.find(w => {
            const cid = String(w?.controller?.convId || '');
            return cid && (cid === targetConvID || cid.replace(/^g/, '') === cleanTarget);
          }) || wins.find(w => w?.controller?.convId) || wins[0];
          activeCtrl = matchedWin?.controller || null;
        } catch (e) {}
        const sendConvId = String(activeCtrl?.convId || targetConvID || '').trim();
        if (!sendConvId) {
          diag.err = 'noSendConvID';
          return { ok: false, UID, name, avatar, QR, phone: displayPhone, diag };
        }
        const descObj = { phone: displayPhone };
        if (QR) descObj.qrCodeUrl = qr;
        const msgObj = {
          message: {
            action: 'recommened.user',
            params: UID,
            thumb: avatar,
            title: name || displayPhone,
            description: JSON.stringify(descObj)
          },
          msgType: (msgTypes && msgTypes.MSG_CONTACT) ? msgTypes.MSG_CONTACT : 6
        };
        let doneFired = false;
        const donePromise = new Promise(resolve => {
          const timer = setTimeout(() => resolve('timeout'), 1800);
          const onDone = () => {
            doneFired = true;
            clearTimeout(timer);
            resolve('done');
          };
          if (Ydol && typeof Ydol.send === 'function' && PopupActions && PopupActions.SHARE_CONTACT) {
            Ydol.send(PopupActions.SHARE_CONTACT, {
              messages: [msgObj],
              conversationId: sendConvId,
              onDone
            });
          } else if (activeCtrl && typeof activeCtrl._shareMessage === 'function') {
            activeCtrl._shareMessage([msgObj], sendConvId, onDone);
          } else {
            clearTimeout(timer);
            resolve('noSender');
          }
        });
        const status = await donePromise;
        if (status === 'noSender') {
          diag.err = 'noSender';
          return { ok: false, UID, name, avatar, QR, phone: displayPhone, diag };
        }
        diag.step = 'sent:' + status;
        return { ok: true, UID, name, avatar, QR, phone: displayPhone, doneFired, diag };
      } catch (err) {
        diag.err = String(err && (err.message || err));
        return { ok: false, diag };
      }
    }
  """
  _inboxConvsJS = r"""
    async (limit) => {
      let req = window.__zaloProWPRequire;
      if (!req && window.webpackJsonp) {
        try {
          const id = '__inbox' + Date.now();
          window.webpackJsonp.push([[id], { [id]: function(m, e, r) { req = r; } }, [[id]]]);
          window.__zaloProWPRequire = req;
        } catch(e) {}
      }
      if (!req) return [];
      let mod = req('XS0u')?.default;
      if (!mod && req.c) {
        for (const mid in req.c) {
          const ex = req.c[mid] && req.c[mid].exports;
          const d = ex && ex.default;
          if (d && typeof d.getConversations === 'function') { mod = d; break; }
          if (ex && typeof ex.getConversations === 'function') { mod = ex; break; }
        }
      }
      if (!mod) return [];
      const rawConvs = (await mod.getConversations()) || [];
      const openDb = n => new Promise((ok, no) => { const r = indexedDB.open(n); r.onsuccess = () => ok(r.result); r.onerror = () => ok(null); });
      const zl = await openDb('zlocalstorage');
      const infoMap = {};
      if (zl) {
        try {
          const q = zl.transaction('info-cache', 'readonly').objectStore('info-cache').getAll();
          const items = await Promise.all([new Promise(r => { q.onsuccess = () => r(q.result); q.onerror = () => r([]); })]);
          for (const it of items[0]) infoMap[it.key] = it.val;
          zl.close();
        } catch(e) {}
      }
      const groupMap = {};
      try {
        let groupStore = req('Gm1y')?.default;
        if (!groupStore && req.c) {
          for (const mid in req.c) {
            const ex = req.c[mid] && req.c[mid].exports;
            const d = ex && ex.default;
            if (d && typeof d.getGroupsListSync === 'function') { groupStore = d; break; }
            if (ex && typeof ex.getGroupsListSync === 'function') { groupStore = ex; break; }
          }
        }
        if (groupStore) {
          const gl = groupStore.getGroupsListSync() || [];
          for (const g of gl) {
            const gid = String(g.userId || g.id || '');
            if (!gid) continue;
            groupMap[gid] = g;
            const cleanGid = gid.replace(/^g/, '');
            groupMap[cleanGid] = g;
            const exists = rawConvs.some(c => {
              const cid = String(c.id || c.userId || '');
              return cid === gid || cid === cleanGid || ('g' + cid) === gid;
            });
            if (!exists) {
              rawConvs.push({
                id: gid,
                userId: gid,
                isGroup: true,
                displayName: g.displayName || g.name || '',
                avatar: g.fullAvt || g.avatar || '',
                unread: Number(g.unread || g.unreadCount || 0),
                totalMsg: Number(g.totalMember || 0)
              });
            }
          }
        }
      } catch(e) {}
      let sendToMeId = window.__zaloProSendToMeID || '3502697311680658697';
      const muteCheckers = [];
      const mutedIdSet = new Set();
      const nowMs = Date.now();
      const nowSec = Math.floor(nowMs / 1000);
      const isMuteValActive = (v) => {
        if (v === true || v === 1 || v === -1) return true;
        if (typeof v === 'number' && v > 0) {
          if (v > 1e12) return v > nowMs;
          if (v > 1e9) return v > nowSec;
          return v === 1;
        }
        if (v && typeof v === 'object') {
          if (v.isMuted === true || v.muted === true || v.mute === true || v.mute === 1) return true;
          const dur = Number(v.duration ?? 0);
          if (dur === -1) return true;
          if (dur > 0) {
            const start = Number(v.startTime ?? v.systemTime ?? 0);
            const cur = Number(v.currentTime ?? nowSec);
            if (!start) return true;
            const startSec = start > 1e12 ? Math.floor(start / 1000) : start;
            const curSec = cur > 1e12 ? Math.floor(cur / 1000) : cur;
            const durSec = dur > 1e9 ? Math.floor(dur / 1000) : dur;
            if (startSec + durSec > curSec) return true;
          }
          const t = Number(v.muteTime ?? v.muteUntil ?? v.expireTime ?? v.endTime ?? v.time ?? 0);
          if (t === -1) return true;
          if (t > 1e12 && t > nowMs) return true;
          if (t > 1e9 && t > nowSec) return true;
        }
        return false;
      };
      if (!window.__zaloProSendToMeID) {
        try {
          if (req.c) {
            for (const mid in req.c) {
              const ex = req.c[mid] && req.c[mid].exports;
              const d = ex && ex.default;
              if (d && d.sendToMeId) { sendToMeId = String(d.sendToMeId); window.__zaloProSendToMeID = sendToMeId; break; }
              if (ex && ex.sendToMeId) { sendToMeId = String(ex.sendToMeId); window.__zaloProSendToMeID = sendToMeId; break; }
            }
          }
        } catch(e) {}
      }
      const domMutedNames = new Set();
      try {
        const rows = document.querySelectorAll('.conv-item');
        for (const row of rows) {
          const hasMuteIcon = Boolean(
            row.querySelector('[class*="mute"], [class*="bell-slash"], [data-id*="mute"], .ic-mute, .conv-status-mute, i[class*="mute"]')
          );
          if (hasMuteIcon) {
            const titleEl = row.querySelector('.conv-item-title__name, .conv-item-title, .truncate');
            const txt = (titleEl?.textContent || '').trim().toLowerCase();
            if (txt) domMutedNames.add(txt);
            const did = row.getAttribute('data-id') || row.getAttribute('id') || '';
            if (did) {
              const cleaned = did.replace(/^(conv_|item_|g)/, '');
              if (cleaned) { mutedIdSet.add(cleaned); mutedIdSet.add('g' + cleaned); }
            }
          }
        }
      } catch(e) {}
      const getSortTs = (c) => Number(
        (c && c.infoCheckSearch && c.infoCheckSearch.lastMessageTime) ||
        (c && c.lastUpdate) ||
        (c && c.lastMessageTime) ||
        0
      );
      const sortedConvs = [...rawConvs].sort((a, b) => getSortTs(b) - getSortTs(a));
      const targetConvs = sortedConvs.slice(0, limit || 200);
      const results = await Promise.all(targetConvs.map(async (c) => {
        const id = String(c.id || c.userId || '');
        if (!id || id === 'stranger_box') return null;
        let name = c.displayName || c.name || '';
        let avatar = c.avatar || '';
        if (!name && id === sendToMeId) {
          name = 'My Documents';
        }
        const isGroup = Boolean(c.isGroup || id.startsWith('g') || groupMap[id] || groupMap[id.replace(/^g/, '')]);
        if (isGroup) {
          const gInfo = groupMap[id] || groupMap[id.replace(/^g/, '')];
          if (gInfo) {
            name = gInfo.displayName || gInfo.name || name;
            avatar = gInfo.fullAvt || gInfo.avatar || avatar;
          }
        } else if (infoMap['0_' + id]) {
          try {
            const p = JSON.parse(infoMap['0_' + id]);
            name = p.zName || p.dName || name;
            avatar = p.avatar || avatar;
          } catch(e) {}
        }
        let lastMsg = '';
        let lastTime = Number(c.lastMessageTime || c.lastUpdate || 0);
        let lastIsMe = 0;
        try {
          if (typeof mod.getMessageFromConversationByLimit === 'function') {
            let lastFew = await mod.getMessageFromConversationByLimit(id, 1);
            if ((!lastFew || !lastFew.length) && id.startsWith('g')) {
              lastFew = await mod.getMessageFromConversationByLimit(id.replace(/^g/, ''), 1);
            }
            if (lastFew && lastFew.length > 0) {
              const m = lastFew[lastFew.length - 1];
              lastIsMe = String(m.fromUid || '0') === '0' ? 1 : 0;
              if (typeof m.message === 'string') lastMsg = m.message;
              else if (m.quote && typeof m.quote.msg === 'string') lastMsg = m.quote.msg;
              else if (m.properties && m.properties.type === 2) lastMsg = '[Hình ảnh]';
              else if (m.properties && m.properties.type === 3) lastMsg = '[Video]';
              else if (m.properties && m.properties.type === 4) lastMsg = '[Tệp tin]';
              else if (typeof m.message === 'object' && m.message) lastMsg = JSON.stringify(m.message);
              if (typeof m.sendDttm === 'number') lastTime = m.sendDttm;
              else if (typeof m.cliMsgId === 'number') lastTime = m.cliMsgId;
              else lastTime = parseInt(m.sendDttm || m.cliMsgId || 0, 10) || 0;
            }
          }
        } catch(e) {}
        const cleanId = id.replace(/^g/, '');
        const gInfoForMute = isGroup ? (groupMap[id] || groupMap[cleanId]) : null;
        let isMuted =
          mutedIdSet.has(id) ||
          mutedIdSet.has(cleanId) ||
          mutedIdSet.has('g' + cleanId) ||
          isMuteValActive(c.isMuted) ||
          isMuteValActive(c.muted) ||
          isMuteValActive(c.mute) ||
          isMuteValActive(c.muteTime) ||
          isMuteValActive(c.muteUntil) ||
          isMuteValActive(c.isMute) ||
          (gInfoForMute && (
            isMuteValActive(gInfoForMute.isMuted) ||
            isMuteValActive(gInfoForMute.muted) ||
            isMuteValActive(gInfoForMute.mute) ||
            isMuteValActive(gInfoForMute.muteTime) ||
            isMuteValActive(gInfoForMute.muteUntil) ||
            isMuteValActive(gInfoForMute.setting && gInfoForMute.setting.mute)
          )) ||
          (name && domMutedNames.has(String(name).trim().toLowerCase()));
        if (!isMuted && muteCheckers.length > 0) {
          for (const [obj, fn] of muteCheckers) {
            try {
              if (isMuteValActive(obj[fn](id)) || (cleanId !== id && isMuteValActive(obj[fn](cleanId)))) {
                isMuted = true;
                break;
              }
            } catch(e) {}
          }
        }
        return {
          convID: String(id),
          name: String(name || (isGroup ? `Nhóm ${id}` : `Khách ${id}`)),
          avatar: String(avatar || ''),
          isGroup: isGroup ? 1 : 0,
          isMuted: isMuted ? 1 : 0,
          unread: parseInt(c.unread || c.unreadCount || 0, 10) || 0,
          totalMsg: parseInt(c.totalMsg || c.numMsg || 0, 10) || 0,
          lastMsg: String(lastMsg || ''),
          lastTime: Number(lastTime) || 0,
          lastIsMe: lastIsMe
        };
      }));
      return results.filter(Boolean);
    }
  """
  _inboxMsgsJS = r"""
    async ({ convID, limit }) => {
      let req = window.__zaloProWPRequire;
      if (!req && window.webpackJsonp) {
        try {
          const id = '__inboxMsg' + Date.now();
          window.webpackJsonp.push([[id], { [id]: function(m, e, r) { req = r; } }, [[id]]]);
          window.__zaloProWPRequire = req;
        } catch(e) {}
      }
      if (!req) return [];
      const mod = req('XS0u')?.default;
      if (!mod) return [];
      let rawMsgs = [];
      try {
        if (typeof mod.getMessageFromConversationByLimit === 'function') {
          rawMsgs = (await mod.getMessageFromConversationByLimit(convID, limit || 60)) || [];
          if (!rawMsgs.length) {
            if (convID.startsWith('g')) {
              rawMsgs = (await mod.getMessageFromConversationByLimit(convID.replace(/^g/, ''), limit || 60)) || [];
            } else {
              rawMsgs = (await mod.getMessageFromConversationByLimit('g' + convID, limit || 60)) || [];
            }
          }
        }
      } catch(e) {
        return [];
      }
      return rawMsgs.map(m => {
        const isMe = String(m.fromUid || '0') === '0';
        let text = '';
        if (typeof m.message === 'string') text = m.message;
        else if (m.quote && typeof m.quote.msg === 'string') text = m.quote.msg;
        else if (m.properties && m.properties.type === 2) text = '[Hình Ảnh]';
        else if (m.properties && m.properties.type === 3) text = '[Video]';
        else if (m.properties && m.properties.type === 4) text = '[Tệp Tin]';
        else if (typeof m.message === 'object' && m.message) text = JSON.stringify(m.message);
        let ts = 0;
        if (typeof m.sendDttm === 'number') ts = m.sendDttm;
        else if (typeof m.cliMsgId === 'number') ts = m.cliMsgId;
        else ts = parseInt(m.sendDttm || m.cliMsgId || 0, 10) || 0;
        return {
          msgID: String(m.msgId || m.cliMsgId || Date.now()),
          fromUID: String(m.fromUid || ''),
          toUID: String(m.toUid || ''),
          senderName: String(m.dName || (isMe ? 'Bạn' : '')),
          isMe: isMe ? 1 : 0,
          message: text,
          timestamp: ts,
          properties: typeof m.properties === 'object' ? JSON.stringify(m.properties || {}) : String(m.properties || '{}')
        };
      });
    }
  """
  async def fetchInboxConversations(self, accountID: str, limit: int = 60) -> list:
    import datetime as _dt
    from client.core.database import getLocalDB
    page = self.pages.get(accountID)
    openedTemp = False
    try:
      if not page or page.is_closed():
        page = await self.launchAccount(accountID, headless=True)
        openedTemp = True
        await asyncio.sleep(2.5)
      try:
        await self.ensurePageLoggedIn(page, accountID, waitSec=8.0 if openedTemp else 3.0)
      except AccountLoggedOutError:
        return []
      if "chat.zalo.me" in (page.url or ""):
        try:
          readyLoc = page.locator('#contact-search-input, #main-tab, #conversationList, .conv-item, .nav__tabs__zalo').first
          await readyLoc.wait_for(state="visible", timeout=15000 if openedTemp else 5000)
        except Exception:
          pass
      rawConvs = []
      reloadedOnce = False
      for _ in range(12 if openedTemp else 8):
        try:
          if "chat.zalo.me" in (page.url or ""):
            if not reloadedOnce and await self._hasZaloDisconnectError(page):
              reloadedOnce = True
              await page.reload(wait_until="domcontentloaded", timeout=30000)
              await asyncio.sleep(2.5)
              continue
            rawConvs = await page.evaluate(self._inboxConvsJS, limit) or []
            if rawConvs and len(rawConvs) > 0:
              break
        except Exception:
          pass
        await asyncio.sleep(1.0)
      if rawConvs:
        now = _dt.datetime.now().isoformat()
        conn = getLocalDB()
        c = conn.cursor()
        for cv in rawConvs:
          lIsMe = int(cv.get("lastIsMe") or 0)
          c.execute(
            "INSERT INTO accountConversations (accountID, convID, name, avatar, isGroup, isMuted, unread, totalMsg, lastMsg, lastTime, updatedAt) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (accountID, convID) DO UPDATE SET name = EXCLUDED.name, avatar = EXCLUDED.avatar, isGroup = EXCLUDED.isGroup, isMuted = EXCLUDED.isMuted, "
            "unread = CASE "
            "  WHEN ? = 1 THEN 0 "
            "  WHEN EXCLUDED.lastTime > COALESCE(accountConversations.lastTime, 0) AND COALESCE(accountConversations.lastTime, 0) > 0 AND ? = 0 THEN 1 "
            "  ELSE accountConversations.unread "
            "END, "
            "totalMsg = EXCLUDED.totalMsg, lastMsg = EXCLUDED.lastMsg, lastTime = EXCLUDED.lastTime, updatedAt = EXCLUDED.updatedAt",
            (
              str(accountID),
              str(cv.get("convID") or ""),
              str(cv.get("name") or ""),
              str(cv.get("avatar") or ""),
              1 if cv.get("isGroup") else 0,
              1 if cv.get("isMuted") else 0,
              int(cv.get("unread") or 0),
              int(cv.get("totalMsg") or 0),
              str(cv.get("lastMsg") or "") if isinstance(cv.get("lastMsg"), (str, int, float)) else json.dumps(cv.get("lastMsg") or ""),
              int(cv.get("lastTime") or 0),
              str(now),
              lIsMe,
              lIsMe
            )
          )
        conn.commit()
        conn.close()
        return rawConvs
    except Exception as e:
      print(f"[BrowserManager] Fetch Inbox Conversations Error: {e}")
    finally:
      pass
    conn = getLocalDB()
    c = conn.cursor()
    c.execute("SELECT * FROM accountConversations WHERE accountID = ? ORDER BY lastTime DESC, unread DESC LIMIT ?", (accountID, limit))
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows
  async def _syncAccountRealtimeUpdates(self, accountID: str) -> list:
    import datetime as _dt
    import time as _time
    from client.core.database import getLocalDB
    events = []
    page = self.pages.get(accountID)
    if not page or page.is_closed() or "chat.zalo.me" not in (page.url or ""):
      return events
    if self._getLock(accountID).locked():
      return events
    rawConvs = await asyncio.wait_for(page.evaluate(self._inboxConvsJS, 30), timeout=10.0) or []
    if not rawConvs:
      return events
    curSnap = {}
    changedConvs = []
    prevSnap = self._convSnapshots.get(accountID)
    for cv in rawConvs:
      convID = str(cv.get("convID") or "")
      if not convID:
        continue
      lmsg = str(cv.get("lastMsg") or "") if isinstance(cv.get("lastMsg"), (str, int, float)) else json.dumps(cv.get("lastMsg") or "")
      lts = int(cv.get("lastTime") or 0)
      curSnap[convID] = (lts, lmsg)
      if prevSnap is not None:
        old = prevSnap.get(convID)
        if old is None or lts > old[0] or (lts == old[0] and lmsg != old[1]):
          changedConvs.append((cv, old[0] if old else 0))
    self._convSnapshots[accountID] = curSnap
    if prevSnap is None:
      return events
    if not changedConvs:
      return events
    nowISO = _dt.datetime.now().isoformat()
    conn = getLocalDB()
    c = conn.cursor()
    for cv, _oldTS in changedConvs:
      CIDStr = str(cv.get("convID") or "")
      lmsg = str(cv.get("lastMsg") or "") if isinstance(cv.get("lastMsg"), (str, int, float)) else json.dumps(cv.get("lastMsg") or "")
      lIsMe = int(cv.get("lastIsMe") or 0)
      c.execute(
        "INSERT INTO accountConversations (accountID, convID, name, avatar, isGroup, isMuted, unread, totalMsg, lastMsg, lastTime, updatedAt) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT (accountID, convID) DO UPDATE SET name = EXCLUDED.name, avatar = EXCLUDED.avatar, isGroup = EXCLUDED.isGroup, isMuted = EXCLUDED.isMuted, "
        "unread = CASE "
        "  WHEN ? = 1 THEN 0 "
        "  WHEN EXCLUDED.lastTime > COALESCE(accountConversations.lastTime, 0) AND COALESCE(accountConversations.lastTime, 0) > 0 AND ? = 0 THEN 1 "
        "  ELSE accountConversations.unread "
        "END, "
        "totalMsg = EXCLUDED.totalMsg, lastMsg = EXCLUDED.lastMsg, lastTime = EXCLUDED.lastTime, updatedAt = EXCLUDED.updatedAt",
        (
          str(accountID),
          CIDStr,
          str(cv.get("name") or ""),
          str(cv.get("avatar") or ""),
          1 if cv.get("isGroup") else 0,
          1 if cv.get("isMuted") else 0,
          int(cv.get("unread") or 0),
          int(cv.get("totalMsg") or 0),
          lmsg,
          int(cv.get("lastTime") or 0),
          nowISO,
          lIsMe,
          lIsMe
        )
      )
    conn.commit()
    conn.close()
    for cv, oldTS in changedConvs[:3]:
      convID = str(cv.get("convID") or "")
      msgs = await self.fetchInboxMessages(accountID, convID, limit=10)
      emittedForConv = 0
      if msgs:
        newOnes = [m for m in msgs if int(m.get("timestamp") or 0) > oldTS] if oldTS > 0 else [msgs[-1]]
        if not newOnes:
          newOnes = [msgs[-1]]
        for m in newOnes[-3:]:
          msgID = str(m.get("msgID") or "")
          key = f"{accountID}:{convID}:{msgID}"
          if msgID and key in self._emittedRealtimeIDs:
            continue
          if msgID:
            if len(self._emittedRealtimeIDs) > 2000:
              self._emittedRealtimeIDs.clear()
            self._emittedRealtimeIDs.add(key)
          events.append({
            "accountID": accountID,
            "convID": convID,
            "convName": str(cv.get("name") or convID),
            "isGroup": int(cv.get("isGroup") or 0),
            "isMuted": int(cv.get("isMuted") or 0),
            "msg": m
          })
          emittedForConv += 1
      if emittedForConv == 0:
        lts = int(cv.get("lastTime") or 0)
        lmsg = str(cv.get("lastMsg") or "") if isinstance(cv.get("lastMsg"), (str, int, float)) else json.dumps(cv.get("lastMsg") or "")
        lIsMe = int(cv.get("lastIsMe") or 0)
        fallbackMID = f"conv_{convID}_{lts}_{hash(lmsg) & 0xffff}"
        fbKey = f"{accountID}:{convID}:{fallbackMID}"
        if lmsg and fbKey not in self._emittedRealtimeIDs:
          if len(self._emittedRealtimeIDs) > 2000:
            self._emittedRealtimeIDs.clear()
          self._emittedRealtimeIDs.add(fbKey)
          events.append({
            "accountID": accountID,
            "convID": convID,
            "convName": str(cv.get("name") or convID),
            "isGroup": int(cv.get("isGroup") or 0),
            "isMuted": int(cv.get("isMuted") or 0),
            "msg": {
              "msgID": fallbackMID,
              "convID": convID,
              "senderName": str(cv.get("name") or convID),
              "isMe": lIsMe,
              "message": lmsg,
              "timestamp": lts,
            }
          })
    return events
  async def pollRealtimeInboxUpdates(self) -> list:
    events = []
    for accountID in list(self.pages.keys()):
      try:
        evs = await self._syncAccountRealtimeUpdates(accountID)
        if evs:
          events.extend(evs)
      except Exception:
        continue
    return events
  async def markConversationRead(self, accountID: str, convID: str, convName: str = "") -> bool:
    page = self.pages.get(accountID)
    if not page or page.is_closed():
      return False
    if "chat.zalo.me" not in (page.url or ""):
      return False
    async with self._getLock(accountID):
      try:
        res = await page.evaluate("""({ convID, convName }) => {
          const clean = String(convID || '').replace(/^g/, '');
          const nameLower = String(convName || '').trim().toLowerCase();
          try {
            const req = window.__zaloProWPRequire;
            const mod = req && req('XS0u')?.default;
            if (mod) {
              for (const fn of ['markAsRead', 'markConversationAsRead', 'setRead', 'seenConversation']) {
                if (typeof mod[fn] === 'function') {
                  try { mod[fn](convID); } catch(e) {}
                  try { mod[fn](clean); } catch(e) {}
                }
              }
            }
          } catch(e) {}
          const isVisibleConvItem = (el) => {
            if (!el) return false;
            const r = el.getBoundingClientRect();
            return r.width > 50 && r.height >= 25 && r.left >= 55 && r.right <= 450;
          };
          for (const id of [convID, clean, 'g' + clean, 'conv_' + clean, 'item_' + clean]) {
            const el = document.getElementById(id);
            if (isVisibleConvItem(el)) { el.click(); return true; }
          }
          for (const val of [clean, 'g' + clean]) {
            try {
              const el = document.querySelector(`[data-id*="${val}"], [data-uid*="${val}"]`);
              if (isVisibleConvItem(el)) { el.click(); return true; }
            } catch(e) {}
          }
          if (nameLower) {
            const norm = (s) => (s || '').replace(/\\u00a0/g, ' ').trim().toLowerCase();
            const allNodes = Array.from(document.querySelectorAll('.conv-item'));
            for (const el of allNodes) {
              if (!isVisibleConvItem(el)) continue;
              const titleEl = el.querySelector('.conv-item-title__name, .conv-item-title, .truncate') || el;
              const firstLine = norm((titleEl.innerText || '').split('\\n')[0]);
              if (firstLine === nameLower) {
                el.click();
                return true;
              }
            }
          }
          return false;
        }""", {"convId": str(convID), "convName": str(convName or "")})
        return bool(res)
      except Exception:
        return False
  async def fetchInboxMessages(self, accountID: str, convID: str, limit: int = 60) -> list:
    import datetime as _dt
    from client.core.database import getLocalDB
    lock = self._getLock(accountID)
    if not lock.locked():
      async with lock:
        page = self.pages.get(accountID)
        openedTemp = False
        try:
          if not page or page.is_closed():
            page = await self.launchAccount(accountID, headless=True)
            openedTemp = True
            await asyncio.sleep(2.5)
          try:
            await self.ensurePageLoggedIn(page, accountID, waitSec=8.0 if openedTemp else 3.0)
          except AccountLoggedOutError:
            return []
          msgs = []
          for _ in range(3):
            try:
              if "chat.zalo.me" in page.url:
                msgs = await page.evaluate(self._inboxMsgsJS, {"convId": str(convID), "limit": limit}) or []
                if msgs and len(msgs) > 0:
                  break
            except Exception:
              pass
            if not msgs and openedTemp:
              await asyncio.sleep(0.6)
            else:
              break
          if msgs:
            now = _dt.datetime.now().isoformat()
            conn = getLocalDB()
            c = conn.cursor()
            c.execute("SELECT name FROM accountConversations WHERE accountID = ? AND convID = ?", (accountID, convID))
            _cRow = c.fetchone()
            fallbackName = _cRow["name"] if (_cRow and _cRow["name"]) else "Khách"
            latestMsgText = None
            latestMsgTS = 0
            for m in msgs:
              isMe = 1 if m.get("isMe") else 0
              sender = str(m.get("senderName") or "").strip()
              if not sender:
                sender = "Bạn" if isMe else fallbackName
              msgText = str(m.get("message") or "") if isinstance(m.get("message"), (str, int, float)) else json.dumps(m.get("message") or "")
              msgTS = int(m.get("timestamp") or 0)
              if msgTS >= latestMsgTS:
                latestMsgTS = msgTS
                latestMsgText = msgText
              if isMe and msgText:
                if "recommened.user" in msgText or "qrCodeUrl" in msgText:
                  try:
                    mReal = json.loads(msgText)
                    dReal = json.loads(mReal.get("description") or "{}") if isinstance(mReal.get("description"), str) else (mReal.get("description") or {})
                    if not dReal.get("phone"):
                      c.execute(
                        "SELECT message FROM accountMessages WHERE accountID = ? AND convID = ? AND msgID LIKE 'sentLocal%' AND isMe = 1 AND message LIKE '%recommened.user%' AND ABS(timestamp - ?) < 180000 ORDER BY timestamp DESC LIMIT 1",
                        (str(accountID), str(convID), msgTS)
                      )
                      tmpRow = c.fetchone()
                      if tmpRow and tmpRow["message"]:
                        mTmp = json.loads(tmpRow["message"])
                        dTmp = json.loads(mTmp.get("description") or "{}") if isinstance(mTmp.get("description"), str) else (mTmp.get("description") or {})
                        if dTmp.get("phone"):
                          dReal["phone"] = dTmp["phone"]
                          mReal["description"] = json.dumps(dReal, ensure_ascii=False)
                          msgText = json.dumps(mReal, ensure_ascii=False)
                  except Exception:
                    pass
                  c.execute(
                    "DELETE FROM accountMessages WHERE accountID = ? AND convID = ? AND msgID LIKE 'sentLocal%' AND isMe = 1 AND message LIKE '%recommened.user%' AND ABS(timestamp - ?) < 180000",
                    (str(accountID), str(convID), msgTS)
                  )
                else:
                  c.execute(
                    "SELECT msgID, message FROM accountMessages WHERE accountID = ? AND convID = ? AND msgID LIKE 'sentLocal%' AND isMe = 1 AND ABS(timestamp - ?) < 120000",
                    (str(accountID), str(convID), msgTS)
                  )
                  plainReal = self._stripMarkdownPlain(msgText)
                  for tmpR in c.fetchall():
                    tmpMsg = str(tmpR["message"] or "")
                    if tmpMsg == msgText or (plainReal and self._stripMarkdownPlain(tmpMsg) == plainReal):
                      c.execute(
                        "DELETE FROM accountMessages WHERE accountID = ? AND convID = ? AND msgID = ?",
                        (str(accountID), str(convID), str(tmpR["msgID"]))
                      )
              c.execute(
                "INSERT INTO accountMessages (accountID, convID, msgID, fromUID, toUID, senderName, isMe, message, timestamp, properties, createdAt) "
                  "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                  "ON CONFLICT (accountID, convID, msgID) DO UPDATE SET fromUID = EXCLUDED.fromUID, toUID = EXCLUDED.toUID, "
                  "senderName = EXCLUDED.senderName, isMe = EXCLUDED.isMe, message = EXCLUDED.message, timestamp = EXCLUDED.timestamp, "
                  "properties = EXCLUDED.properties, createdAt = EXCLUDED.createdAt",
                (
                  str(accountID),
                  str(convID),
                  str(m.get("msgID") or ""),
                  str(m.get("fromUID") or ""),
                  str(m.get("toUID") or ""),
                  str(sender),
                  isMe,
                  msgText,
                  msgTS,
                  str(m.get("properties") or "{}"),
                  str(now)
                )
              )
            if latestMsgText is not None and latestMsgTS > 0:
              c.execute(
                "UPDATE accountConversations SET lastMsg = ?, lastTime = ?, updatedAt = ? "
                  "WHERE accountID = ? AND convID = ? AND COALESCE(lastTime, 0) < ?",
                (latestMsgText, latestMsgTS, now, str(accountID), str(convID), latestMsgTS)
              )
            conn.commit()
            conn.close()
            return msgs
        except Exception as e:
          print(f"[BrowserManager] Fetch Inbox Messages Error: {e}")
    conn = getLocalDB()
    c = conn.cursor()
    c.execute(
      "SELECT * FROM (SELECT * FROM accountMessages WHERE accountID = ? AND convID = ? ORDER BY timestamp DESC LIMIT ?) sub ORDER BY timestamp ASC",
      (accountID, convID, limit)
    )
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows
  @staticmethod
  def _stripMarkdownPlain(text: str) -> str:
    if not text:
      return ""
    s = str(text).strip()
    if s.startswith("{") and '"action"' in s:
      try:
        obj = json.loads(s)
        if isinstance(obj, dict) and obj.get("action") == "rtf" and obj.get("title"):
          s = str(obj.get("title") or "")
      except Exception:
        pass
    lines = []
    for rawLine in s.split("\n"):
      line = rawLine.strip()
      if line.startswith("# "):
        line = line[2:].strip()
      line = re.sub(r"^(?:•\s+|\d+\.\s+)", "", line)
      line = re.sub(r"(\*\*\*|\*\*|__|~~|\*)", "", line)
      lines.append(line.strip())
    return " ".join(l for l in lines if l).strip().lower()
  @staticmethod
  def _hasRichMarkdown(text: str) -> bool:
    if not text:
      return False
    if re.search(r"(\*\*.+?\*\*|__.+?__|~~.+?~~|\*[^*\n]+\*)", text):
      return True
    return any(line.startswith("# ") for line in text.split("\n"))
  @staticmethod
  def _parseInlineMarkdown(text: str, inherited: set = None) -> list:
    baseStyles = set(inherited or ())
    tokenRE = re.compile(r"(\*\*\*[^\n]+?\*\*\*|\*\*[^\n]+?\*\*|__[^\n]+?__|~~[^\n]+?~~|\*[^*\n]+\*)")
    segments = []
    pos = 0
    for m in tokenRE.finditer(text):
      if m.start() > pos:
        segments.append((text[pos:m.start()], set(baseStyles)))
      tok = m.group(0)
      if tok.startswith("***") and tok.endswith("***") and len(tok) > 6:
        segments.extend(BrowserManager._parseInlineMarkdown(tok[3:-3], baseStyles | {"bold", "italic"}))
      elif tok.startswith("**") and tok.endswith("**") and len(tok) > 4:
        segments.extend(BrowserManager._parseInlineMarkdown(tok[2:-2], baseStyles | {"bold"}))
      elif tok.startswith("__") and tok.endswith("__") and len(tok) > 4:
        segments.extend(BrowserManager._parseInlineMarkdown(tok[2:-2], baseStyles | {"underline"}))
      elif tok.startswith("~~") and tok.endswith("~~") and len(tok) > 4:
        segments.extend(BrowserManager._parseInlineMarkdown(tok[2:-2], baseStyles | {"strike"}))
      elif tok.startswith("*") and tok.endswith("*") and len(tok) > 2:
        segments.extend(BrowserManager._parseInlineMarkdown(tok[1:-1], baseStyles | {"italic"}))
      else:
        segments.append((tok, set(baseStyles)))
      pos = m.end()
    if pos < len(text):
      segments.append((text[pos:], set(baseStyles)))
    return segments
  @staticmethod
  def _parseRichMarkdownLines(text: str) -> list:
    parsedLines = []
    for rawLine in text.split("\n"):
      isHeading = rawLine.startswith("# ")
      content = rawLine[2:] if isHeading else rawLine
      segments = BrowserManager._parseInlineMarkdown(content)
      if not segments and content == "":
        segments.append(("", set()))
      parsedLines.append({"heading": isHeading, "segments": segments})
    return parsedLines
  async def _toggleZaloRTFStyle(self, page: Page, style: str):
    if style == "heading":
      await page.keyboard.press("Control+b")
      return
    selMap = {
      "bold": [
        '[data-id*="Bold"]', '[data-id*="bold"]', '[data-translate-title*="BOLD"]',
        '[title*="In đậm"]', '[title*="Bold"]', '.rtf-toolbar [class*="bold"]', 'i[class*="Bold"]',
      ],
      "italic": [
        '[data-id*="Italic"]', '[data-id*="italic"]', '[data-translate-title*="ITALIC"]',
        '[title*="In nghiêng"]', '[title*="Italic"]', '.rtf-toolbar [class*="italic"]', 'i[class*="Italic"]',
      ],
      "underline": [
        '[data-id*="Underline"]', '[data-id*="underline"]', '[data-translate-title*="UNDERLINE"]',
        '[title*="Gạch chân"]', '[title*="Underline"]', '.rtf-toolbar [class*="underline"]', 'i[class*="Underline"]',
      ],
      "strike": [
        '[data-id*="Strike"]', '[data-id*="strike"]', '[data-translate-title*="STRIKE"]',
        '[title*="Gạch ngang"]', '[title*="Strikethrough"]', '.rtf-toolbar [class*="strike"]', 'i[class*="Strike"]',
      ],
    }
    sels = selMap.get(style, [])
    clicked = await page.evaluate("""(selectors) => {
      const scope = document.querySelector('#chat-input-container-id, .chat-input-container, #chatInput') || document.body;
      for (const s of selectors) {
        const el = scope.querySelector(s);
        if (el && el.offsetParent !== null) {
          const btn = el.closest('button, div[data-id], .z--btn, [role="button"]') || el;
          btn.click();
          return true;
        }
      }
      return false;
    }""", sels)
    if clicked:
      return
    if style == "bold":
      await page.keyboard.press("Control+b")
    elif style == "italic":
      await page.keyboard.press("Control+i")
    elif style == "underline":
      await page.keyboard.press("Control+u")
    elif style == "strike":
      ok = await page.evaluate("() => { try { return document.execCommand('strikeThrough'); } catch (e) { return false; } }")
      if not ok:
        await page.keyboard.press("Control+Shift+s")
  async def _typeRichTextIntoZalo(self, page: Page, text: str) -> bool:
    openedRTF = False
    try:
      RTFOpen = await page.evaluate("""() => {
        const bar = document.querySelector('[class*="rtf-toolbar"], [class*="chat-input-rtf"], .rtf-bar, [data-id="div_Rtf_Toolbar"], [data-translate-title*="BOLD"], [title*="In đậm"]');
        return Boolean(bar && bar.offsetParent !== null);
      }""")
      if not RTFOpen:
        clickedFmt = await page.evaluate("""() => {
          const sels = [
            '[data-id="btn_Chat_FormatText"]',
            '[data-id="btn_Chat_Rtf"]',
            '[data-id*="Format"]',
            '[data-id*="Rtf"]',
            '[data-id*="RichText"]',
            '[data-translate-title*="FORMAT"]',
            '[data-translate-title*="RTF"]',
            '[data-translate-title*="RICH"]',
            '[data-translate-title*="STYLE"]',
            '[title*="Định dạng tin nhắn"]',
            '[title*="Định dạng"]',
            '[title*="Format"]',
            'i[class*="Text_Style"]',
            'i[class*="Format"]',
            'i[class*="RichText"]',
            'i[class*="Rtf"]',
          ];
          for (const s of sels) {
            const el = document.querySelector(s);
            if (el && el.offsetParent !== null) {
              const btn = el.closest('button, div[data-id], .z--btn, .chat-input-tool-btn, [role="button"]') || el;
              btn.click();
              return true;
            }
          }
          const contactBtn = document.querySelector('[data-translate-title="STR_SEND_CONTACT"], [data-id="div_CT_Menu"], [data-translate-title="STR_SEND_FILE"]');
          const toolbar = contactBtn?.closest('.chat-input-bar, .chat-input-toolbar, [class*="chat-input"], [class*="toolbar"]');
          if (toolbar) {
            const cands = Array.from(toolbar.querySelectorAll('div[data-id], button, [data-translate-title], [title]'));
            for (const el of cands) {
              if (el.offsetParent === null) continue;
              const meta = [
                el.getAttribute('data-id') || '',
                el.getAttribute('data-translate-title') || '',
                el.getAttribute('title') || '',
                el.className || '',
                el.querySelector('i')?.className || '',
              ].join(' ').toLowerCase();
              if (meta.includes('format') || meta.includes('rtf') || meta.includes('rich') || meta.includes('style') || meta.includes('định dạng')) {
                (el.closest('button, div[data-id], .z--btn, [role="button"]') || el).click();
                return true;
              }
            }
          }
          return false;
        }""")
        if clickedFmt:
          openedRTF = True
          await asyncio.sleep(0.35)
        else:
          try:
            await page.keyboard.press("Control+Shift+x")
            openedRTF = True
            await asyncio.sleep(0.35)
          except Exception:
            pass
      await page.evaluate("""() => {
        const el = document.querySelector('#richInput, .chat-input, [contenteditable="true"]');
        if (el) el.focus();
      }""")
      await asyncio.sleep(0.05)
      parsedLines = self._parseRichMarkdownLines(text)
      for lineIdx, lineObj in enumerate(parsedLines):
        if lineIdx > 0:
          await page.keyboard.press("Shift+Enter")
          await asyncio.sleep(0.03)
        isHeading = lineObj["heading"]
        for segText, styles in lineObj["segments"]:
          if not segText:
            continue
          await page.keyboard.insert_text(segText)
          await asyncio.sleep(0.03)
          wantStyles = list(styles)
          if isHeading and "heading" not in wantStyles:
            wantStyles.append("heading")
          if wantStyles:
            selected = await page.evaluate("""(charLen) => {
              const root = document.querySelector('#richInput, .chat-input, [contenteditable="true"]');
              if (!root || charLen <= 0) return false;
              const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
              const nodes = [];
              let n;
              while ((n = walker.nextNode())) {
                if (n.nodeValue && n.nodeValue.length > 0) nodes.push(n);
              }
              if (!nodes.length) return false;
              const endNode = nodes[nodes.length - 1];
              const endOffset = endNode.nodeValue.length;
              let rem = charLen;
              let startNode = endNode;
              let startOffset = endOffset;
              for (let i = nodes.length - 1; i >= 0 && rem > 0; i--) {
                const cur = nodes[i];
                const len = cur.nodeValue.length;
                if (len >= rem) {
                  startNode = cur;
                  startOffset = len - rem;
                  rem = 0;
                } else {
                  rem -= len;
                  startNode = cur;
                  startOffset = 0;
                }
              }
              const range = document.createRange();
              range.setStart(startNode, startOffset);
              range.setEnd(endNode, endOffset);
              const sel = window.getSelection();
              sel.removeAllRanges();
              sel.addRange(range);
              return true;
            }""", len(segText))
            if selected:
              await asyncio.sleep(0.03)
              for st in wantStyles:
                await self._toggleZaloRTFStyle(page, st)
                await asyncio.sleep(0.03)
              await page.keyboard.press("ArrowRight")
              await asyncio.sleep(0.02)
      return openedRTF
    except Exception:
      await page.keyboard.insert_text(text)
      return openedRTF
  async def sendInboxMessage(
    self,
    accountID: str,
    convID: str,
    text: str = "",
    convName: str = "",
    mediaPaths: Optional[list] = None,
    contactCard: Optional[dict] = None,
    sticker: str = "",
    stickerURL: str = "",
    priority: str = ""
  ) -> dict:
    hasText = bool((text and text.strip()) or (sticker and sticker.strip()))
    hasMedia = bool(mediaPaths and len(mediaPaths) > 0)
    hasContact = bool(contactCard and (contactCard.get("name") or contactCard.get("phone")))
    hasStickerURL = bool(stickerURL and stickerURL.strip())
    if not hasText and not hasMedia and not hasContact and not hasStickerURL:
      raise ValueError("Nội Dung Tin Nhắn Hoặc Tệp Đính Kèm Ko Được Để Trống")
    async with self._getLock(accountID):
      return await self._sendInboxMessageLocked(
        accountID, convID, text or "", convName or "",
        mediaPaths=mediaPaths or [],
        contactCard=contactCard,
        sticker=sticker or "",
        stickerURL=stickerURL or "",
        priority=priority or ""
      )
  async def _sendInboxMessageLocked(
    self,
    accountID: str,
    convID: str,
    text: str = "",
    convName: str = "",
    mediaPaths: Optional[list] = None,
    contactCard: Optional[dict] = None,
    sticker: str = "",
    stickerURL: str = "",
    priority: str = ""
  ) -> dict:
    import datetime as _dt
    import urllib.parse
    import base64
    import mimetypes
    from client.core.database import getLocalDB
    page = self.pages.get(accountID)
    if not page or page.is_closed():
      page = await self.launchAccount(accountID, headless=True)
      await asyncio.sleep(3.0)
    if "chat.zalo.me" not in page.url:
      try:
        await page.goto("https://chat.zalo.me/", wait_until="domcontentloaded", timeout=45000)
      except Exception:
        pass
    await self.ensurePageLoggedIn(page, accountID, waitSec=8.0)
    try:
      readyLoc = page.locator('#contact-search-input, #richInput, .nav__tabs__zalo, .search-box').first
      await readyLoc.wait_for(state="visible", timeout=12000)
    except Exception:
      pass
    try:
      await page.keyboard.press("Escape")
      await asyncio.sleep(0.1)
      await page.evaluate("""() => {
        document.querySelectorAll('.image-show-modal, .media-viewer, .zl-modal, [class*="modal"], .modal-backdrop').forEach(m => {
          const btn = m.querySelector('.btn-close, .close, [icon*="close"], [class*="close"], .fa-close, [title*="Đóng"]');
          if (btn) btn.click();
          else m.remove();
        });
      }""")
    except Exception:
      pass
    chatInput = page.locator('#richInput, .chat-input, [contenteditable="true"]').first
    chatIsOpen = await chatInput.is_visible()
    if chatIsOpen and convName:
      try:
        isCorrect = await page.evaluate("""(targetName) => {
          const norm = (s) => (s || '').replace(/\\u00a0/g, ' ').trim().toLowerCase();
          const t = norm(targetName);
          if (!t) return true;
          const matchExact = (raw) => {
            const first = norm((raw || '').split('\\n')[0]);
            if (!first) return false;
            if (first === t) return true;
            if (first.endsWith('...') && t.startsWith(first.slice(0, -3).trim())) return true;
            return false;
          };
          const header = document.querySelector('.header-title, .chat-title, [class*="header__title"], [data-id*="title"], [class*="chat-box__header"]');
          if (header && header.innerText && header.innerText.trim()) {
            return matchExact(header.innerText);
          }
          const activeItem = document.querySelector('.conv-item.active, [class*="conv-item"][class*="active"], [class*="conv-item"][class*="selected"], [aria-selected="true"]');
          if (activeItem) {
            const titleEl = activeItem.querySelector('.conv-item-title__name, .conv-item-title, .truncate') || activeItem;
            return matchExact(titleEl.innerText);
          }
          return false;
        }""", str(convName))
        if not isCorrect:
          chatIsOpen = False
      except Exception:
        pass
    if not chatIsOpen:
      opened = False
      try:
        opened = await page.evaluate("""({ convID, convName }) => {
          const clean = String(convID || '').replace(/^g/, '');
          const nameLower = String(convName || '').trim().toLowerCase();
          const isVisibleConvItem = (el) => {
            if (!el) return false;
            const r = el.getBoundingClientRect();
            return r.width > 50 && r.height >= 25 && r.left >= 55 && r.right <= 450;
          };
          for (const id of [clean, 'g' + clean, 'conv_' + clean, 'item_' + clean]) {
            const el = document.getElementById(id);
            if (isVisibleConvItem(el)) {
              el.click();
              return true;
            }
          }
          for (const val of [clean, 'g' + clean]) {
            try {
              const el = document.querySelector(`[data-id*="${val}"], [data-uid*="${val}"]`);
              if (isVisibleConvItem(el)) {
                el.click();
                return true;
              }
            } catch(e) {}
          }
          if (nameLower) {
            const norm = (s) => (s || '').replace(/\\u00a0/g, ' ').trim().toLowerCase();
            const targetNorm = norm(nameLower);
            document.querySelectorAll('[data-zalo-exact-target]').forEach(x => x.removeAttribute('data-zalo-exact-target'));
            const allNodes = Array.from(document.querySelectorAll('.conv-item, .msg-item'));
            for (const el of allNodes) {
              if (!isVisibleConvItem(el)) continue;
              const titleEl = el.querySelector('.conv-item-title__name, .conv-item-title, .truncate') || el;
              const itemTitle = norm((titleEl.innerText || '').split('\\n')[0]);
              if (itemTitle === targetNorm || (itemTitle.endsWith('...') && targetNorm.startsWith(itemTitle.slice(0, -3).trim()))) {
                el.setAttribute('data-zalo-exact-target', '1');
                return true;
              }
            }
          }
          return false;
        }""", {"convId": str(convID), "convName": str(convName)})
        if opened:
          exactLoc = page.locator('[data-zalo-exact-target="1"]').first
          if await exactLoc.count() > 0:
            await exactLoc.click(force=True, timeout=2000)
          await asyncio.sleep(0.8)
      except Exception:
        pass
      if not opened or not await chatInput.is_visible():
        searchKw = convName or convID
        searchInput = page.locator('#contact-search-input, input[placeholder*="Tìm kiếm"], [data-id="txt_Main_Search"]').first
        if not await searchInput.is_visible(timeout=2500):
          msgTab = page.locator('[data-id="div_Main_TabMessage"], .fa-Message_28_Line, [title="Tin nhắn"]').first
          if await msgTab.is_visible(timeout=2000):
            await msgTab.click(force=True)
            await asyncio.sleep(1.0)
        if await searchInput.is_visible(timeout=3000):
          await searchInput.click(force=True, timeout=2000)
          await searchInput.fill("")
          await page.keyboard.type(searchKw, delay=35)
          await asyncio.sleep(1.2)
          foundExact = await page.evaluate("""(targetName) => {
            const norm = (s) => (s || '').replace(/\\u00a0/g, ' ').trim().toLowerCase();
            const t = norm(targetName);
            document.querySelectorAll('[data-zalo-exact-target]').forEach(x => x.removeAttribute('data-zalo-exact-target'));
            const selectors = [
              '#searchResultList .conv-item',
              '[data-id="div_Search_Result"] .conv-item',
              '[class*="search"] .conv-item',
              '[class*="search"] .friend-item',
              '.search-item',
              '.friend-item',
              '.conv-item'
            ];
            for (const sel of selectors) {
              const candidates = Array.from(document.querySelectorAll(sel));
              for (const el of candidates) {
                const r = el.getBoundingClientRect();
                if (r.width < 50 || r.height < 25 || r.left < 50 || r.right > 460) continue;
                const titleEl = el.querySelector('.conv-item-title__name, .conv-item-title, .truncate, .friend-item__name') || el;
                const firstLine = norm((titleEl.innerText || '').split('\\n')[0]);
                if (firstLine === t || (firstLine.endsWith('...') && t.startsWith(firstLine.slice(0, -3).trim()))) {
                  el.setAttribute('data-zalo-exact-target', '1');
                  return true;
                }
              }
            }
            return false;
          }""", str(searchKw))
          if foundExact:
            exactLoc = page.locator('[data-zalo-exact-target="1"]').first
            try:
              await exactLoc.click(force=True, timeout=2500)
            except Exception:
              pass
            await asyncio.sleep(1.0)
            if not await chatInput.is_visible():
              try:
                await page.evaluate("() => { const el = document.querySelector('[data-zalo-exact-target=\"1\"]'); if (el) el.click(); }")
                await asyncio.sleep(0.8)
              except Exception:
                pass
          else:
            await page.keyboard.press("Escape")
            raise RuntimeError(f"Ko Tìm Thấy Đúng Hội Thoại '{searchKw}' Trên Zalo Web (Tránh Gửi Nhầm Sang Nhóm Cùng Tên)")
    try:
      await chatInput.wait_for(state="visible", timeout=8000)
    except Exception:
      pass
    if not await chatInput.is_visible():
      isQR = await page.locator('.qrcode-img, .banner-login, [data-id*="login"]').first.is_visible(timeout=1500)
      if isQR:
        raise RuntimeError("Tài Khoản Zalo Này Chưa Đăng Nhập (Đang Hiện Mã QR). Vui Lòng Bấm 'Mở / Quét QR' Tại Danh Sách Tài Khoản Để Đăng Nhập Trước")
      raise RuntimeError(f"Ko Tìm Thấy Ô Nhập Tin Nhắn Zalo Cho Hội Thoại '{convName or convID}'. Vui Lòng Kiểm Tra Lại Tài Khoản Zalo")
    sentRecords = []
    nowISO = _dt.datetime.now().isoformat()
    finalText = (text or "").strip()
    cleanConvName = (convName or "").strip()
    if cleanConvName:
      finalText = re.sub(r"\{\s*name\s*\}", lambda _: cleanConvName, finalText, flags=re.IGNORECASE)
    if priority == "important" and finalText and not finalText.startswith("[QUAN TRỌNG]"):
      finalText = f"[QUAN TRỌNG]\n{finalText}"
    elif priority == "urgent" and finalText and not finalText.startswith("[KHẨN CẤP]"):
      finalText = f"[KHẨN CẤP]\n{finalText}"
    if sticker and sticker.strip() and not finalText:
      finalText = sticker.strip()
    if finalText:
      sentLike = False
      if finalText == "__LIKE__":
        try:
          likeBtn = page.locator('[data-id="btn_SendLike"], .chat-input__like-btn, [title*="Gửi nhanh biểu tượng"], i.fa-Like_24_Line').first
          if await likeBtn.is_visible(timeout=800):
            await likeBtn.click(force=True, timeout=1200)
            sentLike = True
            finalText = "[Like]"
            await asyncio.sleep(0.3)
        except Exception:
          sentLike = False
        if not sentLike:
          finalText = ""
      if not sentLike and finalText:
        try:
          await chatInput.click(force=True, timeout=2000)
        except Exception:
          pass
        await page.evaluate("""() => {
          const el = document.querySelector('#richInput, .chat-input, [contenteditable="true"]');
          if (el) {
            el.focus();
            el.click();
          }
        }""")
        await asyncio.sleep(0.1)
        await page.keyboard.press("Control+A")
        await page.keyboard.press("Backspace")
        await asyncio.sleep(0.05)
        openedRTF = False
        if self._hasRichMarkdown(finalText):
          openedRTF = await self._typeRichTextIntoZalo(page, finalText)
        else:
          await page.keyboard.insert_text(finalText)
        await page.evaluate("""() => {
          const el = document.querySelector('#richInput, .chat-input, [contenteditable="true"]');
          if (el) el.focus();
        }""")
        await asyncio.sleep(0.2)
        await page.keyboard.press("Enter")
        await asyncio.sleep(0.35)
        try:
          rem = await page.evaluate("() => document.querySelector('#richInput, .chat-input, [contenteditable=\"true\"]')?.innerText?.trim() || ''")
          if rem:
            sendBtn = page.locator('.chat-input__send-btn, [data-translate-title="STR_SEND_MESSAGE"], [data-id="btn_SendMessage"], .btn-send').first
            if await sendBtn.is_visible(timeout=1200):
              await sendBtn.click(force=True, timeout=1500)
              await asyncio.sleep(0.35)
        except Exception:
          pass
        if openedRTF:
          try:
            fmtClose = page.locator(
              '[data-id="btn_Chat_FormatText"], [data-id*="Format"], [data-id*="Rtf"], '
              '[data-translate-title*="FORMAT"], [title*="Định dạng tin nhắn"], [title*="Định dạng"]'
            ).first
            if await fmtClose.is_visible(timeout=500):
              await fmtClose.click(force=True, timeout=800)
          except Exception:
            pass
      if sentLike or finalText:
        TSVal = int(_dt.datetime.now().timestamp() * 1000)
        sentRecords.append({
          "msgID": f"sentLocal{TSVal}",
          "convID": convID,
          "message": finalText,
          "timestamp": TSVal,
          "isMe": 1,
          "senderName": "Bạn"
        })
    if contactCard and (contactCard.get("name") or contactCard.get("phone")):
      cName = str(contactCard.get("name") or "Danh Thiếp Zalo").strip()
      cPhone = str(contactCard.get("phone") or "").strip()
      cAva = str(contactCard.get("avatar") or "").strip()
      cUID = str(contactCard.get("uid") or contactCard.get("userID") or "").strip()
      cQR = ""
      contactSentNative = False
      if cPhone and (not cName or cName == cPhone or cName == "Danh Thiếp Zalo" or not cAva or not cQR or not cUID):
        try:
          _cCache = getLocalDB()
          _curCache = _cCache.cursor()
          _curCache.execute(
            "SELECT message FROM accountMessages WHERE accountID = ? AND message LIKE ? AND (message LIKE '%recommened.user%' OR message LIKE '%qrCodeUrl%') ORDER BY timestamp DESC LIMIT 1",
            (accountID, f'%{cPhone}%')
          )
          _rCache = _curCache.fetchone()
          _cCache.close()
          if _rCache and _rCache["message"]:
            _cm = json.loads(_rCache["message"])
            _cd = json.loads(_cm.get("description") or "{}") if isinstance(_cm.get("description"), str) else (_cm.get("description") or {})
            if _cm.get("title") and (not cName or cName == cPhone or cName == "Danh Thiếp Zalo"):
              cName = str(_cm["title"]).strip()
            if not cAva and (_cm.get("thumbUrl") or _cm.get("thumb")):
              cAva = str(_cm.get("thumbUrl") or _cm.get("thumb")).strip()
            if not cQR and _cd.get("qrCodeUrl"):
              cQR = str(_cd["qrCodeUrl"]).strip()
            if not cUID and _cm.get("params") and str(_cm.get("params")).isdigit():
              cUID = str(_cm["params"]).strip()
        except Exception:
          pass
      if cPhone:
        try:
          WPRes = await page.evaluate(self._contactCardWPJS, {
            "phone": cPhone,
            "targetConvId": str(convID),
            "cachedUid": cUID,
            "cachedName": "" if (cName == cPhone or cName == "Danh Thiếp Zalo") else cName,
            "cachedAvatar": cAva,
            "cachedQr": cQR,
          })
          if isinstance(WPRes, dict):
            if WPRes.get("uid") and not cUID:
              cUID = str(WPRes["uid"]).strip()
            if WPRes.get("name") and (not cName or cName == cPhone or cName == "Danh Thiếp Zalo"):
              cName = str(WPRes["name"]).strip()
            if WPRes.get("avatar") and not cAva:
              cAva = str(WPRes["avatar"]).strip()
            if WPRes.get("qr") and not cQR:
              cQR = str(WPRes["qr"]).strip()
            if WPRes.get("phone"):
              cPhone = str(WPRes["phone"]).strip()
            if WPRes.get("ok"):
              contactSentNative = True
              print(f"[ContactCard] Tier1 Webpack OK ({WPRes.get('diag', {}).get('step', '')}) For {cPhone} -> {cName} (UID={cUID})")
            else:
              print(f"[ContactCard] Tier1 Fallback -> Tier2 UI (Diag={WPRes.get('diag')})")
        except Exception as _WPErr:
          print(f"[ContactCard] Tier1 Error: {_WPErr}")
      if not contactSentNative:
        try:
          if cPhone and (not cName or cName == cPhone or cName == "Danh Thiếp Zalo"):
            try:
              mainSearch = page.locator('#contact-search-input, [data-id="txt_Main_Search"], input[placeholder*="Tìm kiếm"]').first
              if await mainSearch.is_visible(timeout=1500):
                await mainSearch.click(force=True)
                await mainSearch.fill("")
                await mainSearch.fill(cPhone)
                foundSearch = None
                for _ in range(9):
                  await asyncio.sleep(0.1)
                  foundSearch = await page.evaluate("""(phoneStr) => {
                    const containers = document.querySelectorAll('#searchResultList, [data-id="div_Search_Result"], [class*="search-result"], [class*="global-search"]');
                    for (const box of containers) {
                      const item = box.querySelector('.conv-item, .friend-item, [class*="search-item"], [data-id*="SearchResult"]');
                      if (item && item.innerText && item.innerText.trim()) {
                        const lines = item.innerText.split('\\n').map(s => s.replace(/\\u00a0/g, ' ').trim()).filter(Boolean);
                        const img = item.querySelector('img');
                        return {
                          name: lines[0] || '',
                          avatar: (img && img.src && img.src.startsWith('http')) ? img.src : ''
                        };
                      }
                    }
                    return null;
                  }""", cPhone)
                  if foundSearch and foundSearch.get("name"):
                    break
                if foundSearch and foundSearch.get("name") and foundSearch["name"] != cPhone:
                  cName = foundSearch["name"]
                if foundSearch and foundSearch.get("avatar") and not cAva:
                  cAva = foundSearch["avatar"]
                closeSearch = page.locator('[data-id="btn_Main_CloseSearch"], .search-close-btn, i.fa-Close_16_Line').first
                if await closeSearch.is_visible(timeout=250):
                  await closeSearch.click(force=True)
                else:
                  await mainSearch.fill("")
                  await page.keyboard.press("Escape")
                await asyncio.sleep(0.1)
            except Exception:
              pass
          skipFriendModal = False
          if cName and cName != cPhone and cName != "Danh Thiếp Zalo":
            try:
              _cFr = getLocalDB()
              _curFr = _cFr.cursor()
              _curFr.execute("SELECT COUNT(1) AS cnt FROM accountFriends WHERE accountID = ?", (accountID,))
              _totalFr = (_curFr.fetchone() or {"cnt": 0})["cnt"]
              if _totalFr > 0:
                _curFr.execute(
                  "SELECT 1 FROM accountFriends WHERE accountID = ? AND LOWER(TRIM(name)) = LOWER(TRIM(?)) LIMIT 1",
                  (accountID, cName)
                )
                if not _curFr.fetchone():
                  skipFriendModal = True
              _cFr.close()
            except Exception:
              skipFriendModal = False
          contactBtn = page.locator(
            '[data-id="div_CT_Menu"], [data-translate-title="STR_SEND_CONTACT"], '
              '[title="Gửi danh thiếp"], [title*="danh thiếp"], [title*="Danh thiếp"], '
              '[data-id="btn_SendContact"], i.fa-Namecard_24_Line'
          ).first
          if not skipFriendModal and await contactBtn.is_visible(timeout=1200):
            await contactBtn.click(force=True, timeout=1200)
            modalSearch = page.locator(
              '[data-id="txt_CT_Search"], .zl-modal__dialog input[type="text"], '
                'input[placeholder*="Tìm danh thiếp"]'
            ).first
            try:
              await modalSearch.wait_for(state="visible", timeout=1500)
            except Exception:
              pass
            if await modalSearch.is_visible():
              await modalSearch.click(force=True)
              searchTerm = cName if (cName and cName != "Danh Thiếp Zalo") else cPhone
              await modalSearch.fill(searchTerm)
              safeTerm = searchTerm.replace('"', '\\"')
              firstChk = page.locator(
                f'[data-id="div_CT_CTItem"]:has-text("{safeTerm}"), '
                  f'.create-group__item:has-text("{safeTerm}")'
              ).first
              try:
                await firstChk.wait_for(state="visible", timeout=900)
              except Exception:
                pass
              if await firstChk.is_visible():
                try:
                  itemTxt = (await firstChk.inner_text()).strip().replace("\xa0", " ")
                  if itemTxt and (not cName or cName == cPhone):
                    parsedName = itemTxt.split("\n")[0].strip()
                    if parsedName:
                      cName = parsedName
                  if not cAva:
                    imgEl = firstChk.locator("img").first
                    if await imgEl.count() > 0:
                      srcVal = await imgEl.get_attribute("src")
                      if srcVal and srcVal.startswith("http"):
                        cAva = srcVal
                except Exception:
                  pass
                await firstChk.click(force=True)
                await asyncio.sleep(0.15)
                try:
                  await page.evaluate("""() => {
                    const chk = Array.from(document.querySelectorAll('.zl-modal__dialog .z-checkbox, .zl-modal__dialog [class*="checkbox"]'))
                      .find(el => (el.innerText || '').includes('Gửi kèm số điện thoại'));
                    if (chk && !chk.className.includes('--active') && !chk.className.includes('checked')) {
                      chk.click();
                    }
                  }""")
                except Exception:
                  pass
                confirmBtn = page.locator(
                  '[data-id="btn_CT_Share"], .zl-modal__dialog button:has-text("Gửi danh thiếp"), '
                    '.zl-modal__dialog .z--btn--v2.btn-primary'
                ).first
                if await confirmBtn.is_visible(timeout=1500):
                  await confirmBtn.click(force=True)
                  contactSentNative = True
                  if not cQR:
                    await asyncio.sleep(0.7)
                    try:
                      QRInfo = await page.evaluate("""() => {
                        const qrImgs = Array.from(document.querySelectorAll('img[src*="qr-talk"], img[src*="qrcode"]'));
                        const lastQr = qrImgs.length ? qrImgs[qrImgs.length - 1].src : '';
                        return { QR: lastQr };
                      }""")
                      if QRInfo and QRInfo.get("qr"):
                        cQR = QRInfo["qr"]
                    except Exception:
                      pass
                  else:
                    await asyncio.sleep(0.25)
            if not contactSentNative:
              await page.keyboard.press("Escape")
              await asyncio.sleep(0.15)
        except Exception:
          try:
            await page.keyboard.press("Escape")
          except Exception:
            pass
      if not contactSentNative:
        cardFallbackTxt = f"[Danh Thiếp Zalo]\n{cName}" + (f"\nSĐT: {cPhone}" if cPhone else "")
        headerMatchesTarget = True
        if convName:
          try:
            headerMatchesTarget = await page.evaluate("""(targetName) => {
              const norm = (s) => (s || '').replace(/\\u00a0/g, ' ').trim().toLowerCase();
              const t = norm(targetName);
              if (!t) return true;
              const header = document.querySelector('.header-title, .chat-title, [class*="header__title"], [data-id*="title"], [class*="chat-box__header"]');
              if (!header || !header.innerText) return false;
              const first = norm(header.innerText.split('\\n')[0]);
              return first === t || (first.endsWith('...') && t.startsWith(first.slice(0, -3).trim()));
            }""", str(convName))
          except Exception:
            headerMatchesTarget = False
        if headerMatchesTarget:
          try:
            await chatInput.click(force=True, timeout=1500)
            await page.keyboard.insert_text(cardFallbackTxt)
            await asyncio.sleep(0.15)
            await page.keyboard.press("Enter")
            await asyncio.sleep(0.3)
          except Exception:
            pass
        else:
          print(f"[ContactCard] Abort Fallback Text: Active Chat Header != '{convName}' (Prevented Sending To Wrong Contact)")
      if not cAva and cName and cName != cPhone:
        try:
          _cDB = getLocalDB()
          _curDB = _cDB.cursor()
          _curDB.execute(
            "SELECT avatar FROM accountFriends WHERE accountID = ? AND name = ? AND avatar != '' LIMIT 1",
            (accountID, cName)
          )
          _rAva = _curDB.fetchone()
          if not _rAva:
            _curDB.execute(
              "SELECT avatar FROM accountConversations WHERE accountID = ? AND name = ? AND avatar != '' LIMIT 1",
              (accountID, cName)
            )
            _rAva = _curDB.fetchone()
          _cDB.close()
          if _rAva and _rAva["avatar"]:
            cAva = _rAva["avatar"]
        except Exception:
          pass
      if not cQR and cName and cName != cPhone:
        try:
          _cQRDB = getLocalDB()
          _curQR = _cQRDB.cursor()
          _curQR.execute(
            "SELECT message FROM accountMessages WHERE accountID = ? AND message LIKE ? AND message LIKE '%qrCodeUrl%' ORDER BY timestamp DESC LIMIT 1",
            (accountID, f'%{cName}%')
          )
          _rQR = _curQR.fetchone()
          _cQRDB.close()
          if _rQR and _rQR["message"]:
            _mObj = json.loads(_rQR["message"])
            _dObj = json.loads(_mObj.get("description") or "{}") if isinstance(_mObj.get("description"), str) else (_mObj.get("description") or {})
            if _dObj.get("qrCodeUrl"):
              cQR = _dObj["qrCodeUrl"]
        except Exception:
          pass
      TSVal = int(_dt.datetime.now().timestamp() * 1000) + 1
      if contactSentNative:
        descPayload = {"phone": cPhone}
        if cQR:
          descPayload["qrCodeUrl"] = cQR
        cardObj = {
          "action": "recommened.user",
          "title": cName,
          "thumbUrl": cAva,
          "description": json.dumps(descPayload, ensure_ascii=False)
        }
        if cUID:
          cardObj["params"] = cUID
        savedMsg = json.dumps(cardObj, ensure_ascii=False)
      else:
        savedMsg = cardFallbackTxt
      sentRecords.append({
        "msgID": f"sentLocal{TSVal}",
        "convID": convID,
        "message": savedMsg,
        "timestamp": TSVal,
        "isMe": 1,
        "senderName": "Bạn"
      })
    mediaPaths = list(mediaPaths or [])
    if stickerURL and stickerURL.strip():
      try:
        import hashlib
        import tempfile
        import urllib.request
        sURL = stickerURL.strip()
        cacheDir = os.path.join(tempfile.gettempdir(), "zaloStickersCache")
        os.makedirs(cacheDir, exist_ok=True)
        URLHash = hashlib.md5(sURL.encode("utf-8")).hexdigest()
        ext = ".png"
        low = sURL.lower().split("?")[0]
        for eCand in (".png", ".jpg", ".jpeg", ".gif", ".webp"):
          if low.endswith(eCand):
            ext = eCand
            break
        cachedPath = os.path.join(cacheDir, f"st_{URLHash}{ext}")
        if not os.path.exists(cachedPath) or os.path.getsize(cachedPath) < 100:
          reqDl = urllib.request.Request(sURL, headers={"User-Agent": self._cleanUA})
          with urllib.request.urlopen(reqDl, timeout=10) as respDl, open(cachedPath, "wb") as outF:
            outF.write(respDl.read())
        if os.path.exists(cachedPath):
          mediaPaths.append(cachedPath)
      except Exception as _stDlErr:
        print(f"[Sticker] Download Failed: {_stDlErr}")
    validFiles = [p for p in mediaPaths if p and os.path.exists(p)]
    if validFiles:
      imageExts = ('.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp')
      videoExts = ('.mp4', '.mov', '.avi', '.mkv', '.webm', '.m4v', '.flv', '.wmv', '.3gp', '.video')
      imageFiles = [p for p in validFiles if p.lower().endswith(imageExts)]
      otherFiles = [p for p in validFiles if p not in imageFiles]
      if imageFiles:
        imgOk = False
        try:
          photoBtnLoc = page.locator(
            'i.fa-Photo_24_Line, .fa-Photo_24_Line, [icon="Photo_24_Line"], [icon="chatbar-photo"], '
              '[data-translate-title="STR_SEND_PHOTO"], [data-translate-title="STR_SEND_SINGLE_PHOTO"], '
              '[title*="Gửi hình ảnh"], [title="Send photos"], [data-id="btn_SendPhoto"]'
          ).first
          if await photoBtnLoc.is_visible(timeout=1800):
            async with page.expect_file_chooser(timeout=4000) as fcInfo:
              await photoBtnLoc.click(force=True)
            fc = await fcInfo.value
            await fc.set_files(imageFiles)
            imgOk = True
        except Exception:
          imgOk = False
        if not imgOk:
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
            resPaste = await page.evaluate("""(items) => {
              try {
                let WPRequire = window.__zaloProWPRequire;
                if (!WPRequire && window.webpackJsonp) {
                  window.webpackJsonp.push([["__ZPWP"], {"__ZPWP": function(m, e, r) { WPRequire = r; }}, [["__ZPWP"]]]);
                  window.__zaloProWPRequire = WPRequire;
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
              imgOk = True
        if imgOk:
          await asyncio.sleep(1.2)
          try:
            await page.evaluate("""() => {
              try {
                const WPRequire = window.__zaloProWPRequire;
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
            if await chatInput.is_visible():
              await chatInput.click(force=True, timeout=1200)
              await page.keyboard.press("Enter")
            sendBtn = page.locator('.preview-modal div[data-id="btn_Send"], .preview-modal button:has-text("Gửi"), div[data-id="btn_Send"]').first
            if await sendBtn.is_visible(timeout=800):
              await sendBtn.click(force=True)
          except Exception:
            pass
          await asyncio.sleep(0.8)
        for idxImg, ipath in enumerate(imageFiles):
          previewURL = f"/api/campaigns/mediaPreview?path={urllib.parse.quote(ipath)}"
          TSVal = int(_dt.datetime.now().timestamp() * 1000) + idxImg + 2
          imgJSON = json.dumps({
            "title": os.path.basename(ipath),
            "thumbUrl": previewURL,
            "oriUrl": previewURL,
            "normalUrl": previewURL,
            "params": json.dumps({"width": 800, "height": 600})
          }, ensure_ascii=False)
          sentRecords.append({
            "msgID": f"sentLocal{TSVal}",
            "convID": convID,
            "message": imgJSON,
            "timestamp": TSVal,
            "isMe": 1,
            "senderName": "Bạn"
          })
      if otherFiles:
        fileOk = False
        try:
          paperclipLoc = page.locator(
            '[data-id="btn_SendFile"], [data-translate-title="STR_SEND_FILE"], [title*="Đính kèm"], '
              '[title*="Gửi File"], [title*="Gửi file"], [title*="Gửi tệp"], i.fa-Attach_24_Line, i.fa-outline-paperclip'
          ).first
          if await paperclipLoc.is_visible(timeout=1500):
            async with page.expect_file_chooser(timeout=4500) as fcInfo:
              await paperclipLoc.click(force=True)
              await asyncio.sleep(0.4)
              chooseFileLoc = page.locator(
                '[data-translate-inner="STR_SEND_FILE"], [data-id*="SendFile_File"], .zmenu-item:has-text("Chọn File"), '
                  '.zmenu-item:has-text("Gửi File"), [role="menuitem"]:has-text("Chọn File"), span:text-is("Chọn File"), div:text-is("Chọn File")'
              ).first
              if await chooseFileLoc.is_visible(timeout=1000):
                await chooseFileLoc.click(force=True)
            fc = await fcInfo.value
            await fc.set_files(otherFiles if fc.isMultiple() else otherFiles[0])
            fileOk = True
        except Exception:
          fileOk = False
        if not fileOk:
          for fpath in otherFiles:
            try:
              with open(fpath, "rb") as ff:
                FB64 = base64.b64encode(ff.read()).decode("ascii")
              fname = os.path.basename(fpath)
              fmime, _ = mimetypes.guess_type(fpath)
              await page.evaluate("""({b64, name, mime}) => {
                try {
                  const bin = atob(b64);
                  const bytes = new Uint8Array(bin.length);
                  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
                  const file = new File([bytes], name, { type: mime || 'application/octet-stream', lastModified: Date.now() });
                  const dt = new DataTransfer();
                  dt.items.add(file);
                  const dropZone = document.querySelector('#messageView, #chatView, .chat-view, #richInput') || document.body;
                  const dropEvt = new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: dt });
                  dropZone.dispatchEvent(dropEvt);
                } catch(e) {}
              }""", {"b64": FB64, "name": fname, "mime": fmime or "application/octet-stream"})
              await asyncio.sleep(1.0)
            except Exception:
              pass
        await asyncio.sleep(1.2)
        try:
          sendBtn = page.locator('.preview-modal div[data-id="btn_Send"], .preview-modal button:has-text("Gửi"), div.modal-footer .z--btn--primary, div[data-id="btn_Send"]').first
          if await sendBtn.is_visible(timeout=1200):
            await sendBtn.click(force=True)
        except Exception:
          pass
        for idxF, fpath in enumerate(otherFiles):
          previewURL = f"/api/campaigns/mediaPreview?path={urllib.parse.quote(fpath)}"
          fsize = os.path.getsize(fpath) if os.path.exists(fpath) else 0
          fname = os.path.basename(fpath)
          fext = os.path.splitext(fname)[1].lstrip('.').lower()
          TSVal = int(_dt.datetime.now().timestamp() * 1000) + idxF + 20
          if fpath.lower().endswith(videoExts):
            fJSON = json.dumps({
              "title": fname,
              "oriUrl": previewURL,
              "thumbUrl": "",
              "duration": 10000,
              "fileSize": fsize,
              "params": json.dumps({"video_height": 720, "duration": 10000, "fileSize": fsize, "fileExt": "mp4"})
            }, ensure_ascii=False)
          else:
            fJSON = json.dumps({
              "title": fname,
              "href": previewURL,
              "fileSize": fsize,
              "params": json.dumps({"fileExt": fext or "file", "fileSize": fsize})
            }, ensure_ascii=False)
          sentRecords.append({
            "msgID": f"sentLocal{TSVal}",
            "convID": convID,
            "message": fJSON,
            "timestamp": TSVal,
            "isMe": 1,
            "senderName": "Bạn"
          })
    conn = getLocalDB()
    c = conn.cursor()
    for rec in sentRecords:
      msgStr = str(rec.get("message") or "")
      isImgRec = "thumbUrl" in msgStr or "rawUrl" in msgStr or "oriUrl" in msgStr
      if str(rec.get("msgID", "")).startswith("sentLocal"):
        if isImgRec:
          c.execute(
            "SELECT 1 FROM accountMessages WHERE accountID = ? AND convID = ? AND isMe = 1 AND msgID NOT LIKE 'sentLocal%' AND ABS(timestamp - ?) < 25000 LIMIT 1",
            (accountID, convID, rec["timestamp"])
          )
          if c.fetchone():
            continue
        else:
          c.execute(
            "SELECT message FROM accountMessages WHERE accountID = ? AND convID = ? AND isMe = 1 AND msgID NOT LIKE 'sentLocal%' AND ABS(timestamp - ?) < 25000",
            (accountID, convID, rec["timestamp"])
          )
          plainRec = self._stripMarkdownPlain(msgStr)
          if any(
            str(r["message"] or "") == msgStr or (plainRec and self._stripMarkdownPlain(str(r["message"] or "")) == plainRec)
            for r in c.fetchall()
          ):
            continue
      c.execute(
        "INSERT INTO accountMessages (accountID, convID, msgID, fromUID, toUID, senderName, isMe, message, timestamp, properties, createdAt) "
          "VALUES (?, ?, ?, '0', ?, 'Bạn', 1, ?, ?, '{}', ?) "
          "ON CONFLICT (accountID, convID, msgID) DO UPDATE SET message = EXCLUDED.message, timestamp = EXCLUDED.timestamp, createdAt = EXCLUDED.createdAt",
        (accountID, convID, rec["msgID"], convID, rec["message"], rec["timestamp"], nowISO)
      )
      c.execute(
        "UPDATE accountConversations SET lastMsg = ?, lastTime = ?, updatedAt = ? WHERE accountID = ? AND convID = ?",
        (rec["message"], rec["timestamp"], nowISO, accountID, convID)
      )
    conn.commit()
    conn.close()
    lastRec = dict(sentRecords[-1]) if sentRecords else {
      "msgID": f"sentLocal{int(_dt.datetime.now().timestamp() * 1000)}",
      "convID": convID,
      "message": finalText,
      "timestamp": int(_dt.datetime.now().timestamp() * 1000),
      "isMe": 1,
      "senderName": "Bạn"
    }
    lastRec["records"] = [dict(r) for r in sentRecords]
    return lastRec
  async def syncAccountProfile(self, accountID: str, page: Optional[Page] = None) -> dict:
    if not hasattr(self, "_sync_locks"):
      self._syncLocks = {}
    if not hasattr(self, "_last_sync_results"):
      self._lastSyncResults = {}
    lock = self._syncLocks.setdefault(accountID, asyncio.Lock())
    if lock.locked():
      async with lock:
        return dict(self._lastSyncResults.get(accountID) or {})
    async with lock:
      if page is None:
        page = self.pages.get(accountID)
      res = await self._syncAccountProfileImpl(accountID, page)
      self._lastSyncResults[accountID] = dict(res or {})
      return res
  async def _syncAccountProfileImpl(self, accountID: str, page: Optional[Page] = None) -> dict:
    extracted = {"name": "", "phone": "", "avatar": "", "zaloUID": "", "friends": 0, "groups": 0, "duplicateOf": None}
    try:
      stateFile = os.path.join(profilesDir, accountID, "storageState.json")
      if os.path.exists(stateFile) and os.path.getsize(stateFile) > 100:
        try:
          with open(stateFile, "r", encoding="utf-8") as f:
            sData = json.load(f)
          storedLs = {}
          for org in sData.get("origins", []):
            for entry in org.get("localStorage", []):
              storedLs[entry["name"]] = entry["value"]
          if "sh_z_recentin" in storedLs:
            try:
              recentObj = json.loads(storedLs["sh_z_recentin"])
              if recentObj.get("displayName"):
                extracted["name"] = recentObj["displayName"].strip()
              if recentObj.get("avatar"):
                extracted["avatar"] = recentObj["avatar"].strip()
            except Exception:
              pass
          userIDs = []
          if "sh_user_ids" in storedLs:
            try:
              userIDs = json.loads(storedLs["sh_user_ids"])
            except Exception:
              pass
          if not userIDs and "sh_z_recentuid" in storedLs:
            userIDs = [storedLs["sh_z_recentuid"].strip()]
          if userIDs and str(userIDs[0]).strip():
            extracted["zaloUID"] = str(userIDs[0]).strip()
          friendsFound = 0
          for k, v in storedLs.items():
            if k.startswith("0_") and "zName" in v:
              friendsFound += 1
              for UID in userIDs:
                if UID and k == f"0_{UID}":
                  try:
                    selfObj = json.loads(v)
                    if selfObj.get("zName") and not extracted["name"]:
                      extracted["name"] = selfObj["zName"].strip()
                    if selfObj.get("avatar") and not extracted["avatar"]:
                      extracted["avatar"] = selfObj["avatar"].strip()
                  except Exception:
                    pass
          if friendsFound > 0:
            extracted["friends"] = max(1, friendsFound - len(userIDs))
          groupKeys = set()
          for k, v in storedLs.items():
            if k.startswith("0_z_ml_g"):
              groupKeys.add(k)
            elif k.startswith("0_") and "grid" in v and "duration" in v:
              groupKeys.add(k)
          if groupKeys:
            extracted["groups"] = len(groupKeys)
        except Exception as fileErr:
          print(f"[BrowserManager] Read Storage State Error: {fileErr}")
      if page and not page.is_closed():
        try:
          pageData = await page.evaluate("""
            () => {
              let res = { name: "", avatar: "", UID: "", friends: 0, groups: 0 };
              try {
                const uids = JSON.parse(localStorage.getItem("sh_user_ids") || "[]");
                res.UID = String((Array.isArray(uids) && uids[0]) || localStorage.getItem("sh_z_recentuid") || "").trim();
              } catch(e) {}
              try {
                const recent = localStorage.getItem("sh_z_recentin");
                if (recent) {
                  const parsed = JSON.parse(recent);
                  if (parsed.displayName) res.name = parsed.displayName;
                  if (parsed.avatar) res.avatar = parsed.avatar;
                }
              } catch(e) {}
              try {
                const avatarEl = document.querySelector(
                  '.nav__tabs__top .avatar img, .nav__tabs__top [data-id="avatar"] img, ' +
                  '.user-avatar img, #main-tab img, .nav-tabs img, [data-id="avatar"] img, ' +
                  '.avatar-img, img[src*="avatar"], img[src*="zadn.vn"]'
                );
                if (avatarEl) {
                  const src = avatarEl.src || avatarEl.getAttribute('src') || '';
                  if (src && !src.startsWith('data:image/svg') && !src.includes('logo-new')) {
                    res.avatar = src;
                  }
                }
              } catch(e) {}
              try {
                let fCount = 0;
                let gCount = 0;
                for (let i = 0; i < localStorage.length; i++) {
                  let k = localStorage.key(i);
                  if (k) {
                    if (k.startsWith("0_")) {
                      let v = localStorage.getItem(k);
                      if (v && v.includes("zName")) fCount++;
                      if (v && v.includes("grid") && v.includes("duration")) gCount++;
                    }
                    if (k.startsWith("0_z_ml_g")) gCount++;
                  }
                }
                if (fCount > 0) res.friends = Math.max(0, fCount - 1);
                if (gCount > 0) res.groups = gCount;
              } catch(e) {}
              return res;
            }
          """)
          if pageData:
            if pageData.get("uid") and not extracted["zaloUID"]:
              extracted["zaloUID"] = str(pageData["uid"]).strip()
            if pageData.get("name") and not extracted["name"]:
              extracted["name"] = pageData["name"]
            if pageData.get("avatar") and not extracted["avatar"]:
              extracted["avatar"] = pageData["avatar"]
            if pageData.get("friends") and pageData["friends"] > extracted["friends"]:
              extracted["friends"] = pageData["friends"]
            if pageData.get("groups") and pageData["groups"] > extracted["groups"]:
              extracted["groups"] = pageData["groups"]
        except Exception as DOMErr:
          print(f"[BrowserManager] DOM Evaluate Error: {DOMErr}")
      friendsExact = False
      groupsExact = False
      contacts = None
      if page and not page.is_closed():
        contacts = await self.fetchContacts(page)
        if contacts.get("uid"):
          extracted["zaloUID"] = str(contacts["uid"]).strip()
        if contacts.get("friendsOk"):
          extracted["friends"] = len(contacts.get("friends", []))
          friendsExact = True
        if contacts.get("groupsOk"):
          extracted["groups"] = len(contacts.get("groups", []))
          groupsExact = True
        if not extracted.get("phone"):
          try:
            accPhone = await self.extractAccountPhone(page)
            if accPhone:
              extracted["phone"] = normalizeAccountPhone(accPhone)
          except Exception as phErr:
            print(f"[BrowserManager] Extract Phone Error: {phErr}")
      extracted["phone"] = normalizeAccountPhone(extracted.get("phone") or "")
      duplicateOf = None
      try:
        with localDBSession() as _chk:
          _chk.execute("SELECT userID, phone, zaloUID FROM accounts WHERE id = ?", (accountID,))
          _row = _chk.fetchone()
          if _row:
            _ownerID = str(_row["userID"] or "")
            _checkPhone = extracted.get("phone") or normalizeAccountPhone(_row["phone"] or "")
            _checkUID = extracted.get("zaloUID") or str(_row["zaloUID"] or "").strip()
            duplicateOf = findDuplicateAccount(
              _chk,
              ownerID=_ownerID,
              phone=_checkPhone,
              zaloUID=_checkUID,
              excludeAccountID=accountID,
            )
      except Exception as dupErr:
        print(f"[BrowserManager] Duplicate Check Error ({accountID}): {dupErr}")
      if duplicateOf:
        extracted["duplicateOf"] = duplicateOf
        print(f"[BrowserManager] Duplicate Account Detected For {accountID}: Matches {duplicateOf.get('id')} ({duplicateOf.get('name')} / {duplicateOf.get('phone')})")
        return extracted
      if contacts is not None:
        try:
          self._saveContacts(accountID, contacts)
        except Exception as saveErr:
          print(f"[BrowserManager] Save Contacts Error: {saveErr}")
      try:
        with localDBSession() as _cur:
          if not friendsExact:
            _cur.execute("SELECT COUNT(*) FROM accountFriends WHERE accountID = ?", (accountID,))
            n = _cur.fetchone()[0]
            if n:
              extracted["friends"] = n
          if not groupsExact:
            _cur.execute("SELECT COUNT(*) FROM accountGroups WHERE accountID = ?", (accountID,))
            n = _cur.fetchone()[0]
            if n:
              extracted["groups"] = n
      except Exception:
        pass
      try:
        with localDBSession(commit=True) as c:
          c.execute("SELECT name, phone, zaloUID, avatarURL, friendsCount, groupsCount FROM accounts WHERE id = ?", (accountID,))
          currentAcc = c.fetchone()
          if currentAcc:
            curName = str(currentAcc["name"] or "")
            newName = extracted.get("name") or curName
            if not newName or curName.startswith("Tài Khoản Zalo"):
              if extracted.get("name"):
                newName = extracted["name"]
            newPhone = extracted.get("phone") or normalizeAccountPhone(currentAcc["phone"] or "")
            newUID = extracted.get("zaloUID") or str(currentAcc["zaloUID"] or "").strip()
            newAvatar = extracted.get("avatar") or currentAcc["avatarURL"]
            newFriends = extracted.get("friends") if extracted.get("friends") else (currentAcc["friendsCount"] or 0)
            newGroups = extracted.get("groups") if extracted.get("groups") else (currentAcc["groupsCount"] or 0)
            c.execute(
              "UPDATE accounts SET name = ?, phone = ?, zaloUID = ?, avatarURL = ?, friendsCount = ?, groupsCount = ? WHERE id = ?",
              (newName, newPhone, newUID, newAvatar, newFriends, newGroups, accountID)
            )
      except Exception as DBErr:
        print(f"Update Account DB Error ({accountID}): {DBErr}")
      print(f"Synced Profile For {accountID}: Name='{extracted.get('name')}', Friends={extracted.get('friends')}, Groups={extracted.get('groups')}")
      return extracted
    except Exception as syncErr:
      print(f"Sync Account Profile Error ({accountID}): {syncErr}")
      return extracted
  _pageStatusProbeJS = """
    () => {
      const href = (window.location.href || '').toLowerCase();
      const title = (document.title || '').toLowerCase();
      const isVisible = (el) => {
        if (!el) return false;
        const style = window.getComputedStyle(el);
        if (!style || style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') return false;
        const rect = el.getBoundingClientRect();
        return rect.width > 0 && rect.height > 0;
      };
      const modalLogoutPhrases = [
        'phiên đăng nhập đã hết hạn',
        'đăng nhập trên thiết bị khác',
        'vui lòng đăng nhập lại',
        'tài khoản đã bị đăng xuất',
        'bạn đã bị đăng xuất',
        'tài khoản của bạn đã đăng xuất',
        'đăng xuất khỏi thiết bị',
        'hết hạn đăng nhập',
      ];
      const loginPagePhrases = [
        ...modalLogoutPhrases,
        'đăng nhập tài khoản zalo',
        'đăng nhập với mã qr',
        'đăng nhập bằng mã qr',
        'quét mã qr để đăng nhập',
        'đăng nhập với mật khẩu',
      ];
      const search = document.querySelector('#contact-search-input') || document.querySelector('input[placeholder*="Tìm kiếm"]');
      const mainTab = document.querySelector('#main-tab') || document.querySelector('.main-tab') || document.querySelector('.nav__tabs__zalo');
      const avatar = document.querySelector('.user-avatar') || document.querySelector('[data-id="avatar"]');
      const convList = document.querySelector('#conversationList') || document.querySelector('.conv-item');
      const hasChatShell = !!(search || mainTab || avatar || convList);
      if (href.includes('chat.zalo.me') && hasChatShell) {
        const modals = Array.from(document.querySelectorAll('.zl-modal, [role="dialog"], .modal-dialog')).filter(isVisible);
        if (modals.length > 0) {
          const modalText = modals.map(m => (m.innerText || '').toLowerCase()).join(' ');
          if (modalLogoutPhrases.some(p => modalText.includes(p))) {
            return 'notLoggedIn';
          }
        }
        return 'loggedIn';
      }
      if (href.includes('id.zalo.me') && href.includes('checksession')) {
        return 'loading';
      }
      const bodyText = (document.body?.innerText || '').toLowerCase();
      const loginQr = document.querySelector('.banner-login, .qrcode-img, .qr-container, [data-id*="login"], iframe[src*="id.zalo.me"]');
      const hasVisibleLoginQr = isVisible(loginQr);
      if (href.includes('id.zalo.me') && !href.includes('checksession')) {
        if (document.readyState === 'complete' && (hasVisibleLoginQr || title.includes('đăng nhập') || loginPagePhrases.some(p => bodyText.includes(p)))) {
          return 'notLoggedIn';
        }
        return 'loading';
      }
      if (title.includes('đăng nhập') || hasVisibleLoginQr || loginPagePhrases.some(p => bodyText.includes(p))) {
        return 'notLoggedIn';
      }
      return 'loading';
    }
  """
  async def _evaluatePageStatus(self, page: Page, accountID: str, triggerBGSync: bool = True) -> str:
    try:
      if "chat.zalo.me" not in page.url and "id.zalo.me" not in page.url:
        await page.goto("https://chat.zalo.me/", wait_until="domcontentloaded", timeout=45000)
        await asyncio.sleep(2.5)
      notLoggedHits = 0
      disconnectReloads = 0
      loadingStreak = 0
      loadingReloaded = False
      lastState = "loading"
      for _ in range(15):
        try:
          curURL = (page.url or "").lower()
          if "id.zalo.me" in curURL and "checksession" not in curURL:
            lastState = "notLoggedIn"
            notLoggedHits += 1
            if notLoggedHits >= 2:
              return "notLoggedIn"
            await asyncio.sleep(1.0)
            continue
          if await self._hasZaloDisconnectError(page):
            if disconnectReloads < 2:
              disconnectReloads += 1
              await self.saveStorageState(accountID)
              await page.reload(wait_until="domcontentloaded", timeout=45000)
              await asyncio.sleep(2.5)
              continue
          state = await asyncio.wait_for(page.evaluate(self._pageStatusProbeJS), timeout=4.0)
          lastState = state
          if state == "loggedIn":
            await self.saveStorageState(accountID)
            if triggerBGSync:
              asyncio.create_task(self.syncAccountProfile(accountID, page))
            return "loggedIn"
          if state == "notLoggedIn":
            notLoggedHits += 1
            loadingStreak = 0
            if notLoggedHits >= 3:
              return "notLoggedIn"
          else:
            notLoggedHits = 0
            loadingStreak += 1
            if loadingStreak >= 5 and not loadingReloaded:
              loadingReloaded = True
              loadingStreak = 0
              try:
                await page.goto("https://chat.zalo.me/", wait_until="domcontentloaded", timeout=30000)
                await asyncio.sleep(2.5)
                continue
              except Exception:
                pass
        except Exception:
          curURL = (page.url or "").lower()
          if "id.zalo.me" in curURL and "checksession" not in curURL:
            lastState = "notLoggedIn"
            notLoggedHits += 1
            if notLoggedHits >= 2:
              return "notLoggedIn"
        await asyncio.sleep(1.2)
      if lastState != "notLoggedIn":
        try:
          ck = await page.context.cookies(["https://chat.zalo.me", "https://zalo.me"])
          hasSEK = any(c.get("name") == "zpw_sek" and c.get("value") for c in ck)
          if not hasSEK:
            return "notLoggedIn"
        except Exception:
          pass
        print(f"[EvaluateStatus] timeout for {accountID[:8]} url={page.url} last_state={lastState}")
      return "notLoggedIn" if lastState == "notLoggedIn" else "timeout"
    except Exception:
      return "error"
  def setStatusChangeCallback(self, cb):
    self._statusChangeCallback = cb
  async def quickProbePageStatus(self, accountID: str) -> str:
    if accountID not in self.pages:
      return "notRunning"
    page = self.pages[accountID]
    if page.is_closed():
      return "notRunning"
    try:
      return await asyncio.wait_for(page.evaluate(self._pageStatusProbeJS), timeout=4.0)
    except Exception:
      return "error"
  async def handleAccountLoggedOut(self, accountID: str, closeBrowser: bool = True):
    self.clearStorageState(accountID)
    if self._statusChangeCallback:
      try:
        await self._statusChangeCallback(accountID, "notLoggedIn")
      except Exception:
        pass
    else:
      try:
        from client.core.database import getLocalDB
        conn = getLocalDB()
        conn.execute("UPDATE accounts SET status = 'notLoggedIn' WHERE id = ?", (accountID,))
        conn.commit()
        conn.close()
      except Exception:
        pass
    if closeBrowser:
      try:
        await self.closeAccount(accountID, saveState=False)
      except Exception:
        pass
      self.clearStorageState(accountID)
  async def ensurePageLoggedIn(self, page: Page, accountID: str, waitSec: float = 20.0) -> bool:
    if not page or page.is_closed():
      raise RuntimeError("Trình Duyệt Tài Khoản Đã Đóng Trước Khi Bắt Đầu Tác Vụ!")
    deadline = asyncio.get_event_loop().time() + max(5.0, float(waitSec))
    notLoggedHits = 0
    while asyncio.get_event_loop().time() < deadline:
      if page.is_closed():
        raise RuntimeError("Trình Duyệt Tài Khoản Đã Bị Đóng Trong Lúc Kiểm Tra Phiên!")
      try:
        st = await asyncio.wait_for(page.evaluate(self._pageStatusProbeJS), timeout=4.0)
      except Exception:
        st = "loading"
      if st == "loggedIn":
        return True
      if st == "notLoggedIn":
        notLoggedHits += 1
        if notLoggedHits >= 4:
          await self.handleAccountLoggedOut(accountID, closeBrowser=True)
          raise AccountLoggedOutError(accountID, "Tài Khoản Zalo Đã Bị Đăng Xuất — Vui Lòng Quét QR Đăng Nhập Lại!")
      else:
        notLoggedHits = 0
      await asyncio.sleep(1.2)
    if notLoggedHits >= 3:
      await self.handleAccountLoggedOut(accountID, closeBrowser=True)
      raise AccountLoggedOutError(accountID, "Tài Khoản Zalo Đã Bị Đăng Xuất — Vui Lòng Quét QR Đăng Nhập Lại!")
    try:
      curURL = (page.url or "").lower()
      if "id.zalo.me" in curURL and "checksession" not in curURL:
        ck = await page.context.cookies(["https://chat.zalo.me", "https://zalo.me"])
        hasSEK = any(c.get("name") == "zpw_sek" and c.get("value") for c in ck)
        if not hasSEK:
          await self.handleAccountLoggedOut(accountID, closeBrowser=True)
          raise AccountLoggedOutError(accountID, "Tài Khoản Zalo Đã Bị Đăng Xuất — Vui Lòng Quét QR Đăng Nhập Lại!")
    except AccountLoggedOutError:
      raise
    except Exception:
      pass
    return True
  async def checkPageStillLoggedIn(self, page: Page, accountID: str):
    if not page or page.is_closed():
      raise RuntimeError("Trình Duyệt Tài Khoản Đã Bị Đóng Giữa Chừng!")
    try:
      st = await asyncio.wait_for(page.evaluate(self._pageStatusProbeJS), timeout=4.0)
    except Exception:
      return
    if st == "notLoggedIn":
      await asyncio.sleep(2.0)
      if page.is_closed():
        raise RuntimeError("Trình Duyệt Tài Khoản Đã Bị Đóng Giữa Chừng!")
      try:
        st2 = await asyncio.wait_for(page.evaluate(self._pageStatusProbeJS), timeout=4.0)
      except Exception:
        return
      if st2 == "notLoggedIn":
        await self.handleAccountLoggedOut(accountID, closeBrowser=True)
        raise AccountLoggedOutError(accountID, "Tài Khoản Zalo Bị Đăng Xuất Giữa Chừng — Đã Tự Động Dừng Riêng Tài Khoản Này!")
  async def _handleNavLogoutCheck(self, accountID: str, page: Page):
    if accountID in self._navCheckInflight:
      return
    self._navCheckInflight.add(accountID)
    try:
      await asyncio.sleep(4.0)
      if page.is_closed() or self.pages.get(accountID) is not page:
        return
      st = await self.quickProbePageStatus(accountID)
      if st != "notLoggedIn":
        return
      await asyncio.sleep(2.5)
      if page.is_closed() or self.pages.get(accountID) is not page:
        return
      st2 = await self.quickProbePageStatus(accountID)
      if st2 == "notLoggedIn" and self._statusChangeCallback:
        await self._statusChangeCallback(accountID, "notLoggedIn")
    except Exception:
      pass
    finally:
      self._navCheckInflight.discard(accountID)
  async def checkLoginStatus(
    self,
    accountID: str,
    autoLaunchIfClosed: bool = True,
    forceReload: bool = False,
    closeIfLoggedOut: bool = False,
  ) -> str:
    if accountID in self.pages and not self.pages[accountID].is_closed():
      page = self.pages[accountID]
      if forceReload:
        try:
          await page.reload(wait_until="domcontentloaded", timeout=30000)
          await asyncio.sleep(3.0)
        except Exception:
          pass
      status = await self._evaluatePageStatus(page, accountID, triggerBGSync=False)
      if status == "notLoggedIn" and closeIfLoggedOut:
        await self.closeAccount(accountID, saveState=False)
        self.clearStorageState(accountID)
      return status
    if not autoLaunchIfClosed:
      return "notRunning"
    try:
      page = await self.launchAccount(accountID, headless=True)
      await asyncio.sleep(3.5)
      status = await self._evaluatePageStatus(page, accountID, triggerBGSync=False)
      if status == "loggedIn":
        try:
          await self.syncAccountProfile(accountID, page)
        except Exception as se:
          print(f"[CheckLoginStatus] Sync Error: {se}")
      await self.closeAccount(accountID, saveState=(status == "loggedIn"))
      if status == "notLoggedIn":
        self.clearStorageState(accountID)
      return status
    except Exception as e:
      errDetail = f"{type(e).__name__}: {e}" if str(e) else type(e).__name__
      print(f"[CheckLoginStatus] Headless Check Error For {accountID}: {errDetail}")
      try:
        await self.closeAccount(accountID, saveState=False)
      except Exception:
        pass
      return "error"
  def _pruneProfileCache(self, accountID: str):
    import shutil
    try:
      pDir = os.path.join(profilesDir, accountID)
      if not os.path.isdir(pDir):
        return
      cacheRelDirs = (
        os.path.join("Default", "Cache"),
        os.path.join("Default", "Code Cache"),
        os.path.join("Default", "GPUCache"),
        os.path.join("Default", "DawnCache"),
        "GrShaderCache",
        "ShaderCache",
      )
      for rel in cacheRelDirs:
        target = os.path.join(pDir, rel)
        if os.path.isdir(target):
          shutil.rmtree(target, ignore_errors=True)
    except Exception:
      pass
  async def closeAccount(self, accountID: str, saveState: bool = True):
    if saveState and accountID in self.contexts:
      try:
        await self.saveStorageState(accountID)
      except Exception:
        pass
    ctx = self.contexts.pop(accountID, None)
    if ctx is not None:
      try:
        await ctx.close()
      except Exception:
        pass
    self.pages.pop(accountID, None)
    self.activeProxySigs.pop(accountID, None)
    self.activeHeadless.pop(accountID, None)
    self._notLoggedInStreaks.pop(accountID, None)
    self._pruneProfileCache(accountID)
  async def closeAll(self):
    for accID in list(self.contexts.keys()):
      await self.closeAccount(accID)
    if self.playwright:
      try:
        await self.playwright.stop()
      except Exception:
        pass
      self.playwright = None
browserManager = BrowserManager()