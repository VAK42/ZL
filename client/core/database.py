from client.core.paths import dataDir
from contextlib import contextmanager
import sqlite3
import base64
import json
import os
import re
DBPath = os.path.join(dataDir, "zalopro.db")
def normalizeAccountPhone(phone: str) -> str:
  raw = re.sub(r"[^\d+]", "", str(phone or "").strip())
  if not raw:
    return ""
  if raw.startswith("+84"):
    raw = "0" + raw[3:]
  elif raw.startswith("84") and len(raw) >= 10:
    raw = "0" + raw[2:]
  elif raw.startswith("+"):
    raw = raw[1:]
  return raw
def findDuplicateAccount(
  c: sqlite3.Cursor,
  ownerID: str,
  phone: str = "",
  zaloUID: str = "",
  excludeAccountID: str = "",
):
  normPhone = normalizeAccountPhone(phone)
  cleanUID = str(zaloUID or "").strip()
  if not normPhone and not cleanUID:
    return None
  c.execute(
    "SELECT id, name, phone, zaloUID, status FROM accounts WHERE userID = ? AND id != ? ORDER BY createdAt ASC",
    (ownerID, excludeAccountID or ""),
  )
  rows = c.fetchall()
  if cleanUID:
    for r in rows:
      if str(r.get("zaloUID") or "").strip() == cleanUID:
        return dict(r)
  if normPhone:
    for r in rows:
      if normalizeAccountPhone(r.get("phone") or "") == normPhone:
        return dict(r)
  return None
class RowDict(dict):
  def __getitem__(self, item):
    if isinstance(item, int):
      return list(self.values())[item]
    return super().__getitem__(item)
def _rowDictFactory(cursor, row):
  return RowDict((col[0], row[idx]) for idx, col in enumerate(cursor.description))
def getLocalDB() -> sqlite3.Connection:
  os.makedirs(dataDir, exist_ok=True)
  conn = sqlite3.connect(DBPath, timeout=30.0, check_same_thread=False)
  conn.row_factory = _rowDictFactory
  conn.execute("PRAGMA foreign_keys = ON")
  conn.execute("PRAGMA busy_timeout = 10000")
  return conn
@contextmanager
def localDBSession(commit: bool = False):
  conn = getLocalDB()
  try:
    c = conn.cursor()
    yield c
    if commit:
      conn.commit()
  except Exception:
    conn.rollback()
    raise
  finally:
    conn.close()
def getCurrentOwnerID() -> str:
  sessionPath = os.path.join(dataDir, "session.json")
  if not os.path.exists(sessionPath):
    return ""
  try:
    with open(sessionPath, "r", encoding="utf-8") as f:
      data = json.load(f)
    token = str(data.get("licenseToken") or "").strip()
    parts = token.split(".")
    if len(parts) >= 2:
      b64 = parts[1] + "=" * (-len(parts[1]) % 4)
      payload = json.loads(base64.urlsafe_b64decode(b64).decode("utf-8"))
      UID = str(payload.get("userID") or "").strip()
      if UID:
        return UID
    return str(data.get("email") or "").strip().lower()
  except Exception:
    return ""
