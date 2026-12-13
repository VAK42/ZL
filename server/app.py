from fastapi import FastAPI, HTTPException, Depends, Header, Request, WebSocket, WebSocketDisconnect, Query, UploadFile, File
from server.security import hashPassword, verifyPassword, createAccessToken, decodeAccessToken
from fastapi.responses import HTMLResponse, FileResponse, RedirectResponse, Response
from server.models import getDB, initDB, defaultSettings
from starlette.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field
from xml.sax.saxutils import escape as XMLEscape
from fastapi.staticfiles import StaticFiles
from typing import Optional, List, Dict
from email.message import EmailMessage
from contextlib import contextmanager
import urllib.request
import urllib.error
import threading
import datetime
import hashlib
import smtplib
import zipfile
import hmac
import json
import math
import time
import uuid
import csv
import io
import os
import re
app = FastAPI(title="Zalo Pro Server", version="1.0.0")
HTMLNoCacheHeaders = {
  "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
  "Pragma": "no-cache",
  "Expires": "0"
}
@app.middleware("http")
async def noCacheHTMLMiddleware(request: Request, callNext):
  response = await callNext(request)
  ctype = (response.headers.get("content-type") or "").lower()
  if "text/html" in ctype:
    for k, v in HTMLNoCacheHeaders.items():
      response.headers[k] = v
  return response
app.add_middleware(
  CORSMiddleware,
  allow_origins=["*"],
  allow_credentials=True,
  allow_methods=["*"],
  allow_headers=["*"],
)
staticDir = os.path.join(os.path.dirname(__file__), "static")
os.makedirs(staticDir, exist_ok=True)
app.mount("/static", StaticFiles(directory=staticDir), name="static")
@app.get("/favicon.ico", include_in_schema=False)
def serveFavicon():
  path = os.path.join(staticDir, "favicon.ico")
  if os.path.exists(path):
    return FileResponse(path, media_type="image/x-icon")
  raise HTTPException(status_code=404, detail="Ko Tìm Thấy Favicon")
initDB()
adminFallbackSub = {
  "planID": "enterprise",
  "expireDate": "2099-12-31T23:59:59+00:00",
  "maxZaloAccounts": 999,
  "maxDevices": 99,
  "status": "active"
}
validUserStatuses = {"active", "blocked", "pending"}
def UTCNow():
  return datetime.datetime.now(datetime.timezone.utc)
def parseUTC(ISOStr: str):
  dt = datetime.datetime.fromisoformat(ISOStr)
  return dt if dt.tzinfo else dt.replace(tzinfo=datetime.timezone.utc)
@contextmanager
def DBSession(commit: bool = False):
  conn = getDB()
  try:
    c = conn.cursor()
    yield c
    if commit:
      conn.commit()
  finally:
    conn.close()
trialPlanID = "trial"
def ensureTrialPlan():
  with DBSession(commit=True) as c:
    c.execute(
      'INSERT INTO plans (id, name, price, "durationDays", "maxZaloAccounts", "maxDevices", features, "isActive") VALUES (?, ?, ?, ?, ?, ?, ?, 1) ON CONFLICT (id) DO NOTHING',
      (trialPlanID, "Gói Dùng Thử", 0, 3, 3, 1, "Dùng Thử Miễn Phí 3 Ngày, Tối Đa 3 Nick Zalo, 1 Máy Tính")
    )
    c.execute("UPDATE plans SET name = ? WHERE id = 'starter' AND name = ?", ("Gói Cơ Bản", "Gói Dùng Thử / Cơ Bản"))
ensureTrialPlan()
def resolvePlan(c, planID: str = "starter"):
  c.execute("SELECT * FROM plans WHERE id = ?", (planID,))
  plan = c.fetchone()
  if not plan:
    c.execute("SELECT * FROM plans LIMIT 1")
    plan = c.fetchone()
  if not plan:
    raise HTTPException(status_code=400, detail="Gói Cước Ko Tồn Tại!")
  return plan
def normLower(val) -> str:
  return str(val or "").strip().lower()
def isLiveSub(sub, at=None) -> bool:
  if not sub or normLower(sub["status"]) != "active":
    return False
  try:
    return parseUTC(sub["expireDate"]) > (at or UTCNow())
  except Exception:
    return False
def getLatestSub(c, userID: str):
  c.execute('SELECT s.*, p.name AS "planName" FROM subscriptions s LEFT JOIN plans p ON s."planID" = p.id WHERE s."userID" = ? ORDER BY s."expireDate" DESC', (userID,))
  subs = c.fetchall()
  if not subs:
    return None
  now = UTCNow()
  for s in subs:
    if isLiveSub(s, now):
      return s
  return subs[0]
def getCurrentSub(c, userID: str):
  c.execute('SELECT s.*, p.name AS "planName" FROM subscriptions s LEFT JOIN plans p ON s."planID" = p.id WHERE s."userID" = ? ORDER BY s."expireDate" DESC', (userID,))
  subs = c.fetchall()
  now = UTCNow()
  for s in subs:
    if isLiveSub(s, now):
      return s
  for s in subs:
    if normLower(s["status"]) != "pending":
      return s
  return None
def passwordVersion(passwordHash: str) -> str:
  return hashlib.sha256(str(passwordHash or "").encode("utf-8")).hexdigest()[:16]
def getPendingRequest(c, userID: str, excludeID: str):
  c.execute(
    'SELECT s.*, p.name AS "planName" FROM subscriptions s LEFT JOIN plans p ON s."planID" = p.id WHERE s."userID" = ? AND s.id != ? AND lower(s.status) = \'pending\' ORDER BY s."expireDate" DESC LIMIT 1',
    (userID, excludeID)
  )
  return c.fetchone()
def deletePendingRequests(c, userID: str, excludeID: str):
  c.execute('DELETE FROM subscriptions WHERE "userID" = ? AND id != ? AND lower(status) = \'pending\'', (userID, excludeID))
def hasPendingRequest(c, userID: str, userStatus: str) -> bool:
  if normLower(userStatus) == "pending":
    return True
  c.execute('SELECT 1 FROM subscriptions WHERE "userID" = ? AND lower(status) = \'pending\' LIMIT 1', (userID,))
  return c.fetchone() is not None
def dropPendingRequests(c, userID: str):
  c.execute('SELECT COUNT(*) FROM subscriptions WHERE "userID" = ? AND lower(status) != \'pending\'', (userID,))
  if c.fetchone()[0] > 0:
    c.execute('DELETE FROM subscriptions WHERE "userID" = ? AND lower(status) = \'pending\'', (userID,))
  else:
    c.execute('UPDATE subscriptions SET status = \'rejected\' WHERE "userID" = ? AND lower(status) = \'pending\'', (userID,))
def getActivePlan(c, planID: str):
  c.execute('SELECT * FROM plans WHERE id = ? AND "isActive" = 1', (planID,))
  return c.fetchone()
def quotePlanChange(c, liveSub, newPlan, at) -> dict:
  price = int(newPlan["price"] or 0)
  if not isLiveSub(liveSub, at):
    return {"mode": "new", "price": price, "fullPrice": price, "credit": 0, "remainingDays": 0}
  remainingDays = max(0, round((parseUTC(liveSub["expireDate"]) - at).total_seconds() / 86400))
  if liveSub["planID"] == newPlan["id"]:
    return {"mode": "renew", "price": price, "fullPrice": price, "credit": 0, "remainingDays": remainingDays}
  c.execute('SELECT price, "durationDays" FROM plans WHERE id = ?', (liveSub["planID"],))
  oldPlan = c.fetchone()
  credit = round(int(oldPlan["price"] or 0) / (oldPlan["durationDays"] or 30) * remainingDays) if oldPlan else 0
  return {"mode": "change", "price": max(0, price - credit), "fullPrice": price, "credit": credit, "remainingDays": remainingDays}
quoteLogPrefix = "planQuote:"
def saveFrozenQuote(c, userID: str, pendingID: str, quote: dict):
  c.execute(
    'INSERT INTO "auditLogs" ("userID", action, "IPAddress", details, "createdAt") VALUES (?, ?, ?, ?, ?)',
    (userID, quoteLogPrefix + pendingID, "", json.dumps(quote), UTCNow().isoformat())
  )
def freezePendingQuote(c, userID: str, liveSub, quote: dict):
  pendingReq = getPendingRequest(c, userID, liveSub["id"] if isLiveSub(liveSub) else "")
  if pendingReq:
    saveFrozenQuote(c, userID, pendingReq["id"], quote)
def quotePendingRequest(c, liveSub, pendingReq) -> dict:
  c.execute('SELECT details FROM "auditLogs" WHERE action = ? ORDER BY id DESC LIMIT 1', (quoteLogPrefix + pendingReq["id"],))
  frozen = c.fetchone()
  if frozen:
    try:
      return json.loads(frozen["details"])
    except Exception:
      pass
  plan = resolvePlan(c, pendingReq["planID"])
  return quotePlanChange(c, liveSub, plan, parseUTC(pendingReq["startDate"]))
def getOrderablePlan(c, planID: str, userID: str):
  plan = getActivePlan(c, planID)
  if plan:
    return plan
  cur = getCurrentSub(c, userID)
  if cur and cur["planID"] == planID:
    c.execute("SELECT * FROM plans WHERE id = ?", (planID,))
    return c.fetchone()
  return None
def getActiveSubOrAdmin(c, userID: str, role: str):
  sub = getLatestSub(c, userID)
  if not sub and normLower(role) == "admin":
    return adminFallbackSub
  return sub
def upsertSubscription(c, sub, userID: str, plan, startStr: str, expireStr: str, status: str) -> bool:
  if sub:
    c.execute(
      'UPDATE subscriptions SET "planID" = ?, status = ?, "startDate" = ?, "expireDate" = ?, "maxZaloAccounts" = ?, "maxDevices" = ? WHERE id = ?',
      (plan["id"], status, startStr, expireStr, plan["maxZaloAccounts"], plan["maxDevices"], sub["id"])
    )
  else:
    c.execute(
      'INSERT INTO subscriptions (id, "userID", "planID", "startDate", "expireDate", status, "maxZaloAccounts", "maxDevices") VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
      (str(uuid.uuid4()), userID, plan["id"], startStr, expireStr, status, plan["maxZaloAccounts"], plan["maxDevices"])
    )
  if normLower(status) == "active":
    c.execute('SELECT COUNT(*) FROM devices WHERE "userID" = ?', (userID,))
    devCount = c.fetchone()[0]
    if devCount > int(plan["maxDevices"] or 1):
      c.execute('DELETE FROM devices WHERE "userID" = ?', (userID,))
      return True
  return False
def buildSubPayload(plan, expireStr: str, status: str = "active"):
  return {
    "planID": plan["id"],
    "planName": plan["name"],
    "expireDate": expireStr,
    "maxZaloAccounts": plan["maxZaloAccounts"],
    "maxDevices": plan["maxDevices"],
    "status": status
  }
VNTZ = datetime.timezone(datetime.timedelta(hours=7))
def clientIPOf(request: Request) -> str:
  return request.client.host if request and request.client else "unknown"
def formatVNDate(ISOStr, withTime: bool = False) -> str:
  try:
    dt = parseUTC(ISOStr).astimezone(VNTZ)
  except Exception:
    return ""
  return dt.strftime("%d/%m/%Y %H:%M" if withTime else "%d/%m/%Y")
eventPrefix = "event:"
def logEvent(c, userID: str, kind: str, details: Optional[dict] = None, by: str = "", ip: str = ""):
  data = dict(details or {})
  if by:
    data["by"] = by
  c.execute(
    'INSERT INTO "auditLogs" ("userID", action, "IPAddress", details, "createdAt") VALUES (?, ?, ?, ?, ?)',
    (userID, eventPrefix + kind, ip or "", json.dumps(data, ensure_ascii=False), UTCNow().isoformat())
  )
def parseDetails(raw) -> dict:
  try:
    val = json.loads(raw or "{}")
    return val if isinstance(val, dict) else {}
  except Exception:
    return {}
def cleanReason(val) -> str:
  return re.sub(r"\s+", " ", str(val or "")).strip()[:300]
def getLatestEvent(c, userID: str, kinds: List[str]):
  marks = ",".join("?" for _ in kinds)
  c.execute(
    f'SELECT id, action, details, "createdAt" FROM "auditLogs" WHERE "userID" = ? AND action IN ({marks}) ORDER BY id DESC LIMIT 1',
    (userID, *[eventPrefix + k for k in kinds])
  )
  return c.fetchone()
def getBlockReason(c, userID: str) -> str:
  row = getLatestEvent(c, userID, ["blocked", "unblocked", "rejectedAccount"])
  if not row or row["action"] == eventPrefix + "unblocked":
    return ""
  return parseDetails(row["details"]).get("reason") or ""
def withReason(base: str, reason: str) -> str:
  return f"{base} Lý Do: {reason}" if reason else base
def issueWebToken(u) -> str:
  return createAccessToken({
    "userID": u["id"],
    "email": u["email"],
    "fullName": u["fullName"],
    "role": u["role"],
    "pv": passwordVersion(u["passwordHash"])
  })
def validateNewPassword(PW: str, role: str) -> str:
  PW = PW or ""
  minLen = 8 if normLower(role) == "admin" else 6
  if len(PW.strip()) < minLen:
    raise HTTPException(status_code=400, detail=f"Mật Khẩu Mới Phải Có Ít Nhất {minLen} Ký Tự!")
  if len(PW) > 128:
    raise HTTPException(status_code=400, detail="Mật Khẩu Mới Quá Dài (Tối Đa 128 Ký Tự)!")
  return PW
