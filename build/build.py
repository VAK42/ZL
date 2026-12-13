import subprocess
import shutil
import sys
import os
rootDir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
clientDir = os.path.join(rootDir, "client")
distDir = os.path.join(rootDir, "dist")
tmpDir = os.path.join(rootDir, "tmp")
UIDir = os.path.join(clientDir, "ui")
UIOut = os.path.join(UIDir, "out")
serverStaticDir = os.path.join(rootDir, "server", "static")
appDisplayName = "ADA Zalo Automator"
appCompany = "ADA Group"
collectAll = ["webview", "playwright", "pythonnet", "clr_loader"]
collectBinaries = []
collectSubmodules = ["client", "uvicorn"]
hiddenImports = [
  "client.API.localServer",
  "clr",
  "clr_loader",
  "pythonnet",
  "webview.platforms.winforms",
  "webview.platforms.edgechromium",
  "fastapi",
  "starlette",
  "pydantic",
]
excludeModules = [
  "server",
  "psycopg2",
  "tkinter",
  "test",
  "unittest",
  "pydoc",
  "doctest",
  "pytest",
  "torch",
  "transformers",
  "webview.platforms.android",
  "webview.platforms.cocoa",
  "webview.platforms.gtk",
  "webview.platforms.qt",
  "webview.platforms.cef",
]
trimRelPaths = [
  os.path.join("_internal", "webview", "lib", "pywebview-android.jar"),
  os.path.join("_internal", "webview", "lib", "WebBrowserInterop.x86.dll"),
  os.path.join("_internal", "webview", "lib", "runtimes", "win-arm64"),
  os.path.join("_internal", "webview", "lib", "runtimes", "win-x86"),
  os.path.join("_internal", "webview", "platforms", "android"),
  os.path.join("_internal", "playwright", "driver", "package", "lib", "vite"),
  os.path.join("_internal", "playwright", "driver", "package", "types"),
]
def trimBundle(outDir):
  for rel in trimRelPaths:
    target = os.path.join(outDir, rel)
    if os.path.isdir(target):
      shutil.rmtree(target, ignore_errors=True)
    elif os.path.isfile(target):
      try:
        os.remove(target)
      except OSError:
        pass
def cleanOldBuilds():
  print("Cleaning Old Build Dirs...")
  for folder in (distDir, tmpDir):
    if os.path.exists(folder):
      shutil.rmtree(folder, ignore_errors=True)
def buildNextUI():
  if not os.path.isfile(os.path.join(UIDir, "package.json")):
    return
  NPMCmd = shutil.which("npm") or shutil.which("npm.cmd")
  if not NPMCmd:
    raise RuntimeError("npm Not Found")
  print("Building NextJS Static UI...")
  if not os.path.isdir(os.path.join(UIDir, "node_modules")):
    subprocess.run([NPMCmd, "--prefix", UIDir, "install", "--legacy-peer-deps", "--no-audit", "--no-fund"], check=True)
  subprocess.run([NPMCmd, "--prefix", UIDir, "run", "build"], check=True)
def appIconPath():
  for name in ("adaFavicon.ico", "favicon.ico"):
    p = os.path.join(serverStaticDir, name)
    if os.path.isfile(p):
      return p
  raise FileNotFoundError("Missing App Icon")
def writeVersionFile():
  raw = os.getenv("appVersion", "").strip() or "1.0.0"
  nums = [int(x) if x.isdigit() else 0 for x in raw.split("-")[0].split(".")][:4]
  nums += [0] * (4 - len(nums))
  ver = tuple(nums)
  verStr = ".".join(str(n) for n in ver)
  content = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={ver}, prodvers={ver}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable("040904B0", [
      StringStruct("CompanyName", "{appCompany}"),
      StringStruct("FileDescription", "{appDisplayName}"),
      StringStruct("FileVersion", "{verStr}"),
      StringStruct("InternalName", "ZaloPro"),
      StringStruct("OriginalFilename", "ZaloPro.exe"),
      StringStruct("ProductName", "{appDisplayName}"),
      StringStruct("ProductVersion", "{verStr}")])]),
    VarFileInfo([VarStruct("Translation", [1033, 1200])])
  ]
)
"""
  os.makedirs(tmpDir, exist_ok=True)
  path = os.path.join(tmpDir, "versionInfo.txt")
  with open(path, "w", encoding="utf-8") as f:
    f.write(content)
  return path
def runPyInstaller():
  serverURL = os.getenv("serverURL", "").strip()
  if not serverURL:
    raise RuntimeError("Missing Server URL")
  buildNextUI()
  if not os.path.isdir(UIOut):
    raise FileNotFoundError(f"Missing Static UI Output: {UIOut}")
  print("Building Desktop Binary...")
  cmd = [
    sys.executable, "-m", "PyInstaller",
    "--noconfirm",
    "--onedir",
    "--windowed",
    "--name=ZaloPro",
    f"--distpath={distDir}",
    f"--workpath={tmpDir}",
    f"--specpath={tmpDir}",
    f"--add-data={UIOut};client/ui/out",
    f"--add-data={serverStaticDir};server/static",
    f"--icon={appIconPath()}",
    f"--version-file={writeVersionFile()}",
    *[f"--collect-all={pkg}" for pkg in collectAll],
    *[f"--collect-binaries={pkg}" for pkg in collectBinaries],
    *[f"--collect-submodules={pkg}" for pkg in collectSubmodules],
    *[f"--hidden-import={mod}" for mod in hiddenImports],
    *[f"--exclude-module={mod}" for mod in excludeModules],
    os.path.join(clientDir, "run.py"),
  ]
  subprocess.run(cmd, check=True)
  outDir = os.path.join(distDir, "ZaloPro")
  trimBundle(outDir)
  with open(os.path.join(outDir, ".env"), "w", encoding="utf-8") as f:
    f.write(f"serverURL={serverURL}\n")
  print(f"Build Ready: {outDir}")
if __name__ == "__main__":
  cleanOldBuilds()
  runPyInstaller()