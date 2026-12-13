from client.modules.warmupChatbot.warmupEngine import parseDialogueScripts
from client.automation.zaloEngine import zaloEngine
from client.core.database import localDBSession
from fastapi import APIRouter, HTTPException
from typing import List, Optional, Union
from pydantic import BaseModel
import datetime
import asyncio
import uuid
router = APIRouter(tags=["Warmup"])
class WarmupStartReq(BaseModel):
  accountIDs: List[str]
  rounds: int = 6
  delayMin: int = 15
  delayMax: int = 35
  customScriptsText: Optional[str] = ""
  threads: Union[int, str] = 2
  isHeadless: bool = False
@router.post("/api/tools/warmup/start")
async def startWarmupAPI(req: WarmupStartReq):
  if getattr(zaloEngine, "warmupRunning", False):
    raise HTTPException(status_code=409, detail="Tiến Trình Nuôi Tài Khoản Đang Chạy. Vui Lòng Dừng Trước Khi Chạy Lại!")
  if len(req.accountIDs) < 2:
    raise HTTPException(status_code=400, detail="Cần Chọn Ít Nhất 2 Tài Khoản Zalo Để Nuôi Tương Tác Chéo!")
  rawScripts = (req.customScriptsText or "").strip()
  if not parseDialogueScripts(rawScripts):
    raise HTTPException(status_code=400, detail="Chưa Có Kịch Bản Hội Thoại. Nhập Hoặc Chọn Kịch Bản Đã Lưu Trước Khi Chạy!")
  asyncio.create_task(
    zaloEngine.runWarmupAccounts(
      accountIDs=req.accountIDs,
      rounds=req.rounds,
      delayMin=req.delayMin,
      delayMax=req.delayMax,
      customScripts=rawScripts,
      threads=req.threads,
      isHeadless=bool(req.isHeadless),
    )
  )
  return {"status": "success", "message": "Đã Khởi Chạy Tiến Trình Nuôi Tài Khoản Tương Tác Chéo"}
@router.post("/api/tools/warmup/stop")
def stopWarmupAPI():
  zaloEngine.stopWarmup()
  return {"status": "success", "message": "Đã Gửi Lệnh Dừng Nuôi Tài Khoản"}
class WarmupScriptReq(BaseModel):
  name: str
  content: str
def _nowIso() -> str:
  return datetime.datetime.now(datetime.timezone.utc).isoformat()
def _validateScript(req: WarmupScriptReq):
  name = (req.name or "").strip()
  content = (req.content or "").replace("\r\n", "\n").strip()
  if not name:
    raise HTTPException(status_code=400, detail="Vui Lòng Đặt Tên Cho Kịch Bản!")
  if not parseDialogueScripts(content):
    raise HTTPException(status_code=400, detail="Nội Dung Kịch Bản Đang Trống!")
  return name[:120], content
@router.get("/api/tools/warmup/scripts")
def listWarmupScripts():
  with localDBSession() as c:
    c.execute("SELECT id, name, content, createdAt, updatedAt FROM warmupScripts ORDER BY updatedAt DESC")
    return {"scripts": [dict(r) for r in c.fetchall()]}
@router.post("/api/tools/warmup/scripts")
def createWarmupScript(req: WarmupScriptReq):
  name, content = _validateScript(req)
  now = _nowIso()
  item = {"id": str(uuid.uuid4()), "name": name, "content": content, "createdAt": now, "updatedAt": now}
  with localDBSession(commit=True) as c:
    c.execute(
      "INSERT INTO warmupScripts (id, name, content, createdAt, updatedAt) VALUES (?, ?, ?, ?, ?)",
      (item["id"], name, content, now, now)
    )
  return item
@router.put("/api/tools/warmup/scripts/{scriptID}")
def updateWarmupScript(scriptID: str, req: WarmupScriptReq):
  name, content = _validateScript(req)
  now = _nowIso()
  with localDBSession(commit=True) as c:
    c.execute(
      "UPDATE warmupScripts SET name = ?, content = ?, updatedAt = ? WHERE id = ?",
      (name, content, now, scriptID)
    )
    if c.rowcount == 0:
      raise HTTPException(status_code=404, detail="Ko Tìm Thấy Kịch Bản")
    c.execute("SELECT id, name, content, createdAt, updatedAt FROM warmupScripts WHERE id = ?", (scriptID,))
    return dict(c.fetchone())
@router.delete("/api/tools/warmup/scripts/{scriptID}")
def deleteWarmupScript(scriptID: str):
  with localDBSession(commit=True) as c:
    c.execute("DELETE FROM warmupScripts WHERE id = ?", (scriptID,))
  return {"status": "success"}