from client.modules.groupManagement.messageAutomation import sendGroupContent
from client.automation.browserManager import AccountLoggedOutError
from pydantic import AliasChoices, BaseModel, Field, model_validator
from client.automation.spintax import personalizeText
from datetime import datetime, timedelta, timezone
from client.core.database import getLocalDB
from contextlib import closing
from random import uniform
import binascii
import asyncio
import hashlib
import base64
import json
import time
import uuid
activeStatuses = {"running", "stopping"}
countedStatuses = ("sending", "sent", "partial", "unconfirmed", "rateLimited")
maxImageBytes = 10 * 1024 * 1024
maxTotalBytes = 25 * 1024 * 1024
class GroupMessageImage(BaseModel):
  filename: str = Field(min_length=1, max_length=255, validation_alias=AliasChoices("filename", "name"))
  base64: str = Field(min_length=1, max_length=14_000_000, validation_alias=AliasChoices("base64", "dataBase64"))
  def payload(self):
    raw = self.base64.split(",", 1)[-1]
    try:
      data = base64.b64decode(raw, validate=True)
    except (ValueError, binascii.Error):
      raise ValueError(f"Ảnh '{self.filename}' Ko Có Dữ Liệu Base64 Hợp Lệ")
    if not data or len(data) > maxImageBytes:
      raise ValueError("Mỗi Ảnh Phải Có Dữ Liệu & Ko Được Vượt 10 MB")
    signatures = [(b"\x89PNG\r\n\x1a\n", "image/png", ".png"),
          (b"\xff\xd8\xff", "image/jpeg", ".jpg"),
          (b"GIF87a", "image/gif", ".gif"), (b"GIF89a", "image/gif", ".gif"),
          (b"BM", "image/bmp", ".bmp")]
    kind = next(((mime, ext) for sig, mime, ext in signatures if data.startswith(sig)), None)
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
      kind = ("image/webp", ".webp")
    if not kind:
      raise ValueError("Chỉ Hỗ Trợ Ảnh PNG, JPG, GIF, WebP Hoặc BMP")
    name = self.filename.replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)[0] or "image"
    return {"name": name + kind[1], "mimeType": kind[0], "buffer": data}
class GroupMessageStartRequest(BaseModel):
  requestID: uuid.uuid | None = None
  accountID: str = Field(min_length=1)
  groupNames: list[str] = Field(min_length=1, max_length=100)
  message: str = Field(default="", max_length=5000)
  images: list[GroupMessageImage] = Field(default_factory=list, max_length=10)
  maxCount: int = Field(default=20, ge=1, le=100)
  hourlyLimit: int = Field(default=30, ge=1, le=1000)
  dailyLimit: int = Field(default=100, ge=1, le=5000)
  delayMin: int = Field(default=15, ge=3, le=86400)
  delayMax: int = Field(default=35, ge=3, le=86400)
  headless: bool = True
  @model_validator(mode="after")
  def validateContent(self):
    self.groupNames = list(dict.fromkeys(g.strip() for g in self.groupNames if g.strip()))
    if not self.groupNames or any(len(g) > 250 for g in self.groupNames):
      raise ValueError("Chọn Ít Nhất 1 Nhóm; Tên Nhóm Tối Đa 250 Ký Tự")
    if not self.message.strip() and not self.images:
      raise ValueError("Nhập Nội Dung Tin Nhắn Hoặc Chọn Ít Nhất 1 Ảnh")
    if self.delayMax < self.delayMin:
      raise ValueError("Thời Gian Nghỉ Tối Đa Phải Lớn Hơn Hoặc Bằng Tối Thiểu")
    return self
