from client.core.license import licenseManager
from typing import Callable, Optional
from urllib.parse import urlparse
import subprocess
import requests
import tempfile
import hashlib
import time
import sys
import os
appVersion = "1.0.0"
def parseVersion(vStr: str) -> tuple:
  try:
    cleaned = str(vStr or "").strip().lstrip("vV").split("-")[0]
    parts = [int(x) for x in cleaned.split(".") if x.isdigit()]
    return tuple(parts) if parts else (0, 0, 0)
  except Exception:
    return (0, 0, 0)
def _computeFileSHA256(filePath: str) -> str:
  h = hashlib.sha256()
  with open(filePath, "rb") as f:
    for chunk in iter(lambda: f.read(65536), b""):
      h.update(chunk)
  return h.hexdigest()
def _resolveServerURL() -> str:
  return (getattr(licenseManager, "serverURL", "") or os.getenv("serverURL", "") or "").strip().rstrip("/")
class AutoUpdater:
  def __init__(self):
    self.currentVersion = appVersion
    self.isUpdating = False
    self.progressPercent = 0
    self.downloadedBytes = 0
    self.totalBytes = 0
    self.speedMB = 0.0
    self.statusMessage = "Chưa Cập Nhật"
    self.error = None
  def checkUpdate(self) -> dict:
    if not getattr(sys, "frozen", False):
      return {
        "hasUpdate": False,
        "currentVersion": self.currentVersion,
        "latestVersion": self.currentVersion,
      }
    serverURL = _resolveServerURL()
    if not serverURL:
      return {"hasUpdate": False, "error": "Chưa Cấu Hình Địa Chỉ Máy Chủ Cập Nhật"}
    headers = {
      "User-Agent": f"ZaloPro/{self.currentVersion}",
      "Accept": "application/json",
      "Cache-Control": "no-cache",
    }
    try:
      resp = requests.get(
        f"{serverURL}/api/app/checkUpdate",
        params={"currentVersion": self.currentVersion},
        headers=headers,
        timeout=10,
        allow_redirects=True,
      )
      if resp.status_code != 200:
        return {"hasUpdate": False, "error": f"Server Update Status {resp.status_code}"}
      data = resp.json()
      latestVersion = str(data.get("latestVersion") or data.get("version") or "").strip().lstrip("vV")
      if not latestVersion:
        return {"hasUpdate": False, "error": "Thiếu Thông Tin Phiên Bản Mới"}
      rawDL = str(data.get("downloadURL") or data.get("URL") or "").strip()
      if rawDL.startswith("/"):
        rawDL = f"{serverURL}{rawDL}"
      elif not rawDL:
        rawDL = f"{serverURL}/api/app/download?version={latestVersion}"
      hasUpdate = parseVersion(latestVersion) > parseVersion(self.currentVersion)
      return {
        "hasUpdate": hasUpdate,
        "currentVersion": self.currentVersion,
        "latestVersion": latestVersion,
        "downloadURL": rawDL,
        "SHA256": data.get("SHA256") or "",
        "changelog": data.get("changelog") or data.get("notes") or "",
        "isMandatory": bool(data.get("isMandatory", False)),
        "createdAt": data.get("createdAt") or "",
      }
    except Exception as e:
      return {"hasUpdate": False, "error": str(e)}
  def prepareDownload(self):
    self.progressPercent = 0
    self.downloadedBytes = 0
    self.totalBytes = 0
    self.speedMB = 0.0
    self.statusMessage = "Đang Kết Nối Tới Máy Chủ Cập Nhật..."
    self.error = None
  def downloadAndApply(
    self,
    downloadURL: str,
    SHA256: Optional[str] = None,
    progressCallback: Optional[Callable[[int], None]] = None,
  ) -> dict:
    if self.isUpdating:
      return {"status": "error", "message": "Đang Có Tiến Trình Cập Nhật Đang Chạy"}
    if not downloadURL or not downloadURL.strip():
      self.error = "Thiếu Đường Dẫn Tải Bản Cập Nhật"
      self.statusMessage = self.error
      return {"status": "error", "message": self.error}
    serverURL = _resolveServerURL()
    targetURL = downloadURL.strip()
    if targetURL.startswith("/") and serverURL:
      targetURL = f"{serverURL}{targetURL}"
    elif serverURL:
      parsedSrv = urlparse(serverURL)
      parsedTgt = urlparse(targetURL)
      if parsedTgt.hostname and parsedSrv.hostname and parsedTgt.hostname.lower() == parsedSrv.hostname.lower():
        suffix = parsedTgt.path + (f"?{parsedTgt.query}" if parsedTgt.query else "")
        targetURL = f"{serverURL}{suffix}"
    self.isUpdating = True
    self.prepareDownload()
    try:
      tempDir = os.path.join(tempfile.gettempdir(), "ZaloProUpdates")
      os.makedirs(tempDir, exist_ok=True)
      savePath = os.path.join(tempDir, f"ZaloProSetup{int(time.time())}.exe")
      headers = {"User-Agent": f"ZaloPro/{self.currentVersion}"}
      if serverURL and not targetURL.startswith(serverURL + "/"):
        self.isUpdating = False
        self.error = "Link Cập Nhật Ko Thuộc Máy Chủ Hợp Lệ"
        self.statusMessage = self.error
        return {"status": "error", "message": self.error}
      self.statusMessage = "Đang Bắt Đầu Tải Bộ Cài Cập Nhật..."
      with requests.get(targetURL, stream=True, timeout=120, headers=headers, allow_redirects=True) as resp:
        if resp.status_code != 200:
          self.isUpdating = False
          self.error = f"Ko Thể Tải File Cập Nhật (HTTP {resp.status_code})"
          self.statusMessage = self.error
          return {"status": "error", "message": self.error}
        totalLen = int(resp.headers.get("content-length", 0))
        self.totalBytes = totalLen
        downloaded = 0
        lastCalcTime = time.time()
        lastDownloaded = 0
        with open(savePath, "wb") as f:
          for chunk in resp.iter_content(chunk_size=65536):
            if not chunk:
              continue
            f.write(chunk)
            downloaded += len(chunk)
            self.downloadedBytes = downloaded
            now = time.time()
            dt = now - lastCalcTime
            if dt >= 0.3:
              self.speedMB = round(((downloaded - lastDownloaded) / (1024 * 1024)) / dt, 2)
              lastCalcTime = now
              lastDownloaded = downloaded
            if totalLen > 0:
              self.progressPercent = min(99, int((downloaded / totalLen) * 100))
              MBDone = round(downloaded / (1024 * 1024), 2)
              MBTotal = round(totalLen / (1024 * 1024), 2)
              self.statusMessage = f"Đang Tải: {MBDone}/{MBTotal} MB ({self.progressPercent}%) - {self.speedMB} MB/s"
              if progressCallback:
                progressCallback(self.progressPercent)
      if totalLen > 0 and downloaded < totalLen:
        try:
          os.remove(savePath)
        except OSError:
          pass
        self.isUpdating = False
        self.error = "File Cập Nhật Bị Ngắt Quãng Giữa Chừng"
        self.statusMessage = self.error
        return {"status": "error", "message": self.error}
      expectedHash = (SHA256 or "").strip().lower()
      if expectedHash:
        self.statusMessage = "Đang Kiểm Tra Chữ Ký Toàn Vẹn SHA-256..."
        actualHash = _computeFileSHA256(savePath).lower()
        if actualHash != expectedHash:
          try:
            os.remove(savePath)
          except OSError:
            pass
          self.isUpdating = False
          self.error = "File Tải Về Ko Khớp SHA-256 (Bị Lỗi Hoặc Bị Thay Đổi)"
          self.statusMessage = self.error
          return {"status": "error", "message": self.error}
      self.progressPercent = 100
      self.statusMessage = "Tải Hoàn Tất! Đang Cài Đặt Bản Cập Nhật & Tự Khởi Động Lại..."
      time.sleep(0.5)
      logPath = os.path.join(tempDir, "update.log")
      args = [
        "/VERYSILENT",
        "/SUPPRESSMSGBOXES",
        "/CLOSEAPPLICATIONS",
        "/FORCECLOSEAPPLICATIONS",
        "/NORESTART",
        f'/LOG="{logPath}"',
      ]
      if getattr(sys, "frozen", False):
        installDir = os.path.dirname(os.path.abspath(sys.executable))
        args.append(f'/DIR="{installDir}"')
      batPath = os.path.join(tempDir, "runUpdate.bat")
      batContent = (
        "@echo off\r\n"
        "chcp 65001 >nul\r\n"
        "ping 127.0.0.1 -n 3 >nul\r\n"
        f'start "" "{savePath}" {" ".join(args)}\r\n'
      )
      with open(batPath, "w", encoding="utf-8") as bf:
        bf.write(batContent)
      creationFlags = (
        getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        | getattr(subprocess, "CREATE_NO_WINDOW", 0)
      )
      subprocess.Popen(
        ["cmd.exe", "/c", batPath],
        shell=False,
        close_fds=True,
        creationflags=creationFlags,
      )
      time.sleep(0.3)
      os._exit(0)
    except Exception as e:
      self.isUpdating = False
      self.error = str(e)
      self.statusMessage = f"Lỗi Khi Cập Nhật: {e}"
      return {"status": "error", "message": self.statusMessage}
updater = AutoUpdater()