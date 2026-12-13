from client.modules.groupManagement.friendJobs import GroupFriendJobs
from client.automation.browserManager import AccountLoggedOutError, browserManager
from pydantic import BaseModel, Field, model_validator
from client.automation.zaloEngine import zaloEngine
from client.core.database import getLocalDB
from fastapi import APIRouter, HTTPException
from typing import Literal, Optional
from contextlib import closing
import asyncio
import datetime
import hashlib
import re
router = APIRouter(tags=["Group Scrape"])
groupFriendJobs = GroupFriendJobs(zaloEngine, browserManager)
groupActionTasks = set()
def checkGroupAccount(accountID, *, requireLoggedIn: bool = True):
  from client.API.localServer import requireValidLicense
  requireValidLicense()
  with closing(getLocalDB()) as conn:
    row = conn.execute("SELECT id, name, phone, status FROM accounts WHERE id=?", (accountID,)).fetchone()
  if not row:
    raise HTTPException(404, "Ko Tìm Thấy Tài Khoản Zalo")
  if requireLoggedIn and (row["status"] or "") != "loggedIn":
    label = (row["name"] or row["phone"] or accountID[:8]).strip()
    raise HTTPException(400, f"Tài Khoản '{label}' Chưa Đăng Nhập — Không Thể Chạy Tác Vụ!")
  if zaloEngine.is_running:
    raise HTTPException(409, "Đang Có Chiến Dịch Chạy. Hãy Dừng Chiến Dịch Trước Khi Thao Tác Nhóm")
def startGroupAction(accountID, action, *, headless=False):
  checkGroupAccount(accountID)
  if accountID in groupFriendJobs.busy:
    raise HTTPException(409, "Tài Khoản Đang Thực Hiện Tác Vụ Nhóm. Hãy Dừng Hoặc Chờ Hoàn Tất")
  accounts = groupFriendJobs
  accounts.busy.add(accountID)
  async def run():
    launched = False
    loggedOut = False
    try:
      page = await accounts.page(accountID, headless)
      launched = True
      return await action(page)
    except asyncio.CancelledError:
      raise
    except AccountLoggedOutError as exc:
      loggedOut = True
      launched = False
      await accounts.engine.log('warning', f'Đã Dừng Tác Vụ Nhóm Do Tài Khoản Bị Đăng Xuất: {exc}', accountID=accountID)
    except Exception as exc:
      await accounts.engine.log('error', f'Lỗi Tác Vụ Nhóm: {exc}', accountID=accountID)
    finally:
      if launched and not loggedOut:
        try:
          await browserManager.closeAccount(accountID)
        except Exception:
          pass
  def finished(task):
    accounts.busy.discard(accountID)
    groupActionTasks.discard(task)
    if not task.cancelled():
      task.exception()
  try:
    task = asyncio.create_task(run())
  except Exception:
    accounts.busy.discard(accountID)
    raise
  groupActionTasks.add(task)
  task.add_done_callback(finished)
  return task
class MultiGroupScanRequest(BaseModel):
  accountID: str = Field(min_length=1)
  groupNames: list[str] = Field(min_length=1, max_length=100)
  scanMode: Literal["auto", "sidebarOnly", "hiddenDeep"] = "sidebarOnly"
  headless: bool = True
  @model_validator(mode="after")
  def cleanGroups(self):
    self.groupNames = list(dict.fromkeys(g.strip() for g in self.groupNames if g.strip()))
    if not self.groupNames:
      raise ValueError("Nhập Hoặc Chọn Ít Nhất 1 Nhóm Zalo")
    if any(len(g) > 250 for g in self.groupNames):
      raise ValueError("Tên Nhóm Ko Được Vượt 250 Ký Tự")
    return self
class GroupFriendStartRequest(BaseModel):
  accountID: str = Field(min_length=1)
  scanID: str = Field(min_length=1)
  memberKeys: list[str] = Field(min_length=1, max_length=10000)
  message: str = Field(default="", max_length=150)
  maxCount: int = Field(default=15, ge=1, le=1000)
  hourlyLimit: int = Field(default=20, ge=1, le=1000)
  dailyLimit: int = Field(default=40, ge=1, le=5000)
  delayMin: int = Field(default=8, ge=3, le=86400)
  delayMax: int = Field(default=15, ge=3, le=86400)
  headless: bool = True
  @model_validator(mode="after")
  def validDelays(self):
    if self.delayMax < self.delayMin:
      raise ValueError("Thời Gian Nghỉ Tối Đa Phải Lớn Hơn Hoặc Bằng Tối Thiểu")
    return self
