from client.modules.warmupChatbot.chatbotEngine import clearGeminiKey, getSavedGeminiKey, maskAPIKey, saveGeminiKey
from client.modules.warmupChatbot.warmupEngine import parseDialogueScripts
from client.core.AIGemini import GeminiCancelled, GeminiError
from fastapi import APIRouter, HTTPException
from client.core import AIGemini
from pydantic import BaseModel
from typing import Optional
import threading
router = APIRouter(tags=["AI Scripts"])
_running: dict = {}
_runningLock = threading.Lock()
def _settingsPayload() -> dict:
  key = getSavedGeminiKey()
  return {"hasApiKey": bool(key), "maskedKey": maskAPIKey(key)}
class AISettingsReq(BaseModel):
  geminiAPIKey: str = ""
@router.get("/api/AI/settings")
def getAISettings():
  return _settingsPayload()
@router.post("/api/AI/settings")
def saveAISettings(req: AISettingsReq):
  saveGeminiKey(req.geminiAPIKey)
  return _settingsPayload()
@router.delete("/api/AI/settings/APIKey")
def clearAIAPIKey():
  clearGeminiKey()
  return _settingsPayload()
class GenerateScriptsReq(BaseModel):
  APIKey: Optional[str] = None
  topic: Optional[str] = ""
  count: int = 6
  turns: int = 4
  requestID: Optional[str] = None
class CancelReq(BaseModel):
  requestID: str
@router.post("/api/AI/scripts/generate")
def generateAIScripts(req: GenerateScriptsReq):
  key = (req.APIKey or "").strip() or getSavedGeminiKey()
  if not key:
    raise HTTPException(status_code=400, detail="Chưa Có Khóa API Gemini. Nhập & Lưu Khóa Trước")
  stopEvent = threading.Event()
  if req.requestID:
    with _runningLock:
      _running[req.requestID] = stopEvent
  try:
    text, usedModel = AIGemini.generateScripts(
      APIKey=key,
      topic=req.topic,
      count=req.count,
      turns=req.turns,
      shouldStop=stopEvent.is_set,
    )
  except GeminiCancelled as e:
    raise HTTPException(status_code=409, detail=str(e))
  except GeminiError as e:
    raise HTTPException(status_code=400, detail=str(e))
  except Exception as e:
    raise HTTPException(status_code=500, detail=f"Lỗi Khi Gọi Gemini: {e}")
  finally:
    if req.requestID:
      with _runningLock:
        _running.pop(req.requestID, None)
  if stopEvent.is_set():
    raise HTTPException(status_code=409, detail="Đã Dừng Tạo Kịch Bản")
  parsed = parseDialogueScripts(text)
  if not parsed:
    raise HTTPException(
      status_code=400,
      detail="Gemini Trả Về Nội Dung Ko Đúng Định Dạng A:/B:. Thử Bấm Tạo Lại",
    )
  return {
    "status": "success",
    "scriptsText": text,
    "scriptCount": len(parsed),
    "turnCounts": [len(s) for s in parsed],
    "model": usedModel,
    "message": f"Đã Tạo {len(parsed)} Kịch Bản Hội Thoại",
  }
@router.post("/api/AI/scripts/cancel")
def cancelAIScripts(req: CancelReq):
  with _runningLock:
    ev = _running.get(req.requestID)
  if ev:
    ev.set()
  return {"status": "success", "cancelled": bool(ev)}