from client.automation.browserManager import AccountLoggedOutError, browserManager
from client.automation.zaloEngine import zaloEngine
from client.core.database import getLocalDB
from fastapi import APIRouter, HTTPException
from typing import Dict, List, Literal, Optional, Union
from pydantic import BaseModel
import asyncio
import json
import uuid
router = APIRouter(tags=["Friends Care"])
_activeCareTasks = {}
_careLabels: Dict[str, str] = {
  "accept": "Duyệt Lời Mời Kết Bạn",
  "care": "Nhắn Tin Chăm Sóc Bạn Bè",
  "bday": "Chúc Mừng Sinh Nhật",
}
_careBatchJobs: Dict[str, dict] = {
  key: {
    "running": False,
    "stopping": False,
    "stopEvent": None,
    "task": None,
    "accountIDs": [],
    "total": 0,
    "completed": 0,
    "failed": 0,
    "skipped": 0,
    "active": 0,
  }
  for key in ("accept", "care", "bday")
}
def _serializeCareJob(toolKey: str) -> dict:
  j = _careBatchJobs[toolKey]
  return {
    "running": bool(j["running"]),
    "stopping": bool(j["stopping"]),
    "accountIDs": list(j["accountIDs"]),
    "total": int(j["total"]),
    "completed": int(j["completed"]),
    "failed": int(j["failed"]),
    "skipped": int(j["skipped"]),
    "active": int(j["active"]),
  }
def _allCareJobsPayload() -> dict:
  return {k: _serializeCareJob(k) for k in ("accept", "care", "bday")}
def _ensureNotRunning(accountID: str):
  existing = _activeCareTasks.get(accountID)
  if existing:
    label, task = existing
    if task and not task.done():
      raise HTTPException(
        status_code=409,
        detail=f"Tài Khoản Zalo Này Đang Chạy Tác Vụ '{label}', Vui Lòng Đợi Hoàn Tất Trước Khi Bấm Lại!"
      )
    _activeCareTasks.pop(accountID, None)
def _resolveCareAccountsAndConcurrency(
  accountID: Optional[str],
  accountIDs: Optional[List[str]],
  threads: Union[int, str] = 3,
) -> tuple[List[str], int]:
  rawIDs: List[str] = []
  if accountIDs:
    rawIDs.extend(accountIDs)
  if accountID:
    rawIDs.append(accountID)
  seen = set()
  cleanIDs: List[str] = []
  for accountID in rawIDs:
    s = (accountID or "").strip()
    if s and s not in seen:
      seen.add(s)
      cleanIDs.append(s)
  if not cleanIDs:
    raise HTTPException(status_code=400, detail="Vui Lòng Chọn Ít Nhất 1 Tài Khoản Zalo")
  conn = getLocalDB()
  try:
    placeholders = ",".join(["?"] * len(cleanIDs))
    rows = conn.execute(
      f"SELECT id, name, phone, status FROM accounts WHERE id IN ({placeholders})",
      cleanIDs,
    ).fetchall()
  finally:
    conn.close()
  rowMap = {str(r["id"]): r for r in rows}
  validIDs: List[str] = []
  notLoggedNames: List[str] = []
  for accountID in cleanIDs:
    r = rowMap.get(accountID)
    if r and (r["status"] or "") == "loggedIn":
      validIDs.append(accountID)
    else:
      label = ((r["name"] or r["phone"]) if r else accountID[:8]) or accountID[:8]
      notLoggedNames.append(str(label).strip())
  if not validIDs:
    raise HTTPException(
      status_code=400,
      detail=f"Tài Khoản [{', '.join(notLoggedNames)}] Chưa Đăng Nhập — Không Thể Chạy Tác Vụ!",
    )
  if isinstance(threads, str):
    tStr = threads.strip().lower()
    if tStr in ("all", "auto", "byAccounts", "0", ""):
      concurrency = len(validIDs)
    else:
      try:
        parsed = int(tStr)
        concurrency = len(validIDs) if parsed <= 0 else min(parsed, len(validIDs))
      except ValueError:
        concurrency = min(3, len(validIDs))
  else:
    parsedInt = int(threads or 3)
    concurrency = len(validIDs) if parsedInt <= 0 else min(parsedInt, len(validIDs))
  return validIDs, max(1, concurrency)
