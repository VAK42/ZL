from client.core.database import getCurrentOwnerID, localDBSession
from client.core.AIGemini import GeminiCancelled, GeminiError
from client.automation.browserManager import browserManager
from client.automation.zaloEngine import zaloEngine
from typing import Dict, List, Optional, Set, Tuple
from client.core import AIGemini
import datetime
import asyncio
import logging
import random
import json
import time
logger = logging.getLogger(__name__)
geminiKey = "geminiKey"
configSettingPrefix = "inboxAIBotConfig"
defaultBotConfig = {
  "accountIDs": [],
  "systemPrompt": (
    "Bạn là nhân viên tư vấn chăm sóc khách hàng trên Zalo.\n"
    "- Xưng 'em' và gọi khách là 'anh/chị' lịch sự, thân thiện.\n"
    "- Trả lời ngắn gọn, tự nhiên, đúng trọng tâm câu hỏi.\n"
    "- Nếu khách hỏi thông tin chưa có sẵn (giá cụ thể, tồn kho, đơn hàng riêng), "
    "hãy lịch sự hẹn kiểm tra và báo lại sớm."
  ),
  "pollInterval": 10,
  "replyDelayMin": 2,
  "replyDelayMax": 5,
  "skipGroups": True,
  "autoPauseOnManualReply": True,
  "maxHistoryMessages": 12,
}
def _UTCNowISO() -> str:
  return datetime.datetime.now(datetime.timezone.utc).isoformat()
def _configKey() -> str:
  owner = getCurrentOwnerID()
  return f"{configSettingPrefix}:{owner}" if owner else configSettingPrefix
def getSavedGeminiKey() -> str:
  with localDBSession() as c:
    c.execute("SELECT value FROM appSettings WHERE key = ?", (geminiKey,))
    row = c.fetchone()
    return (row["value"] if row else "").strip()
def saveGeminiKey(APIKey: str):
  key = (APIKey or "").strip()
  with localDBSession(commit=True) as c:
    if key:
      c.execute(
        "INSERT INTO appSettings (key, value, updatedAt) VALUES (?, ?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updatedAt = excluded.updatedAt",
        (geminiKey, key, _UTCNowISO()),
      )
    else:
      c.execute("DELETE FROM appSettings WHERE key = ?", (geminiKey,))
def clearGeminiKey():
  with localDBSession(commit=True) as c:
    c.execute("DELETE FROM appSettings WHERE key = ?", (geminiKey,))
def maskAPIKey(key: str) -> str:
  if not key:
    return ""
  if len(key) <= 10:
    return "*" * len(key)
  return f"{key[:6]}...{key[-4:]}"
def _sanitizeConfig(raw: dict) -> dict:
  cfg = dict(defaultBotConfig)
  if isinstance(raw, dict):
    if isinstance(raw.get("accountIDs"), list):
      cfg["accountIDs"] = [str(x).strip() for x in raw["accountIDs"] if str(x).strip()]
    if isinstance(raw.get("systemPrompt"), str):
      cfg["systemPrompt"] = raw["systemPrompt"]
    if raw.get("pollInterval") is not None:
      cfg["pollInterval"] = max(5, min(120, int(raw["pollInterval"])))
    if raw.get("replyDelayMin") is not None:
      cfg["replyDelayMin"] = max(0, min(30, int(raw["replyDelayMin"])))
    if raw.get("replyDelayMax") is not None:
      cfg["replyDelayMax"] = max(cfg["replyDelayMin"], min(60, int(raw["replyDelayMax"])))
    if raw.get("skipGroups") is not None:
      cfg["skipGroups"] = bool(raw["skipGroups"])
    if raw.get("autoPauseOnManualReply") is not None:
      cfg["autoPauseOnManualReply"] = bool(raw["autoPauseOnManualReply"])
    if raw.get("maxHistoryMessages") is not None:
      cfg["maxHistoryMessages"] = max(4, min(30, int(raw["maxHistoryMessages"])))
  return cfg
