from client.modules.groupManagement.friendAutomation import sendMemberRequest, inspectMemberProfile
from client.modules.groupManagement.memberDOM import memberRows
from client.automation.browserManager import AccountLoggedOutError
from client.automation.spintax import personalizeText
from contextlib import asynccontextmanager, closing
from datetime import datetime, timedelta, timezone
from client.core.database import getLocalDB
from random import uniform
import asyncio
import hashlib
import time
import uuid
countedStatuses = ("sending", "sent", "unconfirmed")
activeStatuses = {"running", "stopping"}
def memberKey(groupName, member):
  UID = str(member.get("userID") or "").strip()
  identity = "uid:" + UID if UID else "name:" + groupName + "\0" + member["name"].strip()
  return hashlib.sha256(identity.encode("utf-8")).hexdigest()
class GroupFriendJobs:
  def __init__(self, engine, browsers, DBFactory=getLocalDB):
    self.engine = engine
    self.browsers = browsers
    self.DB = DBFactory
    self.busy = set()
    self.scans = {}
    self.jobs = {}
    self.tasks = {}
    self.stops = {}
  @asynccontextmanager
  async def reserve(self, accountID):
    if accountID in self.busy:
      raise ValueError("Tài Khoản Đang Thực Hiện Tác Vụ Nhóm. Hãy Dừng Hoặc Chờ Tiến Trình Hoàn Tất")
    self.busy.add(accountID)
    try:
      yield
    finally:
      self.busy.discard(accountID)
  async def page(self, accountID, headless):
    page = await self.browsers.launchAccount(accountID, headless=headless)
    if "chat.zalo.me" not in page.url:
      await page.goto("https://chat.zalo.me/", wait_until="domcontentloaded", timeout=45000)
    await self.browsers.ensurePageLoggedIn(page, accountID)
    if not await self.engine._waitForZaloReady(page, accountID=accountID):
      await self.browsers.handleAccountLoggedOut(accountID, closeBrowser=True)
      raise ValueError("Tài Khoản Chưa Đăng Nhập Zalo Web Hoặc Giao Diện Chưa Sẵn Sàng. Mở / Quét QR Rồi Thử Lại")
    return page
  async def scan(self, accountID, groups, scanMode, headless):
    async with self.reserve(accountID):
      launched = False
      loggedOut = False
      try:
        page = await self.page(accountID, headless)
        launched = True
        members, errors = [], []
        with closing(self.DB()) as conn:
          previous = {}
          for row in conn.execute(
            "SELECT id,memberKey FROM groupFriendRequests WHERE accountID=? AND status IN (?,?,?) ORDER BY attemptedAt DESC,id DESC",
            (accountID, *countedStatuses),
          ):
            previous.setdefault(row["memberKey"], row["id"])
        for idx, group in enumerate(groups):
          if idx > 0:
            await asyncio.sleep(1.2)
          await self.browsers.checkPageStillLoggedIn(page, accountID)
          try:
            batch = await self.engine.scrapeGroupMembers(
              page, groupName=group, accountID=accountID, scanMode=scanMode,
              strict=True, notifyComplete=False,
            )
            liveFriendIDs = set()
            try:
              liveFriendIDs = set(await page.evaluate("""async () => {
                try {
                  const uid = (JSON.parse(localStorage.getItem('sh_userIDs') || '[]')[0]) || localStorage.getItem('sh_z_recentuid') || '';
                  if (!uid) return [];
                  const db = await new Promise((ok, no) => { const r = indexedDB.open('zdb_' + uid); r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); });
                  const rows = await new Promise(ok => {
                    try { const q = db.transaction('friend', 'readonly').objectStore('friend').getAll(); q.onsuccess = () => ok(q.result || []); q.onerror = () => ok([]); }
                    catch (e) { ok([]); }
                  });
                  db.close();
                  return rows.filter(f => f && f.userId && (f.isFr === undefined || f.isFr == 1)).map(f => String(f.userId));
                } catch (e) { return []; }
              }""") or [])
            except Exception:
              liveFriendIDs = set()
            inspectedProfiles = 0
            inspectDeadline = time.monotonic() + 120.0
            for member in batch:
              member = {**member, "groupName": group, "key": memberKey(group, member)}
              historyID = previous.get(member["key"])
              shouldInspect = (
                not member.get("isSelf")
                and member.get("profilePath") != "chat"
                and (
                  bool(historyID)
                  or (
                    not member.get("profileResolved")
                    and inspectedProfiles < 60
                    and time.monotonic() < inspectDeadline
                  )
                )
              )
              if shouldInspect:
                try:
                  member.update(await inspectMemberProfile(page, member))
                  inspectedProfiles += 1
                except AccountLoggedOutError:
                  raise
                except Exception as exc:
                  member.update(profileResolved=False, friendState="unknown", resolutionDetail=str(exc))
                  errors.append({"groupName": group, "message": f"Ko Kiểm Tra Được Hồ Sơ '{member['name']}'; Giữ Trạng Thái Chống Trùng & Tiếp Tục Các Thành Viên Khác"})
              elif not member.get("isSelf") and not member.get("profileResolved"):
                UID = str(member.get("userID") or "").strip()
                if UID and UID in liveFriendIDs:
                  member.update(friendState="alreadyFriend", profileResolved=True)
              member["key"] = memberKey(group, member)
              historyID = previous.get(member["key"]) or historyID
              canRetry = bool(historyID and member.get("profileResolved") and member.get("friendState") == "canAdd")
              member["previouslyRequested"] = bool(historyID and not canRetry)
              member["canRetry"] = canRetry
              if canRetry:
                member["retryAfterHistoryID"] = historyID
              members.append(member)
            if not batch:
              reason = self.engine.getLastScrapeError(accountID, group) if hasattr(self.engine, "getLastScrapeError") else ""
              errors.append({"groupName": group, "message": reason or "Ko Đọc Được Thành Viên. Kiểm Tra Quyền Xem Danh Sách Hoặc Tên Nhóm."})
          except AccountLoggedOutError:
            raise
          except Exception as exc:
            errors.append({"groupName": group, "message": str(exc)})
        unique = {m["key"] + ":" + m["groupName"]: m for m in members}
        members = list(unique.values())
        scanID = str(uuid.uuid4())
        now = time.time()
        self.scans = {k: v for k, v in self.scans.items() if now - v["createdAt"] < 7200}
        self.scans[scanID] = {"accountID": accountID, "members": members, "createdAt": now}
        if launched and not loggedOut:
          try:
            await self.browsers.closeAccount(accountID)
            launched = False
          except Exception:
            pass
        await self.engine.log(
          "success",
          f"Hoàn Tất! Đã Quét & Kiểm Tra Xong {len(members)} Thành Viên Từ {len(groups)} Nhóm.",
          accountID=accountID,
        )
        return {"scanID": scanID, "members": members, "count": len(members), "errors": errors}
      except AccountLoggedOutError:
        loggedOut = True
        launched = False
        raise
      finally:
        if launched and not loggedOut:
          try:
            await self.browsers.closeAccount(accountID)
          except Exception:
            pass
  def quota(self, accountID, now=None):
    now = time.time() if now is None else now
    VN = timezone(timedelta(hours=7))
    midnight = datetime.fromtimestamp(now, VN).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    with closing(self.DB()) as conn:
      row = conn.execute(
        """SELECT COALESCE(SUM(CASE WHEN attemptedAt >= ? THEN 1 ELSE 0 END),0) AS hourCount,
          COALESCE(SUM(CASE WHEN attemptedAt >= ? THEN 1 ELSE 0 END),0) AS dayCount
          FROM groupFriendRequests WHERE accountID=? AND status IN (?,?,?)""",
        (now - 3600, midnight, accountID, *countedStatuses),
      ).fetchone()
    return {"hour": int(row["hourCount"]), "day": int(row["dayCount"])}
  def start(self, config):
    accountID = config.accountID
    if accountID in self.busy:
      raise ValueError("Tài Khoản Đang Thực Hiện Tác Vụ Nhóm. Chờ Tiến Trình Hiện Tại Hoàn Tất")
    scan = self.scans.get(config.scanID)
    if not scan or time.time() - scan["createdAt"] >= 7200 or scan["accountID"] != accountID:
      raise ValueError("Dữ Liệu Quét Đã Hết Hạn Hoặc Thuộc Tài Khoản Khác. Vui Lòng Quét Lại")
    chosen = set(config.memberKeys)
    if not chosen or not chosen.issubset({m["key"] for m in scan["members"]}):
      raise ValueError("Vui Lòng Chọn Thành Viên Từ Danh Sách Vừa Quét")
    targets = []
    seen = set()
    for member in scan["members"]:
      if member["key"] in chosen and member["key"] not in seen:
        targets.append({**member, "status": "queued", "detail": "Chờ Xử Lý"})
        seen.add(member["key"])
    for member in targets:
      if member.get("source") not in ("Danh sách TV", "Danh sách Thành viên") and not member.get("profileResolved"):
        raise ValueError("Chưa Xác Định Được Hồ Sơ Người Nhận. Hãy Quét Lại Hoặc Chọn Người Đã Đối Chiếu Được Hồ Sơ")
      member["greeting"] = personalizeText(config.message, name=member["name"])
      if len(member["greeting"]) > 150:
        raise ValueError(f"Lời Mời Cho '{member['name']}' Vượt 150 Ký Tự Sau Khi Cá Nhân Hóa. Hãy Rút Ngắn Nội Dung")
    jobID = str(uuid.uuid4())
    self.jobs[jobID] = {
      "id": jobID, "accountID": accountID, "status": "running",
      "total": len(targets), "processed": 0, "sent": 0, "skipped": 0,
      "failed": 0, "unconfirmed": 0, "message": "Đang Mở Zalo Web…",
      "results": targets, "createdAt": time.time(), "quota": self.quota(accountID),
    }
    self.busy.add(accountID)
    self.stops[jobID] = asyncio.Event()
    self.tasks[jobID] = asyncio.create_task(self._run(jobID, config))
    finished = [k for k, v in self.jobs.items() if v["status"] not in activeStatuses]
    for oldID in finished[:-20]:
      self.jobs.pop(oldID, None)
      self.stops.pop(oldID, None)
    return self.public(self.jobs[jobID])
  @staticmethod
  def public(job):
    return {**job, "results": [{k: v for k, v in m.items() if k != "greeting"} for m in job["results"]]}
  def stop(self, jobID):
    job = self.jobs[jobID]
    if job["status"] in activeStatuses:
      self.stops[jobID].set()
      job.update(status="stopping", message="Đang Dừng Sau Thao Tác Hiện Tại…")
    return self.public(job)
  async def _log(self, job, level, message):
    await self.engine.log(level, "[Kết Bạn Nhóm] " + message,
      accountID=job["accountID"], event="groupFriendProgress")
  async def _run(self, jobID, config):
    job, stop = self.jobs[jobID], self.stops[jobID]
    accountID = job["accountID"]
    currentGroup = None
    needsDelay = False
    launched = False
    loggedOut = False
    try:
      page = await self.page(accountID, config.headless)
      launched = True
      for member in job["results"]:
        if stop.is_set():
          break
        await self.browsers.checkPageStillLoggedIn(page, accountID)
        with closing(self.DB()) as conn:
          duplicate = conn.execute(
            "SELECT id FROM groupFriendRequests WHERE accountID=? AND memberKey=? AND status IN (?,?,?) ORDER BY attemptedAt DESC,id DESC LIMIT 1",
            (accountID, member["key"], *countedStatuses),
          ).fetchone()
        if duplicate and member.get("retryAfterHistoryID") != duplicate["id"]:
          member.update(status="duplicate", detail="Đã Gửi Hoặc Đang Chờ Xác Nhận Từ Lần Trước")
          job["skipped"] += 1
          job["processed"] += 1
          await self._log(job, "warning", f"{member['name']} ({member['groupName']}): {member['detail']}")
          continue
        if job["sent"] + job["unconfirmed"] >= config.maxCount:
          job.update(status="limitReached", message="Đã Đạt Số Lời Mời Tối Đa Của Lượt Chạy.")
          break
        quota = self.quota(accountID)
        if quota["hour"] >= config.hourlyLimit or quota["day"] >= config.dailyLimit:
          job.update(status="limitReached", message="Đã Đạt Giới Hạn Giờ/Ngày Của Tài Khoản. Tiến Trình Đã Dừng.")
          break
        if needsDelay:
          delay = uniform(config.delayMin, config.delayMax)
          job["message"] = f"Nghỉ {delay:.0f} Giây Trước Lời Mời Tiếp Theo…"
          try:
            await asyncio.wait_for(stop.wait(), timeout=delay)
            break
          except asyncio.TimeoutError:
            pass
          needsDelay = False
        attemptID = str(uuid.uuid4())
        with closing(self.DB()) as conn:
          conn.execute("INSERT INTO groupFriendRequests VALUES (?,?,?,?,?,?,?)",
            (attemptID, accountID, member["key"], member["name"],
            member["groupName"], "sending", time.time()))
          conn.commit()
        member.update(status="sending", detail="Đang Mở Hồ Sơ & Gửi Lời Mời")
        job["message"] = f"{member['groupName']} → {member['name']}"
        requestStarted = False
        try:
          groupChanged = currentGroup != member["groupName"]
          if groupChanged:
            await page.keyboard.press("Escape")
            if not await self.engine._openGroupByName(page, member["groupName"], accountID=accountID, exact=True):
              raise ValueError("Ko Tìm Thấy Duy Nhất 1 Nhóm Đúng Tên")
            currentGroup = member["groupName"]
          if member.get("profilePath") != "chat":
            if groupChanged or not await page.locator(f':is({memberRows}):visible').count():
              await self.engine.openGroupMembersPanel(page)
          if stop.is_set():
            result = {"status": "notProcessed", "detail": "Đã Dừng Trước Khi Gửi"}
          else:
            requestStarted = True
            result = await sendMemberRequest(page, member, member["greeting"])
        except AccountLoggedOutError:
          raise
        except Exception as exc:
          result = {"status": "unconfirmed" if requestStarted else "failed", "detail": str(exc)}
          currentGroup = None
        member.update(result)
        with closing(self.DB()) as conn:
          conn.execute("UPDATE groupFriendRequests SET status=? WHERE id=?", (member["status"], attemptID))
          conn.commit()
        status = member["status"]
        if status == "notProcessed":
          break
        counter = "sent" if status == "sent" else "unconfirmed" if status == "unconfirmed" else "failed" if status in {"failed", "notFound", "ambiguous", "rateLimited"} else "skipped"
        job[counter] += 1
        job["processed"] += 1
        needsDelay = status in countedStatuses
        job["quota"] = self.quota(accountID)
        await self._log(job, "success" if status == "sent" else "warning",
          f"{member['name']} ({member['groupName']}): {member['detail']}")
        if result.get("halt"):
          job.update(status="limitReached", message=member["detail"])
          break
      if stop.is_set():
        job.update(status="stopped", message="Đã Dừng Theo Yêu Cầu.")
      elif job["status"] == "running":
        summary = (f"Đã Gửi {job['sent']} Lời Mời; Bỏ Qua {job['skipped']}; "
          f"Lỗi {job['failed']}; Chưa Xác Nhận {job['unconfirmed']}.")
        if job["failed"] and not job["sent"] and not job["unconfirmed"]:
          job.update(status="failed", message="Chưa Gửi Được Lời Mời Nào. " + summary + " Xem Lý Do Ở Từng Thành Viên Bên Dưới.")
        elif job["failed"] or job["unconfirmed"]:
          job.update(status="completedWithErrors", message=summary + " Cần Kiểm Tra Các Dòng Có Lỗi Hoặc Chưa Xác Nhận.")
        else:
          job.update(status="completed", message=summary)
    except asyncio.CancelledError:
      job.update(status="stopped", message="Tiến Trình Bị Ngắt Khi Đóng Ứng Dụng.")
      raise
    except AccountLoggedOutError as exc:
      loggedOut = True
      launched = False
      job.update(status="failed", message=str(exc))
      await self._log(job, "warning", f"Đã Dừng Do Tài Khoản Bị Đăng Xuất: {exc}")
    except Exception as exc:
      job.update(status="failed", message=str(exc))
      await self._log(job, "error", str(exc))
    finally:
      for member in job["results"]:
        if member["status"] == "queued":
          member.update(status="notProcessed", detail="Chưa Xử Lý")
        elif member["status"] == "sending":
          member.update(status="unconfirmed", detail="Tiến Trình Bị Ngắt, Cần Kiểm Tra Trên Zalo")
      self.busy.discard(accountID)
      self.tasks.pop(jobID, None)
      job["finishedAt"] = time.time()
      job["quota"] = self.quota(accountID)
      if launched and not loggedOut:
        try:
          await self.browsers.closeAccount(accountID)
          await self._log(job, "info", "Đã Tự Động Đóng Trình Duyệt Chrome Sau Khi Hoàn Tất Kết Bạn Nhóm")
        except Exception:
          pass
      await self._log(job, "info", job["message"])