def _acquireCareBatch(toolKey: str, targetIDs: List[str]) -> asyncio.Event:
  job = _careBatchJobs[toolKey]
  if job["running"]:
    raise HTTPException(
      status_code=409,
      detail=f"Luồng '{_careLabels[toolKey]}' Đang Chạy, Vui Lòng Đợi Xong Hoặc Bấm Dừng Trước Khi Chạy Lại!",
    )
  for otherKey, otherJob in _careBatchJobs.items():
    if otherKey != toolKey and otherJob["running"]:
      overlap = set(targetIDs) & set(otherJob["accountIDs"])
      if overlap:
        raise HTTPException(
          status_code=409,
          detail=f"Có {len(overlap)} Tài Khoản Đang Chạy Trong '{_careLabels[otherKey]}'. Vui Lòng Bỏ Chọn Hoặc Dừng Luồng Kia Trước!",
        )
  for accountID in targetIDs:
    _ensureNotRunning(accountID)
  stopEvent = asyncio.Event()
  job.update({
    "running": True,
    "stopping": False,
    "stopEvent": stopEvent,
    "task": None,
    "accountIDs": list(targetIDs),
    "total": len(targetIDs),
    "completed": 0,
    "failed": 0,
    "skipped": 0,
    "active": 0,
  })
  return stopEvent
def _releaseCareBatch(toolKey: str):
  job = _careBatchJobs[toolKey]
  job["running"] = False
  job["stopping"] = False
  job["stopEvent"] = None
  job["task"] = None
  job["active"] = 0
def _startCareBatch(
  toolKey: str,
  targetIDs: List[str],
  concurrency: int,
  isHeadless: bool,
  workerFn,
):
  label = _careLabels[toolKey]
  stopEvent = _acquireCareBatch(toolKey, targetIDs)
  job = _careBatchJobs[toolKey]
  modeTxt = "Chạy Ẩn (Headless)" if isHeadless else "Hiện Chrome"
  async def _batchRunner():
    sem = asyncio.Semaphore(concurrency)
    try:
      await zaloEngine.log(
        "info",
        f"Bắt Đầu Đợt Chạy '{label}' Cho {len(targetIDs)} Tài Khoản ({concurrency} Luồng Song Song • {modeTxt})...",
      )
      async def _runOne(accID: str, idx: int):
        if stopEvent.is_set():
          job["skipped"] += 1
          return
        async with sem:
          if stopEvent.is_set():
            job["skipped"] += 1
            return
          job["active"] += 1
          loggedOut = False
          launched = False
          try:
            await zaloEngine.log(
              "info",
              f"[Luồng {idx}/{len(targetIDs)}] Khởi Chạy '{label}'...",
              accountID=accID,
            )
            page = await browserManager.launchAccount(accID, headless=isHeadless)
            launched = True
            await browserManager.ensurePageLoggedIn(page, accID)
            if stopEvent.is_set():
              job["skipped"] += 1
              return
            await workerFn(page, accID)
            job["completed"] += 1
          except AccountLoggedOutError as e:
            loggedOut = True
            launched = False
            job["failed"] += 1
            await zaloEngine.log(
              "warning",
              f"[Luồng {idx}/{len(targetIDs)}] Đã Dừng '{label}' Do Tài Khoản Bị Đăng Xuất: {e}",
              accountID=accID,
            )
          except Exception as e:
            job["failed"] += 1
            await zaloEngine.log(
              "error",
              f"[Luồng {idx}/{len(targetIDs)}] Lỗi Khi Chạy '{label}': {e}",
              accountID=accID,
            )
          finally:
            job["active"] = max(0, int(job["active"]) - 1)
            if launched and not loggedOut:
              try:
                await browserManager.closeAccount(accID)
                await zaloEngine.log(
                  "info",
                  f"Đã Tự Động Đóng Trình Duyệt Chrome Sau Khi Hoàn Tất '{label}'",
                  accountID=accID,
                )
              except Exception:
                pass
      tasks = [asyncio.create_task(_runOne(accountID, i + 1)) for i, accountID in enumerate(targetIDs)]
      for accountID, t in zip(targetIDs, tasks):
        _activeCareTasks[accountID] = (label, t)
      try:
        await asyncio.gather(*tasks, return_exceptions=True)
      finally:
        for accountID, t in zip(targetIDs, tasks):
          cur = _activeCareTasks.get(accountID)
          if cur and cur[1] is t:
            _activeCareTasks.pop(accountID, None)
      if stopEvent.is_set():
        await zaloEngine.log(
          "warning",
          f"Đã Dừng Đợt '{label}': Hoàn Tất {job['completed']}/{job['total']}, Lỗi {job['failed']}, Bỏ Qua {job['skipped']} Tài Khoản.",
        )
      else:
        await zaloEngine.log(
          "success",
          f"Hoàn Tất Đợt '{label}': Thành Công {job['completed']}/{job['total']} Tài Khoản (Lỗi/Logout: {job['failed']}).",
        )
    finally:
      _releaseCareBatch(toolKey)
  task = asyncio.create_task(_batchRunner())
  job["task"] = task
  return task
