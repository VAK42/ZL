import tempfile
import sys
import os
def getBaseDataDir() -> str:
  if getattr(sys, "frozen", False):
    exeDir = os.path.dirname(sys.executable)
    try:
      testDir = os.path.join(exeDir, ".test")
      if os.path.exists(testDir):
        with tempfile.TemporaryDirectory(dir=exeDir):
          pass
      else:
        os.mkdir(testDir)
        os.rmdir(testDir)
      return exeDir
    except Exception:
      localAppData = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or os.path.expanduser("~")
      safeDir = os.path.join(localAppData, "ZaloPro")
      os.makedirs(safeDir, exist_ok=True)
      return safeDir
  else:
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
appStorageDir = getBaseDataDir()
dataDir = os.path.join(appStorageDir, "data")
profilesDir = os.path.join(appStorageDir, "profiles")
try:
  os.makedirs(dataDir, exist_ok=True)
  os.makedirs(profilesDir, exist_ok=True)
except Exception:
  pass