import sys
import os
scriptDir = os.path.dirname(os.path.abspath(__file__))
sys.path = [p for p in sys.path if os.path.abspath(p or ".") != scriptDir]
from pathlib import Path
import argparse
import datetime
import hashlib
import json
import re
mandatoryMarker = re.compile(r"(?:\[\s*mandatory\s*\]|<!--\s*mandatory\s*-->)", re.IGNORECASE)
def computeSHA256(filePath: Path) -> str:
  h = hashlib.sha256()
  with filePath.open("rb") as f:
    for chunk in iter(lambda: f.read(65536), b""):
      h.update(chunk)
  return h.hexdigest()
def findInstaller(artifactDir: str) -> Path:
  matches = sorted(Path(artifactDir).glob("*.exe"))
  if matches:
    return matches[0]
  raise FileNotFoundError(f"Installer Not Found In {artifactDir}")
def main():
  parser = argparse.ArgumentParser(description="Generate Update Manifest For Setup Releases")
  parser.add_argument("--version", required=True)
  parser.add_argument("--tag", default="")
  parser.add_argument("--repo", default="cun0906-ops/Zalo-Software")
  parser.add_argument("--notes", default="")
  parser.add_argument("--mandatory", action="store_true")
  parser.add_argument("--artifactDir", default="dist")
  parser.add_argument("--out", default="changelog.json")
  args = parser.parse_args()
  version = args.version.strip().lstrip("vV")
  tag = args.tag.strip() or f"v{version}"
  installerPath = findInstaller(args.artifactDir)
  cleanNotes = mandatoryMarker.sub("", args.notes).strip()
  manifest = {
    "version": version,
    "tag": tag,
    "pubDate": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "notes": cleanNotes or f"ZaloPro {tag}",
    "isMandatory": bool(args.mandatory),
    "URL": f"https://github.com/{args.repo}/releases/download/{tag}/{installerPath.name}",
    "SHA256": computeSHA256(installerPath),
  }
  outPath = Path(args.out)
  outPath.parent.mkdir(parents=True, exist_ok=True)
  outPath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
  print(f"Generated {args.out}: {installerPath.name} (v{version})")
if __name__ == "__main__":
  main()