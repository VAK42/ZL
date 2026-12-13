from client.core.database import (
  DBPath,
  findDuplicateAccount,
  getCurrentOwnerID,
  getLocalDB,
  initLocalDB,
  localDBSession,
  normalizeAccountPhone,
)
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from client.automation.browserManager import browserManager
from client.automation.spintax import personalizeText
from client.automation.zaloEngine import zaloEngine
from client.core.updater import updater, appVersion
from fastapi.middleware.cors import CORSMiddleware
from client.core.license import licenseManager
from contextlib import asynccontextmanager
from typing import Any, Optional, List, Union
from pydantic import BaseModel
import datetime
import ipaddress
import asyncio
import json
import time
import uuid
import sys
import os
import re
initLocalDB()
async def _campaignSchedulerLoop():
  while True:
    await asyncio.sleep(15)
    try:
      if zaloEngine.is_running or groupFriendJobs.busy or not licenseManager.isValid:
        continue
      nowStr = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M")
      ownerID = getCurrentOwnerID()
      with localDBSession() as c:
        c.execute(
          "SELECT id, name, scheduledAt FROM campaigns WHERE userID = ? AND status = 'scheduled' AND scheduledAt != '' AND scheduledAt <= ?",
          (ownerID, nowStr)
        )
        dueRow = c.fetchone()
      if dueRow:
        await broadcastLog({
          "timestamp": datetime.datetime.now().strftime("%H:%M:%S"),
          "level": "info",
          "message": f"[Lịch Hẹn Giờ] Đã Đến Giờ Chạy Chiến Dịch '{dueRow['name']}' ({dueRow['scheduledAt']})! Tự Động Bắt Đầu...",
          "campaignID": dueRow["id"],
          "event": "campaignProgress"
        })
        asyncio.create_task(zaloEngine.runCampaign(dueRow["id"]))
    except Exception:
      pass
def _formatLogMsgPreview(rawMsg) -> str:
  if isinstance(rawMsg, dict):
    s = json.dumps(rawMsg, ensure_ascii=False)
  else:
    s = str(rawMsg or "").strip()
  if not s:
    return ""
  if (s.startswith("{") and s.endswith("}")) or (s.startswith("[") and s.endswith("]")):
    try:
      obj = json.loads(s)
      if isinstance(obj, list):
        if len(obj) == 1 and isinstance(obj[0], dict):
          obj = obj[0]
        else:
          return "[Danh Sách Liên Kết]"
      if isinstance(obj, dict):
        act = str(obj.get("action") or "")
        title = str(obj.get("title") or "").strip()
        params = obj.get("params")
        if isinstance(params, str) and params.strip().startswith("{"):
          try:
            params = json.loads(params)
          except Exception:
            params = {}
        if not isinstance(params, dict):
          params = {}
        if act == "rtf" and title:
          return title[:60]
        if "catId" in obj or (obj.get("id") is not None and obj.get("type") in (7, "7", "sticker")):
          return "[Nhãn Dán]"
        if "recommened.user" in act:
          return f"[Danh Thiếp{': ' + title if title else ''}]"
        if "voice" in act or params.get("fType") == 2:
          return "[Tin Nhắn Thoại]"
        if "calltime" in act or "misscall" in act:
          return "[Cuộc Gọi]"
        if obj.get("duration") or obj.get("video_height") or params.get("duration") or params.get("video_height") or str(params.get("fileExt") or "").lower() == "mp4":
          return f"[Video{': ' + title if title else ''}]"
        if obj.get("oriUrl") or obj.get("thumbUrl") or obj.get("rawUrl") or obj.get("thumb") or obj.get("normalUrl") or params.get("width"):
          return "[Hình Ảnh]"
        if obj.get("href") and title:
          return f"[Tệp: {title}]"
        if title:
          return title[:60]
        if "childnumber" in obj or "params" in obj or "href" in obj:
          return "[Đính Kèm]"
    except Exception:
      pass
  return s[:60]
async def _inboxRealtimeLoop():
  while True:
    await asyncio.sleep(1.0)
    try:
      events = await browserManager.pollRealtimeInboxUpdates()
      for ev in events:
        m = ev.get("msg") or {}
        isMe = m.get("isMe") == 1
        sender = m.get("senderName") or ev.get("convName") or ev.get("convID")
        preview = _formatLogMsgPreview(m.get("message"))
        await broadcastLog({
          "timestamp": datetime.datetime.now().strftime("%H:%M:%S"),
          "level": "info",
          "message": f"{'Đã Gửi' if isMe else 'Tin Nhắn Mới Từ'} '{sender}': {preview}",
          "accountID": ev["accountID"],
          "event": "newInboxMsg",
          "convID": ev["convID"],
          "convName": ev.get("convName") or "",
          "isGroup": int(ev.get("isGroup") or 0),
          "isMuted": int(ev.get("isMuted") or 0),
          "msg": m
        }, saveToDB=False)
    except Exception:
      pass
_mainLoop = None
async def _onAccountStatusChanged(accountID: str, newStatus: str):
  if newStatus not in ("loggedIn", "notLoggedIn"):
    return
  with localDBSession(commit=True) as c:
    c.execute("SELECT name, status FROM accounts WHERE id = ?", (accountID,))
    row = c.fetchone()
    if not row or row["status"] == newStatus:
      return
    accName = row["name"] or accountID[:8]
    c.execute("UPDATE accounts SET status = ? WHERE id = ?", (newStatus, accountID))
  if newStatus == "notLoggedIn":
    browserManager.clearStorageState(accountID)
    if browserManager.activeHeadless.get(accountID, False):
      try:
        await browserManager.closeAccount(accountID)
      except Exception:
        pass
  await broadcastLog({
    "timestamp": datetime.datetime.now().strftime("%H:%M:%S"),
    "level": "warning" if newStatus == "notLoggedIn" else "success",
    "message": f"Tài Khoản '{accName}' Đã Bị Đăng Xuất!" if newStatus == "notLoggedIn" else f"Tài Khoản '{accName}' Đã Đăng Nhập Lại!",
    "accountID": accountID,
    "event": "accountStatusChanged",
    "status": newStatus
  }, saveToDB=True)
@asynccontextmanager
async def _lifespan(_app: FastAPI):
  global _mainLoop
  _mainLoop = asyncio.get_running_loop()
  browserManager.setStatusChangeCallback(_onAccountStatusChanged)
  task = asyncio.create_task(_campaignSchedulerLoop())
  rtTask = asyncio.create_task(_inboxRealtimeLoop())
  try:
    yield
  finally:
    task.cancel()
    rtTask.cancel()
app = FastAPI(title="ZaloPro", version="1.0.0", lifespan=_lifespan)
app.add_middleware(
  CORSMiddleware,
  allow_origins=["*"],
  allow_credentials=True,
  allow_methods=["*"],
  allow_headers=["*"],
)
activeConnections: List[WebSocket] = []
async def broadcastLog(logItem: dict, saveToDB: bool = True):
  if saveToDB:
    try:
      ownerID = getCurrentOwnerID()
      with localDBSession(commit=True) as c:
        c.execute(
          "INSERT INTO actionLogs (userID, accountID, campaignID, level, message, timestamp) VALUES (?, ?, ?, ?, ?, ?)",
          (ownerID, logItem.get("accountID"), logItem.get("campaignID"), logItem["level"], logItem["message"], logItem["timestamp"])
        )
    except Exception:
      pass
  for conn in list(activeConnections):
    try:
      await conn.send_json(logItem)
    except Exception:
      if conn in activeConnections:
        activeConnections.remove(conn)
zaloEngine.logCallback = broadcastLog
@app.websocket("/ws/logs")
async def websocketLogs(websocket: WebSocket):
  await websocket.accept()
  activeConnections.append(websocket)
  try:
    while True:
      await websocket.receive_text()
  except Exception:
    pass
  finally:
    if websocket in activeConnections:
      activeConnections.remove(websocket)
class ClientLoginRequest(BaseModel):
  email: str
  password: str
  serverURL: Optional[str] = None
def _getLicensePayload() -> dict:
  return {
    "isValid": licenseManager.isValid,
    "revokedReason": licenseManager.revokedReason,
    "HWID": licenseManager.HWID,
    "deviceName": licenseManager.deviceName,
    "maxZaloAccounts": licenseManager.maxZaloAccounts,
    "expireDate": licenseManager.expireDate,
    "session": licenseManager.sessionData,
    "serverURL": licenseManager.serverURL,
    "notices": licenseManager.notices
  }
async def _broadcastLicenseState():
  payload = {
    "event": "licenseChanged",
    "license": _getLicensePayload(),
  }
  for conn in list(activeConnections):
    try:
      await conn.send_json(payload)
    except Exception:
      if conn in activeConnections:
        activeConnections.remove(conn)
def _notifyLicenseChanged():
  if _mainLoop and _mainLoop.is_running():
    asyncio.run_coroutine_threadsafe(_broadcastLicenseState(), _mainLoop)
licenseManager.onChange = _notifyLicenseChanged
async def _broadcastAppUpdate(data: dict):
  payload = {
    "event": "appUpdateAvailable",
    "update": data,
  }
  for conn in list(activeConnections):
    try:
      await conn.send_json(payload)
    except Exception:
      if conn in activeConnections:
        activeConnections.remove(conn)
def _notifyAppUpdate(data: dict):
  if _mainLoop and _mainLoop.is_running():
    asyncio.run_coroutine_threadsafe(_broadcastAppUpdate(data), _mainLoop)
licenseManager.onAppUpdate = _notifyAppUpdate
def _getAutomationStatusPayload() -> dict:
  from client.modules.warmupChatbot.chatbotEngine import inboxAIBot
  return {
    "autoReplyRunning": inboxAIBot.running,
    "warmupRunning": getattr(zaloEngine, "warmupRunning", False),
  }
async def _broadcastAutomationStatus():
  payload = {
    "event": "automationStatusChanged",
    "status": _getAutomationStatusPayload(),
  }
  for conn in list(activeConnections):
    try:
      await conn.send_json(payload)
    except Exception:
      if conn in activeConnections:
        activeConnections.remove(conn)
def _notifyAutomationStatusChanged():
  if _mainLoop and _mainLoop.is_running():
    asyncio.run_coroutine_threadsafe(_broadcastAutomationStatus(), _mainLoop)
zaloEngine.statusCallback = _notifyAutomationStatusChanged
@app.get("/api/license")
def getLicense():
  return _getLicensePayload()
_HTMLNoCacheHeaders = {
  "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
  "Pragma": "no-cache",
  "Expires": "0",
}
_licenseExemptPrefixes = (
  "/api/license",
  "/api/updater",
)
@app.middleware("http")
async def licenseGateMiddleware(request: Request, callNext):
  if request.method == "OPTIONS":
    return await callNext(request)
  path = request.url.path or ""
  if path.startswith("/api/") and not any(path.startswith(pfx) for pfx in _licenseExemptPrefixes):
    if not licenseManager.isValid:
      headers = {}
      origin = request.headers.get("origin")
      if origin:
        headers["Access-Control-Allow-Origin"] = origin
        headers["Access-Control-Allow-Credentials"] = "true"
      return JSONResponse(
        status_code=403,
        content={
          "code": "licenseRequired",
          "detail": licenseManager.revokedReason
          or "Bản Quyền Phần Mềm Chưa Kích Hoạt Hoặc Đã Hết Hạn. Vui Lòng Đăng Nhập Tài Khoản Bản Quyền!",
        },
        headers=headers,
      )
  response = await callNext(request)
  if "text/html" in (response.headers.get("content-type") or "").lower():
    for k, v in _HTMLNoCacheHeaders.items():
      response.headers[k] = v
  return response
@app.post("/api/license/login")
def clientLogin(req: ClientLoginRequest):
  res = licenseManager.loginAndVerify(req.email, req.password, serverURL=req.serverURL)
  if not res["success"]:
    raise HTTPException(status_code=400, detail=res["message"])
  return res
@app.post("/api/license/logout")
async def clientLogout():
  licenseManager.logout()
  try:
    await browserManager.closeAll()
  except Exception:
    pass
  return {"status": "success", "message": "Đã Đăng Xuất"}
def requireValidLicense():
  if not licenseManager.isValid:
    raise HTTPException(
      status_code=403,
      detail="Bản Quyền Phần Mềm Chưa Kích Hoạt Hoặc Đã Hết Hạn. Vui Lòng Đăng Nhập Tài Khoản Bản Quyền!"
    )
@app.get("/api/updater/check")
def checkForUpdates():
  info = updater.checkUpdate()
  info["installedVersion"] = appVersion
  return info
class ApplyUpdateRequest(BaseModel):
  downloadURL: str
  SHA256: Optional[str] = ""
@app.post("/api/updater/apply")
def applyUpdateAPI(req: ApplyUpdateRequest):
  import threading
  if updater.isUpdating:
    return {"status": "error", "message": "Đang Có Tiến Trình Cập Nhật Đang Chạy"}
  updater.prepareDownload()
  def _run():
    updater.downloadAndApply(req.downloadURL, SHA256=req.sha256)
  t = threading.Thread(target=_run, daemon=True)
  t.start()
  return {"status": "success", "message": "Đã Bắt Đầu Tải Bản Cập Nhật & Chuẩn Bị Nâng Cấp..."}
@app.get("/api/updater/progress")
def getUpdaterProgressAPI():
  return {
    "isUpdating": updater.isUpdating,
    "progressPercent": updater.progressPercent,
    "downloadedBytes": updater.downloadedBytes,
    "totalBytes": updater.totalBytes,
    "speedMB": updater.speedMB,
    "statusMessage": updater.statusMessage,
    "error": updater.error
  }