def daysLeftOf(sub, now) -> Optional[int]:
  if not isLiveSub(sub, now):
    return None
  return max(0, math.ceil((parseUTC(sub["expireDate"]) - now).total_seconds() / 86400))
def expiryNotice(sub, now) -> Optional[dict]:
  left = daysLeftOf(sub, now)
  if left is None or left > 7 or not sub.get("id"):
    return None
  bucket = 7 if left > 3 else (3 if left > 1 else 1)
  planName = sub.get("planName") or sub.get("planID") or ""
  return {
    "id": f"expire:{sub['id']}:{sub['expireDate']}:{bucket}",
    "level": "warning",
    "title": "Gói Cước Sắp Hết Hạn",
    "message": f"Gói '{planName}' Hết Hạn Vào {formatVNDate(sub['expireDate'])} (Còn {left} Ngày). Vui Lòng Gia Hạn Trên Web Để Ko Bị Gián Đoạn!",
    "daysLeft": left
  }
onlineWindow = datetime.timedelta(minutes=11)
def buildCustomerRows(c, onlyUserID: Optional[str] = None) -> List[dict]:
  now = UTCNow()
  onlineCut = (now - onlineWindow).isoformat()
  if onlyUserID:
    c.execute('SELECT id, email, "fullName", phone, status, "createdAt" FROM users WHERE lower(role) = \'customer\' AND id = ?', (onlyUserID,))
  else:
    c.execute('SELECT id, email, "fullName", phone, status, "createdAt" FROM users WHERE lower(role) = \'customer\'')
  users = [dict(r) for r in c.fetchall()]
  c.execute('SELECT s.*, p.name AS "planName", p.price AS "planPrice" FROM subscriptions s LEFT JOIN plans p ON s."planID" = p.id ORDER BY s."expireDate" DESC')
  subsBy: Dict[str, list] = {}
  for s in c.fetchall():
    subsBy.setdefault(s["userID"], []).append(s)
  c.execute(
    'SELECT "userID", COUNT(*) AS total, SUM(CASE WHEN "lastHeartbeat" > ? THEN 1 ELSE 0 END) AS online, MAX("lastHeartbeat") AS "lastSeen" FROM devices GROUP BY "userID"',
    (onlineCut,)
  )
  devBy = {d["userID"]: d for d in c.fetchall()}
  c.execute(
    'SELECT "userID", action, details FROM "auditLogs" WHERE action IN (?, ?, ?) ORDER BY id',
    (eventPrefix + "blocked", eventPrefix + "unblocked", eventPrefix + "rejectedAccount")
  )
  reasonBy = {}
  for r in c.fetchall():
    reasonBy[r["userID"]] = "" if r["action"] == eventPrefix + "unblocked" else (parseDetails(r["details"]).get("reason") or "")
  rows = []
  for u in users:
    subs = subsBy.get(u["id"], [])
    joined = next((s for s in subs if normLower(s["status"]) == "pending"), subs[0] if subs else None)
    live = next((s for s in subs if isLiveSub(s, now)), None)
    cur = live or next((s for s in subs if normLower(s["status"]) != "pending"), None)
    dev = devBy.get(u["id"]) or {}
    row = dict(u)
    row["status"] = normLower(u["status"])
    row.update({
      "planID": joined["planID"] if joined else None,
      "subStartDate": joined["startDate"] if joined else None,
      "expireDate": joined["expireDate"] if joined else None,
      "subStatus": normLower(joined["status"]) if joined else "",
      "maxZaloAccounts": joined["maxZaloAccounts"] if joined else None,
      "maxDevices": joined["maxDevices"] if joined else None,
      "planName": joined["planName"] if joined else None,
      "planPrice": joined["planPrice"] if joined else None,
      "deviceCount": int(dev.get("total") or 0),
      "onlineDevices": int(dev.get("online") or 0),
      "lastSeen": dev.get("lastSeen"),
      "curPlanID": cur["planID"] if cur else None,
      "curPlanName": cur["planName"] if cur else None,
      "curExpireDate": cur["expireDate"] if cur else None,
      "curMaxDevices": cur["maxDevices"] if cur else None,
      "curState": "live" if live else ("expired" if cur and normLower(cur["status"]) == "active" else (normLower(cur["status"]) if cur else "none")),
      "daysLeft": daysLeftOf(live, now),
      "blockReason": reasonBy.get(u["id"], "") if row["status"] == "blocked" else ""
    })
    row["hasPending"] = row["status"] == "pending" or row["subStatus"] == "pending"
    if row["subStatus"] == "pending":
      latest = live or (subs[0] if subs else None)
      pendingReq = getPendingRequest(c, u["id"], latest["id"]) if isLiveSub(latest, now) else None
      if pendingReq:
        row["quote"] = quotePendingRequest(c, latest, pendingReq)
        row["currentPlanName"] = latest["planName"]
        row["currentExpireDate"] = latest["expireDate"]
      else:
        newReq = getPendingRequest(c, u["id"], "")
        if newReq:
          row["quote"] = quotePendingRequest(c, None, newReq)
        else:
          price = int(row["planPrice"] or 0)
          row["quote"] = {"mode": "new", "price": price, "fullPrice": price, "credit": 0, "remainingDays": 0}
    rows.append(row)
  return rows
userFilterKeys = {"all", "pending", "active", "expired", "expiring", "blocked", "online"}
userSortKeys = {"default", "createdDesc", "createdAsc", "expireAsc", "expireDesc", "name"}
def rowMatchesQuery(r: dict, q: str) -> bool:
  q = normLower(q)
  return not q or q in normLower(r["email"]) or q in normLower(r["fullName"]) or q in str(r["phone"] or "")
def rowMatchesFilter(r: dict, flt: str) -> bool:
  live = r["curState"] == "live"
  if flt == "pending":
    return r["hasPending"]
  if flt == "active":
    return r["status"] == "active" and live
  if flt == "expired":
    return r["status"] == "active" and not live
  if flt == "expiring":
    return r["status"] == "active" and live and r["daysLeft"] is not None and r["daysLeft"] <= 7
  if flt == "blocked":
    return r["status"] == "blocked"
  if flt == "online":
    return r["onlineDevices"] > 0
  return True
def countCustomerFilters(rows: List[dict], q: str) -> Dict[str, int]:
  matched = [r for r in rows if rowMatchesQuery(r, q)]
  return {k: sum(1 for r in matched if rowMatchesFilter(r, k)) for k in userFilterKeys}
def filterCustomerRows(rows: List[dict], q: str, flt: str, sort: str) -> List[dict]:
  flt = flt if flt in userFilterKeys else "all"
  out = [r for r in rows if rowMatchesQuery(r, q) and rowMatchesFilter(r, flt)]
  if sort == "createdAsc":
    out.sort(key=lambda r: r["createdAt"] or "")
  elif sort == "createdDesc":
    out.sort(key=lambda r: r["createdAt"] or "", reverse=True)
  elif sort in ("expireAsc", "expireDesc"):
    withDate = sorted([r for r in out if r["curExpireDate"]], key=lambda r: r["curExpireDate"], reverse=sort == "expireDesc")
    out = withDate + [r for r in out if not r["curExpireDate"]]
  elif sort == "name":
    out.sort(key=lambda r: normLower(r["fullName"]))
  else:
    out.sort(key=lambda r: r["createdAt"] or "", reverse=True)
    out.sort(key=lambda r: 0 if r["hasPending"] else 1)
  return out
userStatusLabels = {"active": "Hoạt Động", "blocked": "Bị Khóa", "pending": "Chờ Duyệt"}
curStateLabels = {"live": "Đang Dùng", "expired": "Hết Hạn", "none": "Chưa Có Gói", "rejected": "Bị Từ Chối", "pending": "Chờ Duyệt"}
exportHeaders = ["Họ Tên", "Email", "Số Điện Thoại", "Tài Khoản", "Gói Hiện Tại", "Trạng Thái Gói", "Hạn Dùng", "Còn (Ngày)", "Số Máy", "Máy Online", "Đang Xin Gói", "Ngày Đăng Ký", "Lý Do Khóa"]
def exportRowValues(r: dict) -> list:
  return [
    r["fullName"] or "",
    r["email"] or "",
    r["phone"] or "",
    userStatusLabels.get(r["status"], r["status"]),
    r["curPlanName"] or "",
    curStateLabels.get(r["curState"], r["curState"]),
    formatVNDate(r["curExpireDate"]) if r["curExpireDate"] else "",
    r["daysLeft"] if r["daysLeft"] is not None else "",
    r["deviceCount"],
    r["onlineDevices"],
    (r["planName"] or "") if r["subStatus"] == "pending" else "",
    formatVNDate(r["createdAt"], True) if r["createdAt"] else "",
    r["blockReason"] or ""
  ]
def CSVSafe(val):
  if isinstance(val, str) and val and (val[0] in "=@\t\r" or (val[0] in "+-" and not re.fullmatch(r"[+-][\d .]*", val))):
    return "'" + val
  return val
def buildCSV(headers: list, rows: List[list]) -> bytes:
  buf = io.StringIO()
  writer = csv.writer(buf)
  writer.writerow(headers)
  for r in rows:
    writer.writerow([CSVSafe(v) for v in r])
  return ("﻿" + buf.getvalue()).encode("utf-8")
XMLBadChars = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
def buildXLSX(headers: list, rows: List[list]) -> bytes:
  def colName(i: int) -> str:
    name = ""
    i += 1
    while i:
      i, rem = divmod(i - 1, 26)
      name = chr(65 + rem) + name
    return name
  def cellXML(ref: str, val, style: int = 0) -> str:
    st = f' s="{style}"' if style else ""
    if isinstance(val, (int, float)) and not isinstance(val, bool):
      return f'<c r="{ref}"{st}><v>{val}</v></c>'
    text = XMLEscape(XMLBadChars.sub("", str(val if val is not None else "")))
    return f'<c r="{ref}" t="inlineStr"{st}><is><t xml:space="preserve">{text}</t></is></c>'
  sheetRows = []
  for ri, row in enumerate([headers] + rows, start=1):
    cells = "".join(cellXML(f"{colName(ci)}{ri}", v, 1 if ri == 1 else 0) for ci, v in enumerate(row))
    sheetRows.append(f'<row r="{ri}">{cells}</row>')
  cols = "".join(f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>' for i, w in enumerate([24, 30, 16, 12, 22, 14, 13, 10, 8, 10, 20, 17, 30][:len(headers)]))
  sheet = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
    f'<cols>{cols}</cols><sheetData>{"".join(sheetRows)}</sheetData></worksheet>'
  )
  styles = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
    '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
    '</styleSheet>'
  )
  parts = {
    "[Content_Types].xml": (
      '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
      '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
      '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
      '<Default Extension="xml" ContentType="application/xml"/>'
      '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
      '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
      '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
      '</Types>'
    ),
    "_rels/.rels": (
      '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
      '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
      '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
      '</Relationships>'
    ),
    "xl/workbook.xml": (
      '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
      '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
      '<sheets><sheet name="Khach hang" sheetId="1" r:id="rId1"/></sheets></workbook>'
    ),
    "xl/_rels/workbook.xml.rels": (
      '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
      '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
      '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
      '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
      '</Relationships>'
    ),
    "xl/worksheets/sheet1.xml": sheet,
    "xl/styles.xml": styles
  }
  buf = io.BytesIO()
  with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
    for name, content in parts.items():
      zf.writestr(name, content)
  return buf.getvalue()
def SMTPConfigured() -> bool:
  return bool((os.getenv("SMTPHost") or "").strip() and (os.getenv("publicURL") or "").strip())
def sendMail(to: str, subject: str, body: str):
  host = os.getenv("SMTPHost").strip()
  port = int((os.getenv("SMTPPort") or "587").strip())
  SMTPUser = (os.getenv("SMTPUser") or "").strip()
  SMTPPass = os.getenv("SMTPPassword") or ""
  msg = EmailMessage()
  msg["Subject"] = subject
  msg["From"] = (os.getenv("SMTPFrom") or SMTPUser).strip()
  msg["To"] = to
  msg.set_content(body)
  if port == 465 or normLower(os.getenv("SMTPSSL")) in ("1", "true", "yes"):
    server = smtplib.SMTPSSL(host, port, timeout=15)
  else:
    server = smtplib.SMTP(host, port, timeout=15)
    server.starttls()
  try:
    if SMTPUser:
      server.login(SMTPUser, SMTPPass)
    server.send_message(msg)
  finally:
    server.quit()
async def broadcastAppRelease(version: str, downloadURL: str, changelog: str, mandatory: bool = False):
  await notificationManager.broadcastAll({
    "type": "newAppVersion",
    "title": f"Đã Có Phiên Bản Mới v{version}!",
    "version": version,
    "changelog": changelog,
    "downloadURL": downloadURL,
    "mandatory": mandatory
  })
