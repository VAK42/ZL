from client.automation.browserManager import AccountLoggedOutError, browserManager
from typing import Dict, List, Literal, Optional, Union
from client.automation.zaloEngine import zaloEngine
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
import asyncio
router = APIRouter(tags=["Friends Growth"])
_toolLabels: Dict[str, str] = {
  "cancel": "Thu Hồi Lời Mời Đã Gửi",
  "suggest": "Kết Bạn Theo Gợi Ý Zalo",
}
def _emptyProgress() -> dict:
  return {
    "accounts": [],
    "totalAccounts": 0,
    "completedAccounts": 0,
    "failedAccounts": 0,
    "totalProcessed": 0,
    "finishedStatus": "",
  }
_growthJobs: Dict[str, dict] = {
  "cancel": {
    "running": False,
    "stopping": False,
    "stopEvent": None,
    "task": None,
    "accountIDs": [],
    "progress": _emptyProgress(),
  },
  "suggest": {
    "running": False,
    "stopping": False,
    "stopEvent": None,
    "task": None,
    "accountIDs": [],
    "progress": _emptyProgress(),
  },
}
class FriendGrowthRequest(BaseModel):
  accountID: Optional[str] = None
  accountIDs: Optional[List[str]] = None
  maxCount: int = Field(default=20, ge=1)
  delaySec: int = Field(default=3, ge=1)
  welcomeMessage: Optional[str] = ""
  threads: Union[int, str] = 1
  isHeadless: bool = False
  autoCloseBrowser: bool = True
class FriendGrowthStopRequest(BaseModel):
  tool: Literal["cancel", "suggest"]
def _serializeJobState(toolKey: str) -> dict:
  job = _growthJobs[toolKey]
  prog = job.get("progress") or _emptyProgress()
  return {
    "running": bool(job["running"]),
    "stopping": bool(job["stopping"]),
    "accountIDs": list(job["accountIDs"]),
    "progress": {
      "accounts": [dict(a) for a in prog.get("accounts", [])],
      "totalAccounts": int(prog.get("totalAccounts", 0)),
      "completedAccounts": int(prog.get("completedAccounts", 0)),
      "failedAccounts": int(prog.get("failedAccounts", 0)),
      "totalProcessed": int(prog.get("totalProcessed", 0)),
      "finishedStatus": str(prog.get("finishedStatus", "")),
    },
  }
def _acquireGrowthJob(toolKey: str, targetIDs: List[str], maxCount: int = 20) -> asyncio.Event:
  job = _growthJobs[toolKey]
  if job["running"]:
    raise HTTPException(
      status_code=409,
      detail=f"Luồng '{_toolLabels[toolKey]}' Đang Chạy, Vui Lòng Đợi Xong Hoặc Bấm Dừng Trước Khi Chạy Lại",
    )
  otherKey = "suggest" if toolKey == "cancel" else "cancel"
  otherJob = _growthJobs[otherKey]
  if otherJob["running"]:
    overlap = set(targetIDs) & set(otherJob["accountIDs"])
    if overlap:
      raise HTTPException(
        status_code=409,
        detail=(
          f"Có {len(overlap)} Tài Khoản Zalo Đang Chạy Trong Luồng '{_toolLabels[otherKey]}'. "
          "Vui Lòng Bỏ Chọn Tài Khoản Đang Chạy Hoặc Dừng Luồng Kia Trước."
        ),
      )
  stopEvent = asyncio.Event()
  job["running"] = True
  job["stopping"] = False
  job["stopEvent"] = stopEvent
  job["accountIDs"] = list(targetIDs)
  job["progress"] = {
    "accounts": [
      {
        "accountID": accountID,
        "status": "queued",
        "processed": 0,
        "maxCount": maxCount,
        "lastMessage": "Đang Chờ Lượt Chạy...",
      }
      for accountID in targetIDs
    ],
    "totalAccounts": len(targetIDs),
    "completedAccounts": 0,
    "failedAccounts": 0,
    "totalProcessed": 0,
    "finishedStatus": "",
  }
  return stopEvent
def _releaseGrowthJob(toolKey: str):
  job = _growthJobs[toolKey]
  job["running"] = False
  job["stopping"] = False
  job["stopEvent"] = None
  job["task"] = None
  job["accountIDs"] = []