@router.post("/api/tools/groupFriends/scan")
async def scanFriendGroups(req: MultiGroupScanRequest):
  checkGroupAccount(req.accountID)
  try:
    return await groupFriendJobs.scan(req.accountID, req.groupNames, req.scanMode, req.headless)
  except ValueError as exc:
    raise HTTPException(409 if req.accountID in groupFriendJobs.busy else 400, str(exc))
  except Exception as exc:
    raise HTTPException(400, f"Ko Thể Quét Nhóm: {exc}")
@router.post("/api/tools/groupFriends/start")
async def startGroupFriends(req: GroupFriendStartRequest):
  checkGroupAccount(req.accountID)
  try:
    return groupFriendJobs.start(req)
  except ValueError as exc:
    raise HTTPException(409 if req.accountID in groupFriendJobs.busy else 400, str(exc))
@router.get("/api/tools/groupFriends/jobs/{jobID}")
async def getGroupFriendJob(jobID: str):
  from client.API.localServer import requireValidLicense
  requireValidLicense()
  job = groupFriendJobs.jobs.get(jobID)
  if not job:
    raise HTTPException(404, "Tiến Trình Ko Còn Tồn Tại. Hãy Quét Lại Nếu Đã Khởi Động Lại Ứng Dụng")
  return groupFriendJobs.public(job)
@router.post("/api/tools/groupFriends/jobs/{jobID}/stop")
async def stopGroupFriendJob(jobID: str):
  if jobID not in groupFriendJobs.jobs:
    raise HTTPException(404, "Ko Tìm Thấy Tiến Trình")
  return groupFriendJobs.stop(jobID)
@router.get("/api/tools/groupFriends/quota/{accountID}")
def getGroupFriendQuota(accountID: str):
  checkGroupAccount(accountID, requireLoggedIn=False)
  return groupFriendJobs.quota(accountID)
class GroupScrapeRequest(BaseModel):
  accountID: str
  groupName: Optional[str] = None
  scanMode: Optional[str] = "auto"
  headless: Optional[bool] = True
@router.post("/api/tools/scrapeGroup")
async def toolScrapeGroup(req: GroupScrapeRequest):
  checkGroupAccount(req.accountID)
  if req.accountID in groupFriendJobs.busy:
    raise HTTPException(409, "Tài Khoản Đang Thực Hiện Tác Vụ Nhóm")
  launched = False
  loggedOut = False
  try:
    async with groupFriendJobs.reserve(req.accountID):
      page = await groupFriendJobs.page(req.accountID, bool(req.headless))
      launched = True
      members = await zaloEngine.scrapeGroupMembers(
        page, groupName=req.groupName, accountID=req.accountID, scanMode=req.scanMode or "auto")
  except AccountLoggedOutError as exc:
    loggedOut = True
    launched = False
    raise HTTPException(400, str(exc))
  finally:
    if launched and not loggedOut:
      try:
        await browserManager.closeAccount(req.accountID)
      except Exception:
        pass
  return {"status": "success", "members": members, "count": len(members)}
class GroupCareMembersRequest(BaseModel):
  accountID: str
  groupName: Optional[str] = None
  message: str = ""
  maxCount: int = 15
  delayMin: int = 15
  delayMax: int = 30
  autoAddFriend: bool = True
  sendMessage: bool = False
@router.post("/api/tools/careGroupMembers")
async def toolCareGroupMembers(req: GroupCareMembersRequest):
  async def care(page):
    return await zaloEngine.careGroupMembers(
      page=page,
      groupName=req.groupName,
      messageTemplate=req.message,
      maxCount=req.maxCount,
      delayMin=req.delayMin,
      delayMax=req.delayMax,
      autoAddFriend=req.autoAddFriend,
      sendMessage=req.sendMessage,
      accountID=req.accountID
    )
  startGroupAction(req.accountID, care)
  return {"status": "success", "message": "Đã Bắt Đầu Tiến Trình Kết Bạn / Nhắn Tin Thành Viên Nhóm"}
class GroupListRequest(BaseModel):
  accountID: str
  refresh: bool = False
