import requests
import time
APIRoot = "https://generativelanguage.googleapis.com/v1beta"
_lastOKModel = {}
class GeminiError(Exception):
  pass
class GeminiCancelled(GeminiError):
  pass
def _explainHTTPError(resp) -> str:
  try:
    detail = resp.json().get("error", {}).get("message", "")
  except Exception:
    detail = (resp.text or "")[:300]
  low = (detail or "").lower()
  if "api key not valid" in low or "api_key_invalid" in low:
    return "Khóa API Ko Hợp Lệ. Kiểm Tra Lại Xem Đã Sao Chép Đủ Khóa Từ Google AI Studio Chưa"
  if "api key expired" in low:
    return "Khóa API Đã Hết Hạn. Tạo Khóa Mới Trên Google AI Studio"
  if "has not been used" in low or "is disabled" in low:
    return "Dự Án Của Khóa Này Chưa Bật Generative Language API. Vào Google Cloud Console Bật Dịch Vụ Rồi Thử Lại"
  if resp.status_code in (401, 403):
    return f"Khóa API Bị Từ Chối (HTTP {resp.status_code}). Kiểm Tra Lại Khóa Hoặc Khóa Chưa Bật Generative Language API{f': {detail}' if detail else ''}"
  if resp.status_code == 404:
    return f"Model Ko Dùng Được (HTTP 404){f': {detail}' if detail else ''}"
  if resp.status_code == 429:
    return f"Vượt Hạn Mức Gọi API Của Google, Thử Lại Sau Ít Phút{f': {detail}' if detail else ''}"
  if resp.status_code in (500, 502, 503, 504):
    return "Máy Chủ Gemini Đang Quá Tải, Thử Lại Sau Ít Phút"
  return f"Google Trả Về HTTP {resp.status_code}{f': {detail}' if detail else ''}"
def _buildPrompt(topic: str, count: int, turns: int) -> str:
  topicLine = (topic or "").strip() or "chuyện đời thường giữa hai người bạn/đồng nghiệp quen biết"
  return "\n".join([
    "Bạn là người viết kịch bản hội thoại tiếng Việt đời thường.",
    "",
    f"Hãy viết {count} đoạn hội thoại ngắn qua tin nhắn Zalo giữa HAI người bạn đã quen nhau.",
    f"Chủ đề: {topicLine}",
    "",
    "QUY TẮC BẮT BUỘC VỀ ĐỊNH DẠNG:",
    f"- Mỗi đoạn hội thoại có {turns} lượt lời, luân phiên A rồi B.",
    '- Mỗi dòng bắt đầu bằng "A: " hoặc "B: " (A là người mở lời).',
    "- Giữa hai đoạn hội thoại để đúng 1 dòng trống.",
    "- Không đánh số, không tiêu đề, không giải thích, không dùng markdown.",
    "",
    "QUY TẮC VỀ NỘI DUNG:",
    "- Văn nói tự nhiên của người Việt nhắn tin: ngắn, đơn giản, không trang trọng.",
    "- Lượt sau phải ăn nhập với lượt trước, đọc vào thấy đúng là đang trò chuyện.",
    "- Tuyệt đối không quảng cáo, không bán hàng, không link, không số điện thoại.",
    "- Không dùng emoji.",
    "- Mỗi lượt tối đa khoảng 20 từ.",
    "",
    "QUY TẮC SPINTAX (quan trọng):",
    "- Trong mỗi lượt, đặt 1 đến 2 cụm từ có thể thay thế vào ngoặc nhọn, các phương án ngăn bằng dấu |",
    "- Ví dụ: A: {Alo|Chào bạn} dạo này {sao rồi|thế nào}?",
    "- Mỗi cụm cho 2 đến 3 phương án.",
    "- Có thể dùng {name} để chèn tên người nhận, nhiều nhất 1 lần mỗi đoạn.",
    "- {name} phải đứng riêng đúng như vậy, không đặt vào trong cụm thay thế (sai: {name|bạn}, {Ê|name}).",
    "",
    "Chỉ trả về nội dung các đoạn hội thoại theo đúng định dạng trên.",
  ])
models = [
  "gemini-3.5-flash-lite",
  "gemini-3.8-flash",
  "gemini-3.6-flash",
]
retryWaits = [2, 5]
_transientStatus = (429, 500, 502, 503, 504)
def _wait(seconds: float, shouldStop=None):
  end = time.monotonic() + seconds
  while time.monotonic() < end:
    if shouldStop and shouldStop():
      raise GeminiCancelled("Đã Dừng Tạo Kịch Bản")
    time.sleep(0.2)
