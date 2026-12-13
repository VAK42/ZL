import importlib.metadata
from pathlib import Path
import subprocess
import webbrowser
import shutil
import socket
import json
import time
import sys
import os
import re
try:
  from dotenv import load_dotenv
except ImportError:
  load_dotenv = None
rootDir = Path(__file__).resolve().parent
UIDir = rootDir / "client" / "ui"
clientReqFile = rootDir / "client" / "requirements.txt"
serverReqFile = rootDir / "server" / "requirements.txt"
UIPkgFile = UIDir / "package.json"
if load_dotenv:
  load_dotenv(rootDir / "server" / ".env")
os.environ["PYTHONIOENCODING"] = "utf-8"
os.environ["PYTHONUTF8"] = "1"
for stream in (sys.stdout, sys.stderr):
  if hasattr(stream, "reconfigure"):
    stream.reconfigure(encoding="utf-8", errors="replace")
def log(msg: str):
  for line in str(msg).splitlines():
    print(f"        {line}", flush=True)
def _parseRequirements(reqPath: Path) -> list[str]:
  if not reqPath.is_file():
    return []
  pkgs = []
  for raw in reqPath.read_text(encoding="utf-8").splitlines():
    line = raw.split("#", 1)[0].strip()
    if not line or line.startswith("-"):
      continue
    name = re.split(r"[\[\s<>=!~;@]", line, maxsplit=1)[0].strip()
    if name:
      pkgs.append(name)
  return pkgs
def checkPythonLibs(reqPath: Path) -> list[str]:
  missing = []
  for pkg in _parseRequirements(reqPath):
    try:
      importlib.metadata.distribution(pkg)
    except importlib.metadata.PackageNotFoundError:
      missing.append(pkg)
  return missing
def checkUILibs() -> list[str]:
  if not UIPkgFile.is_file():
    return []
  pkgData = json.loads(UIPkgFile.read_text(encoding="utf-8"))
  deps = {}
  deps.update(pkgData.get("dependencies") or {})
  deps.update(pkgData.get("devDependencies") or {})
  nodeModules = UIDir / "node_modules"
  missing = []
  for pkg in deps:
    pkgJson = nodeModules.joinpath(*pkg.split("/")) / "package.json"
    if not pkgJson.is_file():
      missing.append(pkg)
  return missing
def findNodePkgManager() -> tuple[str, list[str]]:
  pnpm = shutil.which("pnpm") or shutil.which("pnpm.cmd")
  if pnpm:
    return pnpm, ["install", "--no-frozen-lockfile"]
  npm = shutil.which("npm") or shutil.which("npm.cmd")
  if npm:
    return npm, ["install", "--legacy-peer-deps"]
  raise RuntimeError("        Neither pnpm Nor npm Was Found In PATH")
def checkAllLibs(verbose: bool = True) -> dict[str, list[str]]:
  missing = {
    "client": checkPythonLibs(clientReqFile),
    "server": checkPythonLibs(serverReqFile),
    "ui": checkUILibs(),
  }
  if verbose:
    labels = {
      "client": f"Client Backend ({clientReqFile.relative_to(rootDir)})",
      "server": f"Server ({serverReqFile.relative_to(rootDir)})",
      "ui": f"Client Frontend ({UIPkgFile.relative_to(rootDir)})",
    }
    for key in ("client", "server", "ui"):
      items = missing[key]
      if not items:
        log(f"{labels[key]}: All Installed!")
      else:
        log(f"{labels[key]} ({len(items)}): {', '.join(items)}")
  return missing
def installLibs(target: str = "all", force: bool = False) -> bool:
  targets = ["client", "server", "ui"] if target == "all" else [target]
  valid = {"client", "server", "ui"}
  for t in targets:
    if t not in valid:
      log(f"Unknown Install Target: '{t}' — Use: All | Client | Server | UI")
      return False
  missing = checkAllLibs(verbose=False)
  if "client" in targets:
    if force or missing["client"]:
      log(f"Installing Client Python Libs ({clientReqFile.relative_to(rootDir)})...")
      subprocess.run([sys.executable, "-m", "pip", "install", "-r", str(clientReqFile)], check=True)
    else:
      log("Client Python Libs Already Installed!")
  if "server" in targets:
    if force or missing["server"]:
      log(f"Installing Server Python Libs ({serverReqFile.relative_to(rootDir)})...")
      subprocess.run([sys.executable, "-m", "pip", "install", "-r", str(serverReqFile)], check=True)
    else:
      log("Server Python Libs Already Installed!")
  if "ui" in targets:
    if force or missing["ui"]:
      mgr, args = findNodePkgManager()
      log(f"Installing NextJS UI Libs Via {Path(mgr).name}...")
      subprocess.run([mgr, *args], cwd=UIDir, check=True)
    else:
      log("NextJS UI Libs Already Installed!")
  log("Done Checking & Installing Dependencies!")
  return True
def freePort(port: int):
  try:
    if sys.platform == "win32":
      cmd = (
        f'powershell -Command "Get-NetTCPConnection -LocalPort {port} '
        f'-ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique"'
      )
      out = subprocess.check_output(cmd, shell=True, text=True).strip()
      for pidStr in out.splitlines():
        pidStr = pidStr.strip()
        if pidStr and pidStr != str(os.getpid()):
          subprocess.run(f"taskkill /F /T /PID {pidStr}", shell=True, capture_output=True)
          time.sleep(0.3)
  except Exception:
    pass
def waitForPort(port: int, timeout: float = 20.0) -> bool:
  deadline = time.time() + timeout
  while time.time() < deadline:
    try:
      with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.4)
        if s.connect_ex(("127.0.0.1", port)) == 0:
          return True
    except Exception:
      pass
    time.sleep(0.3)
  return False
