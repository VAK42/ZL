import sys
import os
os.environ["PYTHONIOENCODING"] = "utf-8"
os.environ["PYTHONUTF8"] = "1"
if sys.stdout is None or not hasattr(sys.stdout, "write"):
  sys.stdout = open(os.devnull, "w", encoding="utf-8", errors="replace")
else:
  try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
  except Exception:
    pass
if sys.stderr is None or not hasattr(sys.stderr, "write"):
  sys.stderr = open(os.devnull, "w", encoding="utf-8", errors="replace")
else:
  try:
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
  except Exception:
    pass
if getattr(sys, "frozen", False):
  EXEDir = os.path.dirname(sys.executable)
  meipassDir = getattr(sys, "_MEIPASS", EXEDir)
  for p in [meipassDir, EXEDir]:
    if p and os.path.exists(p):
      if p in sys.path:
        sys.path.remove(p)
      sys.path.insert(0, p)
  try:
    import importlib.machinery
    if importlib.machinery.PathFinder in sys.metaPath:
      sys.metaPath.remove(importlib.machinery.PathFinder)
    sys.metaPath.insert(0, importlib.machinery.PathFinder)
  except Exception:
    pass
  appRoot = EXEDir
else:
  appRoot = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
  if appRoot not in sys.path:
    sys.path.insert(0, appRoot)
from dotenv import load_dotenv
import subprocess
import webbrowser
import threading
import traceback
import platform
import shutil
import socket
import glob
import time
load_dotenv(os.path.join(appRoot, ".env"))
load_dotenv(os.path.join(appRoot, "server", ".env"))
load_dotenv()
from client.API.localServer import app as localAPIApp
def startAPIServer(port=8800):
  try:
    import uvicorn
    config = uvicorn.Config(
      app=localAPIApp,
      host="127.0.0.1",
      port=port,
      log_level="warning",
      loop="asyncio",
      access_log=False
    )
    server = uvicorn.Server(config)
    server.run()
  except Exception as e:
    try:
      from client.core.paths import dataDir
      with open(os.path.join(dataDir, "error.log"), "a", encoding="utf-8") as f:
        f.write(f"Server Error: {e}\n")
    except Exception:
      pass
def waitForServer(port=8800, maxWait=15):
  start = time.time()
  while time.time() - start < maxWait:
    try:
      with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.4)
        if s.connect_ex(("127.0.0.1", port)) == 0:
          return True
    except Exception:
      pass
    time.sleep(0.3)
  return False
def isPortInUse(port=8800):
  try:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
      s.settimeout(0.4)
      return s.connect_ex(("127.0.0.1", port)) == 0
  except Exception:
    return False
def freePort(port=8800):
  try:
    noWin = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    cmd = f'powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort {port} -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique"'
    out = subprocess.check_output(cmd, shell=True, text=True, timeout=5, creationflags=noWin).strip()
    for PIDStr in out.splitlines():
      PIDStr = PIDStr.strip()
      if PIDStr and PIDStr != str(os.getpid()):
        subprocess.run(f'taskkill /F /T /PID {PIDStr}', shell=True, capture_output=True, timeout=5, creationflags=noWin)
        time.sleep(0.5)
  except Exception:
    pass
def pickFreePort():
  with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
    s.bind(("127.0.0.1", 0))
    return s.getsockname()[1]
def hasWebview2Runtime():
  if sys.platform != "win32":
    return True
  try:
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full") as nk:
      netVer, _ = winreg.QueryValueEx(nk, "Release")
    if int(netVer) < 394802:
      return False
    guids = (
      "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}",
      "{2CD8A007-E189-409D-A2C8-9AF4EF3C72AA}",
      "{0D50BFEC-CD6A-4F9A-964C-C7416E3ACB10}",
      "{65C35B14-6C1D-4122-AC46-7148CC9D6497}",
    )
    isX86 = platform.machine().lower() == "x86"
    for guid in guids:
      for hiveName in ("HKEY_CURRENT_USER", "HKEY_LOCAL_MACHINE"):
        sub = rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{guid}" if (isX86 or hiveName == "HKEY_CURRENT_USER") else rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{guid}"
        try:
          with winreg.OpenKey(getattr(winreg, hiveName), sub) as wk:
            pv, _ = winreg.QueryValueEx(wk, "pv")
            major = int(str(pv).split(".")[0])
            if major >= 86:
              return True
        except Exception:
          pass
  except Exception:
    pass
  return False