def _resolveAccountsAndConcurrency(req: FriendGrowthRequest) -> tuple[List[str], int]:
  rawIDs: List[str] = []
  if req.accountIDs:
    rawIDs.extend(req.accountIDs)
  if req.accountID:
    rawIDs.append(req.accountID)
  seen = set()
  targetIDs: List[str] = []
  for accountID in rawIDs:
    clean = (accountID or "").strip()
    if clean and clean not in seen:
      seen.add(clean)
      targetIDs.append(clean)
  if not targetIDs:
    raise HTTPException(status_code=400, detail="Vui Lòng Chọn Ít Nhất 1 Tài Khoản Zalo")
  tVal = req.threads
  if isinstance(tVal, str):
    tStr = tVal.strip().lower()
    if tStr in ("all", "auto", "byAccounts", "0", ""):
      concurrency = len(targetIDs)
    else:
      try:
        parsed = int(tStr)
        if parsed <= 0:
          concurrency = len(targetIDs)
        else:
          if parsed > len(targetIDs):
            raise HTTPException(
              status_code=400,
              detail=f"Số Luồng Chạy ({parsed}) Ko Được Lớn Hơn Số Tài Khoản Đã Chọn ({len(targetIDs)})"
            )
          concurrency = parsed
      except ValueError:
        concurrency = 1
  else:
    parsedInt = int(tVal)
    if parsedInt <= 0:
      concurrency = len(targetIDs)
    else:
      if parsedInt > len(targetIDs):
        raise HTTPException(
          status_code=400,
          detail=f"Số Luồng Chạy ({parsedInt}) Ko Được Lớn Hơn Số Tài Khoản Đã Chọn ({len(targetIDs)})"
        )
      concurrency = parsedInt
  return targetIDs, max(1, concurrency)