def stopProcessTree(proc):
  if proc is None or proc.poll() is not None:
    return
  if sys.platform == "win32":
    subprocess.run(
      ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
      capture_output=True,
      creationflags=subprocess.CREATE_NO_WINDOW,
    )
  else:
    proc.terminate()
def runDevStack(skipCheck: bool = False, appMode: bool = False):
  if not skipCheck:
    log("Checking Dependencies...")
    missing = checkAllLibs(verbose=True)
    if any(missing.values()):
      log("Installing Missing Dependencies Before Starting...")
      installLibs("all", force=False)
  serverPort = int(os.getenv("port", 8000))
  clientPort = 8800
  UIPort = int(os.getenv("UIPort", 3000))
  if appMode:
    log(f"Freeing Ports {serverPort}, {clientPort}...")
    freePort(serverPort)
    freePort(clientPort)
    log(f"Launching Server (http://127.0.0.1:{serverPort})...")
    serverProc = subprocess.Popen([sys.executable, "server/run.py"], cwd=rootDir)
    if waitForPort(serverPort, timeout=15.0):
      webbrowser.open(f"http://127.0.0.1:{serverPort}")
    else:
      log(f"Warning: Server Port {serverPort} Did Not Open Within 15s")
    log(f"Launching Desktop Client App (http://127.0.0.1:{clientPort})...")
    clientProc = subprocess.Popen([sys.executable, "client/run.py"], cwd=rootDir)
    procs = [("Server", serverProc), ("Desktop Client", clientProc)]
  else:
    log(f"Freeing Ports {serverPort}, {clientPort}, {UIPort}...")
    freePort(serverPort)
    freePort(clientPort)
    freePort(UIPort)
    pkgMgr, _ = findNodePkgManager()
    UICmd = [pkgMgr, "run", "dev", "--", "-p", str(UIPort)] if Path(pkgMgr).stem.lower() == "npm" else [pkgMgr, "run", "dev", "-p", str(UIPort)]
    log(f"Launching Server (http://127.0.0.1:{serverPort})...")
    serverProc = subprocess.Popen([sys.executable, "server/run.py"], cwd=rootDir)
    log(f"Launching Client API (http://127.0.0.1:{clientPort})...")
    clientCmd = [
      sys.executable,
      "-m",
      "uvicorn",
      "client.API.localServer:app",
      "--host",
      "127.0.0.1",
      "--port",
      str(clientPort),
    ]
    if sys.platform != "win32":
      clientCmd.extend(["--reload", "--reload-dir", "client"])
    clientProc = subprocess.Popen(clientCmd, cwd=rootDir)
    log(f"Launching NextJS Dev UI (http://localhost:{UIPort})...")
    UIProc = subprocess.Popen(UICmd, cwd=UIDir)
    if waitForPort(serverPort, timeout=15.0):
      webbrowser.open(f"http://127.0.0.1:{serverPort}")
    else:
      log(f"Warning: Server Port {serverPort} Did Not Open Within 15s!")
    if waitForPort(UIPort, timeout=30.0):
      webbrowser.open(f"http://localhost:{UIPort}")
    else:
      log(f"Warning: NextJS UI Port {UIPort} Did Not Open Within 30s!")
    procs = [("Server", serverProc), ("Client API", clientProc), ("NextJS UI", UIProc)]
  try:
    while True:
      for name, proc in procs:
        if proc.poll() is not None:
          log(f"{name} Stopped (Exit Code {proc.returncode})")
          return
      time.sleep(0.5)
  except KeyboardInterrupt:
    log("Stopping Processes...")
  finally:
    for _, proc in reversed(procs):
      stopProcessTree(proc)
    time.sleep(0.5)
    for _, proc in reversed(procs):
      if proc.poll() is None:
        proc.kill()
    log("All Processes Stopped!")
def printUsage():
  log(
    "Usage:\n"
    "  python dev.py                                              Check Libs, Install Missing, Then Run Server + Client API + NextJS Dev\n"
    "  python dev.py --app                                        Check Libs, Then Run Server + Desktop Client App\n"
    "  python dev.py run [--skip-check] [--app]                   Run Dev Stack Or Desktop Client App\n"
    "  python dev.py check                                        Check Client Python, Server Python, & NextJS Libs\n"
    "  python dev.py install [all|client|server|ui] [--force]     Install Libs For Client Python, Server Python, & NextJS UI"
  )
def main():
  args = sys.argv[1:]
  if not args:
    runDevStack(skipCheck=False)
    return
  cmd = args[0].lower()
  rest = args[1:]
  if cmd in ("-h", "--help", "help"):
    printUsage()
    return
  if cmd in ("--app", "--skip-check"):
    runDevStack(skipCheck="--skip-check" in args, appMode="--app" in args)
    return
  if cmd == "check":
    missing = checkAllLibs(verbose=True)
    if any(missing.values()):
      log("Run `python dev.py install` To Install Missing Dependencies!")
      sys.exit(1)
    return
  if cmd == "install":
    force = "--force" in rest or "-f" in rest
    positional = [a for a in rest if not a.startswith("-")]
    target = positional[0].lower() if positional else "all"
    ok = installLibs(target, force=force)
    sys.exit(0 if ok else 1)
  if cmd == "run":
    runDevStack(skipCheck="--skip-check" in rest, appMode="--app" in rest)
    return
  log(f"Unknown Command: '{cmd}'")
  printUsage()
  sys.exit(1)
if __name__ == "__main__":
  main()