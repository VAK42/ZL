import uvicorn
import sys
import os
rootDir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if rootDir not in sys.path:
  sys.path.insert(0, rootDir)
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
if __name__ == "__main__":
  port = int(os.getenv("port", 8000))
  print(f"Server: http://127.0.0.1:{port}")
  uvicorn.run("server.app:app", host="0.0.0.0", port=port, reload=True, reload_dirs=[os.path.dirname(os.path.abspath(__file__))])