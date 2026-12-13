from client.modules.groupManagement.messageJobs import GroupMessageImage, maxTotalBytes
from client.modules.groupManagement.scrapeRoutes import groupFriendJobs
from client.automation.browserManager import AccountLoggedOutError, browserManager
from client.automation.zaloEngine import zaloEngine
from client.core.database import getLocalDB
from fastapi import APIRouter, HTTPException
from typing import Dict, List, Literal, Optional, Union
from pydantic import BaseModel
import asyncio
import uuid
router = APIRouter(tags=["Group Actions"])
GroupImageItem = GroupMessageImage
_groupBatchLabels: Dict[str, str] = {
  "invite": "Kéo / Mời Bạn Bè Vào Nhóm",
  "join": "Tham Gia Nhóm Qua Link",
  "forward": "Chuyển Tiếp Tin Nhắn Vào Nhóm",
}
_groupBatchJobs: Dict[str, dict] = {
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
  for key in ("invite", "join", "forward")
}
def _serializeGroupBatch(toolKey: str) -> dict:
  j = _groupBatchJobs[toolKey]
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
def _allGroupBatchPayload() -> dict:
  return {k: _serializeGroupBatch(k) for k in ("invite", "join", "forward")}
def _resolveGroupBatchAccounts(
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
  notLogged: List[str] = []
  for accountID in cleanIDs:
    r = rowMap.get(accountID)
    if r and (r["status"] or "") == "loggedIn":
      validIDs.append(accountID)
    else:
      label = ((r["name"] or r["phone"]) if r else accountID[:8]) or accountID[:8]
      notLogged.append(str(label).strip())
  if not validIDs:
    raise HTTPException(
      status_code=400,
      detail=f"Tài Khoản [{', '.join(notLogged)}] Chưa Đăng Nhập — Không Thể Chạy Tác Vụ!",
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
def _startGroupBatch(
  toolKey: str,
  targetIDs: List[str],
  concurrency: int,
  isHeadless: bool,
  workerFn,
):
  from client.API.localServer import requireValidLicense
  requireValidLicense()
  if zaloEngine.is_running:
    raise HTTPException(409, "Đang Có Chiến Dịch Chạy. Hãy Dừng Chiến Dịch Trước Khi Thao Tác Nhóm")
  job = _groupBatchJobs[toolKey]
  label = _groupBatchLabels[toolKey]
  if job["running"]:
    raise HTTPException(409, f"Luồng '{label}' Đang Chạy, Vui Lòng Đợi Xong Hoặc Bấm Dừng Trước Khi Chạy Lại!")
  overlap = [accountID for accountID in targetIDs if accountID in groupFriendJobs.busy]
  if overlap:
    raise HTTPException(409, f"Có {len(overlap)} Tài Khoản Đang Thực Hiện Tác Vụ Nhóm Khác. Vui Lòng Đợi Hoặc Bỏ Chọn!")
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
  for accountID in targetIDs:
    groupFriendJobs.busy.add(accountID)
  modeTxt = "Chạy Ẩn (Headless)" if isHeadless else "Hiện Chrome"
  async def _batchRunner():
    sem = asyncio.Semaphore(concurrency)
    try:
      await zaloEngine.log(
        "info",
        f"Bắt Đầu Đợt '{label}' Cho {len(targetIDs)} Tài Khoản ({concurrency} Luồng Song Song • {modeTxt})...",
      )
      async def _runOne(accID: str, idx: int):
        if stopEvent.is_set():
          job["skipped"] += 1
          groupFriendJobs.busy.discard(accID)
          return
        async with sem:
          if stopEvent.is_set():
            job["skipped"] += 1
            groupFriendJobs.busy.discard(accID)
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
            page = await groupFriendJobs.page(accID, isHeadless)
            launched = True
            if stopEvent.is_set():
              job["skipped"] += 1
              return
            result = await workerFn(page, accID)
            if toolKey == "invite" and isinstance(result, dict) and result.get("status") == "stopped":
              job["skipped"] += 1
            else:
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
            groupFriendJobs.busy.discard(accID)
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
      await asyncio.gather(*tasks, return_exceptions=True)
      if stopEvent.is_set():
        await zaloEngine.log(
          "warning",
          f"Đã Dừng Đợt '{label}': Hoàn Tất {job['completed']}/{job['total']}, Lỗi {job['failed']}, Bỏ Qua {job['skipped']} Tài Khoản.",
        )
      else:
        await zaloEngine.log(
          "warning" if job["failed"] else "success",
          f"Hoàn Tất Đợt '{label}': Xử Lý Thành Công {job['completed']}/{job['total']} Tài Khoản (Lỗi/Logout: {job['failed']}).",
        )
    finally:
      for accountID in targetIDs:
        groupFriendJobs.busy.discard(accountID)
      job["running"] = False
      job["stopping"] = False
      job["stopEvent"] = None
      job["task"] = None
      job["active"] = 0
  task = asyncio.create_task(_batchRunner())
  job["task"] = task
  return task
class GroupBatchStopRequest(BaseModel):
  tool: Literal["invite", "join", "forward"]
@router.get("/api/tools/groupBatch/status")
async def getGroupBatchStatus():
  return {"status": "success", "jobs": _allGroupBatchPayload()}
@router.post("/api/tools/groupBatch/stop")
async def stopGroupBatch(req: GroupBatchStopRequest):
  job = _groupBatchJobs[req.tool]
  if not job["running"]:
    return {"status": "success", "message": "Tác Vụ Đã Dừng.", "jobs": _allGroupBatchPayload()}
  job["stopping"] = True
  ev = job.get("stopEvent")
  if ev is not None:
    ev.set()
  return {
    "status": "success",
    "message": f"Đã Yêu Cầu Dừng Mềm '{_groupBatchLabels[req.tool]}' — Đang Hủy Hàng Đợi...",
    "jobs": _allGroupBatchPayload(),
  }
class InviteFriendTarget(BaseModel):
  UID: str
  name: str
class GroupInviteRequest(BaseModel):
  accountID: Optional[str] = None
  accountIDs: Optional[List[str]] = None
  groupName: Optional[str] = ""
  accountGroups: Optional[Dict[str, Union[str, List[str]]]] = None
  friendsData: Optional[str] = ""
  accountFriends: Optional[Dict[str, List[Union[str, InviteFriendTarget]]]] = None
  maxCount: int = 20
  threads: Union[int, str] = 3
  isHeadless: bool = False
@router.post("/api/tools/inviteToGroup")
async def toolInviteToGroup(req: GroupInviteRequest):
  friendKeywords = [line.strip() for line in (req.friendsData or "").split("\n") if line.strip()]
  targetIDs, concurrency = _resolveGroupBatchAccounts(req.accountID, req.accountIDs, req.threads)
  accGroupsMap = req.accountGroups or {}
  for targets in (req.accountFriends or {}).values():
    if any(isinstance(item, InviteFriendTarget) and (not item.UID.strip() or not item.name.strip()) for item in targets):
      raise HTTPException(400, "Bạn Bè Được Chọn Phải Có UID Và Tên")
    if any(isinstance(item, InviteFriendTarget) for item in targets) and any(isinstance(item, str) for item in targets):
      raise HTTPException(400, "Không Thể Trộn UID Và Tên Trong Danh Sách Bạn Bè")
  async def _worker(page, accID: str):
    selected = accGroupsMap.get(accID)
    if selected is None:
      selected = req.groupName or ""
    names = selected if isinstance(selected, list) else [selected]
    names = list(dict.fromkeys(name.strip() for name in names if name.strip())) or [""]
    failures = []
    for name in names:
      if _groupBatchJobs["invite"]["stopEvent"].is_set():
        if failures:
          raise RuntimeError(f"Không Hoàn Tất {len(failures)} Nhóm Trước Khi Dừng: {', '.join(failures)}")
        return {"status": "stopped"}
      accountNames = (req.accountFriends or {}).get(accID)
      UIDTargets = [{"UID": item.UID, "name": item.name} for item in (accountNames or []) if isinstance(item, InviteFriendTarget)]
      result = await zaloEngine.inviteFriendsToGroup(
        page=page,
        groupName=name,
        friendKeywords=friendKeywords,
        UIDTargets=UIDTargets,
        exactNames=bool(accountNames),
        maxCount=req.maxCount,
        accountID=accID,
      )
      if result.get("status") != "success":
        failures.append(f"{name or 'Nhóm Đang Mở'} ({result.get('status', 'unknown')})")
    if failures:
      raise RuntimeError(f"Không Hoàn Tất {len(failures)} Nhóm: {', '.join(failures)}")
  _startGroupBatch("invite", targetIDs, concurrency, bool(req.isHeadless), _worker)
  return {
    "status": "success",
    "message": f"Đã Bắt Đầu Mời Bạn Bè Cho {len(targetIDs)} Tài Khoản ({concurrency} Luồng Song Song)",
    "jobs": _allGroupBatchPayload(),
  }
class GroupSendAccountItem(BaseModel):
  accountID: str
  groupNames: List[str]
class GroupSendRequest(BaseModel):
  accountID: Optional[str] = None
  accountGroups: Optional[List[GroupSendAccountItem]] = None
  groupName: Optional[str] = ""
  groupNames: Optional[List[str]] = None
  message: str = ""
  sendMode: Optional[str] = "direct"
  delayMin: int = 15
  delayMax: int = 35
  threads: Union[int, str] = 3
  isHeadless: bool = False
  headless: Optional[bool] = None
  images: Optional[List[GroupImageItem]] = None
@router.post("/api/tools/sendGroup")
async def toolSendGroup(req: GroupSendRequest):
  from client.modules.groupManagement.scrapeRoutes import checkGroupAccount, groupFriendJobs
  from client.modules.groupManagement.messageJobs import GroupMessageStartRequest
  from client.modules.groupManagement.messageRoutes import groupMessageJobs
  if req.sendMode not in {None, "direct", "shareForward"}:
    raise HTTPException(400, "Chế Độ Gửi Ko Hợp Lệ")
  useHeadless = bool(req.headless) if req.headless is not None else bool(req.isHeadless)
  if req.sendMode != "shareForward":
    if not req.accountID:
      raise HTTPException(400, "Vui Lòng Chọn Tài Khoản Zalo")
    checkGroupAccount(req.accountID)
    groupsList = list(req.groupNames or []) or (req.groupName or "").splitlines()
    try:
      config = GroupMessageStartRequest(
        accountID=req.accountID, groupNames=groupsList, message=req.message,
        images=req.images or [], delayMin=req.delayMin, delayMax=req.delayMax,
        maxCount=100, headless=useHeadless,
      )
      if req.accountID in groupFriendJobs.busy:
        raise HTTPException(409, "Tài Khoản Đang Thực Hiện Tác Vụ Nhóm")
      job = groupMessageJobs.start(config)
      return {"status": "success", "message": "Đã Bắt Đầu Gửi Nhóm", "jobID": job["id"], "job": job}
    except ValueError as exc:
      raise HTTPException(400, str(exc))
  perAccGroups: Dict[str, List[str]] = {}
  if req.accountGroups:
    for item in req.accountGroups:
      accountID = (item.accountID or "").strip()
      cleaned = list(dict.fromkeys(g.strip() for g in (item.groupNames or []) if g.strip()))
      if accountID and cleaned:
        perAccGroups[accountID] = cleaned
  elif req.accountID:
    cleaned = list(dict.fromkeys(g.strip() for g in (list(req.groupNames or []) or (req.groupName or "").splitlines()) if g.strip()))
    if cleaned:
      perAccGroups[req.accountID.strip()] = cleaned
  if not perAccGroups:
    raise HTTPException(400, "Chọn Ít Nhất 1 Tài Khoản & 1 Nhóm Mục Tiêu")
  if not (req.message or "").strip() and not (req.images or []):
    raise HTTPException(400, "Nhập Nội Dung Tin Nhắn Hoặc Chọn Ít Nhất 1 Ảnh")
  try:
    payloads = [image.payload() for image in (req.images or [])]
    if sum(len(image['buffer']) for image in payloads) > maxTotalBytes:
      raise ValueError("Tổng Dung Lượng Ảnh Tối Đa 25 MB Mỗi Lượt Gửi")
  except ValueError as exc:
    raise HTTPException(400, str(exc))
  imagePaths = []
  if req.images:
    from client.API.localServer import _saveCampaignImages
    savedJson = _saveCampaignImages("group" + str(uuid.uuid4())[:8], req.images)
    if savedJson:
      import json
      try:
        imagePaths = json.loads(savedJson)
      except Exception:
        imagePaths = [savedJson]
  if len(imagePaths) != len(req.images or []):
    raise HTTPException(400, "Ko Lưu Được Đủ Ảnh Đính Kèm. Chưa Bắt Đầu Chuyển Tiếp")
  targetIDs, concurrency = _resolveGroupBatchAccounts(None, list(perAccGroups.keys()), req.threads)
  async def _forwardWorker(page, accID: str):
    return await zaloEngine.sendMessageToGroupsBulk(
      page=page,
      groupNames=perAccGroups.get(accID, []),
      messageTemplate=req.message,
      imagePaths=imagePaths,
      sendMode="shareForward",
      delayMin=req.delayMin,
      delayMax=req.delayMax,
      accountID=accID,
    )
  _startGroupBatch("forward", targetIDs, concurrency, useHeadless, _forwardWorker)
  return {
    "status": "success",
    "message": f"Đã Bắt Đầu Chuyển Tiếp Cho {len(targetIDs)} Tài Khoản ({concurrency} Luồng Song Song)",
    "jobs": _allGroupBatchPayload(),
  }
class JoinGroupsLinksReq(BaseModel):
  accountID: Optional[str] = None
  accountIDs: Optional[List[str]] = None
  linksText: str
  joinNote: Optional[str] = ""
  delayMin: int = 15
  delayMax: int = 30
  threads: Union[int, str] = 3
  isHeadless: bool = False
@router.post("/api/tools/joinGroupsLinks")
async def joinGroupsByLinksAPI(req: JoinGroupsLinksReq):
  links = [l.strip() for l in (req.linksText or "").splitlines() if l.strip()]
  if not links:
    raise HTTPException(status_code=400, detail="Vui Lòng Nhập Ít Nhất 1 Đường Link Nhóm Zalo (https://zalo.me/g/...)")
  targetIDs, concurrency = _resolveGroupBatchAccounts(req.accountID, req.accountIDs, req.threads)
  async def _worker(page, accID: str):
    return await zaloEngine.joinGroupsByLinks(
      page=page,
      groupLinks=links,
      joinNote=req.joinNote or "",
      delayMin=req.delayMin,
      delayMax=req.delayMax,
      accountID=accID,
    )
  _startGroupBatch("join", targetIDs, concurrency, bool(req.isHeadless), _worker)
  return {
    "status": "success",
    "message": f"Đã Bắt Đầu Tham Gia {len(links)} Nhóm Cho {len(targetIDs)} Tài Khoản ({concurrency} Luồng Song Song)",
    "jobs": _allGroupBatchPayload(),
  }