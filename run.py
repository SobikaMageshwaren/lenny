import uvicorn
import os
from dotenv import load_dotenv

load_dotenv()

if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", 8000))
    print(f"Starting The Lenny Growth Assistant on http://{host}:{port}")
    uvicorn.run("backend.app:app", host=host, port=port, reload=True)