def findChromiumBrowser():
  candidates = []
  if sys.platform == "win32":
    try:
      import winreg
      for EXEName in ("msedge.exe", "chrome.exe", "brave.exe", "browser.exe", "vivaldi.exe", "chromium.exe"):
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
          try:
            with winreg.OpenKey(hive, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{EXEName}") as k:
              val, _ = winreg.QueryValueEx(k, None)
              if val:
                candidates.append(str(val).strip('"'))
          except Exception:
            pass
    except Exception:
      pass
  for envKey in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
    base = os.environ.get(envKey, "")
    if not base:
      continue
    candidates.extend([
      os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"),
      os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"),
      os.path.join(base, "BraveSoftware", "Brave-Browser", "Application", "brave.exe"),
      os.path.join(base, "CocCoc", "Browser", "Application", "browser.exe"),
      os.path.join(base, "Vivaldi", "Application", "vivaldi.exe"),
      os.path.join(base, "Chromium", "Application", "chrome.exe"),
    ])
  for name in ("msedge", "chrome", "brave", "vivaldi", "chromium"):
    found = shutil.which(name)
    if found:
      candidates.append(found)
  localApp = os.environ.get("LOCALAPPDATA", "")
  if localApp:
    candidates.extend(sorted(glob.glob(os.path.join(localApp, "ms-playwright", "chromium-*", "chrome-win*", "chrome.exe")), reverse=True))
  for path in candidates:
    if path and os.path.isfile(path):
      return path
  return None
def launchChromiumAppWindow(URL, profileDir):
  EXE = findChromiumBrowser()
  if not EXE:
    return False
  os.makedirs(profileDir, exist_ok=True)
  proc = subprocess.Popen([
    EXE,
    f"--app={URL}",
    "--window-size=1320,860",
    f"--user-data-dir={profileDir}",
    "--no-first-run",
    "--no-default-browser-check",
  ])
  proc.wait()
  return True
def main():
  port = 8800
  if isPortInUse(port):
    if "--browser" in sys.argv:
      URL = f"http://127.0.0.1:{port}"
      print(f"Ứng Dụng ADA Zalo Automator Đã Đang Chạy Sẵn Trên Cổng {port}.", flush=True)
      print(f"Đang Tự Động Mở Trình Duyệt: {URL}", flush=True)
      webbrowser.open(URL)
      try:
        while True:
          time.sleep(1)
      except KeyboardInterrupt:
        sys.exit(0)
    else:
      freePort(port)
      if isPortInUse(port):
        port = pickFreePort()
  serverThread = threading.Thread(target=startAPIServer, args=(port,), daemon=True)
  serverThread.start()
  waitForServer(port=port, maxWait=15)
  URL = f"http://127.0.0.1:{port}"
  if "--browser" in sys.argv or "--no-gui" in sys.argv:
    webbrowser.open(URL)
    try:
      while True:
        time.sleep(1)
    except KeyboardInterrupt:
      sys.exit(0)
  from client.core.paths import dataDir
  if hasWebview2Runtime():
    try:
      import webview.util as _wu
      import webview
      _origInterop = _wu.interop_dll_path
      def _safeInterop(name):
        try:
          return _origInterop(name)
        except FileNotFoundError:
          if name in ("win-arm64", "win-x86"):
            return ""
          raise
      _wu.interop_dll_path = _safeInterop
      webviewStorage = os.path.join(dataDir, "webview")
      os.makedirs(webviewStorage, exist_ok=True)
      mainWindow = webview.create_window(
        title="ADA Zalo Automator",
        URL=URL,
        width=1320,
        height=860,
        min_size=(1280, 720),
        background_color="#f8fafc"
      )
      trayState = {"ready": False, "forceQuit": False, "notifiedHide": False, "icon": None}
      def _showMainWindow():
        try:
          mainWindow.show()
          mainWindow.restore()
        except Exception:
          pass
        try:
          from webview.platforms import winforms as _wf
          import System.Windows.Forms as WinForms
          from System import Action
          form = _wf.BrowserView.instances.get(mainWindow.uid)
          if form is not None:
            def _bringFront():
              form.Show()
              if form.WindowState == WinForms.FormWindowState.Minimized:
                form.WindowState = WinForms.FormWindowState.Normal
              form.TopMost = True
              form.Activate()
              form.TopMost = False
            form.Invoke(Action(_bringFront))
        except Exception:
          pass
      def _quitAppCompletely():
        trayState["forceQuit"] = True
        try:
          iconObj = trayState.get("icon")
          if iconObj is not None:
            iconObj.Visible = False
            iconObj.Dispose()
            trayState["icon"] = None
        except Exception:
          pass
        try:
          mainWindow.destroy()
        except Exception:
          os._exit(0)
      def _onWindowClosing():
        if trayState["forceQuit"] or not trayState["ready"]:
          try:
            iconObj = trayState.get("icon")
            if iconObj is not None:
              iconObj.Visible = False
              iconObj.Dispose()
              trayState["icon"] = None
          except Exception:
            pass
          return True
        try:
          mainWindow.hide()
        except Exception:
          return True
        if not trayState["notifiedHide"]:
          trayState["notifiedHide"] = True
          try:
            from client.API.localServer import _dispatchWindowsNativeToast
            _dispatchWindowsNativeToast(
              "ADA Zalo Automator Đang Chạy Ngầm",
              "Ứng Dụng Đã Thu Gọn Xuống Khay Hệ Thống Để Tiếp Tục Nhận Thông Báo Đẩy. Chuột Phải Biểu Tượng Khay Để Thoát Hẳn.",
              silent=True,
            )
          except Exception:
            pass
        return False
      mainWindow.events.closing += _onWindowClosing
      def _setupWindowsTray():
        if sys.platform != "win32":
          return
        try:
          import clr
          clr.AddReference("System.Windows.Forms")
          clr.AddReference("System.Drawing")
          import System.Windows.Forms as WinForms
          import System.Drawing as Drawing
          from System import Action
          from webview.platforms import winforms as _wf
          form = None
          for _ in range(40):
            form = _wf.BrowserView.instances.get(mainWindow.uid)
            if form is not None:
              break
            time.sleep(0.1)
          if form is None:
            return
          def _createTrayOnUIThread():
            tray = WinForms.NotifyIcon()
            tray.Text = "ADA Zalo Automator — Đang Chạy Ngầm"
            trayIcon = None
            try:
              from client.API.localServer import findServerStatic
              for candidate in ("adaFavicon.ico", "adaLogo96.png", "logo96.png"):
                p = findServerStatic(candidate)
                if p and os.path.isfile(p):
                  if p.lower().endswith(".ico"):
                    trayIcon = Drawing.Icon(p)
                  else:
                    bmp = Drawing.Bitmap(p)
                    trayIcon = Drawing.Icon.FromHandle(bmp.GetHicon())
                  break
            except Exception:
              trayIcon = None
            tray.Icon = trayIcon if trayIcon is not None else Drawing.SystemIcons.Application
            menu = WinForms.ContextMenuStrip()
            openItem = WinForms.ToolStripMenuItem("Mở ADA Zalo Automator")
            openItem.Click += lambda _s, _e: _showMainWindow()
            quitItem = WinForms.ToolStripMenuItem("Thoát Hẳn ADA Zalo Automator")
            quitItem.Click += lambda _s, _e: _quitAppCompletely()
            menu.Items.Add(openItem)
            menu.Items.Add(WinForms.ToolStripSeparator())
            menu.Items.Add(quitItem)
            tray.ContextMenuStrip = menu
            tray.DoubleClick += lambda _s, _e: _showMainWindow()
            def _onMouseClick(_s, e):
              try:
                if e.Button == WinForms.MouseButtons.Left:
                  _showMainWindow()
              except Exception:
                pass
            tray.MouseClick += _onMouseClick
            tray.Visible = True
            trayState["icon"] = tray
            trayState["ready"] = True
          form.Invoke(Action(_createTrayOnUIThread))
        except Exception:
          trayState["ready"] = False
      webview.start(_setupWindowsTray, gui="edgechromium", storage_path=webviewStorage)
      return
    except Exception:
      try:
        with open(os.path.join(dataDir, "error.log"), "a", encoding="utf-8") as f:
          f.write(f"WebView Error:\n{traceback.format_exc()}\n")
      except Exception:
        pass
  try:
    if launchChromiumAppWindow(URL, os.path.join(dataDir, "UIProfile")):
      return
  except Exception:
    pass
  webbrowser.open(URL)
  try:
    while True:
      time.sleep(1)
  except KeyboardInterrupt:
    sys.exit(0)
if __name__ == "__main__":
  main()