async def _runBatchGrowth(
  toolKey: str,
  actionLabel: str,
  accountIDs: List[str],
  concurrency: int,
  isHeadless: bool,
  workerFn,
  stopEvent: asyncio.Event,
  autoCloseBrowser: bool = True,
):
  effectiveAutoClose = True if isHeadless else bool(autoCloseBrowser)
  modeTxt = "Chạy Ẩn (Headless)" if isHeadless else "Hiện Chrome"
  closeTxt = "Tự Đóng Chrome" if effectiveAutoClose else "Giữ Chrome Mở"
  completedOk = 0
  failedCount = 0
  totalProcessed = 0
  progress = _growthJobs[toolKey]["progress"]
  accMap = {item["accountID"]: item for item in progress["accounts"]}
  def syncProgressTotals():
    progress["completedAccounts"] = completedOk
    progress["failedAccounts"] = failedCount
    progress["totalProcessed"] = sum(int(item.get("processed", 0)) for item in progress["accounts"])
  try:
    await zaloEngine.log(
      "info",
      f"Bắt Đầu Đợt Chạy '{actionLabel}' Cho {len(accountIDs)} Tài Khoản ({concurrency} Luồng Song Song • {modeTxt} • {closeTxt})..."
    )
    sem = asyncio.Semaphore(concurrency)
    async def runOne(accID: str, idx: int):
      nonlocal completedOk, failedCount, totalProcessed
      accItem = accMap.get(accID)
      if stopEvent.is_set():
        if accItem is not None:
          accItem["status"] = "skipped"
          accItem["lastMessage"] = "Đã Bỏ Qua Do Dừng Luồng"
        return
      async with sem:
        if stopEvent.is_set():
          if accItem is not None:
            accItem["status"] = "skipped"
            accItem["lastMessage"] = "Đã Bỏ Qua Do Dừng Luồng"
          return
        launched = False
        try:
          if accItem is not None:
            accItem["status"] = "running"
            accItem["lastMessage"] = "Đang Khởi Chạy Trình Duyệt..."
          await zaloEngine.log(
            "info",
            f"[Luồng {idx}/{len(accountIDs)}] Khởi Chạy '{actionLabel}'...",
            accountID=accID,
          )
          page = await browserManager.launchAccount(accID, headless=isHeadless)
          launched = True
          await browserManager.ensurePageLoggedIn(page, accID)
          if stopEvent.is_set():
            if accItem is not None:
              accItem["status"] = "stopped"
              accItem["lastMessage"] = "Đã Dừng Trước Khi Xử Lý"
            return
          def onProgress(cnt: int, msg: str):
            if accItem is not None:
              accItem["processed"] = int(cnt or 0)
              if msg:
                accItem["lastMessage"] = msg
              syncProgressTotals()
          count = await workerFn(page, accID, stopEvent, onProgress)
          countInt = int(count or 0)
          totalProcessed += countInt
          completedOk += 1
          if accItem is not None:
            accItem["processed"] = countInt
            accItem["status"] = "stopped" if stopEvent.is_set() else "done"
            if stopEvent.is_set() and not accItem["lastMessage"].startswith("Đã Dừng"):
              accItem["lastMessage"] = f"Đã Dừng ({countInt}/{accItem['maxCount']})"
          syncProgressTotals()
        except AccountLoggedOutError as e:
          failedCount += 1
          launched = False
          if accItem is not None:
            accItem["status"] = "error"
            accItem["lastMessage"] = "Tài Khoản Đã Bị Đăng Xuất"
          syncProgressTotals()
          await zaloEngine.log(
            "warning",
            f"[Luồng {idx}/{len(accountIDs)}] Đã Dừng Riêng Tài Khoản Này Do Bị Đăng Xuất ({e})",
            accountID=accID,
          )
        except Exception as e:
          failedCount += 1
          if accItem is not None:
            accItem["status"] = "error"
            accItem["lastMessage"] = f"Lỗi: {e}"
          syncProgressTotals()
          await zaloEngine.log(
            "error",
            f"[Luồng {idx}/{len(accountIDs)}] Lỗi Khi Chạy '{actionLabel}': {e}",
            accountID=accID,
          )
        finally:
          if launched and effectiveAutoClose:
            try:
              await browserManager.closeAccount(accID)
              await zaloEngine.log(
                "info",
                f"[Luồng {idx}/{len(accountIDs)}] Đã Tự Động Đóng Chrome Giải Phóng RAM",
                accountID=accID,
              )
            except Exception:
              pass
    await asyncio.gather(*(runOne(accountID, i + 1) for i, accountID in enumerate(accountIDs)))
    for item in progress["accounts"]:
      if item["status"] == "queued":
        item["status"] = "skipped"
        item["lastMessage"] = "Đã Bỏ Qua Do Dừng Luồng"
    syncProgressTotals()
    progress["finishedStatus"] = "stopped" if stopEvent.is_set() else "completed"
    if stopEvent.is_set():
      await zaloEngine.log(
        "warning",
        f"Đã Dừng Đợt '{actionLabel}' Theo Yêu Cầu Người Dùng: {completedOk}/{len(accountIDs)} Tài Khoản Đã Xử Lý"
        + (f" ({failedCount} Tài Khoản Lỗi)" if failedCount else "")
        + f" • Tổng Xử Lý: {totalProcessed} Lời Mời"
      )
    else:
      summaryLevel = "success" if failedCount == 0 else "warning"
      await zaloEngine.log(
        summaryLevel,
        f"Hoàn Thành Đợt '{actionLabel}': {completedOk}/{len(accountIDs)} Tài Khoản Chạy Xong"
        + (f" ({failedCount} Tài Khoản Lỗi)" if failedCount else "")
        + f" • Tổng Xử Lý: {totalProcessed} Lời Mời"
      )
  finally:
    _releaseGrowthJob(toolKey)
@router.get("/api/tools/friendGrowth/status")
async def getFriendGrowthStatus():
  return {
    "status": "success",
    "jobs": {
      "cancel": _serializeJobState("cancel"),
      "suggest": _serializeJobState("suggest"),
    },
  }
