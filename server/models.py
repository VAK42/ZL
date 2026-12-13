import psycopg2.extras
import datetime
import psycopg2
import os
defaultSettings = {
  "phone": "088 629 1909",
  "zalo": "https://zalo.me/0886291909",
  "telegram": "https://t.me/zalopro",
  "bankInfo": "Ngân Hàng MB Bank\nSTK: 9999999999\nChủ TK: NGUYEN VAN THUAN\nCú Pháp: KICHHOAT [Email]"
}
class RowDict(dict):
  def __getitem__(self, item):
    if isinstance(item, int):
      return list(self.values())[item]
    return super().__getitem__(item)
class PostgresCursorWrapper:
  def __init__(self, cursor):
    self.cursor = cursor
  def execute(self, query, params=None):
    if params is not None:
      query = query.replace("?", "%s")
      return self.cursor.execute(query, params)
    return self.cursor.execute(query)
  def executemany(self, query, paramsSeq):
    query = query.replace("?", "%s")
    return self.cursor.executemany(query, paramsSeq)
  def fetchone(self):
    row = self.cursor.fetchone()
    return RowDict(row) if row is not None else None
  def fetchall(self):
    rows = self.cursor.fetchall()
    return [RowDict(r) for r in rows]
  def __getattr__(self, name):
    return getattr(self.cursor, name)
class PostgresConnWrapper:
  def __init__(self, conn):
    self.conn = conn
  def cursor(self):
    cur = self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    return PostgresCursorWrapper(cur)
  def commit(self):
    return self.conn.commit()
  def rollback(self):
    return self.conn.rollback()
  def close(self):
    return self.conn.close()
def getDB():
  databaseURL = (os.getenv("databaseURL") or "").strip().strip("'\"")
  if not databaseURL:
    raise RuntimeError("Missing databaseURL For PSQL")
  if databaseURL.startswith("postgres://"):
    databaseURL = databaseURL.replace("postgres://", "postgresql://", 1)
  return PostgresConnWrapper(psycopg2.connect(databaseURL, connect_timeout=5))