def _cloudBackupContext():
  serverURL = (licenseManager.serverURL or "").strip().rstrip("/")
  token = str((licenseManager.sessionData or {}).get("licenseToken") or "").strip()
  if not serverURL or not token:
    raise HTTPException(status_code=400, detail="Chưa Kết Nối Hoặc Chưa Đăng Nhập Bản Quyền Cloud!")
  headers = {"Authorization": f"Bearer {token}", "X-HWID": licenseManager.HWID}
  return serverURL, headers
def _raiseCloudError(resp, defaultMsg: str):
  try:
    detail = resp.json().get("detail") or defaultMsg
  except Exception:
    detail = defaultMsg
  raise HTTPException(status_code=resp.status_code if 400 <= resp.status_code < 500 else 502, detail=detail)
@app.get("/api/backup/cloud/info")
def getCloudBackupInfo():
  import requests as reqLib
  serverURL, headers = _cloudBackupContext()
  try:
    resp = reqLib.get(f"{serverURL}/api/client/backup/info", headers=headers, timeout=15)
  except Exception as e:
    raise HTTPException(status_code=502, detail=f"Ko Thể Kết Nối Máy Chủ Cloud: {e}")
  if resp.status_code != 200:
    _raiseCloudError(resp, f"Lỗi Lấy Thông Tin Sao Lưu (HTTP {resp.status_code})")
  data = resp.json()
  data["localSizeBytes"] = os.path.getsize(DBPath) if os.path.isfile(DBPath) else 0
  return data
@app.post("/api/backup/cloud/upload")
def uploadCloudBackup():
  import gzip
  import sqlite3
  import tempfile
  import requests as reqLib
  serverURL, headers = _cloudBackupContext()
  initLocalDB()
  with tempfile.TemporaryDirectory() as tmpDir:
    snapPath = os.path.join(tmpDir, "zaloProBackup.db")
    src = getLocalDB()
    dst = sqlite3.connect(snapPath)
    try:
      src.backup(dst)
      row = dst.execute("PRAGMA integrity_check").fetchone()
      if not row or str(row[0]).lower() != "ok":
        raise HTTPException(status_code=500, detail="Cơ Sở Dữ Liệu Cục Bộ Lỗi Toàn Vẹn, Ko Thể Sao Lưu!")
    finally:
      dst.close()
      src.close()
    with open(snapPath, "rb") as f:
      rawBytes = f.read()
  gzBytes = gzip.compress(rawBytes, compresslevel=6)
  if len(gzBytes) > 9 * 1024 * 1024:
    raise HTTPException(status_code=413, detail="Dữ Liệu Sau Nén Vượt Quá Giới Hạn 9 MB Của Cloud!")
  try:
    resp = reqLib.post(
      f"{serverURL}/api/client/backup",
      headers=headers,
      files={"file": ("zalopro.db.gz", gzBytes, "application/gzip")},
      timeout=60,
    )
  except Exception as e:
    raise HTTPException(status_code=502, detail=f"Lỗi Tải Bản Sao Lưu Lên Cloud: {e}")
  if resp.status_code != 200:
    _raiseCloudError(resp, f"Sao Lưu Lên Cloud Thất Bại (HTTP {resp.status_code})")
  out = resp.json()
  out["localSizeBytes"] = len(rawBytes)
  out["message"] = "Đã Sao Lưu Cơ Sở Dữ Liệu Lên Cloud Thành Công!"
  return out
@app.post("/api/backup/cloud/restore")
async def restoreCloudBackup():
  import gzip
  import hashlib
  import sqlite3
  import tempfile
  import requests as reqLib
  from client.modules.groupManagement.actionsRoutes import _groupBatchJobs
  from client.modules.groupManagement.messageRoutes import groupMessageJobs
  from client.modules.groupManagement.scrapeRoutes import groupFriendJobs
  from client.modules.warmupChatbot.chatbotEngine import inboxAIBot
  hasGroupMsg = any(j.get("running") for j in getattr(groupMessageJobs, "jobs", {}).values())
  hasGroupBatch = any(j.get("running") for j in _groupBatchJobs.values())
  if zaloEngine.is_running or groupFriendJobs.busy or hasGroupMsg or hasGroupBatch or getattr(inboxAIBot, "running", False):
    raise HTTPException(status_code=409, detail="Vui Lòng Dừng Toàn Bộ Chiến Dịch & Tác Vụ Đang Chạy Trước Khi Khôi Phục DB!")
  serverURL, headers = _cloudBackupContext()
  try:
    resp = reqLib.get(f"{serverURL}/api/client/backup/download", headers=headers, timeout=60)
  except Exception as e:
    raise HTTPException(status_code=502, detail=f"Ko Thể Tải Bản Sao Lưu Từ Cloud: {e}")
  if resp.status_code != 200:
    _raiseCloudError(resp, f"Khôi Phục Từ Cloud Thất Bại (HTTP {resp.status_code})")
  gzBytes = resp.content
  expectedSha = str(resp.headers.get("X-Backup-SHA256") or "").strip().lower()
  if expectedSha and hashlib.sha256(gzBytes).hexdigest() != expectedSha:
    raise HTTPException(status_code=502, detail="File Sao Lưu Tải Về Ko Khớp Mã Kiểm Tra Toàn Vẹn (SHA-256)!")
  try:
    plain = gzip.decompress(gzBytes)
  except Exception:
    raise HTTPException(status_code=502, detail="Ko Thể Giải Nén Bản Sao Lưu Từ Cloud!")
  if not plain.startswith(b"SQLite format 3\x00"):
    raise HTTPException(status_code=502, detail="Bản Sao Lưu Ko Đúng Định Dạng SQLite!")
  await browserManager.closeAll()
  with tempfile.TemporaryDirectory() as tmpDir:
    restorePath = os.path.join(tmpDir, "restore.db")
    with open(restorePath, "wb") as f:
      f.write(plain)
    src = sqlite3.connect(restorePath)
    try:
      chk = src.execute("PRAGMA integrity_check").fetchone()
      if not chk or str(chk[0]).lower() != "ok":
        raise HTTPException(status_code=502, detail="Bản Sao Lưu Trên Cloud Bị Lỗi Toàn Vẹn!")
      tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
      if not {"accounts", "proxies", "campaigns"}.issubset(tables):
        raise HTTPException(status_code=502, detail="Bản Sao Lưu Thiếu Bảng Dữ Liệu Cốt Lõi!")
      dst = getLocalDB()
      try:
        src.backup(dst)
      finally:
        dst.close()
    finally:
      src.close()
  initLocalDB()
  return {
    "status": "success",
    "message": "Đã Khôi Phục Cơ Sở Dữ Liệu Từ Cloud Thành Công!",
    "updatedAt": resp.headers.get("X-Backup-Updated-At") or "",
    "sizeBytes": len(gzBytes),
    "localSizeBytes": os.path.getsize(DBPath) if os.path.isfile(DBPath) else 0,
  }
class CreateAccountRequest(BaseModel):
  name: Optional[str] = ""
  phone: Optional[str] = ""
  proxyID: Optional[str] = ""
  customProxy: Optional[str] = ""
  customProxyType: Optional[str] = "http"
class UpdateAccountRequest(BaseModel):
  name: Optional[str] = ""
  phone: Optional[str] = ""
  proxyID: Optional[str] = ""
  customProxy: Optional[str] = ""
  customProxyType: Optional[str] = "http"
_hostLabelRE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")
_TLDRE = re.compile(r"^(?:[A-Za-z]{2,63}|xn--[A-Za-z0-9](?:[A-Za-z0-9-]{0,57}[A-Za-z0-9])?)$", re.IGNORECASE)
_schemeRE = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*)://")
_supportedSchemes = {
  "http": "http",
  "https": "http",
  "socks5": "socks5",
  "socks5h": "socks5",
  "socks4": "socks4",
  "socks4a": "socks4",
}
_ASCIIDigitsRE = re.compile(r"^[0-9]+$")
_poolMetaRE = re.compile(
  r"(?:https?connectionpool|sockshttps?connectionpool)\([^)]*\)|host\s*=\s*['\"][^'\"]*['\"]|port\s*=\s*\d+",
  re.IGNORECASE,
)
def _hasControlChars(value: str) -> bool:
  return any(ord(ch) < 32 or ord(ch) == 127 for ch in value)
def _normalizeProxyType(rawType: Optional[str]) -> str:
  ptype = (rawType or "").strip().lower()
  if not ptype or ptype in ("http", "https"):
    return "http"
  if ptype in ("socks5", "socks5h"):
    return "socks5"
  if ptype in ("socks4", "socks4a"):
    return "socks4"
  raise HTTPException(status_code=400, detail="Giao Thức Proxy Ko Hợp Lệ (Chỉ Hỗ Trợ HTTP, SOCKS5, SOCKS4)")
def _validateAndNormalizeHost(rawHost: str) -> str:
  host = (rawHost or "").strip()
  m = _schemeRE.match(host)
  if m:
    scheme = m.group(1).lower()
    if scheme not in _supportedSchemes:
      raise HTTPException(status_code=400, detail="Giao Thức Proxy Ko Hợp Lệ (Chỉ Hỗ Trợ HTTP, SOCKS5, SOCKS4)")
    host = host[m.end():]
  host = host.rstrip("/")
  if not host or len(host) > 253 or _hasControlChars(host):
    raise HTTPException(status_code=400, detail="Địa Chỉ Host / IP Ko Hợp Lệ")
  if any(c.isspace() for c in host) or any(c in host for c in ("/", "?", "#", "@")):
    raise HTTPException(status_code=400, detail="Địa Chỉ Host / IP Ko Hợp Lệ")
  if host.startswith("[") or host.endswith("]"):
    if not (host.startswith("[") and host.endswith("]")):
      raise HTTPException(status_code=400, detail="Địa Chỉ Host / IP Ko Hợp Lệ")
    inner = host[1:-1]
    if not inner:
      raise HTTPException(status_code=400, detail="Địa Chỉ Host / IP Ko Hợp Lệ")
    try:
      return str(ipaddress.IPv6Address(inner))
    except ValueError:
      raise HTTPException(status_code=400, detail="Địa Chỉ Host / IP Ko Hợp Lệ")
  try:
    return str(ipaddress.IPv4Address(host))
  except ValueError:
    pass
  try:
    return str(ipaddress.IPv6Address(host))
  except ValueError:
    pass
  if ":" in host:
    raise HTTPException(status_code=400, detail="Địa Chỉ Host / IP Ko Hợp Lệ")
  labels = host.split(".")
  if any(not lbl or len(lbl) > 63 for lbl in labels):
    raise HTTPException(status_code=400, detail="Địa Chỉ Host / IP Ko Hợp Lệ")
  if all(lbl.isdigit() for lbl in labels):
    raise HTTPException(status_code=400, detail="Địa Chỉ IPv4 Ko Hợp Lệ")
  if not all(_hostLabelRE.match(lbl) for lbl in labels):
    raise HTTPException(status_code=400, detail="Địa Chỉ Host / IP Ko Hợp Lệ")
  if len(labels) == 1:
    if host.lower() != "localhost":
      raise HTTPException(status_code=400, detail="Địa Chỉ Host / IP Ko Hợp Lệ")
    return "localhost"
  if not _TLDRE.match(labels[-1]):
    raise HTTPException(status_code=400, detail="Địa Chỉ Host / IP Ko Hợp Lệ")
  return host
def _isStrongProxyHost(host: str) -> bool:
  if not host:
    return False
  try:
    ipaddress.IPAddress(host)
    return True
  except ValueError:
    pass
  return "." in host or host.lower() == "localhost"
def _parsePortToken(portToken: str) -> int:
  tok = (portToken or "").strip()
  if not _ASCIIDigitsRE.match(tok):
    raise HTTPException(status_code=400, detail="Port Của Proxy Phải Là Số (Ví Dụ: 8080)")
  port = int(tok)
  if port < 1 or port > 65535:
    raise HTTPException(status_code=400, detail="Port Của Proxy Phải Nằm Trong Khoảng 1–65535")
  return port
def _validateAuthPair(username: str, password: str) -> tuple[str, str]:
  cleanUser = (username or "").strip()
  cleanPass = (password or "").strip()
  if len(cleanUser) > 255 or len(cleanPass) > 255 or _hasControlChars(cleanUser) or _hasControlChars(cleanPass):
    raise HTTPException(status_code=400, detail="Username / Password Proxy Ko Hợp Lệ")
  if cleanPass and not cleanUser:
    raise HTTPException(status_code=400, detail="Vui Lòng Nhập Username Khi Có Mật Khẩu Proxy")
  return cleanUser, cleanPass
def _parseColonProxy(s: str) -> dict:
  text = s.strip()
  if text.startswith("["):
    endIdx = text.find("]")
    if endIdx == -1:
      raise HTTPException(status_code=400, detail="Định Dạng IPv6 Ko Hợp Lệ. Vui Lòng Dùng [IPv6]:Port")
    hostToken = text[:endIdx + 1]
    rest = text[endIdx + 1:]
    if not rest.startswith(":"):
      raise HTTPException(status_code=400, detail="Định Dạng Proxy Ko Hợp Lệ. Vui Lòng Nhập [IPv6]:Port")
    tail = rest[1:].split(":", 2)
  else:
    parts = text.split(":", 3)
    if len(parts) < 2:
      raise HTTPException(status_code=400, detail="Định Dạng Proxy Ko Hợp Lệ. Vui Lòng Nhập IP:Port Hoặc IP:Port:User:Pass")
    hostToken = parts[0]
    tail = parts[1:]
  portToken = tail[0]
  if len(tail) == 1:
    rawUser, rawPass = "", ""
  elif len(tail) == 2:
    rawUser, rawPass = tail[1], ""
    if not rawUser.strip():
      raise HTTPException(status_code=400, detail="Định Dạng Proxy Ko Hợp Lệ. Vui Lòng Nhập IP:Port Hoặc IP:Port:User:Pass")
  else:
    rawUser, rawPass = tail[1], tail[2]
    if not rawUser.strip() and not rawPass.strip():
      raise HTTPException(status_code=400, detail="Định Dạng Proxy Ko Hợp Lệ. Vui Lòng Nhập IP:Port Hoặc IP:Port:User:Pass")
  cleanHost = _validateAndNormalizeHost(hostToken)
  port = _parsePortToken(portToken)
  cleanUser, cleanPass = _validateAuthPair(rawUser, rawPass)
  return {
    "host": cleanHost,
    "port": port,
    "username": cleanUser,
    "password": cleanPass,
  }