class CareFriendsLookupRequest(BaseModel):
  accountIDs: List[str] = []
class CareStopRequest(BaseModel):
  tool: Literal["accept", "care", "bday"]
class AcceptFriendsRequest(BaseModel):
  accountID: Optional[str] = None
  accountIDs: Optional[List[str]] = None
  maxCount: int = 20
  delaySec: int = 3
  welcomeMessage: Optional[str] = ""
  threads: Union[int, str] = 3
  isHeadless: bool = False
class CareImageItem(BaseModel):
  filename: str = "image.png"
  base64: str = ""
class CareFriendsListRequest(BaseModel):
  accountID: Optional[str] = None
  accountIDs: Optional[List[str]] = None
  message: str = ""
  keywordFilter: Optional[str] = ""
  exactNameMatch: bool = False
  zaloTagFilter: Optional[str] = ""
  selectedFriendNames: Optional[List[str]] = None
  perAccountSelectedFriends: Optional[Dict[str, List[str]]] = None
  sendMode: Optional[str] = "direct"
  maxCount: int = 20
  delayMin: int = 15
  delayMax: int = 35
  images: Optional[List[CareImageItem]] = None
  threads: Union[int, str] = 3
  isHeadless: bool = False
class BirthdayWishesReq(BaseModel):
  accountID: Optional[str] = None
  accountIDs: Optional[List[str]] = None
  wishTemplate: str
  maxCount: int = 20
  delaySec: int = 8
  threads: Union[int, str] = 3
  isHeadless: bool = False
@router.get("/api/tools/careStatus")
async def getCareBatchStatus():
  return {"status": "success", "jobs": _allCareJobsPayload()}
@router.post("/api/tools/careStop")
async def stopCareBatch(req: CareStopRequest):
  job = _careBatchJobs[req.tool]
  if not job["running"]:
    return {"status": "success", "message": "Tác Vụ Đã Dừng.", "jobs": _allCareJobsPayload()}
  job["stopping"] = True
  ev = job.get("stopEvent")
  if ev is not None:
    ev.set()
  return {
    "status": "success",
    "message": f"Đã Yêu Cầu Dừng Mềm '{_careLabels[req.tool]}' — Đang Hủy Hàng Đợi & Chờ Các Luồng Hiện Tại Đóng Sạch...",
    "jobs": _allCareJobsPayload(),
  }
@router.post("/api/tools/acceptFriends")
async def toolAcceptFriends(req: AcceptFriendsRequest):
  from client.API.localServer import requireValidLicense
  requireValidLicense()
  targetIDs, concurrency = _resolveCareAccountsAndConcurrency(req.accountID, req.accountIDs, req.threads)
  async def _worker(page, accID: str):
    return await zaloEngine.acceptPendingFriends(
      page,
      maxCount=req.maxCount,
      delaySec=req.delaySec,
      welcomeMessage=req.welcomeMessage or "",
      accountID=accID,
    )
  _startCareBatch("accept", targetIDs, concurrency, bool(req.isHeadless), _worker)
  return {
    "status": "success",
    "message": f"Đã Bắt Đầu Duyệt Kết Bạn Cho {len(targetIDs)} Tài Khoản ({concurrency} Luồng Song Song)",
    "jobs": _allCareJobsPayload(),
  }