def _candidateModels(key: str) -> list:
  lastOK = _lastOKModel.get(key, "")
  if lastOK in models:
    return [lastOK] + [m for m in models if m != lastOK]
  return list(models)
def _errorDetail(resp) -> str:
  try:
    return resp.json().get("error", {}).get("message", "") or ""
  except Exception:
    return (resp.text or "")[:300]
def _isKeyProblem(resp) -> bool:
  low = _errorDetail(resp).lower()
  if any(k in low for k in ("api key not valid", "api_key_invalid", "api key expired", "has not been used", "is disabled")):
    return True
  return resp.status_code == 401
def generateScripts(APIKey: str, topic: str = "", count: int = 6, turns: int = 4, timeout: int = 40, shouldStop=None):
  key = (APIKey or "").strip()
  if not key:
    raise GeminiError("Chưa Nhập Khóa API Gemini")
  count = max(1, min(20, int(count or 6)))
  turns = max(2, min(10, int(turns or 4)))
  payload = {
    "contents": [{"parts": [{"text": _buildPrompt(topic, count, turns)}]}],
    "generationConfig": {
      "temperature": 1.0,
      "topP": 0.95,
      "maxOutputTokens": 4096,
      "thinkingConfig": {"thinkingLevel": "low"},
    },
  }
  candidatesList = _candidateModels(key)
  lastError = "Ko Có Model Nào Để Thử"
  overloaded = False
  for roundNo in range(len(retryWaits) + 1):
    if roundNo > 0:
      _wait(retryWaits[roundNo - 1], shouldStop)
    retryModels = []
    for mdl in candidatesList:
      if shouldStop and shouldStop():
        raise GeminiCancelled("Đã Dừng Tạo Kịch Bản")
      try:
        resp = requests.post(
          f"{APIRoot}/models/{mdl}:generateContent",
          params={"key": key},
          json=payload,
          timeout=timeout,
        )
      except requests.Timeout:
        lastError = f"{mdl}: Google Phản Hồi Quá Lâu"
        retryModels.append(mdl)
        continue
      except requests.RequestException as e:
        raise GeminiError(f"Ko Kết Nối Được Tới Google: {e}")
      if resp.status_code != 200:
        if _isKeyProblem(resp) or resp.status_code == 403:
          raise GeminiError(_explainHTTPError(resp))
        lastError = f"{mdl}: {_explainHTTPError(resp)}"
        if resp.status_code in _transientStatus:
          overloaded = True
          retryModels.append(mdl)
        continue
      data = resp.json()
      candidates = data.get("candidates") or []
      parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
      text = "\n".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
      blocks = [b for b in _cleanOutput(text).split("\n\n") if b.strip()]
      if not blocks:
        reason = (data.get("promptFeedback") or {}).get("blockReason") or (candidates[0].get("finishReason") if candidates else "")
        lastError = f"{mdl}: Trả Về Nội Dung Rỗng{f' ({reason})' if reason else ''}"
        retryModels.append(mdl)
        continue
      _lastOKModel[key] = mdl
      return "\n\n".join(blocks[:count]), mdl
    if not retryModels:
      break
    candidatesList = retryModels
  if overloaded:
    raise GeminiError("Máy Chủ Gemini Đang Quá Tải, Đã Thử Lại Nhiều Lần Vẫn Chưa Được. Đợi 1-2 Phút Rồi Bấm Tạo Lại")
  raise GeminiError(f"Ko Tạo Được Kịch Bản. Lỗi Cuối: {lastError}")
def _cleanOutput(text: str) -> str:
  lines = []
  for raw in text.replace("\r\n", "\n").split("\n"):
    line = raw.strip()
    if line.startswith("```"):
      continue
    if not line:
      lines.append("")
      continue
    head = line[:2].upper()
    if head in ("A:", "B:"):
      lines.append(head[0] + ":" + line[2:])
  out, prevBlank = [], False
  for l in lines:
    blank = (l == "")
    if blank and prevBlank:
      continue
    out.append(l)
    prevBlank = blank
  return "\n".join(out).strip()