def _parseAtProxy(s: str) -> dict:
  authPart, hostPart = s.rsplit("@", 1)
  if not authPart.strip():
    raise HTTPException(status_code=400, detail="Định Dạng Proxy Ko Hợp Lệ. Vui Lòng Nhập User:Pass@IP:Port")
  rawUser, rawPass = authPart.split(":", 1) if ":" in authPart else (authPart, "")
  hp = hostPart.strip()
  if hp.startswith("["):
    endIdx = hp.find("]")
    if endIdx == -1:
      raise HTTPException(status_code=400, detail="Định Dạng IPv6 Ko Hợp Lệ. Vui Lòng Dùng [IPv6]:Port")
    hostToken = hp[:endIdx + 1]
    rest = hp[endIdx + 1:]
    if not rest.startswith(":") or ":" in rest[1:]:
      raise HTTPException(status_code=400, detail="Định Dạng Proxy Ko Hợp Lệ. Vui Lòng Nhập User:Pass@IP:Port")
    portToken = rest[1:]
  else:
    hparts = hp.split(":")
    if len(hparts) != 2:
      raise HTTPException(status_code=400, detail="Định Dạng Proxy Ko Hợp Lệ. Vui Lòng Nhập User:Pass@IP:Port")
    hostToken, portToken = hparts[0], hparts[1]
  cleanHost = _validateAndNormalizeHost(hostToken)
  port = _parsePortToken(portToken)
  cleanUser, cleanPass = _validateAuthPair(rawUser, rawPass)
  return {
    "host": cleanHost,
    "port": port,
    "username": cleanUser,
    "password": cleanPass,
  }
def _parseRawProxyString(rawStr: str, defaultType: str = "http") -> dict:
  detectedType = _normalizeProxyType(defaultType)
  raw = (rawStr or "").strip()
  if not raw or _hasControlChars(raw):
    raise HTTPException(status_code=400, detail="Định Dạng Proxy Ko Hợp Lệ. Vui Lòng Nhập IP:Port Hoặc IP:Port:User:Pass")
  m = _schemeRE.match(raw)
  if m:
    scheme = m.group(1).lower()
    if scheme not in _supportedSchemes:
      raise HTTPException(status_code=400, detail="Giao Thức Proxy Ko Hợp Lệ (Chỉ Hỗ Trợ HTTP, SOCKS5, SOCKS4)")
    detectedType = _supportedSchemes[scheme]
    raw = raw[m.end():].rstrip("/")
    if not raw:
      raise HTTPException(status_code=400, detail="Định Dạng Proxy Ko Hợp Lệ. Vui Lòng Nhập IP:Port Hoặc IP:Port:User:Pass")
  if "@" not in raw:
    parsed = _parseColonProxy(raw)
    parsed["proxyType"] = detectedType
    return parsed
  atRes = None
  atErr = None
  colonRes = None
  try:
    atRes = _parseAtProxy(raw)
  except HTTPException as e:
    atErr = e
  try:
    colonRes = _parseColonProxy(raw)
  except HTTPException:
    pass
  if atRes is not None and colonRes is not None:
    if _isStrongProxyHost(colonRes["host"]) and not _isStrongProxyHost(atRes["host"]):
      chosen = colonRes
    else:
      chosen = atRes
  elif colonRes is not None:
    chosen = colonRes
  elif atRes is not None:
    chosen = atRes
  else:
    raise atErr
  chosen["proxyType"] = detectedType
  return chosen
def _validateProxyPayload(
  c,
  ownerID: str,
  name: str,
  host: str,
  port: int,
  proxyType: str,
  username: str,
  password: str = "",
  excludeProxyID: Optional[str] = None,
  requireName: bool = True,
  checkDuplicate: bool = True,
) -> tuple[str, str, int, str, str, str]:
  cleanName = (name or "").strip()
  if requireName:
    if not cleanName:
      raise HTTPException(status_code=400, detail="Vui Lòng Nhập Tên Gợi Nhớ Cho Proxy")
    if len(cleanName) > 100 or _hasControlChars(cleanName):
      raise HTTPException(status_code=400, detail="Tên Gợi Nhớ Proxy Tối Đa 100 Ký Tự Và Ko Chứa Ký Tự Điều Khiển")
  ptype = _normalizeProxyType(proxyType)
  cleanHost = _validateAndNormalizeHost(host)
  if port is None or isinstance(port, (bool, float)):
    raise HTTPException(status_code=400, detail="Port Của Proxy Phải Nằm Trong Khoảng 1–65535")
  if isinstance(port, int):
    portInt = port
  elif isinstance(port, str):
    pStr = port.strip()
    if not _ASCIIDigitsRE.match(pStr):
      raise HTTPException(status_code=400, detail="Port Của Proxy Phải Nằm Trong Khoảng 1–65535")
    portInt = int(pStr)
  else:
    raise HTTPException(status_code=400, detail="Port Của Proxy Phải Nằm Trong Khoảng 1–65535")
  if portInt < 1 or portInt > 65535:
    raise HTTPException(status_code=400, detail="Port Của Proxy Phải Nằm Trong Khoảng 1–65535")
  cleanUser = (username or "").strip()
  cleanPass = (password or "").strip()
  if len(cleanUser) > 255 or len(cleanPass) > 255 or _hasControlChars(cleanUser) or _hasControlChars(cleanPass):
    raise HTTPException(status_code=400, detail="Username / Password Proxy Tối Đa 255 Ký Tự Và Ko Chứa Ký Tự Điều Khiển")
  if cleanPass and not cleanUser:
    raise HTTPException(status_code=400, detail="Vui Lòng Nhập Username Khi Có Mật Khẩu Proxy")
  if checkDuplicate and c is not None:
    dupSQL = (
      "SELECT id FROM proxies "
      "WHERE userID = ? "
      "AND (CASE WHEN LOWER(COALESCE(proxyType, 'http')) = 'https' THEN 'http' "
      "          WHEN LOWER(COALESCE(proxyType, 'http')) = 'socks5h' THEN 'socks5' "
      "          WHEN LOWER(COALESCE(proxyType, 'http')) = 'socks4a' THEN 'socks4' "
      "          ELSE LOWER(COALESCE(proxyType, 'http')) END) = ? "
      "AND LOWER(host) = LOWER(?) AND port = ? AND COALESCE(username, '') = ?"
    )
    dupParams: list = [ownerID, ptype, cleanHost, portInt, cleanUser]
    if excludeProxyID:
      dupSQL += " AND id != ?"
      dupParams.append(excludeProxyID)
    c.execute(dupSQL, tuple(dupParams))
    if c.fetchone():
      raise HTTPException(status_code=409, detail="Proxy Này Đã Tồn Tại Trong Danh Sách!")
    if requireName and cleanName:
      c.execute("SELECT id, name FROM proxies WHERE userID = ?", (ownerID,))
      targetCf = cleanName.casefold()
      for r in c.fetchall():
        if excludeProxyID and r["id"] == excludeProxyID:
          continue
        if (r["name"] or "").strip().casefold() == targetCf:
          raise HTTPException(status_code=409, detail="Tên Gợi Nhớ Proxy Này Đã Tồn Tại!")
  return cleanName, cleanHost, portInt, ptype, cleanUser, cleanPass
def _createInlineProxyIfNeeded(c, accName: str, customProxy: str, proxyType: str = "http") -> Optional[str]:
  raw = (customProxy or "").strip()
  if not raw:
    return None
  parsed = _parseRawProxyString(raw, proxyType)
  ownerID = getCurrentOwnerID()
  c.execute(
    "SELECT id, password FROM proxies "
    "WHERE userID = ? "
    "AND (CASE WHEN LOWER(COALESCE(proxyType, 'http')) = 'https' THEN 'http' "
    "          WHEN LOWER(COALESCE(proxyType, 'http')) = 'socks5h' THEN 'socks5' "
    "          WHEN LOWER(COALESCE(proxyType, 'http')) = 'socks4a' THEN 'socks4' "
    "          ELSE LOWER(COALESCE(proxyType, 'http')) END) = ? "
    "AND LOWER(host) = LOWER(?) AND port = ? AND COALESCE(username, '') = ?",
    (ownerID, parsed["proxyType"], parsed["host"], parsed["port"], parsed["username"]),
  )
  existing = c.fetchone()
  if existing:
    if parsed["password"] and parsed["password"] != (existing.get("password") or ""):
      c.execute(
        "UPDATE proxies SET password = ?, status = 'unknown', lastIP = '', lastLocation = '', "
        "lastLatencyMS = 0, lastError = '', lastCheckedAt = '' WHERE id = ? AND userID = ?",
        (parsed["password"], existing["id"], ownerID),
      )
    return existing["id"]
  newProxyID = str(uuid.uuid4())
  safeAccName = "".join(" " if (ord(ch) < 32 or ord(ch) == 127) else ch for ch in (accName or "")).strip()
  baseName = (f"Proxy - {safeAccName}" if safeAccName else "Proxy")[:100]
  c.execute("SELECT name FROM proxies WHERE userID = ?", (ownerID,))
  existingNames = {(r["name"] or "").strip().casefold() for r in c.fetchall()}
  pName = baseName
  if pName.casefold() in existingNames:
    idx = 2
    while True:
      suffix = f" ({idx})"
      candidate = f"{baseName[:100 - len(suffix)]}{suffix}"
      if candidate.casefold() not in existingNames:
        pName = candidate
        break
      idx += 1
  c.execute(
    "INSERT INTO proxies (id, userID, name, host, port, username, password, proxyType, createdAt) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
    (newProxyID, ownerID, pName, parsed["host"], parsed["port"], parsed["username"], parsed["password"], parsed["proxyType"], datetime.datetime.now().isoformat())
  )
  return newProxyID
@app.get("/api/accounts")
def listAccounts():
  todayPrefix = datetime.datetime.now().strftime("%Y-%m-%d")
  ownerID = getCurrentOwnerID()
  with localDBSession() as c:
    c.execute('''
      SELECT a.*,
        p.name as proxyName, p.host as proxyHost, p.port as proxyPort, p.proxyType as proxyType,
        (SELECT COUNT(*) FROM campaignTargets t WHERE t.assignedAccountID = a.id AND t.status = 'sent' AND t.sentAt LIKE ?) as sentToday,
        (SELECT COUNT(*) FROM campaignTargets t WHERE t.assignedAccountID = a.id AND t.status = 'sent') as sentTotal
      FROM accounts a
      LEFT JOIN proxies p ON a.proxyID = p.id
      WHERE a.userID = ?
      ORDER BY a.createdAt DESC
    ''', (f"{todayPrefix}%", ownerID))
    rows = [dict(r) for r in c.fetchall()]
  return {"accounts": rows, "count": len(rows), "maxAllowed": licenseManager.maxZaloAccounts}
@app.get("/api/logs/recent")
def getRecentLogs():
  ownerID = getCurrentOwnerID()
  with localDBSession() as c:
    c.execute("SELECT level, message, timestamp, accountID FROM actionLogs WHERE userID = ? ORDER BY id DESC LIMIT 100", (ownerID,))
    rows = [dict(r) for r in c.fetchall()][::-1]
  return {"logs": rows}
@app.delete("/api/logs")
def clearRecentLogs():
  ownerID = getCurrentOwnerID()
  with localDBSession(commit=True) as c:
    c.execute("DELETE FROM actionLogs WHERE userID = ?", (ownerID,))
  return {"status": "success"}
@app.post("/api/accounts")
def addAccount(req: CreateAccountRequest):
  accID = str(uuid.uuid4())
  profileDir = f"profiles/{accID}"
  now = datetime.datetime.now().isoformat()
  ownerID = getCurrentOwnerID()
  with localDBSession(commit=True) as c:
    c.execute("SELECT COUNT(*) FROM accounts WHERE userID = ?", (ownerID,))
    currentCount = c.fetchone()[0]
    if currentCount >= licenseManager.maxZaloAccounts:
      raise HTTPException(
        status_code=403,
        detail=f"Gói Cước Của Bạn Chỉ Cho Phép Tối Đa {licenseManager.maxZaloAccounts} Tài Khoản Zalo. Vui Lòng Nâng Cấp Gói Cước Trên Web!"
      )
    accountName = (req.name or "").strip() or f"Tài Khoản Zalo {currentCount + 1}"
    cleanPhone = normalizeAccountPhone(req.phone or "")
    if cleanPhone:
      dup = findDuplicateAccount(c, ownerID=ownerID, phone=cleanPhone)
      if dup:
        dupName = dup.get("name") or str(dup.get("id") or "")[:8]
        raise HTTPException(
          status_code=409,
          detail=f"Tài Khoản Zalo Với Số Điện Thoại '{cleanPhone}' Đã Tồn Tại ({dupName})!"
        )
    finalProxyID = req.proxyID if req.proxyID and req.proxyID != "newProxy" else None
    if req.customProxy and req.customProxy.strip():
      finalProxyID = _createInlineProxyIfNeeded(c, accountName, req.customProxy, req.customProxyType)
    elif finalProxyID:
      c.execute("SELECT id FROM proxies WHERE id = ? AND userID = ?", (finalProxyID, ownerID))
      if not c.fetchone():
        raise HTTPException(status_code=400, detail="Proxy Đã Chọn Ko Tồn Tại Hoặc Đã Bị Xóa")
    c.execute(
      "INSERT INTO accounts (id, userID, name, phone, profileDir, proxyID, status, createdAt) VALUES (?, ?, ?, ?, ?, ?, 'notLoggedIn', ?)",
      (accID, ownerID, accountName, cleanPhone, profileDir, finalProxyID, now)
    )
  return {"status": "success", "accountID": accID}