_fetchZaloTagsJS = r"""
async () => {
  const withTimeout = (p, ms = 3500) => Promise.race([
    Promise.resolve(p),
    new Promise(resolve => setTimeout(() => resolve(null), ms))
  ]);
  let req = window.__zaloProWpRequire;
  if (!req && window.webpackJsonp) {
    try {
      const id = '__zp_get_tags_' + Date.now();
      window.webpackJsonp.push([[id], { [id]: function(m, e, r) { req = r; } }, [[id]]]);
      window.__zaloProWpRequire = req;
    } catch (e) {}
  }
  if (!req) return { ok: false, tags: [] };
  const found = [];
  const seen = new Set();
  const pushLabel = (lb) => {
    if (!lb || typeof lb !== 'object') return;
    const name = String(lb.text || lb.name || lb.labelName || lb.title || '').replace(/\u00a0/g, ' ').trim();
    if (!name || name.toLowerCase() === 'tất cả' || seen.has(name.toLowerCase())) return;
    seen.add(name.toLowerCase());
    const convs = lb.conversations || lb.convIds || lb.conversationIds || lb.uids || [];
    const friendConvs = Array.isArray(convs)
      ? convs.filter(x => !String(typeof x === 'object' ? (x.id || x.userId || '') : x).startsWith('g'))
      : [];
    found.push({
      id: String(lb.id ?? lb.labelId ?? name),
      name,
      color: String(lb.color || lb.colorHex || lb.hexColor || ''),
      count: friendConvs.length
    });
  };
  const xs = req('XS0u')?.default;
  const fBUP = req('fBUP')?.default || req('fBUP')?.a;
  const z0WU = req('z0WU')?.default || req('z0WU')?.a;
  const labelMgr = req('yLpj')?._label || req('2oRo')?._label || req('Qo9l')?._label;
  if (fBUP && typeof fBUP.getConversationLabel === 'function') {
    for (let retry = 0; retry < 3; retry++) {
      try {
        const raw = await withTimeout(fBUP.getConversationLabel(), 3500);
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
            try {
              if (xs && typeof xs.clearAllLabels === 'function') await withTimeout(xs.clearAllLabels(), 1500);
              if (xs && typeof xs.updateConvLabels === 'function') xs.updateConvLabels([]);
            } catch (e) {}
            return { ok: true, source: 'server', tags: [] };
          }
          if (Array.isArray(parsedList)) {
            parsedList.forEach(pushLabel);
            try {
              if (xs && typeof xs.clearAllLabels === 'function' && typeof xs.updateChatLabels === 'function') {
                await withTimeout(xs.clearAllLabels(), 1500);
                await withTimeout(xs.updateChatLabels(parsedList), 1500);
              }
              if (xs && typeof xs.updateConvLabels === 'function') xs.updateConvLabels(parsedList);
            } catch (e) {}
            return { ok: true, source: 'server', tags: found };
          }
        }
      } catch (e) {
        await new Promise(r => setTimeout(r, 700));
      }
    }
  }
  try {
    if (xs && typeof xs.getChatLabels === 'function') {
      const labels = (await withTimeout(xs.getChatLabels(), 2500)) || [];
      if (Array.isArray(labels)) {
        labels.forEach(pushLabel);
      }
    }
  } catch (e) {}
  return { ok: found.length > 0, source: 'local', tags: found };
}
"""
@router.post("/api/tools/careFriends/tags")
async def getCareZaloTags(req: CareFriendsLookupRequest):
  accIDs = [str(a).strip() for a in (req.accountIDs or []) if str(a).strip()]
  if not accIDs:
    return {"status": "success", "tags": [], "perAccountTags": {}, "notLoggedInAccounts": [], "totalAccounts": 0}
  conn = getLocalDB()
  accNames = {}
  try:
    c = conn.cursor()
    placeholders = ",".join(["?"] * len(accIDs))
    c.execute(f"SELECT id, name, phone FROM accounts WHERE id IN ({placeholders})", accIDs)
    for r in c.fetchall():
      accNames[str(r["id"])] = (r["name"] or r["phone"] or str(r["id"])[:8]).strip()
  finally:
    conn.close()
  merged = {}
  perAccountTags = {}
  notLoggedInAccounts = []
  for accID in accIDs:
    accLabel = accNames.get(accID, accID[:8])
    perAccountTags[accID] = []
    try:
      page = browserManager.pages.get(accID)
      if not page or page.is_closed():
        page = await browserManager.launchAccount(accID, headless=True)
      if not page or page.is_closed():
        continue
      readyState = "loading"
      for _ in range(15):
        try:
          readyState = await page.evaluate("""() => {
            const url = window.location.href || '';
            const main = document.querySelector('#contact-search-input, #main-tab, .conv-item, [data-id="div_Main_TabMsg"], .user-avatar');
            if (main) return 'loggedIn';
            const isId = url.includes('id.zalo.me') && !url.includes('checksession');
            const qr = document.querySelector('.qrcode, .qr-container, .qrcode-img, .banner-login');
            if (isId || qr) return 'notLoggedIn';
            return 'loading';
          }""")
          if readyState in ("loggedIn", "notLoggedIn"):
            break
        except Exception:
          pass
        await asyncio.sleep(0.8)
      if readyState == "notLoggedIn":
        notLoggedInAccounts.append(accLabel)
        try:
          DBConn = getLocalDB()
          DBConn.execute("UPDATE accounts SET status = 'notLoggedIn' WHERE id = ?", (accID,))
          DBConn.commit()
          DBConn.close()
        except Exception:
          pass
        continue
      tagsFound = []
      fetchedFromServer = False
      for _ in range(4):
        try:
          evalRes = await page.evaluate(_fetchZaloTagsJS)
          if isinstance(evalRes, dict) and evalRes.get("source") == "server":
            tagsFound = evalRes.get("tags") or []
            fetchedFromServer = True
            break
          elif isinstance(evalRes, dict) and evalRes.get("tags"):
            tagsFound = evalRes.get("tags") or []
            break
          elif isinstance(evalRes, list) and evalRes:
            tagsFound = evalRes
            break
        except Exception:
          pass
        await asyncio.sleep(0.8)
      if not tagsFound and not fetchedFromServer:
        try:
          filterBtn = page.locator(
            '[data-id="div_Main_FilterTag"], [data-id*="filter-tag"], .conv-filter-tag, '
            'span:text-is("Phân loại"), div:text-is("Phân loại")'
          ).first
          try:
            await filterBtn.wait_for(state="visible", timeout=2000)
            btnOk = True
          except Exception:
            btnOk = False
          if btnOk:
            await filterBtn.click(force=True)
            await asyncio.sleep(0.6)
            UITags = await page.evaluate("""() => {
              const items = document.querySelectorAll('.zmenu-item, div[role="menuitem"]');
              const res = [];
              const skip = new Set(['quản lý thẻ phân loại', 'tất cả', 'chưa đọc', 'tin nhắn từ người lạ']);
              for (const it of items) {
                const txt = (it.innerText || '').replace(/\\u00a0/g, ' ').trim().split('\\n')[0].trim();
                if (!txt || skip.has(txt.toLowerCase())) continue;
                const icon = it.querySelector('i, svg, span[style*="color"], div[style*="background"]');
                let color = '';
                if (icon) {
                  const st = window.getComputedStyle(icon);
                  color = st.color || st.backgroundColor || '';
                }
                res.push({ id: txt, name: txt, color, count: 0 });
              }
              return res;
            }""") or []
            await page.keyboard.press("Escape")
            tagsFound = UITags
        except Exception:
          try:
            await page.keyboard.press("Escape")
          except Exception:
            pass
      for tg in tagsFound:
        tname = str(tg.get("name") or "").strip()
        if not tname:
          continue
        perAccountTags[accID].append(tname)
        key = tname.lower()
        if key not in merged:
          merged[key] = {
            "name": tname,
            "color": str(tg.get("color") or ""),
            "accounts": [],
            "accountIDs": [],
            "friendCount": 0
          }
        if accID not in merged[key]["accountIDs"]:
          merged[key]["accountIDs"].append(accID)
          merged[key]["accounts"].append(accLabel)
        if not merged[key]["color"] and tg.get("color"):
          merged[key]["color"] = str(tg["color"])
        merged[key]["friendCount"] += int(tg.get("count") or 0)
    except Exception as e:
      print(f"[CareTags] Error fetching tags for {accID}: {e}")
  tagsList = sorted(
    merged.values(),
    key=lambda x: (-len(x["accountIDs"]), -x["friendCount"], x["name"].lower())
  )
  for t in tagsList:
    t["accountCount"] = len(t["accountIDs"])
    t["totalAccounts"] = len(accIDs)
  return {
    "status": "success",
    "tags": tagsList,
    "perAccountTags": perAccountTags,
    "notLoggedInAccounts": notLoggedInAccounts,
    "totalAccounts": len(accIDs)
  }