class NotificationManager:
  def __init__(self):
    self.userSockets: Dict[str, List[WebSocket]] = {}
    self.adminSockets: List[WebSocket] = []
  async def connect(self, userID: str, role: str, websocket: WebSocket):
    await websocket.accept()
    self.userSockets.setdefault(userID, []).append(websocket)
    if normLower(role) == "admin" and websocket not in self.adminSockets:
      self.adminSockets.append(websocket)
  def disconnect(self, userID: str, websocket: WebSocket):
    sockets = self.userSockets.get(userID)
    if sockets:
      if websocket in sockets:
        sockets.remove(websocket)
      if not sockets:
        del self.userSockets[userID]
    if websocket in self.adminSockets:
      self.adminSockets.remove(websocket)
  async def _sendBatch(self, targets: List[tuple], data: dict):
    for userID, ws in targets:
      try:
        await ws.send_json(data)
      except Exception:
        if userID:
          self.disconnect(userID, ws)
        elif ws in self.adminSockets:
          self.adminSockets.remove(ws)
  async def notifyUser(self, userID: str, data: dict):
    targets = [(userID, ws) for ws in list(self.userSockets.get(userID, []))]
    await self._sendBatch(targets, data)
  async def notifyAdmins(self, data: dict):
    targets = [(None, ws) for ws in list(self.adminSockets)]
    await self._sendBatch(targets, data)
  async def broadcastAll(self, data: dict):
    targets = [(uid, ws) for uid, sockets in list(self.userSockets.items()) for ws in list(sockets)]
    await self._sendBatch(targets, data)
notificationManager = NotificationManager()
@app.websocket("/ws/notify")
async def websocketNotify(websocket: WebSocket, token: Optional[str] = Query(None)):
  payload = decodeAccessToken(token, verifyExp=False) if token else None
  userID = payload.get("userID") if payload and not payload.get("purpose") else None
  if not userID:
    await websocket.close(code=1008)
    return
  if payload.get("pv") and not decodeAccessToken(token, verifyExp=True):
    await websocket.close(code=1008)
    return
  with DBSession() as c:
    c.execute('SELECT role, status, "passwordHash" FROM users WHERE id = ?', (userID,))
    u = c.fetchone()
  if not u or normLower(u["status"]) not in ("active", "pending"):
    await websocket.close(code=1008)
    return
  if payload.get("pv") and payload.get("pv") != passwordVersion(u["passwordHash"]):
    await websocket.close(code=1008)
    return
  await notificationManager.connect(userID, u["role"], websocket)
  try:
    while True:
      await websocket.receive_text()
  except (WebSocketDisconnect, Exception):
    notificationManager.disconnect(userID, websocket)
class APISchema(BaseModel):
  model_config = ConfigDict(populate_by_name=True)
class RegisterRequest(APISchema):
  email: str
  password: str
  fullName: str
  phone: Optional[str] = ""
  planID: Optional[str] = "starter"
class LoginRequest(APISchema):
  email: str
  password: str
class VerifyLicenseRequest(APISchema):
  email: str
  password: str
  HWID: str
  deviceName: Optional[str] = "Windows PC"
class HeartbeatRequest(APISchema):
  token: str
  HWID: str
class ExtendSubRequest(APISchema):
  userID: str
  planID: str
  addDays: int
class ToggleStatusRequest(APISchema):
  userID: str
  status: str
  reason: Optional[str] = ""
class UserIDRequest(APISchema):
  userID: str
class RejectRequest(APISchema):
  userID: str
  reason: Optional[str] = ""
class ChangePasswordRequest(APISchema):
  currentPassword: str
  newPassword: str
class ForgotPasswordRequest(APISchema):
  email: str
class ResetPasswordRequest(APISchema):
  token: str
  newPassword: str
class OrderPlanRequest(APISchema):
  planID: str
class ApproveUserRequest(APISchema):
  userID: str
  planID: Optional[str] = None
  durationDays: Optional[int] = None
class AdminCreateUserRequest(APISchema):
  email: str
  password: str
  fullName: str
  phone: Optional[str] = ""
  planID: str = "starter"
  durationDays: int = 30
  status: str = "active"
class AdminUpdateUserRequest(APISchema):
  userID: str
  email: Optional[str] = None
  password: Optional[str] = None
  fullName: Optional[str] = None
  phone: Optional[str] = None
class SavePlanRequest(APISchema):
  id: Optional[str] = None
  name: str
  price: int
  durationDays: int
  maxZaloAccounts: int
  maxDevices: int
  features: Optional[str] = ""
  isActive: int = 1
  applyToExisting: bool = False
class SystemContactRequest(APISchema):
  phone: str
  zalo: str
  telegram: str
  bankInfo: str
def getCurrentUser(authorization: Optional[str] = Header(None)):
  if not authorization or not authorization.startswith("Bearer "):
    raise HTTPException(status_code=401, detail="Bạn Chưa Đăng Nhập Hoặc Phiên Đăng Nhập Ko Hợp Lệ!")
  token = authorization.split(" ", 1)[1]
  payload = decodeAccessToken(token)
  if not payload or not payload.get("userID") or payload.get("purpose"):
    raise HTTPException(status_code=401, detail="Phiên Đăng Nhập Đã Hết Hạn, Vui Lòng Đăng Nhập Lại!")
  with DBSession() as c:
    c.execute('SELECT role, "passwordHash" FROM users WHERE id = ?', (payload["userID"],))
    u = c.fetchone()
  if not u or payload.get("pv") != passwordVersion(u["passwordHash"]):
    raise HTTPException(status_code=401, detail="Phiên Đăng Nhập Đã Hết Hiệu Lực, Vui Lòng Đăng Nhập Lại!")
  payload["role"] = u["role"]
  return payload
def getAdminUser(currentUser: dict = Depends(getCurrentUser)):
  if normLower(currentUser.get("role")) != "admin":
    raise HTTPException(status_code=403, detail="Chỉ Có Admin Mới Có Quyền Truy Cập!")
  return currentUser
def getLicenseUser(authorization: Optional[str] = Header(None), xHWID: Optional[str] = Header(None, alias="X-HWID")):
  if not authorization or not authorization.startswith("Bearer "):
    raise HTTPException(status_code=401, detail="Thiếu Token Bản Quyền!")
  token = authorization.split(" ", 1)[1].strip()
  payload = decodeAccessToken(token)
  if not payload or not payload.get("userID") or payload.get("purpose"):
    raise HTTPException(status_code=401, detail="Phiên Bản Quyền Ko Hợp Lệ Hoặc Đã Hết Hạn!")
  HWID = str(xHWID or "").strip()
  tokenHWID = str(payload.get("HWID") or "").strip()
  if tokenHWID and tokenHWID != HWID:
    raise HTTPException(status_code=403, detail="Phiên Bản Quyền Ko Thuộc Về Máy Này!")
  now = UTCNow()
  with DBSession() as c:
    c.execute("SELECT role, status FROM users WHERE id = ?", (payload["userID"],))
    user = c.fetchone()
    if not user or normLower(user["status"]) != "active":
      raise HTTPException(status_code=403, detail="Tài Khoản Đã Bị Khóa Hoặc Ko Hoạt Động!")
    sub = getActiveSubOrAdmin(c, payload["userID"], user["role"])
    if not sub or normLower(sub["status"]) != "active" or parseUTC(sub["expireDate"]) < now:
      raise HTTPException(status_code=403, detail="Gói Cước Đã Hết Hạn!")
    if tokenHWID:
      c.execute('SELECT id FROM devices WHERE "userID" = ? AND "HWID" = ?', (payload["userID"], tokenHWID))
      if not c.fetchone():
        raise HTTPException(status_code=403, detail="Máy Này Đã Bị Gỡ Khỏi Tài Khoản!")
  return payload
@app.post("/api/auth/register")
async def register(req: RegisterRequest):
  email = req.email.strip().lower()
  if not email or "@" not in email:
    raise HTTPException(status_code=400, detail="Email Ko Hợp Lệ!")
  validateNewPassword(req.password, "customer")
  now = UTCNow()
  nowStr = now.isoformat()
  userID = str(uuid.uuid4())
  with DBSession(commit=True) as c:
    c.execute("SELECT id FROM users WHERE email = ?", (email,))
    if c.fetchone():
      raise HTTPException(status_code=400, detail="Email Này Đã Được Đăng Ký Trong Hệ Thống!")
    plan = getActivePlan(c, req.planID or "starter")
    if not plan:
      raise HTTPException(status_code=400, detail="Gói Cước Ko Hợp Lệ Hoặc Đã Ngừng Cung Cấp!")
    expireStr = (now + datetime.timedelta(days=plan["durationDays"])).isoformat()
    c.execute(
      'INSERT INTO users (id, email, "passwordHash", "fullName", phone, role, status, "createdAt") VALUES (?, ?, ?, ?, ?, \'customer\', \'pending\', ?)',
      (userID, email, hashPassword(req.password), req.fullName, req.phone, nowStr)
    )
    upsertSubscription(c, None, userID, plan, nowStr, expireStr, "pending")
    freezePendingQuote(c, userID, None, quotePlanChange(c, None, plan, now))
    logEvent(c, userID, "registered", {"planName": plan["name"], "price": int(plan["price"] or 0)}, by="self")
  await notificationManager.notifyAdmins({
    "type": "newUserPending",
    "title": "Khách Hàng Mới Đăng Ký!",
    "message": f"Khách Hàng {req.fullName} ({email}) Vừa Đăng Ký Gói '{plan['name']}', Đang Chờ Bạn Phê Duyệt.",
    "user": {
      "id": userID,
      "email": email,
      "fullName": req.fullName,
      "phone": req.phone,
      "planID": plan["id"],
      "planName": plan["name"],
      "status": "pending",
      "subStatus": "pending",
      "createdAt": nowStr,
      "deviceCount": 0
    }
  })
  return {
    "status": "pending",
    "message": "Đăng Ký Thành Công! Tài Khoản Của Bạn Đang Trong Trạng Thái Chờ Quản Trị Viên Phê Duyệt!",
    "userID": userID
  }
@app.post("/api/auth/login")
def login(req: LoginRequest):
  email = req.email.strip().lower()
  with DBSession() as c:
    c.execute("SELECT * FROM users WHERE email = ?", (email,))
    user = c.fetchone()
    if not user or not verifyPassword(req.password, user["passwordHash"]):
      raise HTTPException(status_code=400, detail="Email Hoặc Mật Khẩu Ko Chính Xác!")
    if normLower(user["status"]) == "blocked":
      raise HTTPException(status_code=403, detail=withReason("Tài Khoản Của Bạn Đã Bị Khóa Bởi Quản Trị Viên.", getBlockReason(c, user["id"])))
    sub = getLatestSub(c, user["id"])
    if sub:
      sub = {k: sub[k] for k in ("planID", "planName", "expireDate", "maxZaloAccounts", "maxDevices", "status")}
  token = issueWebToken(user)
  return {
    "status": "success",
    "token": token,
    "user": {
      "id": user["id"],
      "email": user["email"],
      "fullName": user["fullName"],
      "role": user["role"],
      "status": user["status"]
    },
    "subscription": dict(sub) if sub else None
  }
@app.get("/api/auth/me")
def getMe(user: dict = Depends(getCurrentUser)):
  with DBSession() as c:
    c.execute('SELECT id, email, "fullName", phone, role, status FROM users WHERE id = ?', (user["userID"],))
    u = c.fetchone()
    sub = getLatestSub(c, user["userID"])
    pendingReq = None
    planQuotes = {}
    if isLiveSub(sub):
      pendingReq = getPendingRequest(c, user["userID"], sub["id"])
      if pendingReq:
        pendingReq = dict(pendingReq)
        pendingReq["quote"] = quotePendingRequest(c, sub, pendingReq)
      now = UTCNow()
      c.execute('SELECT * FROM plans WHERE ("isActive" = 1 OR id = ?) AND id != ?', (sub["planID"], trialPlanID))
      for p in c.fetchall():
        planQuotes[p["id"]] = quotePlanChange(c, sub, p, now)
    currentPlan = None
    if sub:
      c.execute("SELECT * FROM plans WHERE id = ?", (sub["planID"],))
      cp = c.fetchone()
      currentPlan = dict(cp) if cp else None
    c.execute('SELECT * FROM devices WHERE "userID" = ?', (user["userID"],))
    onlineCut = (UTCNow() - onlineWindow).isoformat()
    devices = [dict(d, online=bool(d["lastHeartbeat"] and d["lastHeartbeat"] > onlineCut)) for d in c.fetchall()]
    lastRejection = None
    rej = getLatestEvent(c, user["userID"], ["rejectedPlan", "planRequested", "approved", "extended"])
    if rej and rej["action"] == eventPrefix + "rejectedPlan" and not pendingReq:
      try:
        if UTCNow() - parseUTC(rej["createdAt"]) < datetime.timedelta(days=14):
          d = parseDetails(rej["details"])
          lastRejection = {"planName": d.get("planName") or "", "reason": d.get("reason") or "", "createdAt": rej["createdAt"]}
      except Exception:
        pass
  return {
    "user": dict(u) if u else None,
    "subscription": dict(sub) if sub else None,
    "currentPlan": currentPlan,
    "pendingRequest": pendingReq,
    "planQuotes": planQuotes,
    "devices": devices,
    "expireWarning": expiryNotice(sub, UTCNow()) if sub else None,
    "lastRejection": lastRejection
  }