@app.put("/api/accounts/{accountID}")
async def updateAccount(accountID: str, req: UpdateAccountRequest):
  ownerID = getCurrentOwnerID()
  with localDBSession(commit=True) as c:
    c.execute("SELECT * FROM accounts WHERE id = ? AND userID = ?", (accountID, ownerID))
    existing = c.fetchone()
    if not existing:
      raise HTTPException(status_code=404, detail="Ko Tìm Thấy Tài Khoản Zalo Này")
    finalProxyID = req.proxyID if req.proxyID and req.proxyID != "newProxy" else None
    cleanName = (req.name or "").strip() or (existing["name"] or "Tài Khoản Zalo")
    if req.customProxy and req.customProxy.strip():
      finalProxyID = _createInlineProxyIfNeeded(c, cleanName, req.customProxy, req.customProxyType)
    elif finalProxyID:
      c.execute("SELECT id FROM proxies WHERE id = ? AND userID = ?", (finalProxyID, ownerID))
      if not c.fetchone():
        raise HTTPException(status_code=400, detail="Proxy Đã Chọn Ko Tồn Tại Hoặc Đã Bị Xóa")
    oldProxyID = existing["proxyID"]
    c.execute(
      "UPDATE accounts SET name = ?, proxyID = ? WHERE id = ? AND userID = ?",
      (cleanName, finalProxyID, accountID, ownerID)
    )
  if oldProxyID != finalProxyID:
    await browserManager.closeAccount(accountID)
  return {"status": "success", "message": "Đã Cập Nhật Thông Tin Tài Khoản Thành Công!"}
@app.post("/api/accounts/{accountID}/open")
async def openAccount(accountID: str):
  from client.modules.groupManagement.scrapeRoutes import groupFriendJobs
  if accountID in groupFriendJobs.busy:
    raise HTTPException(
      status_code=409,
      detail="Tài Khoản Đang Chạy Tác Vụ Nhóm Ở Chế Độ Ngầm. Hãy Dừng Tác Vụ Trước Khi Mở Chrome!"
    )
  with localDBSession() as c:
    c.execute("SELECT a.*, p.host, p.port, p.username, p.password, p.proxyType FROM accounts a LEFT JOIN proxies p ON a.proxyID = p.id WHERE a.id = ?", (accountID,))
    acc = c.fetchone()
  if not acc:
    raise HTTPException(status_code=404, detail="Ko Tìm Thấy Tài Khoản")
  proxyConfig = None
  if acc["host"] and acc["port"]:
    proxyConfig = {
      "host": acc["host"],
      "port": acc["port"],
      "username": acc["username"],
      "password": acc["password"],
      "proxyType": acc["proxyType"]
    }
    await broadcastLog({
      "timestamp": datetime.datetime.now().strftime("%H:%M:%S"),
      "level": "info",
      "message": f"Đang Mở Chrome Cho Tài Khoản '{acc['name']}' Qua Proxy {acc['host']}:{acc['port']} ({acc['proxyType'] or 'http'})...",
      "accountID": accountID
    })
  else:
    await broadcastLog({
      "timestamp": datetime.datetime.now().strftime("%H:%M:%S"),
      "level": "info",
      "message": f"Đang Mở Chrome Cho Tài Khoản '{acc['name']}' (Mạng Trực Tiếp)...",
      "accountID": accountID
    })
  try:
    await browserManager.openZaloLogin(accountID, proxy=proxyConfig)
  except Exception as e:
    errDetail = f"{type(e).__name__}: {e}" if str(e) else type(e).__name__
    print(f"Open Account Browser Error: {errDetail}")
    await broadcastLog({
      "timestamp": datetime.datetime.now().strftime("%H:%M:%S"),
      "level": "error",
      "message": f"Lỗi Khi Mở Trình Duyệt Cho Tài Khoản '{acc['name']}': {errDetail}",
      "accountID": accountID
    })
    raise HTTPException(status_code=500, detail=f"Lỗi Khi Mở Trình Duyệt: {errDetail}")
  initialWasEmpty = (
    not str(acc.get("phone") or "").strip()
    and not str(acc.get("zaloUID") or "").strip()
    and str(acc.get("status") or "").lower() != "loggedIn"
  )
  async def _watchLogin():
    for idx in range(70):
      await asyncio.sleep(1.5 if idx < 20 else 3.0)
      st = await browserManager.checkLoginStatus(accountID, autoLaunchIfClosed=False)
      if st == "loggedIn":
        await asyncio.sleep(4.0)
        await browserManager.saveStorageState(accountID)
        syncRes = {}
        try:
          activePage = browserManager.pages.get(accountID)
          syncRes = await browserManager.syncAccountProfile(accountID, activePage) or {}
        except Exception as ex:
          print(f"Watch Login Sync Error: {ex}")
        dup = syncRes.get("duplicateOf") if isinstance(syncRes, dict) else None
        if dup:
          await browserManager.closeAccount(accountID, saveState=False)
          browserManager.clearStorageState(accountID)
          dupName = dup.get("name") or str(dup.get("id") or "")[:8]
          dupPhone = dup.get("phone") or syncRes.get("phone") or ""
          scannedName = syncRes.get("name") or dupName
          phonePart = f" ({dupPhone})" if dupPhone else ""
          if initialWasEmpty:
            with localDBSession(commit=True) as DBC:
              DBC.execute("DELETE FROM accounts WHERE id = ?", (accountID,))
              DBC.execute("DELETE FROM accountFriends WHERE accountID = ?", (accountID,))
              DBC.execute("DELETE FROM accountGroups WHERE accountID = ?", (accountID,))
              DBC.execute("DELETE FROM accountConversations WHERE accountID = ?", (accountID,))
              DBC.execute("DELETE FROM accountMessages WHERE accountID = ?", (accountID,))
              DBC.execute("DELETE FROM groupFriendRequests WHERE accountID = ?", (accountID,))
              DBC.execute("DELETE FROM groupMessageAttempts WHERE accountID = ?", (accountID,))
            browserManager.removeProfileDir(accountID)
            dupMsg = f"Tài Khoản Zalo '{scannedName}'{phonePart} Đã Tồn Tại (Trùng Với '{dupName}'). Đã Tự Động Hủy Tài Khoản Trùng!"
          else:
            with localDBSession(commit=True) as DBC:
              DBC.execute("UPDATE accounts SET status = 'notLoggedIn' WHERE id = ?", (accountID,))
            dupMsg = f"Tài Khoản Zalo '{scannedName}'{phonePart} Đã Tồn Tại (Trùng Với '{dupName}'). Vui Lòng Quét Mã QR Của Tài Khoản Khác!"
          await broadcastLog({
            "timestamp": datetime.datetime.now().strftime("%H:%M:%S"),
            "level": "warning",
            "message": dupMsg,
            "accountID": accountID,
            "duplicateOfID": dup.get("id"),
            "event": "accountDuplicate"
          })
          break
        try:
          await browserManager.fetchInboxConversations(accountID, limit=200)
        except Exception as ex:
          print(f"Watch Login Fetch Inbox Error: {ex}")
        with localDBSession(commit=True) as DBC:
          DBC.execute("UPDATE accounts SET status = 'loggedIn' WHERE id = ?", (accountID,))
          DBC.execute("SELECT name, phone, friendsCount, groupsCount FROM accounts WHERE id = ?", (accountID,))
          freshAcc = DBC.fetchone()
        accNameDisp = freshAcc["name"] if freshAcc else "Tài Khoản Zalo"
        fCnt = freshAcc["friendsCount"] if freshAcc and freshAcc["friendsCount"] else 0
        gCnt = freshAcc["groupsCount"] if freshAcc and freshAcc["groupsCount"] else 0
        await broadcastLog({
          "timestamp": datetime.datetime.now().strftime("%H:%M:%S"),
          "level": "success",
          "message": f"Đã Nhận Diện Đăng Nhập Thành Công Cho '{accNameDisp}' ({fCnt} Bạn, {gCnt} Nhóm) & Tự Động Cập Nhật Thông Tin!",
          "accountID": accountID,
          "event": "accountStatusChanged"
        })
        async def _postLoginInboxSync():
          for waitS in (6, 12, 20):
            await asyncio.sleep(waitS)
            pg = browserManager.pages.get(accountID)
            if not pg or pg.is_closed():
              break
            try:
              convs = await browserManager.fetchInboxConversations(accountID, limit=200)
              if convs:
                await broadcastLog({
                  "timestamp": datetime.datetime.now().strftime("%H:%M:%S"),
                  "level": "info",
                  "message": f"Đã Tự Động Đồng Bộ {len(convs)} Hội Thoại Cho '{accNameDisp}'!",
                  "accountID": accountID,
                  "event": "accountStatusChanged"
                })
            except Exception as syncEx:
              print(f"Post-login Inbox Sync Error: {syncEx}")
        asyncio.create_task(_postLoginInboxSync())
        break
      elif st in ("closed", "notRunning"):
        break
  asyncio.create_task(_watchLogin())
  return {"status": "success", "message": "Đã Mở Trình Duyệt Zalo Web Cho Tài Khoản Này"}
@app.post("/api/accounts/{accountID}/check")
async def checkAccountStatus(accountID: str):
  status = await browserManager.checkLoginStatus(
    accountID,
    autoLaunchIfClosed=True,
    forceReload=True,
    closeIfLoggedOut=True,
  )
  syncRes = {}
  if status == "loggedIn":
    try:
      activePage = browserManager.pages.get(accountID)
      if activePage and not activePage.is_closed():
        syncRes = await browserManager.syncAccountProfile(accountID, activePage) or {}
    except Exception as ex:
      print(f"Check Account Sync Profile Error: {ex}")
  dup = syncRes.get("duplicateOf") if isinstance(syncRes, dict) else None
  if dup:
    dupName = dup.get("name") or str(dup.get("id") or "")[:8]
    dupPhone = dup.get("phone") or syncRes.get("phone") or ""
    phonePart = f" ({dupPhone})" if dupPhone else ""
    dupMsg = f"Tài Khoản Này Bị Trùng Với Tài Khoản '{dupName}'{phonePart}. Vui Lòng Xóa Bớt Tài Khoản Trùng!"
    await broadcastLog({
      "timestamp": datetime.datetime.now().strftime("%H:%M:%S"),
      "level": "warning",
      "message": dupMsg,
      "accountID": accountID,
      "duplicateOfID": dup.get("id"),
      "event": "accountDuplicate"
    })
    raise HTTPException(status_code=409, detail=dupMsg)
  if status == "notLoggedIn":
    browserManager.clearStorageState(accountID)
  with localDBSession(commit=True) as c:
    if status in ("loggedIn", "notLoggedIn"):
      c.execute("UPDATE accounts SET status = ? WHERE id = ?", (status, accountID))
    c.execute("SELECT name, status, friendsCount, groupsCount FROM accounts WHERE id = ?", (accountID,))
    accRow = c.fetchone()
  accNameDisp = accRow["name"] if accRow else "Tài Khoản"
  fCnt = accRow["friendsCount"] if accRow and accRow["friendsCount"] else 0
  gCnt = accRow["groupsCount"] if accRow and accRow["groupsCount"] else 0
  if status not in ("loggedIn", "notLoggedIn"):
    await broadcastLog({
      "timestamp": datetime.datetime.now().strftime("%H:%M:%S"),
      "level": "warning",
      "message": f"Kiểm Tra Tài Khoản '{accNameDisp}' Ko Hoàn Tất (Trạng Thái: '{status}') — Giữ Nguyên Trạng Thái Hiện Tại",
      "accountID": accountID,
    })
    raise HTTPException(
      status_code=503,
      detail=f"Ko Thể Xác Định Trạng Thái Tài Khoản ({status}). Vui Lòng Thử Lại Hoặc Bấm 'Mở / Quét QR'."
    )
  await broadcastLog({
    "timestamp": datetime.datetime.now().strftime("%H:%M:%S"),
    "level": "info",
    "message": f"Kiểm Tra Tài Khoản '{accNameDisp}': Trạng Thái '{status}' ({fCnt} Bạn, {gCnt} Nhóm)",
    "accountID": accountID,
    "event": "accountStatusChanged"
  })
  return {"status": status, "name": accNameDisp, "friendsCount": fCnt, "groupsCount": gCnt}
@app.get("/api/accounts/{accountID}/contacts")
def getAccountContacts(accountID: str):
  with localDBSession() as c:
    c.execute("SELECT userID, name, avatar FROM accountFriends WHERE accountID = ? ORDER BY LOWER(name)", (accountID,))
    friends = [dict(r) for r in c.fetchall()]
    c.execute("SELECT groupID, name, avatar, totalMember, creatorID FROM accountGroups WHERE accountID = ? ORDER BY LOWER(name)", (accountID,))
    groups = [dict(r) for r in c.fetchall()]
    c.execute("SELECT MAX(updatedAt) FROM accountFriends WHERE accountID = ?", (accountID,))
    row = c.fetchone()
  return {"friends": friends, "groups": groups, "friendsCount": len(friends), "groupsCount": len(groups), "updatedAt": row[0] if row else None}
@app.post("/api/accounts/{accountID}/syncContacts")
async def syncAccountContacts(accountID: str):
  page = browserManager.pages.get(accountID)
  openedTemp = False
  try:
    if not page or page.is_closed():
      page = await browserManager.launchAccount(accountID, headless=True)
      openedTemp = True
      await asyncio.sleep(4)
    await browserManager.syncAccountProfile(accountID, page)
  finally:
    if openedTemp:
      try:
        await browserManager.closeAccount(accountID)
      except Exception:
        pass
  data = getAccountContacts(accountID)
  if not data["friendsCount"] and not data["groupsCount"]:
    raise HTTPException(status_code=400, detail="Ko Lấy Được Danh Sách. Vui Lòng Kiểm Tra Tài Khoản Đã Đăng Nhập Zalo Web Chưa (Bấm 'Mở / Quét QR')")
  await broadcastLog({
    "timestamp": datetime.datetime.now().strftime("%H:%M:%S"),
    "level": "success",
    "message": f"Đã Đồng Bộ {data['friendsCount']} Bạn Bè & {data['groupsCount']} Nhóm Cho Tài Khoản",
    "accountID": accountID,
    "event": "accountStatusChanged"
  })
  return data
