from client.core.HWID import getHardwareID, getComputerName
from client.core.paths import dataDir
import threading
import datetime
import requests
import base64
import json
import os
sessionFile = os.path.join(dataDir, "session.json")
def _parseUTC(ISOStr: str) -> datetime.datetime:
  dt = datetime.datetime.fromisoformat(ISOStr)
  return dt if dt.tzinfo else dt.replace(tzinfo=datetime.timezone.utc)
def _extractJWTPayload(token: str) -> dict:
  try:
    parts = str(token or "").strip().split(".")
    if len(parts) < 2:
      return {}
    b64 = parts[1] + "=" * (-len(parts[1]) % 4)
    return json.loads(base64.urlsafe_b64decode(b64).decode("utf-8"))
  except Exception:
    return {}
class LicenseManager:
  def __init__(self, serverURL: str = ""):
    self.HWID = getHardwareID()
    self.deviceName = getComputerName()
    self.sessionData = self._loadSession()
    envURL = os.getenv("serverURL")
    if envURL:
      self.serverURL = envURL.strip().rstrip("/")
    elif self.sessionData and self.sessionData.get("serverURL"):
      self.serverURL = str(self.sessionData.get("serverURL")).strip().rstrip("/")
    else:
      self.serverURL = (serverURL or "").strip().rstrip("/")
    self.isValid = False
    self.revokedReason = ""
    self.notices = []
    self.maxZaloAccounts = 3
    self.expireDate = None
    self.heartbeatThread = None
    self.WSThread = None
    self._stopHeartbeat = threading.Event()
    self._WSGen = 0
    self.onChange = None
    self.onAppUpdate = None
    if self.sessionData and "licenseToken" in self.sessionData:
      self._applySession(self.sessionData)
      if self.isValid:
        self.startHeartbeat()
  def _notifyChange(self):
    cb = self.onChange
    if callable(cb):
      try:
        cb()
      except Exception:
        pass
  def _notifyAppUpdate(self, data: dict):
    cb = self.onAppUpdate
    if callable(cb):
      try:
        cb(data)
      except Exception:
        pass
  def _stopAllAutomation(self):
    try:
      from client.automation.zaloEngine import zaloEngine
      zaloEngine.stopCampaign()
      zaloEngine.stopWarmup()
    except Exception:
      pass
    try:
      from client.modules.warmupChatbot.chatbotEngine import inboxAIBot
      inboxAIBot.running = False
      if inboxAIBot._task and not inboxAIBot._task.done():
        loop = inboxAIBot._task.get_loop()
        if loop.is_running():
          loop.call_soon_threadsafe(inboxAIBot._task.cancel)
      inboxAIBot._notifyStatus()
    except Exception:
      pass
    try:
      from client.modules.groupManagement.messageRoutes import groupMessageJobs
      from client.modules.groupManagement.scrapeRoutes import groupFriendJobs
      for mgr in (groupFriendJobs, groupMessageJobs):
        for jobID in list(getattr(mgr, "jobs", {}).keys()):
          try:
            mgr.stop(jobID)
          except Exception:
            pass
    except Exception:
      pass
  def _loadSession(self) -> dict:
    os.makedirs(dataDir, exist_ok=True)
    if os.path.exists(sessionFile):
      try:
        with open(sessionFile, "r", encoding="utf-8") as f:
          return json.load(f)
      except Exception:
        pass
    return {}
  def _saveSession(self, data: dict):
    os.makedirs(dataDir, exist_ok=True)
    with open(sessionFile, "w", encoding="utf-8") as f:
      json.dump(data, f, ensure_ascii=False, indent=2)
  def _applySession(self, data: dict):
    sessionHWID = str(data.get("HWID") or "").strip()
    if not sessionHWID or sessionHWID != self.HWID:
      self.isValid = False
      self.revokedReason = "Phiên Bản Quyền Ko Thuộc Về Thiết Bị (HWID) Này. Vui Lòng Đăng Nhập Lại!"
      return
    token = str(data.get("licenseToken") or "").strip()
    if token:
      payload = _extractJWTPayload(token)
      tokenHWID = str(payload.get("HWID") or "").strip()
      if tokenHWID and tokenHWID != self.HWID:
        self.isValid = False
        self.revokedReason = "Token Bản Quyền Ko Khớp Với Thiết Bị (HWID) Này. Vui Lòng Đăng Nhập Lại!"
        return
    self.isValid = True
    self.revokedReason = ""
    self.maxZaloAccounts = data.get("maxZaloAccounts", 3)
    self.expireDate = data.get("expireDate")
    if self.expireDate:
      try:
        if _parseUTC(self.expireDate) < datetime.datetime.now(datetime.timezone.utc):
          self.isValid = False
          self.revokedReason = "Gói Cước Bản Quyền Đã Hết Hạn. Vui Lòng Gia Hạn Hoặc Đăng Nhập Tài Khoản Khác."
      except Exception:
        self.isValid = False
        self.revokedReason = "Thông Tin Thời Hạn Bản Quyền Ko Hợp Lệ."
  def loginAndVerify(self, email: str, password: str, serverURL: str = None) -> dict:
    if serverURL:
      self.serverURL = serverURL.strip().rstrip("/")
    if not self.serverURL:
      return {"success": False, "message": "Thiếu Địa Chỉ Máy Chủ Xác Thực (Server URL)"}
    URL = f"{self.serverURL}/api/license/verify"
    payload = {
      "email": email.strip().lower(),
      "password": password,
      "HWID": self.HWID,
      "deviceName": self.deviceName
    }
    try:
      resp = requests.post(URL, json=payload, timeout=10)
      if resp.status_code == 200:
        data = resp.json()
        self.sessionData = {
          "email": email.strip().lower(),
          "licenseToken": data["licenseToken"],
          "maxZaloAccounts": data["maxZaloAccounts"],
          "expireDate": data["expireDate"],
          "fullName": data["fullName"],
          "HWID": self.HWID,
          "serverURL": self.serverURL
        }
        self._saveSession(self.sessionData)
        self._applySession(self.sessionData)
        self.startHeartbeat()
        self._notifyChange()
        return {"success": True, "message": "Xác Thực Bản Quyền Thành Công!", "data": self.sessionData}
      else:
        try:
          errMsg = resp.json().get("detail", "Xác Thực Thất Bại")
        except Exception:
          errMsg = f"Máy Chủ Xác Thực Phản Hồi Lỗi (HTTP {resp.status_code})"
        self.isValid = False
        self._notifyChange()
        return {"success": False, "message": errMsg}
    except Exception as e:
      return {"success": False, "message": f"Ko Thể Kết Nối Đến Máy Chủ Xác Thực: {str(e)}"}
  def logout(self):
    self.isValid = False
    self.revokedReason = ""
    self.notices = []
    self.sessionData = {}
    self.maxZaloAccounts = 0
    self.expireDate = None
    if os.path.exists(sessionFile):
      os.remove(sessionFile)
    self._stopAllAutomation()
    self.stopHeartbeat()
    self._notifyChange()
  def startHeartbeat(self):
    self._WSGen += 1
    gen = self._WSGen
    self._stopHeartbeat.clear()
    self.heartbeatThread = threading.Thread(target=self._heartbeatLoop, args=(gen,), daemon=True)
    self.heartbeatThread.start()
    self.WSThread = threading.Thread(target=self._WSRealtimeLoop, args=(gen,), daemon=True)
    self.WSThread.start()
  def stopHeartbeat(self):
    self._WSGen += 1
    self._stopHeartbeat.set()
  def _WSRealtimeLoop(self, gen: int):
    import websockets
    import asyncio
    async def _connect():
      while not self._stopHeartbeat.is_set() and gen == self._WSGen:
        token = self.sessionData.get("licenseToken")
        if not token or not self.serverURL:
          await asyncio.sleep(5)
          continue
        WSURL = self.serverURL.replace("http://", "ws://").replace("https://", "wss://")
        URL = f"{WSURL}/ws/notify?token={token}"
        try:
          async with websockets.connect(URL) as WS:
            print("Desktop Client Realtime Channel Connected")
            while not self._stopHeartbeat.is_set() and gen == self._WSGen:
              try:
                msg = await asyncio.wait_for(WS.recv(), timeout=2.0)
              except asyncio.TimeoutError:
                continue
              data = json.loads(msg)
              msgType = data.get("type")
              if msgType == "deviceRemoved":
                if str(data.get("HWID") or "") != self.HWID:
                  continue
                msgType = "HWIDReset"
                data["message"] = "Máy Tính Này Đã Bị Quản Trị Viên Gỡ Khỏi Tài Khoản. Vui Lòng Đăng Nhập Lại!"
              if msgType in ("accountBlocked", "accountRejected", "accountDeleted", "HWIDReset"):
                self.isValid = False
                if msgType == "HWIDReset":
                  self.revokedReason = data.get("message") if data.get("type") == "deviceRemoved" else "Thiết Bị Đã Được Reset HWID Bởi Quản Trị Viên. Vui Lòng Đăng Nhập Lại!"
                  print("Thiết Bị Đã Được Reset! Dừng Toàn Bộ Tác Vụ!")
                elif msgType == "accountDeleted":
                  self.revokedReason = "Tài Khoản Bản Quyền Đã Bị Xóa. Vui Lòng Liên Hệ Quản Trị Viên!"
                  print("Tài Khoản Đã Bị Xóa! Dừng Toàn Bộ Tác Vụ!")
                else:
                  self.revokedReason = data.get("message") or "Tài Khoản Bản Quyền Đã Bị Khóa Hoặc Từ Chối. Vui Lòng Liên Hệ Quản Trị Viên!"
                  print("Tài Khoản Đã Bị Quản Trị Viên Khóa! Dừng Toàn Bộ Tác Vụ!")
                if msgType in ("accountDeleted", "HWIDReset"):
                  self.sessionData = {}
                  self.notices = []
                  if os.path.exists(sessionFile):
                    try:
                      os.remove(sessionFile)
                    except Exception:
                      pass
                self._stopAllAutomation()
                self._notifyChange()
                if msgType in ("accountDeleted", "HWIDReset"):
                  break
              elif msgType == "accountActivated":
                self.isValid = True
                self.revokedReason = ""
                print("Tài Khoản Đã Được Quản Trị Viên Mở Khóa Trở Lại!")
                self._notifyChange()
              elif msgType in ("subscriptionUpdated", "accountApproved"):
                sub = data.get("subscription", {})
                if sub:
                  self.maxZaloAccounts = sub.get("maxZaloAccounts", self.maxZaloAccounts)
                  self.expireDate = sub.get("expireDate", self.expireDate)
                  self.isValid = True
                  self.revokedReason = ""
                  self.sessionData["maxZaloAccounts"] = self.maxZaloAccounts
                  self.sessionData["expireDate"] = self.expireDate
                  self._saveSession(self.sessionData)
                  print(f"Gói Cước Đã Được Cập Nhật! Hạn Mới: {self.expireDate}")
                  self._notifyChange()
              elif msgType == "newAppVersion":
                self._notifyAppUpdate(data)
        except Exception:
          await asyncio.sleep(5)
    try:
      asyncio.run(_connect())
    except Exception:
      pass
  def _heartbeatLoop(self, gen: int):
    while not self._stopHeartbeat.is_set() and gen == self._WSGen:
      token = self.sessionData.get("licenseToken")
      if not token:
        break
      if self.serverURL:
        try:
          URL = f"{self.serverURL}/api/license/heartbeat"
          resp = requests.post(
            URL,
            json={"token": token, "HWID": self.HWID},
            timeout=10
          )
          if self._stopHeartbeat.is_set() or gen != self._WSGen:
            break
          if resp.status_code == 200:
            prevValid = self.isValid
            prevNotices = list(self.notices)
            prevMax = self.maxZaloAccounts
            prevExpire = self.expireDate
            try:
              body = resp.json()
              sessionDirty = False
              if body.get("maxZaloAccounts") is not None and body["maxZaloAccounts"] != self.sessionData.get("maxZaloAccounts"):
                self.sessionData["maxZaloAccounts"] = body["maxZaloAccounts"]
                sessionDirty = True
              if body.get("expireDate") and body["expireDate"] != self.sessionData.get("expireDate"):
                self.sessionData["expireDate"] = body["expireDate"]
                sessionDirty = True
              if sessionDirty:
                self._saveSession(self.sessionData)
              notices = body.get("notices")
              if isinstance(notices, list):
                self.notices = [n for n in notices if isinstance(n, dict) and n.get("id")][:20]
            except Exception:
              pass
            self._applySession(self.sessionData)
            if (
              self.isValid != prevValid
              or self.notices != prevNotices
              or self.maxZaloAccounts != prevMax
              or self.expireDate != prevExpire
            ):
              self._notifyChange()
          elif resp.status_code in (401, 403):
            self.isValid = False
            self.sessionData = {}
            if os.path.exists(sessionFile):
              try:
                os.remove(sessionFile)
              except Exception:
                pass
            try:
              self.revokedReason = resp.json().get("detail") or "Bản Quyền Đã Bị Khóa Hoặc Hết Hạn."
            except Exception:
              self.revokedReason = "Bản Quyền Đã Bị Khóa Hoặc Hết Hạn."
            print(f"Heartbeat Bị Từ Chối: {resp.text}. Tạm Dừng Quyền Sử Dụng!")
            self._stopAllAutomation()
            self._notifyChange()
            break
          else:
            print(f"Heartbeat Lỗi Máy Chủ (HTTP {resp.status_code}), Sẽ Thử Lại Sau")
        except Exception as e:
          print(f"Ko Gửi Được Heartbeat: {e}")
      if self._stopHeartbeat.wait(300):
        break
licenseManager = LicenseManager()