@app.post("/api/auth/changePassword")
def changePassword(req: ChangePasswordRequest, request: Request, user: dict = Depends(getCurrentUser)):
  ip = clientIPOf(request)
  with DBSession(commit=True) as c:
    c.execute("SELECT * FROM users WHERE id = ?", (user["userID"],))
    u = c.fetchone()
    if not u:
      raise HTTPException(status_code=404, detail="Người Dùng Ko Tồn Tại!")
    if normLower(u["status"]) == "blocked":
      raise HTTPException(status_code=403, detail="Tài Khoản Của Bạn Đã Bị Khóa Bởi Quản Trị Viên!")
    if not verifyPassword(req.currentPassword, u["passwordHash"]):
      raise HTTPException(status_code=400, detail="Mật Khẩu Hiện Tại Ko Đúng!")
    newPW = validateNewPassword(req.newPassword, u["role"])
    if verifyPassword(newPW, u["passwordHash"]):
      raise HTTPException(status_code=400, detail="Mật Khẩu Mới Phải Khác Mật Khẩu Hiện Tại!")
    newHash = hashPassword(newPW)
    c.execute('UPDATE users SET "passwordHash" = ? WHERE id = ?', (newHash, u["id"]))
    logEvent(c, u["id"], "passwordChanged", {}, by="self", ip=ip)
  token = issueWebToken({**dict(u), "passwordHash": newHash})
  return {"status": "success", "token": token, "message": "Đã Đổi Mật Khẩu Thành Công! Các Phiên Đăng Nhập Web Khác Đã Bị Đăng Xuất."}
resetTokenPurpose = "PWreset"
@app.post("/api/auth/forgotPassword")
async def forgotPassword(req: ForgotPasswordRequest, request: Request):
  email = req.email.strip().lower()
  ip = clientIPOf(request)
  useEmail = SMTPConfigured()
  with DBSession(commit=True) as c:
    c.execute('SELECT id, email, "fullName", role, status, "passwordHash" FROM users WHERE email = ?', (email,))
    u = c.fetchone()
    canReset = bool(u) and normLower(u["status"]) != "blocked"
    if canReset:
      logEvent(c, u["id"], "passwordResetRequested", {"via": "email" if useEmail else "admin"}, by="self", ip=ip)
  if not useEmail:
    if canReset:
      await notificationManager.notifyAdmins({
        "type": "passwordResetRequest",
        "title": "Khách Yêu Cầu Cấp Lại Mật Khẩu",
        "message": f"{u['fullName']} ({u['email']}) Quên Mật Khẩu. Mở Khách Này Trong Tab Khách Hàng → Sửa Thông Tin Để Đặt Mật Khẩu Mới.",
        "userID": u["id"]
      })
    return {
      "status": "manual",
      "message": "Hệ Thống Chưa Bật Gửi Email Tự Động. Nếu Email Có Trong Hệ Thống, Quản Trị Viên Đã Nhận Được Yêu Cầu Của Bạn. Vui Lòng Liên Hệ Qua Zalo / Hotline Để Được Cấp Lại Mật Khẩu."
    }
  if canReset:
    token = createAccessToken({"purpose": resetTokenPurpose, "userID": u["id"], "pv": passwordVersion(u["passwordHash"])}, expiresDeltaHours=1)
    link = f"{os.getenv('publicURL').strip().rstrip('/')}/?resetToken={token}"
    body = (
      f"Xin Chào {u['fullName']},\n\n"
      "Chúng Tôi Nhận Được Yêu Cầu Đặt Lại Mật Khẩu Cho Tài Khoản Zalo Pro Của Bạn.\n"
      f"Bấm Vào Link Sau Để Đặt Mật Khẩu Mới (Hiệu Lực 60 Phút, Chỉ Dùng Được 1 Lần):\n\n{link}\n\n"
      "Nếu Bạn Không Yêu Cầu, Hãy Bỏ Qua Email Này. Mật Khẩu Hiện Tại Vẫn Giữ Nguyên.\n"
    )
    try:
      await run_in_threadpool(sendMail, u["email"], "Đặt Lại Mật Khẩu Zalo Pro", body)
    except Exception as e:
      print(f"Send Reset Mail Error: {e}")
  return {
    "status": "sent",
    "message": "Nếu Email Có Trong Hệ Thống, Link Đặt Lại Mật Khẩu Đã Được Gửi (Hiệu Lực 60 Phút). Ko Thấy Email? Hãy Kiểm Tra Thư Rác Hoặc Liên Hệ Quản Trị Viên."
  }
@app.post("/api/auth/resetPassword")
def resetPassword(req: ResetPasswordRequest, request: Request):
  payload = decodeAccessToken(req.token)
  if not payload or payload.get("purpose") != resetTokenPurpose or not payload.get("userID"):
    raise HTTPException(status_code=400, detail="Link Đặt Lại Mật Khẩu Ko Hợp Lệ Hoặc Đã Hết Hạn!")
  with DBSession(commit=True) as c:
    c.execute('SELECT id, role, status, "passwordHash" FROM users WHERE id = ?', (payload["userID"],))
    u = c.fetchone()
    if not u or payload.get("pv") != passwordVersion(u["passwordHash"]):
      raise HTTPException(status_code=400, detail="Link Đặt Lại Mật Khẩu Đã Được Sử Dụng Hoặc Đã Hết Hạn!")
    if normLower(u["status"]) == "blocked":
      raise HTTPException(status_code=403, detail="Tài Khoản Đã Bị Khóa, Vui Lòng Liên Hệ Quản Trị Viên!")
    newPW = validateNewPassword(req.newPassword, u["role"])
    c.execute('UPDATE users SET "passwordHash" = ? WHERE id = ?', (hashPassword(newPW), u["id"]))
    logEvent(c, u["id"], "passwordReset", {}, by="self", ip=clientIPOf(request))
  return {"status": "success", "message": "Đã Đặt Lại Mật Khẩu! Vui Lòng Đăng Nhập Bằng Mật Khẩu Mới."}
@app.post("/api/license/verify")
def verifyLicense(req: VerifyLicenseRequest, request: Request):
  email = req.email.strip().lower()
  now = UTCNow()
  nowStr = now.isoformat()
  clientIP = clientIPOf(request)
  with DBSession(commit=True) as c:
    c.execute("SELECT * FROM users WHERE email = ?", (email,))
    user = c.fetchone()
    if not user or not verifyPassword(req.password, user["passwordHash"]):
      raise HTTPException(status_code=400, detail="Tài Khoản Hoặc Mật Khẩu Ko Đúng!")
    userStatus = normLower(user["status"])
    if userStatus == "pending":
      raise HTTPException(
        status_code=403,
        detail="Tài Khoản Của Bạn Đang Trong Trạng Thái Chờ Duyệt! Vui Lòng Liên Hệ Admin Qua Zalo/Telegram Để Được Kích Hoạt Trước Khi Dùng Tool!"
      )
    if userStatus != "active":
      raise HTTPException(status_code=403, detail=withReason("Tài Khoản Đã Bị Tạm Dừng Hoặc Khóa Bởi Quản Trị Viên.", getBlockReason(c, user["id"])))
    sub = getActiveSubOrAdmin(c, user["id"], user["role"])
    if not sub:
      raise HTTPException(status_code=400, detail="Tài Khoản Chưa Đăng Ký Gói Cước Nào! Vui Lòng Đăng Nhập Web Để Kích Hoạt!")
    subStatus = normLower(sub["status"])
    if subStatus == "pending":
      raise HTTPException(
        status_code=403,
        detail="Gói Cước Của Bạn Đang Chờ Admin Duyệt! Vui Lòng Liên Hệ Admin Qua Zalo/Telegram Để Kích Hoạt!"
      )
    if subStatus != "active":
      raise HTTPException(status_code=403, detail="Gói Cước Của Bạn Hiện Ko Hoạt Động!")
    expireDt = parseUTC(sub["expireDate"])
    if expireDt < now:
      raise HTTPException(status_code=403, detail=f"Gói Cước Đã Hết Hạn Vào Ngày {expireDt.strftime('%d/%m/%Y')}! Vui Lòng Gia Hạn Trên Web!")
    c.execute('SELECT COUNT(*) FROM devices WHERE "userID" = ?', (user["id"],))
    totalDevices = c.fetchone()[0]
    if totalDevices > sub["maxDevices"]:
      raise HTTPException(
        status_code=403,
        detail=f"Số Thiết Bị Đã Đăng Ký ({totalDevices}) Vượt Quá Giới Hạn Gói ({sub['maxDevices']} Thiết Bị)! Hãy Vào Web Quản Trị Để Reset Thiết Bị!"
      )
    c.execute('SELECT id FROM devices WHERE "userID" = ? AND "HWID" = ?', (user["id"], req.HWID))
    existingDevice = c.fetchone()
    if existingDevice:
      c.execute('UPDATE devices SET "lastIP" = ?, "lastHeartbeat" = ? WHERE id = ?', (clientIP, nowStr, existingDevice["id"]))
    else:
      if totalDevices >= sub["maxDevices"]:
        raise HTTPException(
          status_code=403,
          detail=f"Tài Khoản Đã Đạt Giới Hạn {sub['maxDevices']} Thiết Bị! Hãy Vào Web Quản Trị Để Đổi/Reset Máy Tính!"
        )
      c.execute(
        'INSERT INTO devices (id, "userID", "HWID", "deviceName", "lastIP", "lastHeartbeat", "createdAt") VALUES (?, ?, ?, ?, ?, ?, ?)',
        (str(uuid.uuid4()), user["id"], req.HWID, req.deviceName, clientIP, nowStr, nowStr)
      )
  licenseToken = createAccessToken({
    "userID": user["id"],
    "email": user["email"],
    "HWID": req.HWID,
    "maxZaloAccounts": sub["maxZaloAccounts"],
    "expireDate": sub["expireDate"],
    "planID": sub["planID"]
  }, expiresDeltaHours=24 * 365)
  return {
    "status": "valid",
    "licenseToken": licenseToken,
    "maxZaloAccounts": sub["maxZaloAccounts"],
    "expireDate": sub["expireDate"],
    "fullName": user["fullName"],
    "email": user["email"]
  }
@app.post("/api/license/heartbeat")
def heartbeat(req: HeartbeatRequest, request: Request):
  payload = decodeAccessToken(req.token)
  if not payload or not payload.get("userID"):
    raise HTTPException(status_code=401, detail="Phiên Bản Quyền Ko Hợp Lệ Hoặc Đã Hết Hạn! Vui Lòng Đăng Nhập Lại!")
  if payload.get("HWID") != req.HWID:
    raise HTTPException(status_code=403, detail="Phiên Bản Quyền Ko Thuộc Về Máy Này! Vui Lòng Đăng Nhập Lại!")
  now = UTCNow()
  clientIP = clientIPOf(request)
  with DBSession(commit=True) as c:
    c.execute("SELECT role, status FROM users WHERE id = ?", (payload["userID"],))
    user = c.fetchone()
    if not user or normLower(user["status"]) != "active":
      raise HTTPException(status_code=403, detail=withReason("Tài Khoản Đã Bị Khóa!", getBlockReason(c, payload["userID"]) if user else ""))
    sub = getActiveSubOrAdmin(c, payload["userID"], user["role"])
    if not sub or normLower(sub["status"]) != "active" or parseUTC(sub["expireDate"]) < now:
      raise HTTPException(status_code=403, detail="Gói Cước Đã Hết Hạn!")
    c.execute('SELECT COUNT(*) FROM devices WHERE "userID" = ?', (payload["userID"],))
    totalDevices = c.fetchone()[0]
    if totalDevices > sub["maxDevices"]:
      raise HTTPException(
        status_code=403,
        detail=f"Số Thiết Bị Đã Đăng Ký ({totalDevices}) Vượt Quá Giới Hạn Gói ({sub['maxDevices']} Thiết Bị)! Vui Lòng Reset Thiết Bị Trên Web & Đăng Nhập Lại!"
      )
    c.execute('SELECT id FROM devices WHERE "userID" = ? AND "HWID" = ?', (payload["userID"], req.HWID))
    device = c.fetchone()
    if not device:
      raise HTTPException(status_code=403, detail="Máy Này Đã Bị Gỡ Khỏi Tài Khoản! Vui Lòng Đăng Nhập Lại!")
    c.execute('UPDATE devices SET "lastHeartbeat" = ?, "lastIP" = ? WHERE id = ?', (now.isoformat(), clientIP, device["id"]))
    warn = expiryNotice(sub, now)
    notices = [warn] if warn else []
  return {
    "status": "active",
    "serverTime": now.isoformat(),
    "notices": notices,
    "maxZaloAccounts": sub["maxZaloAccounts"],
    "expireDate": sub["expireDate"]
  }
@app.post("/api/user/resetDevices")
async def resetDevices(user: dict = Depends(getCurrentUser)):
  with DBSession(commit=True) as c:
    c.execute("SELECT status FROM users WHERE id = ?", (user["userID"],))
    u = c.fetchone()
    if not u:
      raise HTTPException(status_code=404, detail="Người Dùng Ko Tồn Tại!")
    if normLower(u["status"]) == "blocked":
      raise HTTPException(status_code=403, detail="Tài Khoản Của Bạn Đã Bị Khóa Bởi Quản Trị Viên!")
    c.execute('DELETE FROM devices WHERE "userID" = ?', (user["userID"],))
    logEvent(c, user["userID"], "devicesReset", {}, by="self")
  await notificationManager.notifyUser(user["userID"], {
    "type": "HWIDReset",
    "title": "Thiết Bị Đã Được Reset",
    "message": "Đã Gỡ Toàn Bộ Máy Tính Khỏi Tài Khoản! Máy Cũ Sẽ Phải Đăng Nhập Lại!"
  })
  return {"status": "success", "message": "Đã Reset Toàn Bộ Thiết Bị! Bây Giờ Bạn Có Thể Đăng Nhập Trên Máy Mới!"}