class InboxSendMessageRequest(BaseModel):
  text: Optional[str] = ""
  convName: Optional[str] = ""
  mediaPaths: Optional[List[str]] = None
  contactCard: Optional[dict] = None
  sticker: Optional[str] = ""
  stickerURL: Optional[str] = ""
  priority: Optional[str] = ""
@app.get("/api/inbox/accounts")
def getInboxAccounts():
  ownerID = getCurrentOwnerID()
  with localDBSession() as c:
    c.execute("""
      SELECT a.id, a.name, a.phone, a.avatarURL, a.status,
        COALESCE((SELECT SUM(unread) FROM accountConversations WHERE accountID = a.id), 0) as unreadCount,
        COALESCE((SELECT COUNT(*) FROM accountConversations WHERE accountID = a.id), 0) as convCount
      FROM accounts a
      WHERE a.userID = ?
      ORDER BY a.createdAt DESC
    """, (ownerID,))
    rows = [dict(r) for r in c.fetchall()]
  return {"accounts": rows}
@app.get("/api/inbox/{accountID}/conversations")
async def getInboxConversations(accountID: str, sync: bool = False, limit: int = 300):
  with localDBSession() as c:
    c.execute("SELECT COUNT(*) FROM accountConversations WHERE accountID = ?", (accountID,))
    count = c.fetchone()[0]
  if sync or count == 0:
    await browserManager.fetchInboxConversations(accountID, limit=limit)
  with localDBSession() as c:
    c.execute("""
      SELECT * FROM accountConversations
      WHERE accountID = ?
      ORDER BY lastTime DESC, unread DESC
      LIMIT ?
    """, (accountID, limit))
    rows = [dict(r) for r in c.fetchall()]
  return {"conversations": rows, "count": len(rows)}
@app.get("/api/inbox/{accountID}/conversations/{convID}/messages")
async def getInboxMessages(accountID: str, convID: str, sync: bool = False, limit: int = 100, markRead: bool = False):
  cleanID = convID.lstrip("g")
  withG = f"g{cleanID}"
  with localDBSession() as c:
    c.execute("SELECT COUNT(*) FROM accountMessages WHERE accountID = ? AND (convID = ? OR convID = ? OR convID = ?)", (accountID, convID, cleanID, withG))
    count = c.fetchone()[0]
    c.execute("SELECT name FROM accountConversations WHERE accountID = ? AND (convID = ? OR convID = ? OR convID = ?) LIMIT 1", (accountID, convID, cleanID, withG))
    convRow = c.fetchone()
    convName = convRow["name"] if convRow else ""
  if markRead and sync:
    await browserManager.markConversationRead(accountID, convID, convName)
    await asyncio.sleep(0.35)
  elif markRead:
    asyncio.create_task(browserManager.markConversationRead(accountID, convID, convName))
  if sync or count == 0:
    await browserManager.fetchInboxMessages(accountID, convID, limit=limit)
  with localDBSession(commit=True) as c:
    c.execute("""
      SELECT * FROM (
        SELECT * FROM accountMessages
        WHERE accountID = ? AND (convID = ? OR convID = ? OR convID = ?)
        ORDER BY timestamp DESC
        LIMIT ?
      ) sub
      ORDER BY timestamp ASC
    """, (accountID, convID, cleanID, withG, limit))
    rows = [dict(r) for r in c.fetchall()]
    c.execute("UPDATE accountConversations SET unread = 0 WHERE accountID = ? AND (convID = ? OR convID = ? OR convID = ?)", (accountID, convID, cleanID, withG))
  def _isImg(s):
    return isinstance(s, str) and ("thumbUrl" in s or "rawUrl" in s or "oriUrl" in s)
  realImgTS = [
    int(r.get("timestamp") or 0)
    for r in rows
    if r.get("isMe") == 1 and not str(r.get("msgID") or "").startswith("sentLocal") and _isImg(r.get("message"))
  ]
  if realImgTS:
    rows = [
      r for r in rows
      if not (
        r.get("isMe") == 1
        and str(r.get("msgID") or "").startswith("sentLocal")
        and _isImg(r.get("message"))
        and any(abs(TS - int(r.get("timestamp") or 0)) < 25000 for TS in realImgTS)
      )
    ]
  return {"messages": rows, "count": len(rows)}
@app.post("/api/inbox/{accountID}/conversations/{convID}/send")
async def sendInboxMessageAPI(accountID: str, convID: str, req: InboxSendMessageRequest):
  try:
    res = await browserManager.sendInboxMessage(
      accountID,
      convID,
      req.text or "",
      convName=req.convName or "",
      mediaPaths=req.mediaPaths,
      contactCard=req.contactCard,
      sticker=req.sticker or "",
      stickerURL=req.stickerURL or "",
      priority=req.priority or ""
    )
    stickerLabel = "[Like]" if req.sticker == "__LIKE__" else req.sticker
    summaryTxt = req.text or (f"[{len(req.mediaPaths)} Tệp Đính Kèm]" if req.mediaPaths else "") or (f"[Danh Thiếp: {req.contactCard.get('name', '')}]" if req.contactCard else "") or ("[Nhãn Dán]" if req.stickerURL else "") or stickerLabel or "Tin Nhắn"
    await broadcastLog({
      "timestamp": datetime.datetime.now().strftime("%H:%M:%S"),
      "level": "success",
      "message": f"Đã Gửi Tin Nhắn Đến '{req.convName or convID}': {summaryTxt[:60]}...",
      "accountID": accountID,
      "event": "newInboxMsg",
      "convID": convID,
      "msg": res
    })
    from client.modules.warmupChatbot.chatbotEngine import inboxAIBot
    inboxAIBot.markManualReply(accountID, convID)
    return {"status": "success", "data": res}
  except Exception as e:
    errStr = str(e)
    low = errStr.lower()
    if "đã bị đăng xuất" in low or "target page, context or browser has been closed" in low or "target closed" in low:
      with localDBSession() as c:
        row = c.execute("SELECT status FROM accounts WHERE id = ?", (accountID,)).fetchone()
      if "đã bị đăng xuất" in low or (row and row["status"] != "loggedIn"):
        raise HTTPException(status_code=400, detail="Tài Khoản Zalo Đã Bị Đăng Xuất — Vui Lòng Quét QR Đăng Nhập Lại!")
    raise HTTPException(status_code=400, detail=f"Ko Thể Gửi Tin Nhắn: {errStr}")
@app.get("/api/inbox/{accountID}/conversations/{convID}/export")
def exportInboxMessagesCSV(accountID: str, convID: str):
  import io
  import CSV
  from fastapi.responses import Response
  cleanID = convID[1:] if convID.startswith("g") and len(convID) > 10 else convID
  altIDs = (convID, cleanID, f"g{cleanID}")
  with localDBSession() as c:
    c.execute("SELECT name FROM accountConversations WHERE accountID = ? AND convID IN (?, ?, ?) LIMIT 1", (accountID, *altIDs))
    convRow = c.fetchone()
    convName = convRow["name"] if convRow else convID
    c.execute("""
      SELECT senderName, isMe, message, timestamp
      FROM accountMessages
      WHERE accountID = ? AND convID IN (?, ?, ?)
      ORDER BY timestamp ASC
    """, (accountID, *altIDs))
    rows = c.fetchall()
  output = io.StringIO()
  writer = CSV.writer(output)
  writer.writerow(["STT", "Thời Gian", "Người Gửi", "Vai Trò", "Nội Dung Tin Nhắn"])
  for idx, r in enumerate(rows, 1):
    TS = r["timestamp"]
    TSStr = datetime.datetime.fromtimestamp(TS / 1000.0).strftime("%Y-%m-%d %H:%M:%S") if TS else ""
    role = "Tôi (Tài Khoản Zalo)" if r["isMe"] else "Đối Tác / Khách"
    sender = r["senderName"] or ("Bạn" if r["isMe"] else convName)
    writer.writerow([idx, TSStr, sender, role, r["message"]])
  CSVData = "\ufeff" + output.getvalue()
  import urllib.parse
  ASCIIName = "".join(ch for ch in convName if ch.isascii() and (ch.isalnum() or ch in (" ", "_", "-"))).strip().replace(" ", "_") or "chat"
  timeStr = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
  filenameASCII = f"chat_{ASCIIName}_{timeStr}.csv"
  filenameUTF8 = urllib.parse.quote(f"chat_{convName}_{timeStr}.csv")
  return Response(
    content=CSVData.encode("utf-8"),
    media_type="text/csv; charset=utf-8",
    headers={"Content-Disposition": f'attachment; filename="{filenameASCII}"; filename*=UTF-8\'\'{filenameUTF8}'}
  )
@app.post("/api/accounts/{accountID}/close")
async def closeAccountBrowser(accountID: str):
  await browserManager.closeAccount(accountID)
  return {"status": "success", "message": "Đã Đóng Trình Duyệt"}
@app.delete("/api/accounts/{accountID}")
async def deleteAccount(accountID: str):
  ownerID = getCurrentOwnerID()
  await browserManager.closeAccount(accountID, saveState=False)
  browserManager.removeProfileDir(accountID)
  with localDBSession(commit=True) as c:
    c.execute("DELETE FROM accounts WHERE id = ? AND userID = ?", (accountID, ownerID))
    c.execute("DELETE FROM accountFriends WHERE accountID = ?", (accountID,))
    c.execute("DELETE FROM accountGroups WHERE accountID = ?", (accountID,))
    c.execute("DELETE FROM accountConversations WHERE accountID = ?", (accountID,))
    c.execute("DELETE FROM accountMessages WHERE accountID = ?", (accountID,))
    c.execute("DELETE FROM groupFriendRequests WHERE accountID = ?", (accountID,))
    c.execute("DELETE FROM groupMessageAttempts WHERE accountID = ?", (accountID,))
  return {"status": "success", "message": "Đã Xóa Tài Khoản"}
class CreateProxyRequest(BaseModel):
  name: Optional[str] = ""
  host: Optional[str] = ""
  port: Any = None
  username: Optional[str] = ""
  password: Optional[str] = ""
  proxyType: Optional[str] = "http"
class UpdateProxyRequest(BaseModel):
  name: Optional[str] = ""
  host: Optional[str] = ""
  port: Any = None
  username: Optional[str] = ""
  password: Optional[str] = ""
  proxyType: Optional[str] = "http"
class TestProxyRequest(BaseModel):
  host: Optional[str] = ""
  port: Any = None
  username: Optional[str] = ""
  password: Optional[str] = ""
  proxyType: Optional[str] = "http"
def _sanitizeProxyErrorText(raw: str, ptype: str = "http") -> str:
  text = (raw or "").strip()
  if not text:
    return ""
  low = text.lower()
  cleanedLow = _poolMetaRE.sub(" ", low)
  if ptype in ("socks5", "socks4") and "missing dependencies for socks" in low:
    return "Thiếu Thư Viện PySocks Để Kiểm Tra SOCKS Proxy"
  if re.search(r"(?<![:\d=.])407(?![\d.])", cleanedLow) or "proxy authentication required" in low or "authentication failed" in low:
    return "Sai Username Hoặc Password Proxy (407)"
  if re.search(r"(?<![:\d=.])403(?![\d.])", cleanedLow) or "forbidden" in low:
    return "Proxy Từ Chối Truy Cập (403)"
  if re.search(r"(?<![:\d=.])502(?![\d.])", cleanedLow) or "bad gateway" in low:
    return "Máy Chủ Proxy Gặp Lỗi (502)"
  if re.search(r"(?<![:\d=.])503(?![\d.])", cleanedLow) or "service unavailable" in low:
    return "Máy Chủ Proxy Quá Tải Hoặc Ngưng Hoạt Động (503)"
  if "timed out" in low or "timeout" in low:
    return "Proxy Quá Thời Gian Phản Hồi (Timeout)"
  if "10061" in low or "connection refused" in low or "actively refused" in low:
    return "Proxy Từ Chối Kết Nối (Sai Port Hoặc Proxy Đã Tắt)"
  if "nameresolutionerror" in low or "getaddrinfo failed" in low or "failed to resolve" in low or "name or service not known" in low:
    return "Ko Tìm Thấy Địa Chỉ Host / Domain Proxy"
  if "ssl" in low or "certificate" in low:
    return "Lỗi Chứng Chỉ SSL Khi Đi Qua Proxy"
  if "wrong_version_number" in low or "invalidsocks" in low or "remotedisconnected" in low or "connectionreseterror" in low or "10054" in low:
    return "Kết Nối Bị Ngắt Hoặc Sai Giao Thức (Thử Đổi HTTP / SOCKS5)"
  if any(k in low for k in ("connectionpool", "max retries", "proxyerror", "oserror", "winerror", "traceback", "urllib3")):
    return "Ko Thể Kết Nối Tới Proxy"
  return text
def _HTTPStatusToProxyError(status_code: int) -> str:
  if status_code == 407:
    return "Sai Username Hoặc Password Proxy (407)"
  if status_code == 403:
    return "Proxy Từ Chối Truy Cập (403)"
  if status_code == 502:
    return "Máy Chủ Proxy Gặp Lỗi (502)"
  if status_code == 503:
    return "Máy Chủ Proxy Quá Tải Hoặc Ngưng Hoạt Động (503)"
  return f"Proxy Trả Về Lỗi HTTP ({status_code})"