defaultCustomerSystemPrompt = (
  "Bạn là nhân viên tư vấn chăm sóc khách hàng trên Zalo. "
  "Trả lời tự nhiên, lịch sự, ngắn gọn, đi thẳng vào câu hỏi của khách."
)
def _normalizeChatContents(messages: list) -> list:
  merged = []
  for item in messages or []:
    role = "model" if item.get("role") == "model" else "user"
    text = str(item.get("text") or "").strip()
    if not text:
      continue
    if merged and merged[-1]["role"] == role:
      merged[-1]["parts"][0]["text"] += "\n" + text
    else:
      merged.append({"role": role, "parts": [{"text": text}]})
  while merged and merged[0]["role"] != "user":
    merged.pop(0)
  return merged
def _buildCustomerSystemInstruction(systemPrompt: str, customerName: str = "") -> str:
  base = (systemPrompt or "").strip() or defaultCustomerSystemPrompt
  lines = [
    base,
    "",
    "QUY TẮC TRẢ LỜI TIN NHẮN ZALO:",
    "- Chỉ trả về đúng nội dung tin nhắn gửi cho khách (không thêm tiêu đề, không giải thích, không bọc trong ngoặc kép hay markdown)",
    "- Giọng điệu tự nhiên như người thật nhắn tin Zalo, lịch sự, ngắn gọn, rõ ràng",
    "- Trả lời đúng ngôn ngữ khách đang dùng (mặc định tiếng Việt)",
    "- Nếu thông tin chưa có trong hướng dẫn ở trên (ví dụ giá sản phẩm hoặc chính sách đặc thù), không bịa đặt — hãy trả lời lịch sự rằng nhân viên sẽ kiểm tra và phản hồi lại sớm",
  ]
  cname = (customerName or "").strip()
  if cname:
    lines.append(f"- Tên hiển thị Zalo của khách hiện tại: {cname}")
  return "\n".join(lines)
def generateCustomerReply(
  APIKey: str,
  messages: list,
  systemPrompt: str = "",
  customerName: str = "",
  timeout: int = 30,
  shouldStop=None,
):
  key = (APIKey or "").strip()
  if not key:
    raise GeminiError("Chưa Nhập Khóa API Gemini")
  contents = _normalizeChatContents(messages)
  if not contents:
    raise GeminiError("Ko Có Nội Dung Tin Nhắn Khách Hàng Để Phản Hồi")
  payload = {
    "systemInstruction": {
      "parts": [{"text": _buildCustomerSystemInstruction(systemPrompt, customerName)}]
    },
    "contents": contents,
    "generationConfig": {
      "temperature": 0.65,
      "topP": 0.9,
      "maxOutputTokens": 512,
    },
  }
  candidatesList = _candidateModels(key)
  lastError = "Ko Có Model Nào Để Thử"
  overloaded = False
  for roundNo in range(len(retryWaits) + 1):
    if roundNo > 0:
      _wait(retryWaits[roundNo - 1], shouldStop)
    retryModels = []
    for mdl in candidatesList:
      if shouldStop and shouldStop():
        raise GeminiCancelled("Đã Dừng Phản Hồi AI")
      try:
        resp = requests.post(
          f"{APIRoot}/models/{mdl}:generateContent",
          params={"key": key},
          json=payload,
          timeout=timeout,
        )
      except requests.Timeout:
        lastError = f"{mdl}: Google Phản Hồi Quá Lâu"
        retryModels.append(mdl)
        continue
      except requests.RequestException as e:
        raise GeminiError(f"Ko Kết Nối Được Tới Google: {e}")
      if resp.status_code != 200:
        if _isKeyProblem(resp) or resp.status_code == 403:
          raise GeminiError(_explainHTTPError(resp))
        lastError = f"{mdl}: {_explainHTTPError(resp)}"
        if resp.status_code in _transientStatus:
          overloaded = True
          retryModels.append(mdl)
        continue
      data = resp.json()
      candidates = data.get("candidates") or []
      parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
      text = "\n".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
      if text:
        _lastOKModel[key] = mdl
        return text, mdl
      reason = (data.get("promptFeedback") or {}).get("blockReason") or (candidates[0].get("finishReason") if candidates else "")
      lastError = f"{mdl}: Trả Về Nội Dung Rỗng{f' ({reason})' if reason else ''}"
      retryModels.append(mdl)
    if not retryModels:
      break
    candidatesList = retryModels
  if overloaded:
    raise GeminiError("Máy Chủ Gemini Đang Quá Tải, Vui Lòng Thử Lại Sau Ít Phút")
  raise GeminiError(f"Ko Tạo Được Phản Hồi AI — Lỗi Cuối: {lastError}")