@router.post("/api/tools/careFriends/friends")
async def getCareFriendsPool(req: CareFriendsLookupRequest):
  accIDs = [str(a).strip() for a in (req.accountIDs or []) if str(a).strip()]
  if not accIDs:
    return {"status": "success", "accounts": []}
  conn = getLocalDB()
  try:
    c = conn.cursor()
    placeholders = ",".join(["?"] * len(accIDs))
    c.execute(f"SELECT id, name, phone, avatar_url FROM accounts WHERE id IN ({placeholders})", accIDs)
    accMap = {}
    for r in c.fetchall():
      accMap[str(r["id"])] = {
        "accountID": str(r["id"]),
        "accountName": (r["name"] or r["phone"] or str(r["id"])[:8]).strip(),
        "phone": r["phone"] or "",
        "avatarURL": r["avatarURL"] or "",
        "friends": []
      }
    c.execute(
      f"SELECT account_id, user_id, name, avatar FROM account_friends WHERE account_id IN ({placeholders}) ORDER BY LOWER(name) ASC",
      accIDs
    )
    for r in c.fetchall():
      accountID = str(r["accountID"])
      if accountID not in accMap:
        continue
      fname = (r["name"] or "").strip()
      UID = str(r["userID"] or "").strip()
      if not fname or not UID:
        continue
      accMap[accountID]["friends"].append({
        "UID": UID,
        "name": fname,
        "avatar": r["avatar"] or ""
      })
    ordered = [accMap[accountID] for accountID in accIDs if accountID in accMap]
    return {"status": "success", "accounts": ordered}
  finally:
    conn.close()