def _formatProxyError(exc: Exception, ptype: str = "http") -> str:
  raw = str(exc or "")
  print(f"[ProxyCheck] Raw Error ({ptype}): {type(exc).__name__}: {raw}")
  res = _sanitizeProxyErrorText(raw, ptype)
  if res == raw.strip():
    return "Ko Thể Kết Nối Tới Proxy"
  return res
def _testProxyConnectionSync(host: str, port: int, ptype: str, user: str, pw: str) -> dict:
  import time as _time
  from urllib.parse import quote as _URLQuote
  import requests as _requests
  t0 = _time.time()
  scheme = "socks5h" if ptype == "socks5" else ("socks4" if ptype == "socks4" else "http")
  authPart = f"{_URLQuote(user, safe='')}:{_URLQuote(pw, safe='')}@" if user else ""
  formattedHost = f"[{host}]" if (":" in host and not host.startswith("[")) else host
  proxyURL = f"{scheme}://{authPart}{formattedHost}:{port}"
  proxies = {"http": proxyURL, "https": proxyURL}
  firstErr: Optional[str] = None
  try:
    resp = _requests.get("http://ip-api.com/json/?fields=status,country,city,isp,query", proxies=proxies, timeout=8)
    latency = int((_time.time() - t0) * 1000)
    if resp.status_code == 200:
      j = resp.json()
      if isinstance(j, dict) and j.get("status") != "fail" and j.get("query"):
        return {
          "status": "live",
          "ip": j.get("query"),
          "location": f"{j.get('city', '')}, {j.get('country', '')}".strip(", "),
          "isp": j.get("isp") or "",
          "latencyMS": latency
        }
      firstErr = "Proxy Trả Về Dữ Liệu Ko Hợp Lệ"
    else:
      firstErr = _HTTPStatusToProxyError(resp.status_code)
      if resp.status_code == 407:
        return {"status": "die", "error": firstErr}
  except Exception as e1:
    firstErr = _formatProxyError(e1, ptype)
  secondErr: Optional[str] = None
  try:
    t1 = _time.time()
    resp2 = _requests.get("https://api.ipify.org?format=json", proxies=proxies, timeout=8)
    latency = int((_time.time() - t1) * 1000)
    if resp2.status_code == 200:
      j2 = resp2.json()
      if isinstance(j2, dict) and j2.get("ip"):
        return {
          "status": "live",
          "ip": j2.get("ip"),
          "location": "",
          "isp": "",
          "latencyMS": latency
        }
      secondErr = "Proxy Trả Về Dữ Liệu Ko Hợp Lệ"
    else:
      secondErr = _HTTPStatusToProxyError(resp2.status_code)
  except Exception as e2:
    secondErr = _formatProxyError(e2, ptype)
  generic = "Ko Thể Kết Nối Tới Proxy"
  chosen = secondErr if (secondErr and (secondErr != generic or not firstErr)) else (firstErr or "Ko Phản Hồi")
  return {"status": "die", "error": chosen}
@app.get("/api/proxies")
def listProxies():
  ownerID = getCurrentOwnerID()
  with localDBSession() as c:
    c.execute("SELECT * FROM proxies WHERE userID = ? ORDER BY createdAt DESC", (ownerID,))
    rows = [dict(r) for r in c.fetchall()]
    c.execute("SELECT id, name, phone, proxyID FROM accounts WHERE proxyID IS NOT NULL AND userID = ?", (ownerID,))
    accountsByProxy: dict[str, list[dict]] = {}
    for acc in c.fetchall():
      accDict = dict(acc)
      PID = accDict.pop("proxyID", None)
      if PID:
        accountsByProxy.setdefault(PID, []).append(accDict)
    for r in rows:
      r["assignedAccounts"] = accountsByProxy.get(r["id"], [])
      if r.get("lastError"):
        r["lastError"] = _sanitizeProxyErrorText(r["lastError"], r.get("proxyType") or "http")
  return {"proxies": rows}
@app.post("/api/proxies")
def addProxy(req: CreateProxyRequest):
  proxyID = str(uuid.uuid4())
  ownerID = getCurrentOwnerID()
  with localDBSession(commit=True) as c:
    cleanName, rawHost, portInt, ptype, cleanUser, cleanPass = _validateProxyPayload(
      c, ownerID, req.name, req.host, req.port, req.proxyType or "http", req.username or "", req.password or ""
    )
    c.execute(
      "INSERT INTO proxies (id, userID, name, host, port, username, password, proxyType, createdAt) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
      (proxyID, ownerID, cleanName, rawHost, portInt, cleanUser, cleanPass, ptype, datetime.datetime.now().isoformat())
    )
  return {"status": "success", "proxyID": proxyID}
@app.post("/api/proxies/test")
async def testProxyConnection(req: TestProxyRequest):
  _, cleanHost, portInt, ptype, cleanUser, cleanPass = _validateProxyPayload(
    None, "", "", req.host, req.port, req.proxyType or "http", req.username or "", req.password or "",
    requireName=False, checkDuplicate=False,
  )
  return await asyncio.to_thread(_testProxyConnectionSync, cleanHost, portInt, ptype, cleanUser, cleanPass)
@app.put("/api/proxies/{proxyID}")
async def updateProxy(proxyID: str, req: UpdateProxyRequest):
  ownerID = getCurrentOwnerID()
  with localDBSession(commit=True) as c:
    c.execute("SELECT id FROM proxies WHERE id = ? AND userID = ?", (proxyID, ownerID))
    if not c.fetchone():
      raise HTTPException(status_code=404, detail="Ko Tìm Thấy Proxy Này")
    cleanName, rawHost, portInt, ptype, cleanUser, cleanPass = _validateProxyPayload(
      c, ownerID, req.name, req.host, req.port, req.proxyType or "http", req.username or "", req.password or "", excludeProxyID=proxyID
    )
    c.execute(
      "UPDATE proxies SET name = ?, host = ?, port = ?, username = ?, password = ?, proxyType = ?, "
      "status = 'unknown', lastIP = '', lastLocation = '', lastLatencyMS = 0, lastError = '', lastCheckedAt = '' "
      "WHERE id = ? AND userID = ?",
      (cleanName, rawHost, portInt, cleanUser, cleanPass, ptype, proxyID, ownerID)
    )
    c.execute("SELECT id FROM accounts WHERE proxyID = ? AND userID = ?", (proxyID, ownerID))
    affectedAccs = [r["id"] for r in c.fetchall()]
  for accID in affectedAccs:
    await browserManager.closeAccount(accID)
  return {"status": "success", "message": "Đã Cập Nhật Proxy Thành Công!"}
@app.post("/api/proxies/{proxyID}/check")
async def checkProxyLive(proxyID: str):
  ownerID = getCurrentOwnerID()
  with localDBSession() as c:
    c.execute("SELECT * FROM proxies WHERE id = ? AND userID = ?", (proxyID, ownerID))
    row = c.fetchone()
  if not row:
    raise HTTPException(status_code=404, detail="Ko Tìm Thấy Proxy")
  p = dict(row)
  try:
    ptype = _normalizeProxyType(p.get("proxyType"))
  except HTTPException:
    ptype = "http"
  try:
    host = _validateAndNormalizeHost(str(p.get("host") or ""))
  except HTTPException:
    checkedAt = datetime.datetime.now().isoformat()
    result = {"status": "die", "error": "Địa Chỉ Host / IP Ko Hợp Lệ", "checkedAt": checkedAt}
    with localDBSession(commit=True) as c:
      c.execute(
        "UPDATE proxies SET status = 'die', lastIP = '', lastLocation = '', lastLatencyMS = 0, lastError = ?, lastCheckedAt = ? WHERE id = ? AND userID = ?",
        (result["error"], checkedAt, proxyID, ownerID),
      )
    return result
  port = int(p["port"])
  user = (p.get("username") or "").strip()
  pw = (p.get("password") or "").strip()
  result = await asyncio.to_thread(_testProxyConnectionSync, host, port, ptype, user, pw)
  checkedAt = datetime.datetime.now().isoformat()
  statusVal = "live" if result.get("status") == "live" else "die"
  with localDBSession(commit=True) as c:
    c.execute(
      "UPDATE proxies SET status = ?, lastIP = ?, lastLocation = ?, lastLatencyMS = ?, lastError = ?, lastCheckedAt = ? WHERE id = ? AND userID = ?",
      (
        statusVal,
        result.get("ip") or "",
        result.get("location") or "",
        int(result.get("latencyMS") or 0),
        result.get("error") or "",
        checkedAt,
        proxyID,
        ownerID,
      ),
    )
  result["checkedAt"] = checkedAt
  return result
@app.delete("/api/proxies/{proxyID}")
async def deleteProxy(proxyID: str):
  ownerID = getCurrentOwnerID()
  with localDBSession(commit=True) as c:
    c.execute("SELECT id FROM proxies WHERE id = ? AND userID = ?", (proxyID, ownerID))
    if not c.fetchone():
      raise HTTPException(status_code=404, detail="Ko Tìm Thấy Proxy Này")
    c.execute("SELECT id FROM accounts WHERE proxyID = ? AND userID = ?", (proxyID, ownerID))
    affectedAccs = [r["id"] for r in c.fetchall()]
    c.execute("UPDATE accounts SET proxyID = NULL WHERE proxyID = ? AND userID = ?", (proxyID, ownerID))
    c.execute("DELETE FROM proxies WHERE id = ? AND userID = ?", (proxyID, ownerID))
  for accID in affectedAccs:
    await browserManager.closeAccount(accID)
  return {"status": "success"}
def _normalizeCampaignThreads(rawVal: Optional[Union[int, str]]) -> int:
  if rawVal is None:
    return 1
  if isinstance(rawVal, str):
    tStr = rawVal.strip().lower()
    if tStr in ("all", "auto", "byAccounts", "0", ""):
      return 0
    try:
      parsed = int(tStr)
      return 0 if parsed <= 0 else parsed
    except ValueError:
      return 1
  return 0 if int(rawVal) <= 0 else int(rawVal)
def _validateCampaignThreads(threads: int, accountCount: int):
  if threads > 0 and accountCount > 0 and threads > accountCount:
    raise HTTPException(
      status_code=400,
      detail=f"Số Luồng Chạy ({threads}) Ko Được Lớn Hơn Số Tài Khoản Đã Chọn ({accountCount})"
    )
def _normalizeCampaignDailyLimit(rawLimit: Optional[int]) -> int:
  return max(1, min(130, int(rawLimit or 40)))
class CampaignImageItem(BaseModel):
  filename: str
  base64: str
class CreateCampaignRequest(BaseModel):
  name: str
  campaignType: str = "sendPhoneFriend"
  spintaxContent: str
  selectedAccounts: List[str]
  phonesData: str
  delayMin: int = 25
  delayMax: int = 50
  dailyLimit: int = 40
  threads: Optional[Union[int, str]] = 1
  autoAddFriend: bool = True
  friendMessage: Optional[str] = ""
  autoRename: bool = True
  autoTag: Optional[str] = ""
  dataSplitMode: Optional[str] = "split"
  scheduledAt: Optional[str] = ""
  imageBase64: Optional[str] = ""
  imageFilename: Optional[str] = ""
  images: Optional[List[CampaignImageItem]] = None
  mediaPaths: Optional[List[str]] = None
  isHeadless: Optional[bool] = False
class UpdateCampaignRequest(BaseModel):
  name: str
  spintaxContent: str
  selectedAccounts: List[str]
  delayMin: int = 25
  delayMax: int = 50
  dailyLimit: int = 40
  threads: Optional[Union[int, str]] = 1
  autoAddFriend: bool = True
  friendMessage: Optional[str] = ""
  autoRename: bool = True
  autoTag: Optional[str] = ""
  dataSplitMode: Optional[str] = "split"
  scheduledAt: Optional[str] = ""
  mediaPaths: Optional[List[str]] = None
  isHeadless: Optional[bool] = False
  phonesData: Optional[str] = None
@app.post("/api/campaigns/uploadMedia")
async def uploadCampaignMediaEndpoint(request: Request, filename: str = "media.bin"):
  import urllib.parse
  from client.core.paths import dataDir
  imgDir = os.path.join(dataDir, "campaignImages")
  os.makedirs(imgDir, exist_ok=True)
  videoExts = {'.mp4', '.mov', '.avi', '.mkv', '.webm', '.m4v', '.flv', '.wmv', '.3gp', '.video'}
  content = await request.body()
  safeOrig = os.path.basename(filename or "media.bin")
  baseName, ext = os.path.splitext(safeOrig)
  extLower = ext.lower()
  isMP4Header = len(content) > 12 and content[4:8] in (b'ftyp', b'moov', b'wide', b'mdat')
  isMkvHeader = len(content) > 4 and content[:4] == b'\x1a\x45\xdf\xa3'
  isAviHeader = len(content) > 12 and content[:4] == b'RIFF' and content[8:12] == b'AVI '
  isVideo = (extLower in videoExts) or isMP4Header or isMkvHeader or isAviHeader
  if isVideo and extLower in ('.video', '', '.bin', '.dat'):
    extLower = '.mp4'
    safeOrig = f"{baseName}.mp4"
  UID = uuid.uuid4().hex[:10]
  safeName = f"{UID}_{safeOrig}"
  savePath = os.path.join(imgDir, safeName)
  with open(savePath, "wb") as outF:
    outF.write(content)
  imageExts = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp', '.jxl', '.svg'}
  if isVideo:
    fileType = "video"
  elif extLower in imageExts or (len(content) > 4 and (content[:3] == b'\xff\xd8\xff' or content[:8] == b'\x89PNG\r\n\x1a\n' or content[:4] in (b'GIF8', b'RIFF'))):
    fileType = "image"
  else:
    fileType = "file"
  sizeMB = round(len(content) / (1024 * 1024), 2)
  previewURL = f"/api/campaigns/mediaPreview?path={urllib.parse.quote(savePath)}"
  item = {
    "filename": safeOrig,
    "path": savePath,
    "type": fileType,
    "sizeMB": sizeMB,
    "sizeBytes": len(content),
    "previewURL": previewURL
  }
  return {"status": "success", "file": item, "files": [item]}
