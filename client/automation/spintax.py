import random
import re
def parseSpintax(text: str) -> str:
  pattern = re.compile(r'\{([^{}]+)\}')
  while True:
    match = pattern.search(text)
    if not match:
      break
    choices = match.group(1).split('|')
    text = text[:match.start()] + random.choice(choices) + text[match.end():]
  return text
def personalizeText(template: str, name: str = "", phone: str = "", zaloName: str = "") -> str:
  cleanName = (name or "").strip()
  cleanZaloName = (zaloName or "").strip()
  cleanPhone = (phone or "").strip()
  effectiveName = cleanName or cleanZaloName or "Quý Khách"
  effectiveZaloName = cleanZaloName or effectiveName
  result = template or ""
  result = re.sub(r"\{\s*name\s*\}", lambda _: effectiveName, result, flags=re.IGNORECASE)
  result = re.sub(r"\{\s*zaloName\s*\}", lambda _: effectiveZaloName, result, flags=re.IGNORECASE)
  result = re.sub(r"\{\s*phone\s*\}", lambda _: cleanPhone, result, flags=re.IGNORECASE)
  return parseSpintax(result)