class GroupMessageJobs:
  def __init__(self, accounts, DBFactory=getLocalDB, sender=sendGroupContent):
    self.accounts = accounts
    self.DB = DBFactory
    self.sender = sender
    self.jobs, self.tasks, self.stops = {}, {}, {}
    self.requestSignatures = {}
  def quota(self, accountID, now=None):
    now = time.time() if now is None else now
    midnight = datetime.fromtimestamp(now, timezone(timedelta(hours=7))).replace(
      hour=0, minute=0, second=0, microsecond=0).timestamp()
    with closing(self.DB()) as conn:
      row = conn.execute(
        "SELECT COALESCE(SUM(CASE WHEN attemptedAt>=? THEN 1 ELSE 0 END),0) AS hourCount, "
        "COALESCE(SUM(CASE WHEN attemptedAt>=? THEN 1 ELSE 0 END),0) AS dayCount "
        "FROM groupMessageAttempts WHERE accountID=? AND status IN (?,?,?,?,?)",
        (now - 3600, midnight, accountID, *countedStatuses),
      ).fetchone()
    return {"hour": int(row["hourCount"]), "day": int(row["dayCount"])}
  def start(self, config):
    images = [image.payload() for image in config.images]
    if sum(len(image["buffer"]) for image in images) > maxTotalBytes:
      raise ValueError("Tổng Dung Lượng Ảnh Tối Đa 25 MB Mỗi Lượt Gửi")
    jobID = str(config.requestID or uuid.uuid4())
    signature = hashlib.sha256(json.dumps(
      config.model_dump(mode="json", exclude={"images", "requestID"}),
      sort_keys=True, ensure_ascii=False,
    ).encode('utf-8'))
    for image in images:
      signature.update(json.dumps([image['name'], image['mimeType']], ensure_ascii=False).encode('utf-8'))
      signature.update(hashlib.sha256(image['buffer']).digest())
    signature = signature.hexdigest()
    if jobID in self.jobs:
      if self.requestSignatures.get(jobID) != signature:
        raise ValueError("Mã Yêu Cầu Đã Được Dùng Cho Nội Dung Khác. Hãy Tạo Lượt Gửi Mới")
      return self.public(self.jobs[jobID])
    if config.accountID in self.accounts.busy:
      raise ValueError("Tài Khoản Đang Thực Hiện Tác Vụ Nhóm. Hãy Dừng Hoặc Chờ Hoàn Tất")
    targets = [{"groupName": name, "status": "queued", "detail": "Chờ Xử Lý",
          "content": personalizeText(config.message, name=name)} for name in config.groupNames]
    if any(len(target["content"]) > 5000 for target in targets):
      raise ValueError("Nội Dung Sau Cá Nhân Hóa Ko Được Vượt 5.000 Ký Tự")
    if any(not target["content"].strip() for target in targets) and not images:
      raise ValueError("1 Phương Án Spintax Tạo Tin Nhắn Trống. Hãy Sửa Nội Dung")
    self.jobs[jobID] = {
      "id": jobID, "accountID": config.accountID, "status": "running",
      "total": len(targets), "processed": 0, "sent": 0, "partial": 0,
      "failed": 0, "unconfirmed": 0, "message": "Đang Mở Zalo Web…",
      "results": targets, "createdAt": time.time(), "quota": self.quota(config.accountID),
      "imageCount": len(images),
    }
    self.requestSignatures[jobID] = signature
    self.accounts.busy.add(config.accountID)
    self.stops[jobID] = asyncio.Event()
    settings = config.model_dump(exclude={"images", "message", "groupNames", "requestID"})
    self.tasks[jobID] = asyncio.create_task(self._run(jobID, settings, images))
    finished = [key for key, job in self.jobs.items() if job["status"] not in activeStatuses]
    for key in finished[:-20]:
      self.jobs.pop(key, None)
      self.stops.pop(key, None)
      self.requestSignatures.pop(key, None)
    return self.public(self.jobs[jobID])
  @staticmethod
  def public(job):
    return {**job, "results": [{k: v for k, v in row.items() if k != "content"} for row in job["results"]]}
  def stop(self, jobID):
    job = self.jobs[jobID]
    if job["status"] in activeStatuses:
      self.stops[jobID].set()
      job.update(status="stopping", message="Đang Dừng Sau Thao Tác Hiện Tại…")
    return self.public(job)
  async def _log(self, job, level):
    await self.accounts.engine.log(level, "[Gửi Nhóm] " + job["message"],
                  accountID=job["accountID"], event="groupMessageProgress")
  async def _run(self, jobID, config, images):
    job, stop = self.jobs[jobID], self.stops[jobID]
    accountID = job["accountID"]
    launched = False
    loggedOut = False
    try:
      page = await self.accounts.page(accountID, config["headless"])
      launched = True
      for index, target in enumerate(job["results"]):
        if stop.is_set():
          break
        await self.accounts.browsers.checkPageStillLoggedIn(page, accountID)
        if index >= config["maxCount"]:
          job.update(status="limitReached", message="Đã Đạt Số Nhóm Tối Đa Của Lượt Chạy.")
          break
        if index:
          delay = uniform(config["delayMin"], config["delayMax"])
          job["message"] = f"Nghỉ {delay:.0f} Giây Trước Nhóm Tiếp Theo…"
          try:
            await asyncio.wait_for(stop.wait(), timeout=delay)
            break
          except asyncio.TimeoutError:
            pass
        quota = self.quota(accountID)
        if quota["hour"] >= config["hourlyLimit"] or quota["day"] >= config["dailyLimit"]:
          job.update(status="limitReached", message="Đã Đạt Hạn Mức Gửi Nhóm Theo Giờ/Ngày Của Tài Khoản.")
          break
        attemptID = str(uuid.uuid4())
        with closing(self.DB()) as conn:
          conn.execute("INSERT INTO groupMessageAttempts VALUES (?,?,?,?,?)",
                (attemptID, accountID, target["groupName"], "sending", time.time()))
          conn.commit()
        target.update(status="sending", detail="Đang Mở Nhóm & Gửi Nội Dung")
        job["message"] = f"Đang Gửi {index + 1}/{job['total']}: {target['groupName']}"
        try:
          result = await self.sender(self.accounts.engine, page, target["groupName"],
                      target["content"], images, accountID, stop)
        except AccountLoggedOutError:
          raise
        except Exception as exc:
          result = {"status": "unconfirmed", "detail": f"Cần Kiểm Tra Trên Zalo: {exc}"}
        target.update(result)
        with closing(self.DB()) as conn:
          conn.execute("UPDATE groupMessageAttempts SET status=? WHERE id=?", (target["status"], attemptID))
          conn.commit()
        if target["status"] == "notProcessed":
          break
        counter = {"sent": "sent", "partial": "partial", "unconfirmed": "unconfirmed"}.get(target["status"], "failed")
        job[counter] += 1
        job["processed"] += 1
        job["quota"] = self.quota(accountID)
        job["message"] = f"{target['groupName']}: {target['detail']}"
        await self._log(job, "success" if counter == "sent" else "warning")
        if target["status"] == "rateLimited":
          job.update(status="limitReached", message=job["message"])
          break
      if stop.is_set():
        job.update(status="stopped", message="Đã Dừng Theo Yêu Cầu. Xem Kết Quả Từng Nhóm Bên Dưới.")
      elif job["status"] == "running":
        issues = job["failed"] + job["partial"] + job["unconfirmed"]
        if job["failed"] and not (job["sent"] + job["partial"] + job["unconfirmed"]):
          status = "failed"
        else:
          status = "completedWithErrors" if issues else "completed"
        job.update(status=status, message=(
          f"Đã Xử Lý {job['processed']}/{job['total']} Nhóm: Gửi Đủ {job['sent']}; "
          f"1 Phần {job['partial']}; Lỗi {job['failed']}; Chưa Xác Nhận {job['unconfirmed']}."
        ))
    except asyncio.CancelledError:
      job.update(status="stopped", message="Tiến Trình Bị Ngắt Khi Đóng Ứng Dụng. Kiểm Tra Nhóm Đang Gửi Trên Zalo.")
      raise
    except AccountLoggedOutError as exc:
      loggedOut = True
      launched = False
      job.update(status="failed", message=str(exc))
      await self._log(job, "warning")
    except Exception as exc:
      job.update(status="failed", message=str(exc))
      await self._log(job, "warning")
    finally:
      for target in job["results"]:
        if target["status"] == "queued":
          target.update(status="notProcessed", detail="Chưa Xử Lý")
        elif target["status"] == "sending":
          target.update(status="unconfirmed", detail="Tiến Trình Bị Ngắt, Cần Kiểm Tra Trên Zalo")
          job["unconfirmed"] += 1
          job["processed"] += 1
        target.pop("content", None)
      self.accounts.busy.discard(accountID)
      self.tasks.pop(jobID, None)
      job["finishedAt"] = time.time()
      job["quota"] = self.quota(accountID)
      if launched and not loggedOut:
        try:
          await self.accounts.browsers.closeAccount(accountID)
          await self.accounts.engine.log(
            "info",
            "[Gửi Nhóm] Đã Tự Động Đóng Trình Duyệt Chrome Sau Khi Hoàn Tất Gửi Tin Nhóm",
            accountID=accountID,
            event="groupMessageProgress",
          )
        except Exception:
          pass
      await self._log(job, "error" if job["status"] == "failed" else "info")