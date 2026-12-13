import subprocess
import platform
import hashlib
import uuid
def getHardwareID() -> str:
  components = []
  noWin = getattr(subprocess, "CREATE_NO_WINDOW", 0)
  try:
    import winreg
    key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
    GUID, _ = winreg.QueryValueEx(key, "MachineGuid")
    winreg.CloseKey(key)
    components.append(f"GUID:{GUID}")
  except Exception:
    components.append(f"NODE:{uuid.getnode()}")
  try:
    cmd = 'powershell -NoProfile -Command "(Get-CimInstance Win32_BaseBoard).SerialNumber"'
    output = subprocess.check_output(cmd, shell=True, text=True, stderr=subprocess.DEVNULL, timeout=5, creationflags=noWin).strip()
    if output:
      components.append(f"MB:{output}")
  except Exception:
    pass
  try:
    cmd = 'powershell -NoProfile -Command "(Get-CimInstance Win32_Processor).ProcessorId"'
    output = subprocess.check_output(cmd, shell=True, text=True, stderr=subprocess.DEVNULL, timeout=5, creationflags=noWin).strip()
    if output:
      components.append(f"CPU:{output}")
  except Exception:
    pass
  rawFingerprint = "||".join(components)
  HWID = hashlib.sha256(rawFingerprint.encode('utf-8')).hexdigest()[:32].upper()
  return HWID
def getComputerName() -> str:
  return platform.node() or "Windows-PC"
if __name__ == "__main__":
  print(f"HWID Máy Tính Này: {getHardwareID()}")
  print(f"Tên Máy: {getComputerName()}")