def loadBotConfig() -> dict:
  key = _configKey()
  try:
    with localDBSession() as c:
      c.execute("SELECT value FROM appSettings WHERE key = ?", (key,))
      row = c.fetchone()
      if not row and key != configSettingPrefix:
        c.execute("SELECT value FROM appSettings WHERE key = ?", (configSettingPrefix,))
        row = c.fetchone()
      if row and row["value"]:
        return _sanitizeConfig(json.loads(row["value"]))
  except Exception as e:
    logger.warning("Ko Đọc Được Cấu Hình AI Inbox Bot: %s", e)
  return dict(defaultBotConfig)
def saveBotConfig(partial: dict) -> dict:
  current = loadBotConfig()
  merged = dict(current)
  for k, v in (partial or {}).items():
    if v is not None and k in defaultBotConfig:
      merged[k] = v
  cleaned = _sanitizeConfig(merged)
  with localDBSession(commit=True) as c:
    c.execute(
      "INSERT INTO appSettings (key, value, updatedAt) VALUES (?, ?, ?) "
      "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updatedAt = excluded.updatedAt",
      (_configKey(), json.dumps(cleaned, ensure_ascii=False), _UTCNowISO()),
    )
  return cleaned
def _formatMessageForAI(rawMsg) -> str:
  if rawMsg is None:
    return ""
  text = str(rawMsg).strip()
  if not text:
    return ""
  if text.startswith("{") and text.endswith("}"):
    try:
      obj = json.loads(text)
      if isinstance(obj, dict):
        if any(k in obj for k in ("thumbUrl", "rawUrl", "oriUrl", "hdUrl")):
          caption = str(obj.get("title") or obj.get("description") or "").strip()
          return f"[Hình Ảnh] {caption}".strip()
        if "catId" in obj or "stickerId" in obj or obj.get("type") == "sticker":
          return "[Nhãn Dán]"
        if "href" in obj:
          title = str(obj.get("title") or "").strip()
          href = str(obj.get("href") or "").strip()
          return f"{title} ({href})".strip() if title else href
        if "fileName" in obj or "fileName" in obj:
          fname = obj.get("fileName") or obj.get("fileName")
          return f"[Tệp Đính Kèm: {fname}]"
        if "voiceUrl" in obj or "audioUrl" in obj:
          return "[Tin Nhắn Thoại]"
        desc = str(obj.get("title") or obj.get("description") or obj.get("text") or "").strip()
        if desc:
          return desc
    except Exception:
      pass
  return text
def _normalizeConvKey(accountID: str, convID: str) -> Tuple[str, str]:
  convID = str(convID or "").strip()
  return (str(accountID), convID.lstrip("g") if convID.startswith("g") and convID[1:].isdigit() else convID)