def initDB():
  conn = getDB()
  cursor = conn.cursor()
  cursor.execute('''
  CREATE TABLE IF NOT EXISTS plans (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    price INTEGER NOT NULL,
    "durationDays" INTEGER NOT NULL,
    "maxZaloAccounts" INTEGER NOT NULL,
    "maxDevices" INTEGER NOT NULL,
    features TEXT,
    "isActive" INTEGER DEFAULT 1
  )
  ''')
  cursor.execute('''
  CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    "passwordHash" TEXT NOT NULL,
    "fullName" TEXT NOT NULL,
    phone TEXT,
    role TEXT DEFAULT 'customer',
    status TEXT DEFAULT 'active',
    "createdAt" TEXT NOT NULL
  )
  ''')
  cursor.execute('''
  CREATE TABLE IF NOT EXISTS subscriptions (
    id TEXT PRIMARY KEY,
    "userID" TEXT NOT NULL REFERENCES users(id),
    "planID" TEXT NOT NULL REFERENCES plans(id),
    "startDate" TEXT NOT NULL,
    "expireDate" TEXT NOT NULL,
    status TEXT DEFAULT 'active',
    "maxZaloAccounts" INTEGER NOT NULL,
    "maxDevices" INTEGER NOT NULL
  )
  ''')
  cursor.execute('''
  CREATE TABLE IF NOT EXISTS devices (
    id TEXT PRIMARY KEY,
    "userID" TEXT NOT NULL REFERENCES users(id),
    "HWID" TEXT NOT NULL,
    "deviceName" TEXT,
    "lastIP" TEXT,
    "lastHeartbeat" TEXT,
    "createdAt" TEXT NOT NULL,
    UNIQUE("userID", "HWID")
  )
  ''')
  cursor.execute('''
  CREATE TABLE IF NOT EXISTS "auditLogs" (
    id SERIAL PRIMARY KEY,
    "userID" TEXT,
    action TEXT NOT NULL,
    "IPAddress" TEXT,
    details TEXT,
    "createdAt" TEXT NOT NULL
  )
  ''')
  cursor.execute('''
  CREATE TABLE IF NOT EXISTS "appVersions" (
    id SERIAL PRIMARY KEY,
    version TEXT NOT NULL UNIQUE,
    "downloadURL" TEXT NOT NULL,
    "SHA256" TEXT DEFAULT '',
    changelog TEXT,
    "isMandatory" INTEGER DEFAULT 0,
    "createdAt" TEXT NOT NULL
  )
  ''')
  cursor.execute('''
  CREATE TABLE IF NOT EXISTS "systemSettings" (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
  )
  ''')
  cursor.execute('''
  CREATE TABLE IF NOT EXISTS "userDBBackups" (
    "userID" TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    data BYTEA NOT NULL,
    "sizeBytes" INTEGER NOT NULL,
    "SHA256" TEXT NOT NULL,
    "updatedAt" TEXT NOT NULL
  )
  ''')
  cursor.execute('SELECT COUNT(*) FROM "systemSettings"')
  resSet = cursor.fetchone()
  countSet = resSet[0] if resSet else 0
  if countSet == 0:
    cursor.executemany('INSERT INTO "systemSettings" (key, value) VALUES (?, ?)', list(defaultSettings.items()))
  cursor.execute("SELECT COUNT(*) FROM plans")
  res = cursor.fetchone()
  count = res[0] if res else 0
  if count == 0:
    defaultPlans = [
      ("starter", "Gói Cơ Bản", 199000, 30, 3, 1, "Tối Đa 3 Nick Zalo, 1 Máy Tính, Nhắn Tin & Kết Bạn SĐT"),
      ("pro", "Gói Chuyên Nghiệp", 499000, 30, 15, 2, "Tối Đa 15 Nick Zalo, 2 Máy Tính, Quét Group & Forward Tin Nhắn"),
      ("enterprise", "Gói Doanh Nghiệp", 999000, 30, 999, 5, "Ko Giới Hạn Nick Zalo, 5 Máy Tính, Đầy Đủ Tính Năng Cao Cấp")
    ]
    cursor.executemany("INSERT INTO plans VALUES (?, ?, ?, ?, ?, ?, ?, 1)", defaultPlans)
  cursor.execute('SELECT COUNT(*) FROM "appVersions"')
  vres = cursor.fetchone()
  if not vres or vres[0] == 0:
    cursor.execute(
      'INSERT INTO "appVersions" (version, "downloadURL", "SHA256", changelog, "isMandatory", "createdAt") VALUES (?, ?, ?, ?, ?, ?)',
      (
        "1.0.0",
        "/api/app/download?version=1.0.0",
        "",
        "Official Release",
        0,
        datetime.datetime.now(datetime.timezone.utc).isoformat()
      )
    )
  cursor.execute("SAVEPOINT seedAdmin")
  try:
    from server.security import hashPassword
    adminEmail = (os.getenv("adminEmail") or "admin@zalopro.vn").strip().lower()
    cursor.execute("SELECT id FROM users WHERE email = ?", (adminEmail,))
    adminRow = cursor.fetchone()
    nowISO = datetime.datetime.now(datetime.timezone.utc).isoformat()
    if not adminRow:
      import secrets
      import uuid
      initialPassword = os.getenv("adminPassword") or ""
      if len(initialPassword.strip()) < 8:
        initialPassword = secrets.token_urlsafe(12)
        print(f"[ZaloPro] Đã Tạo Tài Khoản Admin {adminEmail} Với Mật Khẩu Ngẫu Nhiên: {initialPassword} (Đặt adminPassword Trong .env Để Tự Chọn). Hãy Đăng Nhập & Đổi Mật Khẩu Ngay!", flush=True)
      adminHash = hashPassword(initialPassword)
      cursor.execute(
        'INSERT INTO users (id, email, "passwordHash", "fullName", phone, role, status, "createdAt") VALUES (?, ?, ?, ?, ?, \'admin\', \'active\', ?)',
        (str(uuid.uuid4()), adminEmail, adminHash, "Admin", "0999999999", nowISO)
      )
    else:
      cursor.execute("UPDATE users SET role = 'admin', status = 'active' WHERE email = ?", (adminEmail,))
    cursor.execute("SELECT id FROM users WHERE email = ?", (adminEmail,))
    adminU = cursor.fetchone()
    if adminU:
      cursor.execute('SELECT id FROM subscriptions WHERE "userID" = ?', (adminU["id"],))
      adminSub = cursor.fetchone()
      if not adminSub:
        import uuid
        cursor.execute(
          'INSERT INTO subscriptions (id, "userID", "planID", "startDate", "expireDate", "maxZaloAccounts", "maxDevices", status) VALUES (?, ?, \'enterprise\', ?, \'2099-12-31T23:59:59+00:00\', 999, 99, \'active\')',
          (str(uuid.uuid4()), adminU["id"], nowISO)
        )
    cursor.execute("RELEASE SAVEPOINT seedAdmin")
  except Exception as e:
    cursor.execute("ROLLBACK TO SAVEPOINT seedAdmin")
    print(f"Seed Error: {e}")
  conn.commit()
  conn.close()