def _syncScannedGroupsToDB(accountID: str, groupItems: list):
  now = datetime.datetime.now().isoformat()
  try:
    with closing(getLocalDB()) as conn:
      c = conn.cursor()
      c.execute(
        "SELECT groupID, name FROM accountGroups WHERE accountID = ?",
        (accountID,),
      )
      existingByName = {}
      allExistingIDs = set()
      for row in c.fetchall():
        groupID = row[0]
        allExistingIDs.add(groupID)
        gname = (row[1] or "").strip().lower()
        if gname and gname not in existingByName:
          existingByName[gname] = groupID
      activeGroupIDs = set()
      for g in groupItems:
        name = (g.get("name") or "").strip()
        if not name:
          continue
        key = name.lower()
        avatar = (g.get("avatar") or "").strip()
        membersRaw = str(g.get("members") or "")
        mNum = re.search(r"(\d+)", membersRaw)
        totalMember = int(mNum.group(1)) if mNum else 0
        if key in existingByName:
          groupID = existingByName[key]
          c.execute(
            "UPDATE accountGroups SET name = ?, avatar = CASE WHEN ? != '' THEN ? ELSE avatar END, totalMember = CASE WHEN ? > 0 THEN ? ELSE totalMember END, updatedAt = ? WHERE accountID = ? AND groupID = ?",
            (name, avatar, avatar, totalMember, totalMember, now, accountID, groupID),
          )
        else:
          groupID = f"dom:{hashlib.md5(key.encode('utf-8')).hexdigest()[:16]}"
          c.execute(
            "INSERT INTO accountGroups (accountID, groupID, name, avatar, totalMember, creatorID, updatedAt) VALUES (?, ?, ?, ?, ?, '', ?)",
            (accountID, groupID, name, avatar, totalMember, now),
          )
          existingByName[key] = groupID
        activeGroupIDs.add(groupID)
      staleIDs = allExistingIDs - activeGroupIDs
      if staleIDs:
        placeholders = ",".join("?" for _ in staleIDs)
        c.execute(
          f"DELETE FROM account_groups WHERE account_id = ? AND group_id IN ({placeholders})",
          (accountID, *staleIDs),
        )
      c.execute(
        "UPDATE accounts SET groupsCount = (SELECT COUNT(*) FROM accountGroups WHERE accountID = ?) WHERE id = ?",
        (accountID, accountID),
      )
      conn.commit()
  except Exception:
    pass
@router.post("/api/tools/listGroups")
async def toolListGroups(req: GroupListRequest):
  checkGroupAccount(req.accountID)
  if req.accountID in groupFriendJobs.busy:
    raise HTTPException(409, "Tài Khoản Đang Quét Hoặc Kết Bạn Nhóm")
  wasOpen = False
  launched = False
  loggedOut = False
  try:
    async with groupFriendJobs.reserve(req.accountID):
      existing = browserManager.pages.get(req.accountID)
      wasOpen = bool(existing and not existing.is_closed())
      page = await groupFriendJobs.page(req.accountID, headless=True)
      launched = True
      if req.refresh and wasOpen:
        await page.reload(wait_until="domcontentloaded", timeout=45000)
        await browserManager.ensurePageLoggedIn(page, req.accountID)
        if not await zaloEngine._waitForZaloReady(page, accountID=req.accountID):
          await browserManager.handleAccountLoggedOut(req.accountID, closeBrowser=True)
          loggedOut = True
          raise ValueError("Tài Khoản Chưa Đăng Nhập Zalo Web Hoặc Giao Diện Chưa Sẵn Sàng. Mở / Quét QR Rồi Thử Lại")
      groupItems = await zaloEngine.listJoinedGroupsDetailed(page, accountID=req.accountID)
      groups = [g["name"] for g in groupItems]
      _syncScannedGroupsToDB(req.accountID, groupItems)
  except AccountLoggedOutError as exc:
    loggedOut = True
    launched = False
    raise HTTPException(400, str(exc))
  except ValueError as exc:
    raise HTTPException(400, str(exc))
  finally:
    if launched and not wasOpen and not loggedOut:
      try:
        await browserManager.closeAccount(req.accountID)
      except Exception:
        pass
  return {"status": "success", "groups": groups, "groupItems": groupItems, "count": len(groups)}