@app.get("/api/campaigns/mediaPreview")
def getCampaignMediaPreview(path: str):
  from client.core.paths import dataDir
  if not path:
    raise HTTPException(status_code=404, detail="Ko Tìm Thấy Tệp Media")
  allowedRoot = os.path.realpath(dataDir)
  realPath = os.path.realpath(path)
  if os.path.commonpath([allowedRoot, realPath]) != allowedRoot or not os.path.isfile(realPath):
    raise HTTPException(status_code=403, detail="Đường Dẫn Media Ko Hợp Lệ")
  ext = os.path.splitext(realPath)[1].lower()
  if ext in (".mp4", ".video", ".m4v"):
    return FileResponse(realPath, media_type="video/mp4")
  elif ext == ".mov":
    return FileResponse(realPath, media_type="video/quicktime")
  elif ext == ".webm":
    return FileResponse(realPath, media_type="video/webm")
  return FileResponse(realPath)
def _normalizePhone(rawPhone: str) -> str:
  p = rawPhone.strip().replace(" ", "").replace(".", "").replace("-", "")
  if p.startswith("+84"):
    p = "0" + p[3:]
  elif p.startswith("84") and len(p) == 11:
    p = "0" + p[2:]
  return p
def _saveCampaignImages(campID: str, images: Optional[List[CampaignImageItem]], singleB64: str = "", singleName: str = "") -> str:
  import base64
  from client.core.paths import dataDir
  items = list(images or [])
  if not items and singleB64:
    items.append(CampaignImageItem(filename=singleName or "image.png", base64=singleB64))
  if not items:
    return ""
  imgDir = os.path.join(dataDir, "campaignImages")
  os.makedirs(imgDir, exist_ok=True)
  savedPaths = []
  for idx, item in enumerate(items):
    try:
      rawB64 = item.base64
      if not rawB64:
        continue
      ext = os.path.splitext(item.filename or f"img_{idx}.png")[1].lower() or ".png"
      if "," in rawB64:
        rawB64 = rawB64.split(",", 1)[1]
      imgBytes = base64.b64decode(rawB64)
      savePath = os.path.join(imgDir, f"{campID}_{idx}{ext}")
      with open(savePath, "wb") as f:
        f.write(imgBytes)
      savedPaths.append(savePath)
    except Exception:
      continue
  return json.dumps(savedPaths, ensure_ascii=False) if savedPaths else ""
@app.get("/api/campaigns")
def listCampaigns():
  ownerID = getCurrentOwnerID()
  with localDBSession() as c:
    c.execute('''
      SELECT c.*,
        (SELECT COUNT(*) FROM campaignTargets t WHERE t.campaignID = c.id) as totalTargets,
        (SELECT COUNT(*) FROM campaignTargets t WHERE t.campaignID = c.id AND t.status = 'sent') as sentCount,
        (SELECT COUNT(*) FROM campaignTargets t WHERE t.campaignID = c.id AND t.status = 'strangerBlocked') as strangerBlockedCount,
        (SELECT COUNT(*) FROM campaignTargets t WHERE t.campaignID = c.id AND t.status = 'noZalo') as noZaloCount,
        (SELECT COUNT(*) FROM campaignTargets t WHERE t.campaignID = c.id AND t.status = 'failed') as failedCount
      FROM campaigns c
      WHERE c.userID = ?
      ORDER BY c.createdAt DESC
    ''', (ownerID,))
    rows = [dict(r) for r in c.fetchall()]
  return {"campaigns": rows}
@app.get("/api/campaigns/{campaignID}")
def getCampaignDetailEndpoint(campaignID: str):
  ownerID = getCurrentOwnerID()
  with localDBSession() as c:
    c.execute("SELECT * FROM campaigns WHERE id = ? AND userID = ?", (campaignID, ownerID))
    row = c.fetchone()
    if not row:
      raise HTTPException(status_code=404, detail="Ko Tìm Thấy Chiến Dịch")
    camp = dict(row)
    c.execute("SELECT targetPhone, targetName, status, resultMessage FROM campaignTargets WHERE campaignID = ?", (campaignID,))
    camp["targets"] = [dict(t) for t in c.fetchall()]
  return {"campaign": camp}
def _validateLoggedInAccounts(c, accountIDs: List[str]):
  cleanIDs = [accountID for accountID in (accountIDs or []) if accountID]
  if not cleanIDs:
    raise HTTPException(status_code=400, detail="Vui Lòng Chọn Ít Nhất 1 Tài Khoản Đã Đăng Nhập!")
  placeholders = ",".join("?" for _ in cleanIDs)
  c.execute(f"SELECT id, status FROM accounts WHERE id IN ({placeholders})", cleanIDs)
  statusMap = {r["id"]: r["status"] for r in c.fetchall()}
  if any(statusMap.get(accountID) != "loggedIn" for accountID in cleanIDs):
    raise HTTPException(status_code=400, detail="Ko Thể Chọn Tài Khoản Chưa Đăng Nhập Cho Chiến Dịch!")
@app.put("/api/campaigns/{campaignID}")
def updateCampaignEndpoint(campaignID: str, req: UpdateCampaignRequest):
  splitMode = (req.dataSplitMode or "split").strip().lower()
  dailyLimit = _normalizeCampaignDailyLimit(req.dailyLimit)
  threads = _normalizeCampaignThreads(req.threads)
  _validateCampaignThreads(threads, len(req.selectedAccounts or []))
  ownerID = getCurrentOwnerID()
  with localDBSession(commit=True) as c:
    c.execute("SELECT * FROM campaigns WHERE id = ? AND userID = ?", (campaignID, ownerID))
    existing = c.fetchone()
    if not existing:
      raise HTTPException(status_code=404, detail="Ko Tìm Thấy Chiến Dịch")
    _validateLoggedInAccounts(c, req.selectedAccounts)
    mediaJson = json.dumps(req.mediaPaths, ensure_ascii=False) if req.mediaPaths is not None else existing["imagePath"]
    c.execute('''
      UPDATE campaigns
      SET name = ?, spintaxContent = ?, selectedAccounts = ?, delayMin = ?, delayMax = ?, dailyLimit = ?, threads = ?,
        autoAddFriend = ?, friendMessage = ?, autoRename = ?, autoTag = ?, imagePath = ?, dataSplitMode = ?,
        scheduledAt = ?, isHeadless = ?
      WHERE id = ?
    ''', (
      req.name, req.spintaxContent, json.dumps(req.selectedAccounts), req.delayMin, req.delayMax, dailyLimit, threads,
      int(req.autoAddFriend), (req.friendMessage or "").strip(), int(req.autoRename), (req.autoTag or "").strip(), mediaJson,
      splitMode, (req.scheduledAt or "").strip(), int(bool(getattr(req, 'isHeadless', False))),
      campaignID
    ))
    if req.phonesData is not None and req.phonesData.strip():
      c.execute("DELETE FROM campaignTargets WHERE campaignID = ? AND status = 'pending'", (campaignID,))
      lines = req.phonesData.strip().split("\n")
      targetsBatch = []
      c.execute("SELECT targetPhone FROM campaignTargets WHERE campaignID = ?", (campaignID,))
      seenPhones = {r["targetPhone"] for r in c.fetchall()}
      for line in lines:
        line = line.strip()
        if not line:
          continue
        parts = line.split("|")
        phone = _normalizePhone(parts[0])
        name = parts[1].strip() if len(parts) > 1 else ""
        if phone and phone not in seenPhones:
          seenPhones.add(phone)
          if splitMode == "all" and len(req.selectedAccounts) > 1:
            for accID in req.selectedAccounts:
              targetsBatch.append((str(uuid.uuid4()), campaignID, phone, name, accID, 'pending'))
          else:
            targetsBatch.append((str(uuid.uuid4()), campaignID, phone, name, None, 'pending'))
      if targetsBatch:
        c.executemany("INSERT INTO campaignTargets (id, campaignID, targetPhone, targetName, assignedAccountID, status) VALUES (?, ?, ?, ?, ?, ?)", targetsBatch)
        c.execute("UPDATE campaigns SET status = 'incomplete' WHERE id = ? AND status = 'completed'", (campaignID,))
  return {"status": "success", "message": "Đã Cập Nhật Chiến Dịch Thành Công!"}
@app.post("/api/campaigns")
def createCampaign(req: CreateCampaignRequest):
  campID = str(uuid.uuid4())
  now = datetime.datetime.now().isoformat()
  if req.mediaPaths is not None:
    imagePath = json.dumps(req.mediaPaths, ensure_ascii=False) if req.mediaPaths else ""
  else:
    imagePath = _saveCampaignImages(campID, req.images, req.imageBase64 or "", req.imageFilename or "")
  splitMode = (req.dataSplitMode or "split").strip().lower()
  schedTime = (req.scheduledAt or "").strip()
  initialStatus = "scheduled" if schedTime else "idle"
  friendMsg = (req.friendMessage or "").strip()
  dailyLimit = _normalizeCampaignDailyLimit(req.dailyLimit)
  threads = _normalizeCampaignThreads(req.threads)
  _validateCampaignThreads(threads, len(req.selectedAccounts or []))
  lines = req.phonesData.strip().split("\n")
  targetsBatch = []
  seenPhones = set()
  duplicatesSkipped = 0
  for line in lines:
    line = line.strip()
    if not line:
      continue
    parts = line.split("|")
    phone = _normalizePhone(parts[0])
    name = parts[1].strip() if len(parts) > 1 else ""
    if phone:
      if phone in seenPhones:
        duplicatesSkipped += 1
        continue
      seenPhones.add(phone)
      if splitMode == "all" and len(req.selectedAccounts) > 1:
        for accID in req.selectedAccounts:
          targetsBatch.append((str(uuid.uuid4()), campID, phone, name, accID, 'pending'))
      else:
        targetsBatch.append((str(uuid.uuid4()), campID, phone, name, None, 'pending'))
  ownerID = getCurrentOwnerID()
  with localDBSession(commit=True) as c:
    _validateLoggedInAccounts(c, req.selectedAccounts)
    c.execute(
      "INSERT INTO campaigns (id, userID, name, campaignType, spintaxContent, selectedAccounts, delayMin, delayMax, dailyLimit, threads, autoAddFriend, friendMessage, autoRename, autoTag, imagePath, dataSplitMode, scheduledAt, isHeadless, status, createdAt) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
      (campID, ownerID, req.name, (req.campaignType or "sendPhoneFriend").strip().lower(), req.spintaxContent, json.dumps(req.selectedAccounts), req.delayMin, req.delayMax, dailyLimit, threads, int(req.autoAddFriend), friendMsg, int(req.autoRename), (req.autoTag or "").strip(), imagePath, splitMode, schedTime, int(bool(getattr(req, 'isHeadless', False))), initialStatus, now)
    )
    if targetsBatch:
      c.executemany("INSERT INTO campaignTargets (id, campaignID, targetPhone, targetName, assignedAccountID, status) VALUES (?, ?, ?, ?, ?, ?)", targetsBatch)
  return {
    "status": "success",
    "campaignID": campID,
    "totalTargets": len(targetsBatch),
    "duplicatesSkipped": duplicatesSkipped
  }
@app.delete("/api/campaigns/{campaignID}")
def deleteCampaignEndpoint(campaignID: str):
  ownerID = getCurrentOwnerID()
  with localDBSession(commit=True) as c:
    c.execute("SELECT id FROM campaigns WHERE id = ? AND userID = ?", (campaignID, ownerID))
    if not c.fetchone():
      raise HTTPException(status_code=404, detail="Ko Tìm Thấy Chiến Dịch")
    c.execute("DELETE FROM campaignTargets WHERE campaignID = ?", (campaignID,))
    c.execute("DELETE FROM campaigns WHERE id = ? AND userID = ?", (campaignID, ownerID))
  return {"status": "success", "message": "Đã Xóa Chiến Dịch"}
@app.post("/api/campaigns/{campaignID}/start")
async def startCampaignEndpoint(campaignID: str):
  requireValidLicense()
  if groupFriendJobs.busy:
    raise HTTPException(status_code=409, detail="Đang Quét Hoặc Kết Bạn Nhóm. Dừng Tiến Trình Đó Trước Khi Chạy Chiến Dịch")
  if zaloEngine.is_running:
    raise HTTPException(status_code=400, detail="Đang Có 1 Chiến Dịch Khác Đang Chạy. Vui Lòng Dừng Trước Khi Chạy Chiến Dịch Mới!")
  with localDBSession() as c:
    c.execute("SELECT id, name, selectedAccounts FROM campaigns WHERE id = ?", (campaignID,))
    campRow = c.fetchone()
    if not campRow:
      raise HTTPException(status_code=404, detail="Ko Tìm Thấy Chiến Dịch!")
    c.execute("SELECT COUNT(*) FROM campaignTargets WHERE campaignID = ? AND status = 'pending'", (campaignID,))
    pendingCount = c.fetchone()[0]
    if pendingCount == 0:
      raise HTTPException(status_code=400, detail="Chiến Dịch Không Còn SĐT Nào Ở Trạng Thái Chờ Gửi!")
    try:
      rawIDs = json.loads(campRow["selectedAccounts"] or "[]")
    except Exception:
      rawIDs = []
    validIDs = []
    loggedOutLabels = []
    if rawIDs:
      placeholders = ",".join("?" for _ in rawIDs)
      c.execute(f"SELECT id, name, phone, status FROM accounts WHERE id IN ({placeholders})", rawIDs)
      rowMap = {str(r["id"]): dict(r) for r in c.fetchall()}
      for accountID in rawIDs:
        r = rowMap.get(str(accountID))
        if r and (r.get("status") or "") == "loggedIn":
          validIDs.append(str(accountID))
        else:
          label = ((r.get("name") or r.get("phone")) if r else str(accountID)[:6]) or str(accountID)[:6]
          loggedOutLabels.append(str(label).strip())
    if not validIDs:
      detailMsg = (
        f"Tất Cả Tài Khoản Trong Chiến Dịch [{', '.join(loggedOutLabels)}] Đều Chưa Đăng Nhập!"
        if loggedOutLabels
        else "Chiến Dịch Chưa Chọn Tài Khoản Zalo Nào!"
      )
      raise HTTPException(status_code=400, detail=detailMsg)
  asyncio.create_task(zaloEngine.runCampaign(campaignID))
  return {"status": "success", "message": "Đã Bắt Đầu Chạy Chiến Dịch"}
