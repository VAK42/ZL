from client.modules.warmupChatbot.chatbotEngine import clearGeminiKey, getSavedGeminiKey, inboxAIBot, loadBotConfig, saveBotConfig, saveGeminiKey
from client.automation.zaloEngine import zaloEngine
from client.core.AIGemini import GeminiError
from fastapi import APIRouter, HTTPException
from client.core import AIGemini
from typing import List, Optional
from pydantic import BaseModel
import asyncio
router = APIRouter(tags=["Inbox AI Bot"])
class InboxAIConfigReq(BaseModel):
  geminiAPIKey: Optional[str] = None
  accountIDs: Optional[List[str]] = None
  systemPrompt: Optional[str] = None
  pollInterval: Optional[int] = None
  replyDelayMin: Optional[int] = None
  replyDelayMax: Optional[int] = None
  skipGroups: Optional[bool] = None
  autoPauseOnManualReply: Optional[bool] = None
  maxHistoryMessages: Optional[int] = None
class InboxAITestReq(BaseModel):
  message: str
  systemPrompt: Optional[str] = None
  customerName: Optional[str] = "Khách Hàng"
  geminiAPIKey: Optional[str] = None
class InboxAISuggestReq(BaseModel):
  accountID: str
  convID: str
  convName: Optional[str] = ""
@router.get("/api/autoReply/status")
def getAutoReplyAndWarmupStatus():
  return {
    "autoReplyRunning": inboxAIBot.running,
    "warmupRunning": getattr(zaloEngine, "warmupRunning", False),
  }
@router.get("/api/inbox/AIBot/config")
def getInboxAIBotConfig():
  return inboxAIBot.getStatus()
@router.post("/api/inbox/AIBot/config")
def updateInboxAIBotConfig(req: InboxAIConfigReq):
  if req.geminiAPIKey is not None:
    cleaned = req.geminiAPIKey.strip()
    if cleaned:
      saveGeminiKey(cleaned)
  partial = req.model_dump(exclude={"geminiAPIKey"}, exclude_none=True)
  if partial:
    cfg = saveBotConfig(partial)
    if inboxAIBot.running:
      inboxAIBot._config = cfg
  return inboxAIBot.getStatus()
@router.delete("/api/inbox/AIBot/APIKey")
def deleteInboxAIAPIKey():
  clearGeminiKey()
  return inboxAIBot.getStatus()
@router.post("/api/inbox/AIBot/start")
async def startInboxAIBot(req: Optional[InboxAIConfigReq] = None):
  if req and req.geminiAPIKey is not None and req.geminiAPIKey.strip():
    saveGeminiKey(req.geminiAPIKey.strip())
  override = req.model_dump(exclude={"geminiAPIKey"}, exclude_none=True) if req else None
  try:
    return await inboxAIBot.start(configOverride=override)
  except ValueError as ve:
    raise HTTPException(status_code=400, detail=str(ve))
  except Exception as e:
    raise HTTPException(status_code=500, detail=f"Ko Thể Bật AI Tự Động Trả Lời: {e}")
@router.post("/api/inbox/AIBot/stop")
async def stopInboxAIBot():
  return await inboxAIBot.stop()
@router.post("/api/inbox/AIBot/test")
async def testInboxAIReply(req: InboxAITestReq):
  sample = (req.message or "").strip()
  if not sample:
    raise HTTPException(status_code=400, detail="Vui Lòng Nhập Tin Nhắn Mẫu Của Khách Để Thử")
  APIKey = (req.geminiAPIKey or "").strip() or getSavedGeminiKey()
  if not APIKey:
    raise HTTPException(status_code=400, detail="Chưa Có Khóa API Gemini — Vui Lòng Nhập & Lưu Khóa Trước")
  cfg = loadBotConfig()
  prompt = req.systemPrompt if req.systemPrompt is not None else cfg.get("systemPrompt", "")
  try:
    reply, model = await asyncio.to_thread(
      AIGemini.generateCustomerReply,
      APIKey=APIKey,
      messages=[{"role": "user", "text": sample}],
      systemPrompt=prompt,
      customerName=req.customerName or "Khách Hàng",
      timeout=30,
    )
    return {"reply": reply, "model": model}
  except GeminiError as ge:
    raise HTTPException(status_code=400, detail=str(ge))
  except Exception as e:
    raise HTTPException(status_code=500, detail=f"Lỗi Thử Phản Hồi AI: {e}")
@router.post("/api/inbox/AIBot/suggest")
async def suggestInboxAIReply(req: InboxAISuggestReq):
  try:
    return await inboxAIBot.suggestReply(
      accountID=req.accountID,
      convID=req.convID,
      convName=req.convName or "",
    )
  except ValueError as ve:
    raise HTTPException(status_code=400, detail=str(ve))
  except GeminiError as ge:
    raise HTTPException(status_code=400, detail=str(ge))
  except Exception as e:
    raise HTTPException(status_code=500, detail=f"Ko Thể Gợi Ý Câu Trả Lời AI: {e}")
@router.post("/api/inbox/AIBot/conversations/{accountID}/{convID}/pause")
def pauseInboxAIConversation(accountID: str, convID: str):
  inboxAIBot.pauseConversation(accountID, convID)
  return {"status": "paused", "pausedConversations": inboxAIBot.getStatus()["pausedConversations"]}
@router.post("/api/inbox/AIBot/conversations/{accountID}/{convID}/resume")
def resumeInboxAIConversation(accountID: str, convID: str):
  inboxAIBot.resumeConversation(accountID, convID)
  return {"status": "active", "pausedConversations": inboxAIBot.getStatus()["pausedConversations"]}