def initLocalDB():
  with localDBSession(commit=True) as c:
    c.execute("PRAGMA journal_mode = WAL")
    c.execute('''
      CREATE TABLE IF NOT EXISTS accounts (
        id TEXT PRIMARY KEY,
        userID TEXT DEFAULT '',
        zaloUID TEXT DEFAULT '',
        phone TEXT,
        name TEXT,
        profileDir TEXT NOT NULL,
        proxyID TEXT,
        status TEXT DEFAULT 'notLoggedIn',
        avatarURL TEXT,
        friendsCount INTEGER DEFAULT 0,
        groupsCount INTEGER DEFAULT 0,
        createdAt TEXT NOT NULL
      )
    ''')
    c.execute('''
      CREATE TABLE IF NOT EXISTS proxies (
        id TEXT PRIMARY KEY,
        userID TEXT DEFAULT '',
        name TEXT NOT NULL,
        host TEXT NOT NULL,
        port INTEGER NOT NULL,
        username TEXT,
        password TEXT,
        proxyType TEXT DEFAULT 'http',
        status TEXT DEFAULT 'unknown',
        lastIP TEXT DEFAULT '',
        lastLocation TEXT DEFAULT '',
        lastLatencyMS INTEGER DEFAULT 0,
        lastError TEXT DEFAULT '',
        lastCheckedAt TEXT DEFAULT '',
        createdAt TEXT NOT NULL
      )
    ''')
    c.execute('''
      CREATE TABLE IF NOT EXISTS campaigns (
        id TEXT PRIMARY KEY,
        userID TEXT DEFAULT '',
        name TEXT NOT NULL,
        campaignType TEXT NOT NULL,
        spintaxContent TEXT NOT NULL,
        selectedAccounts TEXT NOT NULL,
        delayMin INTEGER DEFAULT 25,
        delayMax INTEGER DEFAULT 50,
        dailyLimit INTEGER DEFAULT 40,
        threads INTEGER DEFAULT 1,
        autoAddFriend INTEGER DEFAULT 1,
        friendMessage TEXT DEFAULT '',
        autoRename INTEGER DEFAULT 1,
        autoTag TEXT DEFAULT '',
        imagePath TEXT DEFAULT '',
        dataSplitMode TEXT DEFAULT 'split',
        scheduledAt TEXT DEFAULT '',
        isHeadless INTEGER DEFAULT 1,
        status TEXT DEFAULT 'idle',
        createdAt TEXT NOT NULL
      )
    ''')
    c.execute('''
      CREATE TABLE IF NOT EXISTS accountFriends (
        accountID TEXT NOT NULL,
        userID TEXT NOT NULL,
        name TEXT,
        avatar TEXT,
        updatedAt TEXT,
        PRIMARY KEY (accountID, userID)
      )
    ''')
    c.execute('''
      CREATE TABLE IF NOT EXISTS accountGroups (
        accountID TEXT NOT NULL,
        groupID TEXT NOT NULL,
        name TEXT,
        avatar TEXT,
        totalMember INTEGER DEFAULT 0,
        creatorID TEXT,
        updatedAt TEXT,
        PRIMARY KEY (accountID, groupID)
      )
    ''')
    c.execute('''
      CREATE TABLE IF NOT EXISTS accountConversations (
        accountID TEXT NOT NULL,
        convID TEXT NOT NULL,
        name TEXT,
        avatar TEXT,
        isGroup INTEGER DEFAULT 0,
        isMuted INTEGER DEFAULT 0,
        unread INTEGER DEFAULT 0,
        totalMsg INTEGER DEFAULT 0,
        lastMsg TEXT,
        lastTime INTEGER DEFAULT 0,
        updatedAt TEXT,
        PRIMARY KEY (accountID, convID)
      )
    ''')
    c.execute('''
      CREATE TABLE IF NOT EXISTS accountMessages (
        accountID TEXT NOT NULL,
        convID TEXT NOT NULL,
        msgID TEXT NOT NULL,
        fromUID TEXT,
        toUID TEXT,
        senderName TEXT,
        isMe INTEGER DEFAULT 0,
        message TEXT,
        timestamp INTEGER DEFAULT 0,
        properties TEXT,
        createdAt TEXT,
        PRIMARY KEY (accountID, convID, msgID)
      )
    ''')
    c.execute('''
      CREATE TABLE IF NOT EXISTS campaignTargets (
        id TEXT PRIMARY KEY,
        campaignID TEXT NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
        targetPhone TEXT,
        targetName TEXT,
        assignedAccountID TEXT,
        status TEXT DEFAULT 'pending',
        resultMessage TEXT,
        sentAt TEXT
      )
    ''')
    c.execute('''
      CREATE TABLE IF NOT EXISTS actionLogs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        userID TEXT DEFAULT '',
        accountID TEXT,
        campaignID TEXT,
        level TEXT DEFAULT 'info',
        message TEXT NOT NULL,
        timestamp TEXT NOT NULL
      )
    ''')
    c.execute('''
      CREATE TABLE IF NOT EXISTS groupFriendRequests (
        id TEXT PRIMARY KEY,
        accountID TEXT NOT NULL,
        memberKey TEXT NOT NULL,
        memberName TEXT NOT NULL,
        groupName TEXT NOT NULL,
        status TEXT NOT NULL,
        attemptedAt REAL NOT NULL
      )
    ''')
    c.execute("CREATE INDEX IF NOT EXISTS idxGroupFriendHistory ON groupFriendRequests(accountID, memberKey, status)")
    c.execute("CREATE INDEX IF NOT EXISTS idxGroupFriendLimits ON groupFriendRequests(accountID, attemptedAt, status)")
    c.execute('''
      CREATE TABLE IF NOT EXISTS groupMessageAttempts (
        id TEXT PRIMARY KEY,
        accountID TEXT NOT NULL,
        groupName TEXT NOT NULL,
        status TEXT NOT NULL,
        attemptedAt REAL NOT NULL
      )
    ''')
    c.execute("CREATE INDEX IF NOT EXISTS idxGroupMessageLimits ON groupMessageAttempts(accountID, attemptedAt, status)")
    c.execute('''
      CREATE TABLE IF NOT EXISTS appSettings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL,
        updatedAt TEXT NOT NULL
      )
    ''')
    c.execute('''
      CREATE TABLE IF NOT EXISTS warmupScripts (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        content TEXT NOT NULL,
        createdAt TEXT NOT NULL,
        updatedAt TEXT NOT NULL
      )
    ''')
if __name__ == "__main__":
  initLocalDB()
  print(f"Khởi Tạo SQLite Database Thành Công: {DBPath}")