@router.post("/api/tools/careFriends")
async def toolCareFriends(req: CareFriendsListRequest):
  from client.API.localServer import requireValidLicense, _saveCampaignImages
  requireValidLicense()
  targetIDs, concurrency = _resolveCareAccountsAndConcurrency(req.accountID, req.accountIDs, req.threads)
  imagePaths = []
  if req.images:
    savedJson = _saveCampaignImages("friendCare" + str(uuid.uuid4())[:8], req.images)
    if savedJson:
      try:
        imagePaths = json.loads(savedJson)
      except Exception:
        imagePaths = [savedJson]
  perAccMap = req.perAccountSelectedFriends or {}
  async def _worker(page, accID: str):
    picked = perAccMap.get(accID) if perAccMap else req.selectedFriendNames
    return await zaloEngine.careFriendsList(
      page=page,
      messageTemplate=req.message,
      imagePaths=imagePaths,
      keywordFilter=req.keywordFilter or "",
      exactNameMatch=bool(req.exactNameMatch),
      zaloTagFilter=req.zaloTagFilter or "",
      selectedFriendNames=picked or None,
      sendMode=req.sendMode or "direct",
      maxCount=req.maxCount,
      delayMin=req.delayMin,
      delayMax=req.delayMax,
      accountID=accID,
    )
  _startCareBatch("care", targetIDs, concurrency, bool(req.isHeadless), _worker)
  return {
    "status": "success",
    "message": f"Đã Bắt Đầu Chăm Sóc Bạn Bè Cho {len(targetIDs)} Tài Khoản ({concurrency} Luồng Song Song)",
    "jobs": _allCareJobsPayload(),
  }
@router.post("/api/tools/birthdayWishes")
async def birthdayWishesAPI(req: BirthdayWishesReq):
  from client.API.localServer import requireValidLicense
  requireValidLicense()
  targetIDs, concurrency = _resolveCareAccountsAndConcurrency(req.accountID, req.accountIDs, req.threads)
  async def _worker(page, accID: str):
    return await zaloEngine.sendBirthdayWishes(
      page=page,
      wishTemplate=req.wishTemplate,
      maxCount=req.maxCount,
      delaySec=req.delaySec,
      accountID=accID,
    )
  _startCareBatch("bday", targetIDs, concurrency, bool(req.isHeadless), _worker)
  return {
    "status": "success",
    "message": f"Đã Bắt Đầu Chúc Mừng Sinh Nhật Cho {len(targetIDs)} Tài Khoản ({concurrency} Luồng Song Song)",
    "jobs": _allCareJobsPayload(),
  }