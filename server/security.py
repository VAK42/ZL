import datetime
import hashlib
import jwt
import os
secretKey = os.getenv("JWTSecret", "").strip()
if not secretKey:
  raise RuntimeError("Missing JWT Secret")
algorithm = "HS256"
passwordSalt = "zalo"
def hashPassword(password: str) -> str:
  return hashlib.sha256((password + passwordSalt).encode("utf-8")).hexdigest()
def verifyPassword(plainPassword: str, hashedPassword: str) -> bool:
  return hashPassword(plainPassword) == hashedPassword
def createAccessToken(data: dict, expiresDeltaHours: int = 72) -> str:
  toEncode = data.copy()
  expire = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=expiresDeltaHours)
  toEncode.update({"exp": expire})
  encodedJWT = jwt.encode(toEncode, secretKey, algorithm=algorithm)
  return encodedJWT
def decodeAccessToken(token: str, verifyExp: bool = True) -> dict:
  try:
    payload = jwt.decode(token, secretKey, algorithms=[algorithm], options={"verify_exp": verifyExp})
    return payload
  except Exception:
    return None