@app.post("/api/campaigns/{campaignID}/stop")
async def stopCampaignEndpoint(campaignID: str):
  zaloEngine.stopCampaign()
  try:
    await zaloEngine.closeCampaignBrowsers()
  except Exception:
    pass
  with localDBSession(commit=True) as c:
    c.execute("UPDATE campaigns SET status = 'paused' WHERE id = ?", (campaignID,))
  return {"status": "success", "message": "Đã Tạm Dừng Chiến Dịch & Đóng Trình Duyệt Chrome Của Chiến Dịch"}
class AppendDataRequest(BaseModel):
  phonesData: str
@app.post("/api/campaigns/{campaignID}/appendData")
def appendCampaignData(campaignID: str, req: AppendDataRequest):
  with localDBSession(commit=True) as c:
    c.execute("SELECT targetPhone FROM campaignTargets WHERE campaignID = ?", (campaignID,))
    seenPhones = {r["targetPhone"] for r in c.fetchall() if r["targetPhone"]}
    lines = req.phonesData.strip().split("\n")
    targetsBatch = []
    duplicatesSkipped = 0
    for line in lines:
      line = line.strip()
      if not line:
        continue
      parts = line.split("|")
      phone = _normalizePhone(parts[0])
      name = parts[1].strip() if len(parts) > 1 else ""
      if phone:
        if phone in seenPhones:
          duplicatesSkipped += 1
          continue
        seenPhones.add(phone)
        targetsBatch.append((str(uuid.uuid4()), campaignID, phone, name, 'pending'))
    if targetsBatch:
      c.executemany("INSERT INTO campaignTargets (id, campaignID, targetPhone, targetName, status) VALUES (?, ?, ?, ?, ?)", targetsBatch)
      c.execute("UPDATE campaigns SET status = 'incomplete' WHERE id = ? AND status = 'completed'", (campaignID,))
  return {"status": "success", "addedCount": len(targetsBatch), "duplicatesSkipped": duplicatesSkipped}
class CloneCampaignRequest(BaseModel):
  newName: str
  filterStatus: str
@app.post("/api/campaigns/{campaignID}/cloneFromFilter")
def cloneCampaignFromFilter(campaignID: str, req: CloneCampaignRequest):
  filterStatus = req.filterStatus.strip().lower()
  newID = str(uuid.uuid4())
  now = datetime.datetime.now().isoformat()
  ownerID = getCurrentOwnerID()
  with localDBSession(commit=True) as c:
    c.execute("SELECT * FROM campaigns WHERE id = ? AND userID = ?", (campaignID, ownerID))
    parent = c.fetchone()
    if not parent:
      raise HTTPException(status_code=404, detail="Ko Tìm Thấy Chiến Dịch Gốc")
    c.execute("SELECT targetPhone, targetName FROM campaignTargets WHERE campaignID = ? AND status = ?", (campaignID, filterStatus))
    targets = c.fetchall()
    if not targets:
      raise HTTPException(status_code=400, detail=f"Ko Có Số Điện Thoại Nào Thỏa Mãn Trạng Thái '{filterStatus}'")
    c.execute(
      "INSERT INTO campaigns (id, userID, name, campaignType, spintaxContent, selectedAccounts, delayMin, delayMax, dailyLimit, autoAddFriend, autoRename, status, createdAt) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'idle', ?)",
      (newID, ownerID, req.newName, parent["campaignType"], parent["spintaxContent"], parent["selectedAccounts"], parent["delayMin"], parent["delayMax"], parent["dailyLimit"], parent["autoAddFriend"], parent["autoRename"], now)
    )
    newBatch = [(str(uuid.uuid4()), newID, t["targetPhone"], t["targetName"], 'pending') for t in targets]
    c.executemany("INSERT INTO campaignTargets (id, campaignID, targetPhone, targetName, status) VALUES (?, ?, ?, ?, ?)", newBatch)
  return {"status": "success", "newCampaignID": newID, "clonedCount": len(newBatch)}
@app.get("/api/campaigns/{campaignID}/targets")
def getCampaignTargets(campaignID: str):
  with localDBSession() as c:
    c.execute("SELECT * FROM campaignTargets WHERE campaignID = ?", (campaignID,))
    targets = [dict(t) for t in c.fetchall()]
  return {"targets": targets}
from client.modules.groupManagement.scrapeRoutes import router as groupScrapeRouter, groupFriendJobs
from client.modules.groupManagement.actionsRoutes import router as groupActionsRouter
from client.modules.groupManagement.messageRoutes import router as groupMessageRouter
from client.modules.friendCare.growthRoutes import router as friendGrowthRouter
from client.modules.warmupChatbot.chatbotRoutes import router as chatbotRouter
from client.modules.friendCare.careRoutes import router as friendCareRouter
from client.modules.warmupChatbot.AIRoutes import router as AIScriptsRouter
from client.modules.warmupChatbot.warmupRoutes import router as warmupRouter
app.include_router(groupScrapeRouter)
app.include_router(groupActionsRouter)
app.include_router(groupMessageRouter)
app.include_router(friendCareRouter)
app.include_router(friendGrowthRouter)
app.include_router(warmupRouter)
app.include_router(chatbotRouter)
app.include_router(AIScriptsRouter)
@app.post("/api/tools/spintaxTest")
def testSpintax(data: dict):
  template = data.get("template", "")
  sample = personalizeText(template, name="Nguyễn Văn A", phone="0912345678")
  return {"result": sample}
class DesktopNotifyRequest(BaseModel):
  title: str
  body: str = ""
  silent: bool = False
_zaloProAUMID = "ADA.ZaloAutomator.Desktop"
_AUMIDRegistered = False
def _ensureWindowsAUMID(iconPath: str = ""):
  global _AUMIDRegistered
  if _AUMIDRegistered or sys.platform != "win32":
    return
  try:
    import winreg
    keyPath = rf"Software\Classes\AppUserModelId\{_zaloProAUMID}"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, keyPath) as k:
      winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, "ADA Zalo Automator")
      winreg.SetValueEx(k, "IconBackgroundColor", 0, winreg.REG_SZ, "FF1D4ED8")
      if iconPath and os.path.isfile(iconPath):
        winreg.SetValueEx(k, "IconUri", 0, winreg.REG_SZ, os.path.abspath(iconPath))
    _AUMIDRegistered = True
  except Exception:
    pass
_winToastPS = r"""
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$title = [System.Security.SecurityElement]::Escape($env:zaloProToastTitle)
$body = [System.Security.SecurityElement]::Escape($env:zaloProToastBody)
$icon = $env:zaloProToastIcon
$silent = $env:zaloProToastSilent -eq '1'
$appId = $env:zaloProToastAUMID
if (-not $appId) { $appId = 'ADA.ZaloAutomator.Desktop' }
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
$imgXml = if ($icon -and (Test-Path $icon)) { "<image placement='appLogoOverride' src='file:///$($icon -replace '\\','/')'/>" } else { "" }
$audioXml = if ($silent) { "<audio silent='true'/>" } else { "" }
$xmlStr = "<toast><visual><binding template='ToastGeneric'>$imgXml<text>$title</text><text>$body</text></binding></visual>$audioXml</toast>"
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml($xmlStr)
$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show($toast)
"""
def _dispatchWindowsNativeToast(title: str, body: str, silent: bool = False) -> bool:
  if sys.platform != "win32":
    return False
  try:
    import subprocess
    iconPath = (
      findServerStatic("adaFavicon.png")
      or findServerStatic("adaFavicon.ico")
      or findServerStatic("logo192.png")
      or findServerStatic("favicon.ico")
      or findUIAsset("icon.png")
      or findUIAsset("icon.ico")
      or ""
    )
    absIcon = os.path.abspath(iconPath) if iconPath else ""
    _ensureWindowsAUMID(absIcon)
    env = os.environ.copy()
    env["zaloProToastTitle"] = (title or "ADA Zalo Automator")[:120]
    env["zaloProToastBody"] = (body or "")[:240]
    env["zaloProToastSilent"] = "1" if silent else "0"
    env["zaloProToastIcon"] = absIcon
    env["zaloProToastAUMID"] = _zaloProAUMID
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    subprocess.Popen(
      ["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", _winToastPS],
      env=env,
      stdout=subprocess.devnull,
      stderr=subprocess.devnull,
      creationflags=creationflags,
    )
    return True
  except Exception:
    return False
@app.post("/api/notifications/desktop")
async def triggerDesktopNotification(req: DesktopNotifyRequest):
  OK = _dispatchWindowsNativeToast(req.title, req.body, silent=req.silent)
  return {"status": "success" if OK else "unsupported"}
def _UISearchRoots():
  roots = []
  if getattr(sys, "frozen", False):
    EXEDir = os.path.dirname(sys.executable)
    baseDir = getattr(sys, "_MEIPASS", EXEDir)
    roots.extend([
      os.path.join(EXEDir, "client", "ui", "out"),
      os.path.join(EXEDir, "client", "ui"),
      os.path.join(EXEDir, "ui", "out"),
      os.path.join(EXEDir, "ui"),
      EXEDir,
      os.path.join(baseDir, "client", "ui", "out"),
      os.path.join(baseDir, "client", "ui"),
      os.path.join(baseDir, "ui", "out"),
      os.path.join(baseDir, "ui"),
      baseDir,
    ])
  curDir = os.path.dirname(os.path.abspath(__file__))
  clientDir = os.path.dirname(curDir)
  rootDir = os.path.dirname(clientDir)
  roots.extend([
    os.path.join(clientDir, "ui", "out"),
    os.path.join(clientDir, "ui"),
    os.path.join(clientDir, "ui", "public"),
    clientDir,
    rootDir,
    os.path.join(os.getcwd(), "client", "ui", "out"),
    os.path.join(os.getcwd(), "client", "ui"),
    os.path.join(os.getcwd(), "client", "ui", "public"),
    os.getcwd(),
  ])
  return roots
def findUIAsset(filename: str = "index.html"):
  relClean = filename.lstrip("/\\")
  if ".." in relClean.replace("\\", "/").split("/"):
    return None
  for root in _UISearchRoots():
    p = os.path.join(root, relClean)
    if os.path.isfile(p):
      return p
  return None
def findUIFile():
  return findUIAsset("index.html")
def _serverStaticRoots():
  roots = []
  if getattr(sys, "frozen", False):
    EXEDir = os.path.dirname(sys.executable)
    baseDir = getattr(sys, "_MEIPASS", EXEDir)
    roots.extend([
      os.path.join(EXEDir, "server", "static"),
      os.path.join(baseDir, "server", "static"),
    ])
  curDir = os.path.dirname(os.path.abspath(__file__))
  rootDir = os.path.dirname(os.path.dirname(curDir))
  roots.extend([
    os.path.join(rootDir, "server", "static"),
    os.path.join(os.getcwd(), "server", "static"),
  ])
  return roots
def findServerStatic(filename: str):
  relClean = filename.lstrip("/\\")
  if ".." in relClean.replace("\\", "/").split("/"):
    return None
  for root in _serverStaticRoots():
    p = os.path.join(root, relClean)
    if os.path.isfile(p):
      return p
  return None
@app.get("/_next/{asset_path:path}")
def serveNextAssets(assetPath: str):
  p = findUIAsset(os.path.join("_next", assetPath))
  if p:
    return FileResponse(p)
  raise HTTPException(status_code=404, detail="Asset Not Found")
@app.get("/icon.png")
def serveIconPNG():
  p = findServerStatic("adaLogo192.png") or findServerStatic("logo192.png")
  if p:
    return FileResponse(p, media_type="image/png")
  raise HTTPException(status_code=404, detail="Icon Not Found")
@app.get("/favicon.png")
def serveFaviconPNG():
  p = findServerStatic("adaLogo96.png") or findServerStatic("logo96.png")
  if p:
    return FileResponse(p, media_type="image/png")
  raise HTTPException(status_code=404, detail="Favicon Not Found")
@app.get("/favicon.ico")
def serveFaviconIco():
  p = findServerStatic("adaFavicon.ico") or findServerStatic("favicon.ico")
  if p:
    return FileResponse(p, media_type="image/x-icon")
  raise HTTPException(status_code=404, detail="Favicon Not Found")
@app.get("/icon.ico")
def serveIconIco():
  p = findServerStatic("adaFavicon.ico") or findServerStatic("favicon.ico")
  if p:
    return FileResponse(p, media_type="image/x-icon")
  raise HTTPException(status_code=404, detail="Icon Not Found")
@app.get("/appleTouchIcon.png")
def serveAppleTouchIcon():
  p = findServerStatic("adaAppleTouchIcon.png") or findServerStatic("appleTouchIcon.png")
  if p:
    return FileResponse(p, media_type="image/png")
  raise HTTPException(status_code=404, detail="Icon Not Found")
@app.get("/", response_class=HTMLResponse)
def serveUI():
  UIPath = findUIFile()
  if UIPath and os.path.exists(UIPath):
    with open(UIPath, "r", encoding="utf-8") as f:
      return HTMLResponse(content=f.read(), headers=_HTMLNoCacheHeaders)
  return HTMLResponse(content="<h1>ADA Zalo Automator...</h1>", headers=_HTMLNoCacheHeaders)