class InboxAIBotEngine:
  def __init__(self):
    self.running: bool = False
    self._task: Optional[asyncio.Task] = None
    self._config: dict = dict(defaultBotConfig)
    self._startedAtMS: int = 0
    self._baseline: Dict[Tuple[str, str], Tuple[int, str]] = {}
    self._initializedAccounts: Set[str] = set()
    self._repliedMsgIDs: Dict[Tuple[str, str], str] = {}
    self._pausedConvs: Set[Tuple[str, str]] = set()
    self._inFlight: Set[Tuple[str, str]] = set()
    self.repliedCount: int = 0
    self.lastReplyAt: str = ""
    self.lastModel: str = ""
    self.lastError: str = ""
  def _notifyStatus(self):
    cb = getattr(zaloEngine, "statusCallback", None)
    if callable(cb):
      try:
        cb()
      except Exception:
        pass
  async def _log(
    self,
    level: str,
    message: str,
    accountID: Optional[str] = None,
    event: Optional[str] = None,
    convID: Optional[str] = None,
    msg: Optional[dict] = None,
  ):
    cb = getattr(zaloEngine, "logCallback", None)
    payload = {
      "timestamp": datetime.datetime.now().strftime("%H:%M:%S"),
      "level": level,
      "message": message,
      "accountID": accountID,
    }
    if event:
      payload["event"] = event
    if convID:
      payload["convID"] = convID
    if msg is not None:
      payload["msg"] = msg
    if cb:
      try:
        await cb(payload)
      except Exception:
        pass
  def getStatus(self) -> dict:
    cfg = self._config if self.running else loadBotConfig()
    APIKey = getSavedGeminiKey()
    return {
      "running": self.running,
      "hasApiKey": bool(APIKey),
      "maskedKey": maskAPIKey(APIKey),
      "config": cfg,
      "pausedConversations": [f"{acc}:{convID}" for acc, convID in sorted(self._pausedConvs)],
      "stats": {
        "repliedCount": self.repliedCount,
        "lastReplyAt": self.lastReplyAt,
        "lastModel": self.lastModel,
        "lastError": self.lastError,
      },
    }
  def pauseConversation(self, accountID: str, convID: str):
    self._pausedConvs.add(_normalizeConvKey(accountID, convID))
  def resumeConversation(self, accountID: str, convID: str):
    self._pausedConvs.discard(_normalizeConvKey(accountID, convID))
  def isConversationPaused(self, accountID: str, convID: str) -> bool:
    return _normalizeConvKey(accountID, convID) in self._pausedConvs
  def markManualReply(self, accountID: str, convID: str):
    if self.running and self._config.get("autoPauseOnManualReply", True):
      self.pauseConversation(accountID, convID)
  def _seedBaselineFromDB(self, accountIDs: List[str]):
    self._baseline.clear()
    self._initializedAccounts.clear()
    if not accountIDs:
      return
    try:
      placeholders = ",".join(["?"] * len(accountIDs))
      with localDBSession() as c:
        c.execute(
          f"SELECT account_id, conv_id, last_time, last_msg FROM account_conversations WHERE account_id IN ({placeholders})",
          tuple(accountIDs),
        )
        for row in c.fetchall():
          key = _normalizeConvKey(row["accountID"], row["convID"])
          self._baseline[key] = (int(row["lastTime"] or 0), str(row["lastMsg"] or ""))
    except Exception as e:
      logger.warning("Ko Tạo Được Mốc Hội Thoại Ban Đầu: %s", e)
  async def start(self, configOverride: Optional[dict] = None) -> dict:
    if configOverride:
      cfg = saveBotConfig(configOverride)
    else:
      cfg = loadBotConfig()
    APIKey = getSavedGeminiKey()
    if not APIKey:
      raise ValueError("Chưa Có Khóa API Gemini — Vui Lòng Nhập & Lưu Khóa Trước Khi Bật AI")
    if not cfg.get("accountIDs"):
      raise ValueError("Vui Lòng Chọn Ít Nhất 1 Tài Khoản Zalo Để Bật AI Tự Động Trả Lời")
    if self.running:
      self._config = cfg
      return self.getStatus()
    self._config = cfg
    self._startedAtMS = int(time.time() * 1000)
    self._repliedMsgIDs.clear()
    self._inFlight.clear()
    self.lastError = ""
    self._seedBaselineFromDB(cfg["accountIDs"])
    self.running = True
    zaloEngine.autoReplyRunning = True
    self._notifyStatus()
    self._task = asyncio.create_task(self._pollLoop())
    await self._log(
      "info",
      f"[AI Inbox Bot] Đã Bật AI Tự Động Trả Lời Cho {len(cfg['accountIDs'])} Tài Khoản (Chu Kỳ {cfg['pollInterval']}s)",
    )
    return self.getStatus()
  async def stop(self) -> dict:
    wasRunning = self.running
    self.running = False
    zaloEngine.autoReplyRunning = False
    self._notifyStatus()
    if self._task and not self._task.done():
      self._task.cancel()
      try:
        await self._task
      except asyncio.CancelledError:
        pass
      except Exception:
        pass
    self._task = None
    if wasRunning:
      await self._log("info", "[AI Inbox Bot] Đã Tắt AI Tự Động Trả Lời")
    return self.getStatus()
  async def _pollLoop(self):
    try:
      while self.running:
        cfg = dict(self._config)
        accountIDs = list(cfg.get("accountIDs") or [])
        for accountID in accountIDs:
          if not self.running:
            break
          try:
            await self._checkAccount(accountID, cfg)
          except asyncio.CancelledError:
            raise
          except Exception as e:
            self.lastError = str(e)[:240]
            logger.warning("[AI Inbox Bot] Lỗi Quét Tài Khoản %s: %s", accountID, e)
        interval = max(5, int(cfg.get("pollInterval") or 10))
        for _ in range(interval * 2):
          if not self.running:
            break
          await asyncio.sleep(0.5)
    except asyncio.CancelledError:
      pass
    finally:
      self.running = False
      zaloEngine.autoReplyRunning = False
      self._notifyStatus()
  async def _checkAccount(self, accountID: str, cfg: dict):
    convs = await browserManager.fetchInboxConversations(accountID, limit=30)
    if not convs:
      return
    firstPass = accountID not in self._initializedAccounts
    if firstPass:
      self._initializedAccounts.add(accountID)
      for cv in convs:
        convID = str(cv.get("convID") or "").strip()
        if not convID:
          continue
        key = _normalizeConvKey(accountID, convID)
        lastTime = int(cv.get("lastTime") or 0)
        lastMsg = str(cv.get("lastMsg") or "")
        if key not in self._baseline and lastTime < self._startedAtMS:
          self._baseline[key] = (lastTime, lastMsg)
    skipGroups = bool(cfg.get("skipGroups", True))
    for cv in convs:
      if not self.running:
        return
      convID = str(cv.get("convID") or "").strip()
      if not convID:
        continue
      isGroup = bool(cv.get("isGroup"))
      if skipGroups and isGroup:
        continue
      key = _normalizeConvKey(accountID, convID)
      if key in self._pausedConvs or key in self._inFlight:
        continue
      lastTime = int(cv.get("lastTime") or 0)
      lastMsg = str(cv.get("lastMsg") or "")
      unread = int(cv.get("unread") or 0)
      prev = self._baseline.get(key)
      isNewAfterStart = lastTime >= self._startedAtMS and (prev is None or lastTime > prev[0] or lastMsg != prev[1])
      isChangedUnread = unread > 0 and prev is not None and (lastTime != prev[0] or lastMsg != prev[1])
      if not (isNewAfterStart or isChangedUnread):
        continue
      await self._handleConversation(accountID, cv, cfg)
  async def _handleConversation(self, accountID: str, cv: dict, cfg: dict):
    convID = str(cv.get("convID") or "").strip()
    convName = str(cv.get("name") or convID).strip()
    key = _normalizeConvKey(accountID, convID)
    self._inFlight.add(key)
    try:
      limit = max(4, min(30, int(cfg.get("maxHistoryMessages") or 12)))
      msgs = await browserManager.fetchInboxMessages(accountID, convID, limit=limit)
      if not msgs:
        return
      latest = msgs[-1]
      if int(latest.get("isMe") or 0) == 1:
        self._baseline[key] = (int(cv.get("lastTime") or 0), str(cv.get("lastMsg") or ""))
        return
      latestTS = int(latest.get("timestamp") or 0)
      if latestTS > 0 and latestTS < self._startedAtMS - 5000:
        self._baseline[key] = (int(cv.get("lastTime") or 0), str(cv.get("lastMsg") or ""))
        return
      latestID = str(latest.get("msgID") or f"{latestTS}:{latest.get('message', '')[:40]}")
      if self._repliedMsgIDs.get(key) == latestID:
        return
      for _ in range(7):
        if not self.running or key in self._pausedConvs:
          return
        await asyncio.sleep(0.5)
      msgs = await browserManager.fetchInboxMessages(accountID, convID, limit=limit)
      if not msgs:
        return
      latest = msgs[-1]
      if int(latest.get("isMe") or 0) == 1:
        return
      latestTS = int(latest.get("timestamp") or 0)
      latestID = str(latest.get("msgID") or f"{latestTS}:{latest.get('message', '')[:40]}")
      if self._repliedMsgIDs.get(key) == latestID:
        return
      history = []
      for m in msgs[-limit:]:
        formatted = _formatMessageForAI(m.get("message"))
        if not formatted:
          continue
        history.append({
          "role": "model" if int(m.get("isMe") or 0) == 1 else "user",
          "text": formatted,
        })
      if not history or history[-1]["role"] != "user":
        return
      APIKey = getSavedGeminiKey()
      if not APIKey:
        self.lastError = "Thiếu Khóa API Gemini"
        return
      try:
        replyText, usedModel = await asyncio.to_thread(
          AIGemini.generateCustomerReply,
          APIKey=APIKey,
          messages=history,
          systemPrompt=cfg.get("systemPrompt") or "",
          customerName=convName,
          timeout=30,
          shouldStop=lambda: not self.running,
        )
      except GeminiCancelled:
        return
      except GeminiError as ge:
        self.lastError = str(ge)
        await self._log("warning", f"[AI Inbox Bot] Lỗi Gemini Khi Trả Lời '{convName}': {ge}", accountID=accountID)
        return
      delayMin = max(0, int(cfg.get("replyDelayMin") or 0))
      delayMax = max(delayMin, int(cfg.get("replyDelayMax") or delayMin))
      if delayMax > 0:
        waitS = random.uniform(delayMin, delayMax)
        endT = time.monotonic() + waitS
        while time.monotonic() < endT:
          if not self.running or key in self._pausedConvs:
            return
          await asyncio.sleep(0.25)
      if not self.running or key in self._pausedConvs:
        return
      sentData = await browserManager.sendInboxMessage(
        accountID,
        convID,
        replyText,
        convName=convName,
      )
      self._repliedMsgIDs[key] = latestID
      self._baseline[key] = (int(time.time() * 1000), replyText)
      self.repliedCount += 1
      self.lastReplyAt = _UTCNowISO()
      self.lastModel = usedModel
      self.lastError = ""
      await self._log(
        "success",
        f"[AI Inbox Bot] Đã Trả Lời '{convName}' ({usedModel}): {replyText[:80]}",
        accountID=accountID,
        event="newInboxMsg",
        convID=convID,
        msg=sentData,
      )
    finally:
      self._inFlight.discard(key)
  async def suggestReply(self, accountID: str, convID: str, convName: str = "") -> dict:
    APIKey = getSavedGeminiKey()
    if not APIKey:
      raise ValueError("Chưa Có Khóa API Gemini — Vui Lòng Nhập Khóa Trong Cài Đặt AI Trả Lời Tự Động")
    cfg = loadBotConfig()
    limit = max(4, min(30, int(cfg.get("maxHistoryMessages") or 12)))
    cleanID = convID.replace("g", "")
    withG = f"g{cleanID}"
    with localDBSession() as c:
      c.execute(
        """
        SELECT * FROM (
          SELECT isMe, message, timestamp FROM accountMessages
          WHERE accountID = ? AND (convID = ? OR convID = ? OR convID = ?)
          ORDER BY timestamp DESC
          LIMIT ?
        ) sub
        ORDER BY timestamp ASC
        """,
        (accountID, convID, cleanID, withG, limit),
      )
      rows = [dict(r) for r in c.fetchall()]
    if not rows:
      rows = await browserManager.fetchInboxMessages(accountID, convID, limit=limit)
    history = []
    for m in rows:
      formatted = _formatMessageForAI(m.get("message"))
      if not formatted:
        continue
      history.append({
        "role": "model" if int(m.get("isMe") or 0) == 1 else "user",
        "text": formatted,
      })
    if not history:
      raise ValueError("Chưa Có Nội Dung Tin Nhắn Nào Trong Hội Thoại Này Để AI Gợi Ý")
    if history[-1]["role"] != "user":
      history.append({
        "role": "user",
        "text": "(Hãy viết 1 câu nhắn tiếp nối lịch sự, ngắn gọn để chăm sóc khách hàng)",
      })
    replyText, usedModel = await asyncio.to_thread(
      AIGemini.generateCustomerReply,
      APIKey=APIKey,
      messages=history,
      systemPrompt=cfg.get("systemPrompt") or "",
      customerName=convName,
      timeout=30,
    )
    return {"reply": replyText, "model": usedModel}
inboxAIBot = InboxAIBotEngine()