@app.get("/api/system/contact")
def getSystemContact():
  with DBSession() as c:
    c.execute('SELECT key, value FROM "systemSettings"')
    settings = {r["key"]: r["value"] for r in c.fetchall()}
  return {
    k: settings.get(k, v)
    for k, v in defaultSettings.items()
  }
@app.post("/api/admin/system/contact")
def updateSystemContact(req: SystemContactRequest, admin: dict = Depends(getAdminUser)):
  with DBSession(commit=True) as c:
    c.executemany(
      'INSERT INTO "systemSettings" (key, value) VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value',
      [("phone", req.phone), ("zalo", req.zalo), ("telegram", req.telegram), ("bankInfo", req.bankInfo)]
    )
  return {"status": "success", "message": "Đã Cập Nhật Thông Tin Liên Hệ Admin Thành Công!"}
@app.post("/api/user/orderPlan")
async def userOrderPlan(req: OrderPlanRequest, user: dict = Depends(getCurrentUser)):
  now = UTCNow()
  nowStr = now.isoformat()
  with DBSession(commit=True) as c:
    plan = getOrderablePlan(c, req.planID, user["userID"])
    if not plan:
      raise HTTPException(status_code=400, detail="Gói Cước Ko Hợp Lệ Hoặc Đã Ngừng Cung Cấp!")
    if plan["id"] == trialPlanID:
      raise HTTPException(status_code=400, detail="Gói Dùng Thử Chỉ Áp Dụng 1 Lần Khi Đăng Ký Tài Khoản Mới! Vui Lòng Chọn Gói Trả Phí.")
    c.execute('SELECT email, "fullName", status FROM users WHERE id = ?', (user["userID"],))
    u = c.fetchone()
    if not u:
      raise HTTPException(status_code=404, detail="Người Dùng Ko Tồn Tại!")
    if normLower(u["status"]) == "blocked":
      raise HTTPException(status_code=403, detail="Tài Khoản Của Bạn Đã Bị Khóa Bởi Quản Trị Viên")
    sub = getLatestSub(c, user["userID"])
    quote = quotePlanChange(c, sub, plan, now)
    if quote["mode"] == "new":
      expireStr = (now + datetime.timedelta(days=plan["durationDays"])).isoformat()
      if sub and normLower(sub["status"]) == "pending":
        upsertSubscription(c, sub, user["userID"], plan, nowStr, expireStr, "pending")
      else:
        if sub:
          deletePendingRequests(c, user["userID"], sub["id"])
        upsertSubscription(c, None, user["userID"], plan, nowStr, expireStr, "pending")
    else:
      baseTime = parseUTC(sub["expireDate"]) if quote["mode"] == "renew" else now
      expireStr = (baseTime + datetime.timedelta(days=plan["durationDays"])).isoformat()
      deletePendingRequests(c, user["userID"], sub["id"])
      upsertSubscription(c, None, user["userID"], plan, nowStr, expireStr, "pending")
    freezePendingQuote(c, user["userID"], sub, quote)
    logEvent(c, user["userID"], "planRequested", {"planName": plan["name"], "mode": quote["mode"], "price": quote["price"], "credit": quote["credit"]}, by="self")
  priceText = f"{quote['price']:,}".replace(",", ".") + "đ"
  if quote["mode"] == "change" and quote["credit"] > 0:
    creditText = f"{quote['credit']:,}".replace(",", ".") + "đ"
    detail = f"Đổi Sang Gói '{plan['name']}', Cần Thanh Toán {priceText} (Đã Trừ {creditText} Cho {quote['remainingDays']} Ngày Còn Lại Của Gói Cũ)"
  elif quote["mode"] == "change":
    detail = f"Đổi Sang Gói '{plan['name']}', Cần Thanh Toán {priceText}"
  elif quote["mode"] == "renew":
    detail = f"Gia Hạn Gói '{plan['name']}', Cần Thanh Toán {priceText}"
  else:
    detail = f"Kích Hoạt Gói '{plan['name']}', Cần Thanh Toán {priceText}"
  await notificationManager.notifyAdmins({
    "type": "userPlanRequest",
    "title": "Yêu Cầu Kích Hoạt Gói!" if quote["mode"] == "new" else "Yêu Cầu Gia Hạn / Đổi Gói!",
    "message": f"Khách Hàng {u['fullName']} ({u['email']}): {detail}.",
    "userID": user["userID"],
    "planName": plan["name"],
    "quote": quote
  })
  if quote["mode"] == "new":
    return {"status": "pending", "quote": quote, "message": f"Yêu Cầu Đăng Ký Gói Đã Được Gửi Tới Quản Trị Viên! {detail}."}
  return {"status": "pending", "quote": quote, "message": f"Đã Gửi Yêu Cầu Tới Quản Trị Viên! {detail}. Gói Hiện Tại Vẫn Dùng Bình Thường Cho Tới Khi Được Duyệt."}
def slimCustomer(r: dict) -> dict:
  keys = ("id", "fullName", "email", "phone", "status", "curPlanID", "curPlanName", "curExpireDate", "curState", "daysLeft", "deviceCount", "onlineDevices", "hasPending", "planName", "subStatus")
  return {k: r.get(k) for k in keys}
@app.get("/api/admin/stats")
def adminStats(admin: dict = Depends(getAdminUser)):
  now = UTCNow()
  with DBSession() as c:
    rows = buildCustomerRows(c)
    c.execute("SELECT COUNT(*) FROM devices")
    totalDevices = c.fetchone()[0]
  weekAgo = now - datetime.timedelta(days=7)
  monthAgo = now - datetime.timedelta(days=30)
  def after(ISOStr, cut) -> bool:
    try:
      return parseUTC(ISOStr) >= cut
    except Exception:
      return False
  activeRows = [r for r in rows if r["status"] == "active"]
  expiring = sorted([r for r in activeRows if r["curState"] == "live" and r["daysLeft"] is not None and r["daysLeft"] <= 7], key=lambda r: r["curExpireDate"])
  expired = sorted([r for r in activeRows if r["curState"] == "expired" and not r["hasPending"] and after(r["curExpireDate"], monthAgo)], key=lambda r: r["curExpireDate"], reverse=True)
  return {
    "totalUsers": len(rows),
    "totalDevices": totalDevices,
    "activeSubscriptions": sum(1 for r in rows if rowMatchesFilter(r, "active")),
    "pendingUsers": sum(1 for r in rows if r["hasPending"]),
    "onlineDevices": sum(r["onlineDevices"] for r in rows),
    "onlineUsers": sum(1 for r in rows if r["onlineDevices"] > 0),
    "expiring7d": len(expiring),
    "expired30d": len(expired),
    "newUsers7d": sum(1 for r in rows if after(r["createdAt"], weekAgo)),
    "blockedUsers": sum(1 for r in rows if r["status"] == "blocked"),
    "expiringSoon": [slimCustomer(r) for r in expiring[:50]],
    "recentlyExpired": [slimCustomer(r) for r in expired[:50]]
  }
@app.get("/api/admin/users")
def adminGetUsers(
  q: str = Query(""),
  flt: str = Query("all"),
  sort: str = Query("default"),
  page: int = Query(1),
  pageSize: int = Query(0),
  admin: dict = Depends(getAdminUser)
):
  with DBSession() as c:
    allRows = buildCustomerRows(c)
  rows = filterCustomerRows(allRows, q, flt, sort)
  counts = countCustomerFilters(allRows, q)
  total = len(rows)
  if pageSize <= 0:
    return {"users": rows, "total": total, "page": 1, "pageSize": total, "pages": 1, "counts": counts}
  pageSize = min(pageSize, 200)
  pages = max(1, math.ceil(total / pageSize))
  page = min(max(1, page), pages)
  return {"users": rows[(page - 1) * pageSize: page * pageSize], "total": total, "page": page, "pageSize": pageSize, "pages": pages, "counts": counts}
