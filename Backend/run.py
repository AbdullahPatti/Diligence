import asyncio

import uvicorn

if __name__ == "__main__":
    config = uvicorn.Config("app.api.main:app", host="127.0.0.1", port=8000)
    server = uvicorn.Server(config)
    asyncio.run(server.serve(), loop_factory=asyncio.SelectorEventLoop)