@router.post("/api/tools/friendGrowth/stop")
async def stopFriendGrowth(req: FriendGrowthStopRequest):
  toolKey = req.tool
  job = _growthJobs[toolKey]
  label = _toolLabels[toolKey]
  if not job["running"]:
    return {
      "status": "success",
      "alreadyStopped": True,
      "message": f"Luồng '{label}' Hiện Ko Chạy",
      "jobs": {
        "cancel": _serializeJobState("cancel"),
        "suggest": _serializeJobState("suggest"),
      },
    }
  if not job["stopping"]:
    job["stopping"] = True
    stopEvent = job.get("stopEvent")
    if stopEvent is not None:
      stopEvent.set()
    await zaloEngine.log("warning", f"Đang Gửi Lệnh Dừng Luồng '{label}'...")
  return {
    "status": "success",
    "stopping": True,
    "message": f"Đang Dừng Luồng '{label}'...",
    "jobs": {
      "cancel": _serializeJobState("cancel"),
      "suggest": _serializeJobState("suggest"),
    },
  }
@router.post("/api/tools/friendGrowth/clear")
async def clearFriendGrowthProgress(req: FriendGrowthStopRequest):
  toolKey = req.tool
  job = _growthJobs[toolKey]
  if not job["running"]:
    job["progress"] = _emptyProgress()
  return {
    "status": "success",
    "jobs": {
      "cancel": _serializeJobState("cancel"),
      "suggest": _serializeJobState("suggest"),
    },
  }
@router.post("/api/tools/cancelRequests")
async def toolCancelRequests(req: FriendGrowthRequest):
  from client.API.localServer import requireValidLicense
  requireValidLicense()
  targetIDs, concurrency = _resolveAccountsAndConcurrency(req)
  stopEvent = _acquireGrowthJob("cancel", targetIDs, maxCount=req.maxCount)
  async def worker(page, accID, ev, onProgress):
    return await zaloEngine.cancelSentRequests(
      page,
      maxCount=req.maxCount,
      delaySec=req.delaySec,
      accountID=accID,
      stopEvent=ev,
      onProgress=onProgress,
    )
  task = asyncio.create_task(
    _runBatchGrowth(
      toolKey="cancel",
      actionLabel=_toolLabels["cancel"],
      accountIDs=targetIDs,
      concurrency=concurrency,
      isHeadless=req.isHeadless,
      workerFn=worker,
      stopEvent=stopEvent,
      autoCloseBrowser=req.autoCloseBrowser,
    )
  )
  _growthJobs["cancel"]["task"] = task
  return {
    "status": "success",
    "message": f"Đã Bắt Đầu Thu Hồi Lời Mời Cho {len(targetIDs)} Tài Khoản ({concurrency} Luồng Song Song)",
    "totalAccounts": len(targetIDs),
    "concurrency": concurrency,
    "jobs": {
      "cancel": _serializeJobState("cancel"),
      "suggest": _serializeJobState("suggest"),
    },
  }
@router.post("/api/tools/addSuggestedFriends")
async def toolAddSuggestedFriends(req: FriendGrowthRequest):
  from client.API.localServer import requireValidLicense
  requireValidLicense()
  targetIDs, concurrency = _resolveAccountsAndConcurrency(req)
  stopEvent = _acquireGrowthJob("suggest", targetIDs, maxCount=req.maxCount)
  async def worker(page, accID, ev, onProgress):
    return await zaloEngine.addSuggestedFriends(
      page,
      maxCount=req.maxCount,
      delaySec=req.delaySec,
      greetingTemplate=req.welcomeMessage or "",
      accountID=accID,
      stopEvent=ev,
      onProgress=onProgress,
    )
  task = asyncio.create_task(
    _runBatchGrowth(
      toolKey="suggest",
      actionLabel=_toolLabels["suggest"],
      accountIDs=targetIDs,
      concurrency=concurrency,
      isHeadless=req.isHeadless,
      workerFn=worker,
      stopEvent=stopEvent,
      autoCloseBrowser=req.autoCloseBrowser,
    )
  )
  _growthJobs["suggest"]["task"] = task
  return {
    "status": "success",
    "message": f"Đã Bắt Đầu Kết Bạn Gợi Ý Cho {len(targetIDs)} Tài Khoản ({concurrency} Luồng Song Song)",
    "totalAccounts": len(targetIDs),
    "concurrency": concurrency,
    "jobs": {
      "cancel": _serializeJobState("cancel"),
      "suggest": _serializeJobState("suggest"),
    },
  }