@app.get("/api/admin/users/export")
def adminExportUsers(
  q: str = Query(""),
  flt: str = Query("all"),
  sort: str = Query("default"),
  fmt: str = Query("xlsx"),
  admin: dict = Depends(getAdminUser)
):
  with DBSession() as c:
    rows = filterCustomerRows(buildCustomerRows(c), q, flt, sort)
  values = [exportRowValues(r) for r in rows]
  stamp = UTCNow().astimezone(VNTZ).strftime("%Y%m%d-%H%M")
  if normLower(fmt) == "csv":
    return Response(content=buildCSV(exportHeaders, values), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="khach-hang-{stamp}.csv"'})
  return Response(
    content=buildXLSX(exportHeaders, values),
    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    headers={"Content-Disposition": f'attachment; filename="khach-hang-{stamp}.xlsx"'}
  )
eventLabels = {
  "registered": "Đăng Ký Tài Khoản",
  "createdByAdmin": "Admin Tạo Tài Khoản",
  "planRequested": "Gửi Yêu Cầu Gói",
  "approved": "Được Duyệt Gói",
  "rejectedPlan": "Yêu Cầu Gói Bị Từ Chối",
  "rejectedAccount": "Đăng Ký Bị Từ Chối",
  "extended": "Admin Gia Hạn / Đổi Gói",
  "blocked": "Bị Khóa Tài Khoản",
  "unblocked": "Được Mở Khóa",
  "devicesReset": "Reset Toàn Bộ Thiết Bị",
  "deviceRemoved": "Gỡ 1 Máy Tính",
  "planLimitsUpdated": "Cập Nhật Giới Hạn Gói",
  "passwordChanged": "Tự Đổi Mật Khẩu",
  "passwordReset": "Đặt Lại Mật Khẩu Qua Email",
  "passwordResetRequested": "Yêu Cầu Cấp Lại Mật Khẩu",
  "passwordSetByAdmin": "Admin Đặt Mật Khẩu Mới"
}
@app.get("/api/admin/users/{userID}/detail")
def adminUserDetail(userID: str, admin: dict = Depends(getAdminUser)):
  now = UTCNow()
  onlineCut = (now - onlineWindow).isoformat()
  with DBSession() as c:
    c.execute('SELECT id, email, "fullName", phone, role, status, "createdAt" FROM users WHERE id = ?', (userID,))
    u = c.fetchone()
    if not u:
      raise HTTPException(status_code=404, detail="Người Dùng Ko Tồn Tại!")
    c.execute('SELECT id, "HWID", "deviceName", "lastIP", "lastHeartbeat", "createdAt" FROM devices WHERE "userID" = ? ORDER BY "createdAt"', (userID,))
    devices = [dict(d, online=bool(d["lastHeartbeat"] and d["lastHeartbeat"] > onlineCut)) for d in c.fetchall()]
    c.execute('SELECT s.*, p.name AS "planName" FROM subscriptions s LEFT JOIN plans p ON s."planID" = p.id WHERE s."userID" = ? ORDER BY s."startDate" DESC', (userID,))
    subs = []
    for s in c.fetchall():
      st = normLower(s["status"])
      subs.append({**dict(s), "state": "live" if isLiveSub(s, now) else ("expired" if st == "active" else st)})
    c.execute(
      'SELECT id, action, details, "createdAt" FROM "auditLogs" WHERE "userID" = ? AND action LIKE ? ORDER BY id DESC LIMIT 200',
      (userID, eventPrefix + "%")
    )
    events = []
    for r in c.fetchall():
      kind = r["action"][len(eventPrefix):]
      events.append({"id": r["id"], "kind": kind, "label": eventLabels.get(kind, kind), "details": parseDetails(r["details"]), "createdAt": r["createdAt"]})
    blockReason = getBlockReason(c, userID) if normLower(u["status"]) == "blocked" else ""
    summaryRows = buildCustomerRows(c, userID)
  return {
    "user": {**dict(u), "status": normLower(u["status"]), "blockReason": blockReason},
    "summary": summaryRows[0] if summaryRows else None,
    "devices": devices,
    "subscriptions": subs,
    "events": events
  }
@app.delete("/api/admin/users/{userID}/devices/{deviceID}")
async def adminRemoveDevice(userID: str, deviceID: str, admin: dict = Depends(getAdminUser)):
  with DBSession(commit=True) as c:
    c.execute('SELECT "HWID", "deviceName" FROM devices WHERE id = ? AND "userID" = ?', (deviceID, userID))
    d = c.fetchone()
    if not d:
      raise HTTPException(status_code=404, detail="Máy Tính Ko Tồn Tại Hoặc Đã Bị Gỡ!")
    c.execute("DELETE FROM devices WHERE id = ?", (deviceID,))
    logEvent(c, userID, "deviceRemoved", {"deviceName": d["deviceName"] or "", "HWID": str(d["HWID"] or "")[:16]}, by=admin.get("email", ""))
  name = d["deviceName"] or "Windows PC"
  await notificationManager.notifyUser(userID, {
    "type": "deviceRemoved",
    "HWID": d["HWID"],
    "title": "1 Máy Tính Đã Bị Gỡ",
    "message": f"Quản Trị Viên Đã Gỡ Máy '{name}' Khỏi Tài Khoản Của Bạn! Máy Đó Sẽ Phải Đăng Nhập Lại."
  })
  return {"status": "success", "message": f"Đã Gỡ Máy '{name}' Khỏi Tài Khoản!"}
@app.post("/api/admin/approveUser")
async def adminApproveUser(req: ApproveUserRequest, admin: dict = Depends(getAdminUser)):
  now = UTCNow()
  nowStr = now.isoformat()
  with DBSession(commit=True) as c:
    c.execute('SELECT "fullName", status FROM users WHERE id = ?', (req.userID,))
    u = c.fetchone()
    if not u:
      raise HTTPException(status_code=404, detail="Người Dùng Ko Tồn Tại!")
    if not hasPendingRequest(c, req.userID, u["status"]):
      raise HTTPException(status_code=400, detail="Ko Có Yêu Cầu Nào Đang Chờ Duyệt! Có Thể Yêu Cầu Này Đã Được Xử Lý.")
    sub = getLatestSub(c, req.userID)
    liveSub = sub if isLiveSub(sub, now) else None
    pendingReq = getPendingRequest(c, req.userID, liveSub["id"] if liveSub else "")
    plan = resolvePlan(c, req.planID or (pendingReq or sub or {}).get("planID") or "starter")
    days = req.durationDays or plan["durationDays"] or 30
    approvedQuote = quotePendingRequest(c, liveSub, pendingReq) if pendingReq else None
    c.execute("UPDATE users SET status = 'active' WHERE id = ? AND lower(status) = 'pending'", (req.userID,))
    devicesReset = False
    if liveSub and pendingReq and plan["id"] == liveSub["planID"]:
      expireStr = (parseUTC(liveSub["expireDate"]) + datetime.timedelta(days=days)).isoformat()
      devicesReset = upsertSubscription(c, liveSub, req.userID, plan, liveSub["startDate"] or nowStr, expireStr, "active")
      deletePendingRequests(c, req.userID, liveSub["id"])
    else:
      target = liveSub or pendingReq or sub
      expireStr = (now + datetime.timedelta(days=days)).isoformat()
      devicesReset = upsertSubscription(c, target, req.userID, plan, nowStr, expireStr, "active")
      if target:
        deletePendingRequests(c, req.userID, target["id"])
    logEvent(c, req.userID, "approved", {
      "planName": plan["name"],
      "days": days,
      "expireDate": expireStr,
      "amount": approvedQuote["price"] if approvedQuote else None,
      "mode": approvedQuote["mode"] if approvedQuote else None,
      "devicesReset": devicesReset
    }, by=admin.get("email", ""))
  await notificationManager.notifyUser(req.userID, {
    "type": "accountApproved",
    "title": "Tài Khoản Đã Được Kích Hoạt!",
    "message": f"Quản Trị Viên Đã Phê Duyệt Tài Khoản & Kích Hoạt Gói '{plan['name']}' Của Bạn ({days} Ngày)!",
    "subscription": buildSubPayload(plan, expireStr, "active")
  })
  if devicesReset:
    await notificationManager.notifyUser(req.userID, {
      "type": "HWIDReset",
      "title": "Thiết Bị Đã Được Reset Do Đổi Gói",
      "message": f"Gói '{plan['name']}' Cho Phép Tối Đa {plan['maxDevices']} Thiết Bị. Hệ Thống Đã Reset Danh Sách Thiết Bị Cũ, Vui Lòng Đăng Nhập Lại Trên Thiết Bị Muốn Sử Dụng!"
    })
  await notificationManager.notifyAdmins({
    "type": "userApprovedSync",
    "userID": req.userID,
    "status": "active",
    "planName": plan["name"],
    "expireDate": expireStr
  })
  return {"status": "success", "message": f"Đã Phê Duyệt Tài Khoản {u['fullName']}."}
@app.post("/api/admin/rejectUser")
async def adminRejectUser(req: RejectRequest, admin: dict = Depends(getAdminUser)):
  reason = cleanReason(req.reason)
  with DBSession(commit=True) as c:
    c.execute("SELECT status FROM users WHERE id = ?", (req.userID,))
    u = c.fetchone()
    if not u:
      raise HTTPException(status_code=404, detail="Người Dùng Ko Tồn Tại!")
    if not hasPendingRequest(c, req.userID, u["status"]):
      raise HTTPException(status_code=400, detail="Ko Có Yêu Cầu Nào Đang Chờ Duyệt! Có Thể Yêu Cầu Này Đã Được Xử Lý.")
    isNewAccount = normLower(u["status"]) == "pending"
    pendingReq = None
    if not isNewAccount:
      sub = getLatestSub(c, req.userID)
      liveSub = sub if isLiveSub(sub) else None
      pendingReq = getPendingRequest(c, req.userID, liveSub["id"] if liveSub else "")
      planLabel = (pendingReq["planName"] or pendingReq["planID"]) if pendingReq else ""
      dropPendingRequests(c, req.userID)
      logEvent(c, req.userID, "rejectedPlan", {"planName": planLabel, "reason": reason}, by=admin.get("email", ""))
    else:
      pendingReq = getPendingRequest(c, req.userID, "")
      logEvent(c, req.userID, "rejectedAccount", {"planName": (pendingReq["planName"] or pendingReq["planID"]) if pendingReq else "", "reason": reason}, by=admin.get("email", ""))
      c.execute("UPDATE users SET status = 'blocked' WHERE id = ? AND role != 'admin'", (req.userID,))
      c.execute('UPDATE subscriptions SET status = \'rejected\' WHERE "userID" = ?', (req.userID,))
  if not isNewAccount:
    keepText = "Gói Hiện Tại Vẫn Được Giữ Nguyên." if liveSub else "Bạn Có Thể Chọn Gói Khác Hoặc Liên Hệ Admin."
    await notificationManager.notifyUser(req.userID, {
      "type": "planRequestRejected",
      "title": "Yêu Cầu Gia Hạn Bị Từ Chối",
      "message": withReason(f"Yêu Cầu Gói '{planLabel}' Đã Bị Từ Chối! {keepText}", reason),
      "reason": reason
    })
    await notificationManager.notifyAdmins({"type": "userApprovedSync", "userID": req.userID, "status": u["status"]})
    return {"status": "success", "message": "Đã Từ Chối Yêu Cầu Gói, Tài Khoản Khách Ko Bị Khóa!"}
  await notificationManager.notifyUser(req.userID, {
    "type": "accountRejected",
    "title": "Yêu Cầu Bị Từ Chối",
    "message": withReason("Yêu Cầu Kích Hoạt Của Bạn Đã Bị Từ Chối! Vui Lòng Liên Hệ Admin Qua Zalo/Telegram Để Biết Thêm Chi Tiết!", reason),
    "reason": reason
  })
  return {"status": "success", "message": "Đã Từ Chối Yêu Cầu Của Người Dùng!"}
@app.post("/api/admin/createUser")
def adminCreateUser(req: AdminCreateUserRequest, admin: dict = Depends(getAdminUser)):
  email = req.email.strip().lower()
  status = req.status.strip().lower()
  if status not in validUserStatuses:
    raise HTTPException(status_code=400, detail="Trạng Thái Ko Hợp Lệ!")
  if not email or "@" not in email:
    raise HTTPException(status_code=400, detail="Email Ko Hợp Lệ!")
  if not req.password or len(req.password.strip()) < 6:
    raise HTTPException(status_code=400, detail="Mật Khẩu Phải Có Ít Nhất 6 Ký Tự!")
  if not (1 <= int(req.durationDays or 0) <= 3650):
    raise HTTPException(status_code=400, detail="Số Ngày Dùng Phải Từ 1 Đến 3650!")
  now = UTCNow()
  nowStr = now.isoformat()
  expireStr = (now + datetime.timedelta(days=req.durationDays)).isoformat()
  userID = str(uuid.uuid4())
  with DBSession(commit=True) as c:
    c.execute("SELECT id FROM users WHERE email = ?", (email,))
    if c.fetchone():
      raise HTTPException(status_code=400, detail="Email Này Đã Tồn Tại Trong Hệ Thống!")
    plan = getActivePlan(c, req.planID)
    if not plan:
      raise HTTPException(status_code=400, detail="Gói Cước Ko Hợp Lệ Hoặc Đã Ngừng Cung Cấp!")
    c.execute(
      'INSERT INTO users (id, email, "passwordHash", "fullName", phone, role, status, "createdAt") VALUES (?, ?, ?, ?, ?, \'customer\', ?, ?)',
      (userID, email, hashPassword(req.password), req.fullName, req.phone, status, nowStr)
    )
    upsertSubscription(c, None, userID, plan, nowStr, expireStr, status)
    logEvent(c, userID, "createdByAdmin", {"planName": plan["name"], "days": req.durationDays, "expireDate": expireStr}, by=admin.get("email", ""))
  return {"status": "success", "message": f"Đã Tạo Thành Công Khách Hàng {req.fullName}!", "userID": userID}
@app.post("/api/admin/updateUser")
def adminUpdateUser(req: AdminUpdateUserRequest, admin: dict = Depends(getAdminUser)):
  with DBSession(commit=True) as c:
    c.execute('SELECT email, "fullName", phone, "passwordHash" FROM users WHERE id = ?', (req.userID,))
    u = c.fetchone()
    if not u:
      raise HTTPException(status_code=404, detail="Người Dùng Ko Tồn Tại!")
    fullName = req.fullName if req.fullName is not None else u["fullName"]
    phone = req.phone if req.phone is not None else u["phone"]
    email = req.email.strip().lower() if req.email is not None else u["email"]
    if not email or "@" not in email:
      raise HTTPException(status_code=400, detail="Email Ko Hợp Lệ!")
    if req.password and req.password.strip() and len(req.password.strip()) < 6:
      raise HTTPException(status_code=400, detail="Mật Khẩu Phải Có Ít Nhất 6 Ký Tự!")
    if email != u["email"]:
      c.execute("SELECT id FROM users WHERE email = ? AND id != ?", (email, req.userID))
      if c.fetchone():
        raise HTTPException(status_code=400, detail="Email Này Đã Tồn Tại Trong Hệ Thống!")
    PWDHash = hashPassword(req.password.strip()) if (req.password and req.password.strip()) else u["passwordHash"]
    c.execute('UPDATE users SET "fullName" = ?, phone = ?, email = ?, "passwordHash" = ? WHERE id = ?', (fullName, phone, email, PWDHash, req.userID))
    if PWDHash != u["passwordHash"]:
      logEvent(c, req.userID, "passwordSetByAdmin", {}, by=admin.get("email", ""))
  return {"status": "success", "message": "Đã Cập Nhật Thông Tin Người Dùng Thành Công!"}
@app.delete("/api/admin/deleteUser/{userID}")
async def adminDeleteUser(userID: str, admin: dict = Depends(getAdminUser)):
  with DBSession(commit=True) as c:
    c.execute("SELECT role FROM users WHERE id = ?", (userID,))
    u = c.fetchone()
    if not u:
      raise HTTPException(status_code=404, detail="Người Dùng Ko Tồn Tại!")
    if normLower(u["role"]) == "admin":
      raise HTTPException(status_code=403, detail="Ko Thể Xóa Tài Khoản Admin!")
    c.execute('DELETE FROM devices WHERE "userID" = ?', (userID,))
    c.execute('DELETE FROM subscriptions WHERE "userID" = ?', (userID,))
    c.execute('DELETE FROM "userDBBackups" WHERE "userID" = ?', (userID,))
    c.execute("DELETE FROM users WHERE id = ?", (userID,))
  await notificationManager.notifyUser(userID, {
    "type": "accountDeleted",
    "title": "Tài Khoản Đã Bị Xóa",
    "message": "Tài Khoản Của Bạn Đã Bị Xóa Khỏi Hệ Thống!"
  })
  return {"status": "success", "message": "Đã Xóa Người Dùng Thành Công!"}
@app.post("/api/admin/resetUserHWID")
async def adminResetUserHWID(req: UserIDRequest, admin: dict = Depends(getAdminUser)):
  with DBSession(commit=True) as c:
    c.execute('DELETE FROM devices WHERE "userID" = ?', (req.userID,))
    logEvent(c, req.userID, "devicesReset", {}, by=admin.get("email", ""))
  await notificationManager.notifyUser(req.userID, {
    "type": "HWIDReset",
    "title": "Thiết Bị Đã Được Reset",
    "message": "Quản Trị Viên Đã Giải Phóng Thiết Bị Máy Tính Của Bạn! Bạn Có Thể Đăng Nhập Trên Máy Mới Ngay Bây Giờ!"
  })
  return {"status": "success", "message": "Đã Reset Thiết Bị Của Người Dùng Thành Công!"}
@app.post("/api/admin/extendSubscription")
async def adminExtendSub(req: ExtendSubRequest, admin: dict = Depends(getAdminUser)):
  now = UTCNow()
  nowStr = now.isoformat()
  with DBSession(commit=True) as c:
    if not (1 <= int(req.addDays or 0) <= 3650):
      raise HTTPException(status_code=400, detail="Số Ngày Cộng Thêm Phải Từ 1 Đến 3650!")
    c.execute("SELECT * FROM plans WHERE id = ?", (req.planID,))
    plan = c.fetchone()
    if not plan:
      raise HTTPException(status_code=400, detail="Gói Cước Ko Tồn Tại!")
    c.execute("SELECT status FROM users WHERE id = ?", (req.userID,))
    u = c.fetchone()
    if not u:
      raise HTTPException(status_code=404, detail="Người Dùng Ko Tồn Tại!")
    currentSub = getCurrentSub(c, req.userID)
    if isLiveSub(currentSub, now):
      baseTime = parseUTC(currentSub["expireDate"])
      startStr = currentSub["startDate"] or nowStr
      target = currentSub
    else:
      baseTime = now
      startStr = nowStr
      target = currentSub
      if normLower(u["status"]) == "pending":
        target = getPendingRequest(c, req.userID, "") or currentSub
    newExpire = (baseTime + datetime.timedelta(days=req.addDays)).isoformat()
    targetID = target["id"] if target else ""
    openRequest = getPendingRequest(c, req.userID, targetID)
    devicesReset = upsertSubscription(c, target, req.userID, plan, startStr, newExpire, "active")
    logEvent(c, req.userID, "extended", {
      "planName": plan["name"],
      "previousPlan": (currentSub["planName"] or currentSub["planID"]) if currentSub else "",
      "addDays": req.addDays,
      "expireDate": newExpire,
      "devicesReset": devicesReset,
      "resolvedRequest": (openRequest["planName"] or openRequest["planID"]) if openRequest else None
    }, by=admin.get("email", ""))
    wasPending = normLower(u["status"]) == "pending"
    if wasPending:
      c.execute("UPDATE users SET status = 'active' WHERE id = ?", (req.userID,))
    if wasPending or openRequest:
      deletePendingRequests(c, req.userID, targetID)
  await notificationManager.notifyUser(req.userID, {
    "type": "subscriptionUpdated",
    "title": "Gói Cước Đã Được Gia Hạn!",
    "message": f"Quản Trị Viên Vừa Gia Hạn Gói '{plan['name']}' Thêm {req.addDays} Ngày!",
    "subscription": buildSubPayload(plan, newExpire, "active")
  })
  if devicesReset:
    await notificationManager.notifyUser(req.userID, {
      "type": "HWIDReset",
      "title": "Thiết Bị Đã Được Reset Do Đổi Gói",
      "message": f"Gói '{plan['name']}' Cho Phép Tối Đa {plan['maxDevices']} Thiết Bị. Hệ Thống Đã Reset Danh Sách Thiết Bị Cũ, Vui Lòng Đăng Nhập Lại Trên Thiết Bị Muốn Sử Dụng!"
    })
  if wasPending or openRequest:
    await notificationManager.notifyAdmins({"type": "userApprovedSync", "userID": req.userID, "status": "active"})
  return {"status": "success", "message": f"Đã Gia Hạn Thành Công Thêm {req.addDays} Ngày & Gửi Thông Báo!"}
@app.post("/api/admin/toggleUserStatus")
async def adminToggleStatus(req: ToggleStatusRequest, admin: dict = Depends(getAdminUser)):
  status = req.status.strip().lower()
  if status not in ("active", "blocked"):
    raise HTTPException(status_code=400, detail="Trạng Thái Ko Hợp Lệ!")
  with DBSession(commit=True) as c:
    c.execute("SELECT role, status FROM users WHERE id = ?", (req.userID,))
    u = c.fetchone()
    if not u:
      raise HTTPException(status_code=404, detail="Người Dùng Ko Tồn Tại!")
    if normLower(u["role"]) == "admin":
      raise HTTPException(status_code=403, detail="Ko Thể Thay Đổi Trạng Thái Admin!")
    if status == "active" and normLower(u["status"]) == "pending":
      raise HTTPException(status_code=400, detail="Tài Khoản Đang Chờ Duyệt! Hãy Dùng Nút Duyệt Để Kích Hoạt.")
    reason = cleanReason(req.reason) if status == "blocked" else ""
    c.execute("UPDATE users SET status = ? WHERE id = ?", (status, req.userID))
    if status != normLower(u["status"]):
      logEvent(c, req.userID, "blocked" if status == "blocked" else "unblocked", {"reason": reason} if reason else {}, by=admin.get("email", ""))
  if status == "blocked":
    payload = {
      "type": "accountBlocked",
      "title": "Tài Khoản Bị Khóa",
      "message": withReason("Tài Khoản Của Bạn Đã Bị Quản Trị Viên Tạm Khóa!", reason),
      "reason": reason,
      "status": "blocked"
    }
  else:
    payload = {
      "type": "accountActivated",
      "title": "Tài Khoản Đã Mở Khóa",
      "message": "Tài Khoản Của Bạn Đã Được Quản Trị Viên Mở Khóa Hoạt Động Trở Lại!",
      "status": "active"
    }
  await notificationManager.notifyUser(req.userID, payload)
  return {"status": "success", "message": f"Đã Cập Nhật Trạng Thái User Thành {status} & Gửi Thông Báo!"}
@app.get("/api/admin/plans/all")
def adminGetAllPlans(admin: dict = Depends(getAdminUser)):
  with DBSession() as c:
    c.execute("SELECT * FROM plans ORDER BY price ASC")
    plans = [dict(p) for p in c.fetchall()]
    usage: Dict[str, int] = {}
    for r in buildCustomerRows(c):
      if r["curState"] == "live" and r["curPlanID"]:
        usage[r["curPlanID"]] = usage.get(r["curPlanID"], 0) + 1
  for pl in plans:
    pl["liveUsers"] = usage.get(pl["id"], 0)
  return {"plans": plans}
@app.post("/api/admin/plans/save")
async def adminSavePlan(req: SavePlanRequest, admin: dict = Depends(getAdminUser)):
  planID = (req.id or "").strip() or str(uuid.uuid4())[:8]
  name = (req.name or "").strip()
  if not name:
    raise HTTPException(status_code=400, detail="Tên Gói Ko Được Để Trống!")
  if req.price < 0:
    raise HTTPException(status_code=400, detail="Giá Gói Ko Được Âm!")
  if not (1 <= req.durationDays <= 3650):
    raise HTTPException(status_code=400, detail="Số Ngày Sử Dụng Phải Từ 1 Đến 3650!")
  if req.maxZaloAccounts < 1 or req.maxDevices < 1:
    raise HTTPException(status_code=400, detail="Số Nick Zalo & Số Máy Tính Phải Từ 1 Trở Lên!")
  if planID == trialPlanID and req.price != 0:
    raise HTTPException(status_code=400, detail="Gói Dùng Thử Luôn Miễn Phí, Giá Phải Là 0đ!")
  isActive = 1 if req.isActive else 0
  affected = []
  with DBSession(commit=True) as c:
    c.execute(
      'INSERT INTO plans (id, name, price, "durationDays", "maxZaloAccounts", "maxDevices", features, "isActive") VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, price = EXCLUDED.price, "durationDays" = EXCLUDED."durationDays", "maxZaloAccounts" = EXCLUDED."maxZaloAccounts", "maxDevices" = EXCLUDED."maxDevices", features = EXCLUDED.features, "isActive" = EXCLUDED."isActive"',
      (planID, name, req.price, req.durationDays, req.maxZaloAccounts, req.maxDevices, (req.features or "").strip(), isActive)
    )
    if req.applyToExisting:
      nowISO = UTCNow().isoformat()
      c.execute('SELECT id, "userID", "expireDate" FROM subscriptions WHERE "planID" = ? AND lower(status) = \'active\' AND "expireDate" > ?', (planID, nowISO))
      subs = c.fetchall()
      for s in subs:
        c.execute('UPDATE subscriptions SET "maxZaloAccounts" = ?, "maxDevices" = ? WHERE id = ?', (req.maxZaloAccounts, req.maxDevices, s["id"]))
        c.execute('SELECT COUNT(*) FROM devices WHERE "userID" = ?', (s["userID"],))
        devicesReset = c.fetchone()[0] > req.maxDevices
        if devicesReset:
          c.execute('DELETE FROM devices WHERE "userID" = ?', (s["userID"],))
        affected.append((s["userID"], s["expireDate"], devicesReset))
        logEvent(c, s["userID"], "planLimitsUpdated", {"planName": name, "maxZaloAccounts": req.maxZaloAccounts, "maxDevices": req.maxDevices, "devicesReset": devicesReset}, by=admin.get("email", ""))
  plan = {"id": planID, "name": name, "maxZaloAccounts": req.maxZaloAccounts, "maxDevices": req.maxDevices}
  for userID, expireStr, devicesReset in affected:
    await notificationManager.notifyUser(userID, {
      "type": "subscriptionUpdated",
      "title": "Gói Cước Đã Được Cập Nhật!",
      "message": f"Gói '{name}' Của Bạn Đã Được Cập Nhật: Tối Đa {req.maxZaloAccounts} Nick Zalo, {req.maxDevices} Máy Tính.",
      "subscription": buildSubPayload(plan, expireStr, "active")
    })
    if devicesReset:
      await notificationManager.notifyUser(userID, {
        "type": "HWIDReset",
        "title": "Thiết Bị Đã Được Reset Do Đổi Gói",
        "message": f"Gói '{name}' Giờ Cho Phép Tối Đa {req.maxDevices} Thiết Bị. Hệ Thống Đã Reset Danh Sách Thiết Bị Cũ, Vui Lòng Đăng Nhập Lại Trên Thiết Bị Muốn Sử Dụng!"
      })
  msg = "Đã Lưu Gói Cước Thành Công!"
  if req.applyToExisting:
    resetCount = sum(1 for a in affected if a[2])
    msg += f" Đã Áp Dụng Cho {len(affected)} Khách Đang Dùng Gói" + (f", Reset Thiết Bị Của {resetCount} Khách Vượt Giới Hạn." if resetCount else ".")
  return {"status": "success", "message": msg, "affected": len(affected)}
@app.delete("/api/admin/plans/{planID}")
def adminDeletePlan(planID: str, admin: dict = Depends(getAdminUser)):
  if planID == trialPlanID:
    raise HTTPException(status_code=400, detail="Ko Thể Xóa Gói Dùng Thử! Nếu Ko Muốn Cho Khách Dùng Thử, Hãy Sửa Gói & Chọn Ẩn.")
  with DBSession(commit=True) as c:
    c.execute('SELECT 1 FROM subscriptions WHERE "planID" = ? LIMIT 1', (planID,))
    if c.fetchone():
      raise HTTPException(status_code=400, detail="Gói Đã Có Khách Sử Dụng Nên Ko Thể Xóa! Hãy Sửa Gói & Chọn Ẩn Thay Vì Xóa.")
    c.execute("DELETE FROM plans WHERE id = ?", (planID,))
  return {"status": "success", "message": "Đã Xóa Gói Cước Thành Công!"}
@app.get("/api/plans")
def getPlans():
  with DBSession() as c:
    c.execute('SELECT * FROM plans WHERE "isActive" = 1 ORDER BY price, id')
    plans = [dict(p) for p in c.fetchall()]
  return {"plans": plans}
def parseVersion(vStr: str):
  try:
    return [int(x) for x in str(vStr or "").strip().lstrip("vV").split("-")[0].split(".")]
  except Exception:
    return [0, 0, 0]
class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
  def redirect_request(self, req, fp, code, msg, headers, newURL):
    return None
GitHubRepo = (os.getenv("GitHubRepo") or "cun0906-ops/Zalo-Software").strip()
releaseCacheTTL = 10
releaseCache = {"at": 0.0, "releases": None, "error": "", "etag": ""}
releaseSHACache: Dict[str, str] = {}
releaseLock = threading.Lock()
mandatoryMarker = re.compile(r"(?:\[\s*mandatory\s*\]|<!--\s*mandatory\s*-->)", re.IGNORECASE)
versionPattern = re.compile(r"^\d+(\.\d+)*$")
def GitHubHeaders(accept: str = "application/vnd.github+json", etag: str = "") -> dict:
  headers = {
    "Accept": accept,
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "ZaloPro-Server"
  }
  GHToken = (os.getenv("GitHubSecret") or "").strip()
  if GHToken:
    headers["Authorization"] = f"Bearer {GHToken}"
  if etag:
    headers["If-None-Match"] = etag
  return headers
def GitHubGet(url: str, accept: str = "application/vnd.github+json", timeout: int = 15, etag: str = "") -> tuple:
  req = urllib.request.Request(url, headers=GitHubHeaders(accept, etag=etag))
  try:
    with urllib.request.urlopen(req, timeout=timeout) as resp:
      return resp.status, resp.read(), resp.headers.get("ETag") or ""
  except urllib.error.HTTPError as e:
    if e.code == 304:
      return 304, b"", e.headers.get("ETag") or etag
    raise
def readManifestSHA(asset: dict) -> str:
  try:
    opener = urllib.request.build_opener(NoRedirectHandler())
    req = urllib.request.Request(asset["url"], headers=GitHubHeaders("application/octet-stream"))
    location = None
    try:
      with opener.open(req, timeout=15) as resp:
        location = resp.headers.get("Location")
        if not location:
          return str(json.loads(resp.read().decode("utf-8")).get("SHA256") or "").strip().lower()
    except urllib.error.HTTPError as e:
      if e.code in (301, 302, 303, 307, 308):
        location = e.headers.get("Location")
      else:
        return ""
    if not location:
      return ""
    DLReq = urllib.request.Request(location, headers={"User-Agent": "ZaloPro-Server"})
    with urllib.request.urlopen(DLReq, timeout=15) as resp:
      return str(json.loads(resp.read().decode("utf-8")).get("SHA256") or "").strip().lower()
  except Exception:
    return ""
def normalizeGitHubRelease(r: dict):
  if r.get("draft") or r.get("prerelease"):
    return None
  version = str(r.get("tag_name") or "").strip().lstrip("vV")
  if not versionPattern.match(version):
    return None
  assets = r.get("assets") or []
  exe = next((a for a in assets if str(a.get("name") or "").lower().endswith(".exe")), None)
  if not exe or not exe.get("url"):
    return None
  manifest = next((a for a in assets if str(a.get("name") or "").lower() in ("changelog.json", "latest.json")), None)
  body = str(r.get("body") or "")
  digest = str(exe.get("digest") or "").strip().lower()
  return {
    "version": version,
    "tag": r.get("tag_name"),
    "title": r.get("name") or f"Zalo Pro v{version}",
    "changelog": mandatoryMarker.sub("", body).strip() or f"Zalo Pro v{version}",
    "isMandatory": bool(mandatoryMarker.search(body)),
    "createdAt": r.get("published_at") or r.get("created_at") or "",
    "sizeBytes": int(exe.get("size") or 0),
    "fileName": exe.get("name"),
    "SHA256": digest.split(":", 1)[1] if digest.startswith("sha256:") else "",
    "releaseURL": r.get("html_url") or "",
    "_assetURL": exe["url"],
    "_manifest": manifest
  }
def fetchGitHubReleases(force: bool = False) -> list:
  with releaseLock:
    now = time.time()
    cached = releaseCache["releases"]
    if not force and cached is not None and now - releaseCache["at"] < releaseCacheTTL:
      return cached
    try:
      etag = releaseCache["etag"] if cached is not None else ""
      status, raw, nextEtag = GitHubGet(f"https://api.github.com/repos/{GitHubRepo}/releases?per_page=50", etag=etag)
      if status == 304 and cached is not None:
        releaseCache.update({"at": now, "error": "", "etag": nextEtag or etag})
        return cached
      items = [x for x in (normalizeGitHubRelease(r) for r in json.loads(raw.decode("utf-8"))) if x]
      items.sort(key=lambda x: parseVersion(x["version"]), reverse=True)
      for x in items:
        if not x["SHA256"]:
          x["SHA256"] = releaseSHACache.get(x["version"], "")
      if items and not items[0]["SHA256"] and items[0]["_manifest"]:
        sha = readManifestSHA(items[0]["_manifest"])
        if sha:
          releaseSHACache[items[0]["version"]] = sha
          items[0]["SHA256"] = sha
      releaseCache.update({"at": now, "releases": items, "error": "", "etag": nextEtag})
      return items
    except HTTPException:
      raise
    except Exception as e:
      releaseCache["error"] = str(e)
      if cached is not None:
        releaseCache["at"] = now - releaseCacheTTL + 15
        return cached
      if isinstance(e, urllib.error.HTTPError):
        raise HTTPException(status_code=502, detail=f"Lỗi GitHub API (HTTP {e.code})!")
      raise HTTPException(status_code=502, detail=f"Ko Thể Kết Nối GitHub API: {e}")
def publicRelease(x: dict, includeAdmin: bool = False) -> dict:
  out = {k: v for k, v in x.items() if not k.startswith("_") and (includeAdmin or k != "releaseURL")}
  out["downloadURL"] = f"/api/app/download?version={x['version']}"
  return out
def findGitHubRelease(version: Optional[str] = None) -> dict:
  releases = fetchGitHubReleases()
  if not releases:
    releases = fetchGitHubReleases(force=True)
  if not releases:
    raise HTTPException(status_code=404, detail="Chưa Có Bản Phát Hành Nào Trên GitHub!")
  cleanVer = (version or "").strip().lstrip("vV")
  if not cleanVer:
    return releases[0]
  found = next((x for x in releases if x["version"] == cleanVer), None)
  if not found:
    releases = fetchGitHubReleases(force=True)
    found = next((x for x in releases if x["version"] == cleanVer), None)
  if not found:
    raise HTTPException(status_code=404, detail="Ko Tìm Thấy Bản Phát Hành Trên GitHub!")
  return found
def resolveGitHubReleaseRedirect(version: Optional[str] = None) -> str:
  release = findGitHubRelease(version)
  opener = urllib.request.build_opener(NoRedirectHandler())
  assetReq = urllib.request.Request(release["_assetURL"], headers=GitHubHeaders("application/octet-stream"))
  location = None
  try:
    with opener.open(assetReq, timeout=15) as resp:
      location = resp.headers.get("Location")
  except urllib.error.HTTPError as e:
    if e.code in (301, 302, 303, 307, 308):
      location = e.headers.get("Location")
    else:
      raise HTTPException(status_code=502, detail=f"Lỗi Tải Asset Từ GitHub (HTTP {e.code})!")
  except Exception as e:
    raise HTTPException(status_code=502, detail=f"Lỗi Lấy Link Tải Từ GitHub: {e}")
  if not location:
    raise HTTPException(status_code=502, detail="GitHub Ko Trả Về Link Chuyển Hướng Tải File!")
  return location
@app.get("/api/app/download")
def downloadAppInstaller(version: Optional[str] = Query(None)):
  signedURL = resolveGitHubReleaseRedirect(version)
  return RedirectResponse(url=signedURL, status_code=302)
@app.get("/api/app/checkUpdate")
def checkAppUpdate(response: Response, currentVersion: str = Query("1.0.0")):
  for k, v in HTMLNoCacheHeaders.items():
    response.headers[k] = v
  try:
    releases = fetchGitHubReleases()
  except HTTPException as e:
    return {"hasUpdate": False, "currentVersion": currentVersion, "latestVersion": currentVersion, "error": e.detail}
  if not releases:
    return {"hasUpdate": False, "currentVersion": currentVersion, "latestVersion": currentVersion}
  latest = releases[0]
  return {
    "hasUpdate": parseVersion(latest["version"]) > parseVersion(currentVersion),
    "currentVersion": currentVersion,
    "latestVersion": latest["version"],
    "downloadURL": f"/api/app/download?version={latest['version']}",
    "SHA256": latest["SHA256"],
    "patchURL": "",
    "changelog": latest["changelog"],
    "isMandatory": latest["isMandatory"],
    "sizeBytes": latest["sizeBytes"],
    "createdAt": latest["createdAt"]
  }
@app.get("/api/app/versions")
def listAppVersions(response: Response):
  for k, v in HTMLNoCacheHeaders.items():
    response.headers[k] = v
  releases = fetchGitHubReleases()
  return {"versions": [publicRelease(x) for x in releases], "count": len(releases), "source": "github"}
@app.get("/api/admin/releases")
def adminListReleases(response: Response, refresh: bool = Query(True), admin: dict = Depends(getAdminUser)):
  for k, v in HTMLNoCacheHeaders.items():
    response.headers[k] = v
  releases = fetchGitHubReleases(force=True if refresh else False)
  return {
    "versions": [publicRelease(x, includeAdmin=True) for x in releases],
    "count": len(releases),
    "repo": GitHubRepo,
    "syncedAt": datetime.datetime.fromtimestamp(releaseCache["at"], datetime.timezone.utc).isoformat() if releaseCache["at"] else "",
    "lastError": releaseCache["error"]
  }
maxCloudBackupBytes = 9 * 1024 * 1024
@app.get("/api/client/backup/info")
def getClientBackupInfo(response: Response, user: dict = Depends(getLicenseUser)):
  for k, v in HTMLNoCacheHeaders.items():
    response.headers[k] = v
  with DBSession() as c:
    c.execute('SELECT "sizeBytes", "SHA256", "updatedAt" FROM "userDBBackups" WHERE "userID" = ?', (user["userID"],))
    row = c.fetchone()
  if not row:
    return {"exists": False, "sizeBytes": 0, "SHA256": "", "updatedAt": ""}
  return {"exists": True, "sizeBytes": int(row["sizeBytes"] or 0), "SHA256": row["SHA256"] or "", "updatedAt": row["updatedAt"] or ""}
@app.post("/api/client/backup")
async def uploadClientBackup(file: UploadFile = File(...), user: dict = Depends(getLicenseUser)):
  import gzip
  raw = await file.read(maxCloudBackupBytes + 1)
  if not raw:
    raise HTTPException(status_code=400, detail="File Sao Lưu Trống!")
  if len(raw) > maxCloudBackupBytes:
    raise HTTPException(status_code=413, detail="Bản Sao Lưu Vượt Quá Giới Hạn 9 MB!")
  try:
    plain = gzip.decompress(raw)
  except Exception:
    raise HTTPException(status_code=400, detail="File Sao Lưu Ko Hợp Lệ (Lỗi Giải Nén Gzip)!")
  if not plain.startswith(b"SQLite format 3\x00"):
    raise HTTPException(status_code=400, detail="File Sao Lưu Ko Phải Định Dạng SQLite Hợp Lệ!")
  digest = hashlib.sha256(raw).hexdigest()
  nowStr = UTCNow().isoformat()
  with DBSession(commit=True) as c:
    c.execute(
      'INSERT INTO "userDBBackups" ("userID", data, "sizeBytes", "SHA256", "updatedAt") VALUES (?, ?, ?, ?, ?) '
      'ON CONFLICT ("userID") DO UPDATE SET data = EXCLUDED.data, "sizeBytes" = EXCLUDED."sizeBytes", "SHA256" = EXCLUDED."SHA256", "updatedAt" = EXCLUDED."updatedAt"',
      (user["userID"], raw, len(raw), digest, nowStr)
    )
    logEvent(c, user["userID"], "DBBackup", {"sizeBytes": len(raw)}, by="client")
  return {"status": "success", "sizeBytes": len(raw), "SHA256": digest, "updatedAt": nowStr}
@app.get("/api/client/backup/download")
def downloadClientBackup(user: dict = Depends(getLicenseUser)):
  with DBSession() as c:
    c.execute('SELECT data, "sizeBytes", "SHA256", "updatedAt" FROM "userDBBackups" WHERE "userID" = ?', (user["userID"],))
    row = c.fetchone()
  if not row:
    raise HTTPException(status_code=404, detail="Chưa Có Bản Sao Lưu Nào Trên Cloud!")
  headers = {
    "X-Backup-SHA256": row["SHA256"] or "",
    "X-Backup-Updated-At": row["updatedAt"] or "",
    **HTMLNoCacheHeaders
  }
  return Response(content=bytes(row["data"]), media_type="application/gzip", headers=headers)
@app.post("/api/app/webhookRelease")
async def webhookRelease(request: Request):
  expectedSecret = (os.getenv("webhookSecret") or "").strip()
  if not expectedSecret:
    raise HTTPException(status_code=503, detail="Webhook Secret Is Not Configured!")
  rawBody = await request.body()
  try:
    body = json.loads(rawBody.decode("utf-8")) if rawBody else {}
  except Exception:
    raise HTTPException(status_code=400, detail="Invalid JSON Payload!")
  if not isinstance(body, dict):
    body = {}
  GHSig = (request.headers.get("x-hub-signature-256") or "").strip()
  if GHSig:
    expectedSig = "sha256=" + hmac.new(expectedSecret.encode("utf-8"), rawBody, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(GHSig, expectedSig):
      raise HTTPException(status_code=403, detail="Chữ Ký GitHub Webhook Ko Hợp Lệ!")
    GHEvent = (request.headers.get("x-github-event") or "").strip().lower()
    if GHEvent == "ping":
      return {"status": "ok", "message": "GitHub Webhook Connected!"}
    if GHEvent != "release":
      return {"status": "ignored", "message": "Event Ignored!"}
  else:
    providedSecret = str(request.headers.get("x-webhook-secret") or body.get("secretKey") or "").strip()
    if not hmac.compare_digest(providedSecret, expectedSecret):
      raise HTTPException(status_code=403, detail="Mã Xác Thực Webhook Ko Hợp Lệ!")
  previous = releaseCache["releases"]
  previousLatest = previous[0]["version"] if previous else None
  if not GHSig and body.get("version") and body.get("SHA256"):
    releaseSHACache[str(body["version"]).strip().lstrip("vV")] = str(body["SHA256"]).strip().lower()
  releases = await run_in_threadpool(fetchGitHubReleases, True)
  latest = releases[0] if releases else None
  if latest and latest["version"] != previousLatest and (previousLatest is None or parseVersion(latest["version"]) > parseVersion(previousLatest)):
    await broadcastAppRelease(latest["version"], f"/api/app/download?version={latest['version']}", latest["changelog"], latest["isMandatory"])
  return {
    "status": "success",
    "latestVersion": latest["version"] if latest else None,
    "count": len(releases),
    "message": f"Đã Đồng Bộ {len(releases)} Bản Phát Hành Từ GitHub!"
  }
frontendDir = os.path.join(os.path.dirname(__file__), "frontend")
@app.get("/", response_class=HTMLResponse)
def servePortal():
  htmlFile = os.path.join(frontendDir, "index.html")
  if os.path.exists(htmlFile):
    with open(htmlFile, "r", encoding="utf-8") as f:
      return f.read()
  return "<h1>Zalo Pro Server</h1>"
@app.get("/huongDan", response_class=HTMLResponse)
def serveUserGuide():
  htmlFile = os.path.join(frontendDir, "huongDan.html")
  if os.path.exists(htmlFile):
    with open(htmlFile, "r", encoding="utf-8") as f:
      return f.read()
  raise HTTPException(status_code=404, detail="Chưa Có Trang Hướng Dẫn Sử Dụng")