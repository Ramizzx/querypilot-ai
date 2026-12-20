"""Run Uvicorn with psycopg's compatible event loop on Windows."""

import argparse
import asyncio
import sys

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--forwarded-allow-ips", default="127.0.0.1")
    args = parser.parse_args()
    server = uvicorn.Server(uvicorn.Config(
        "app.main:app", host=args.host, port=args.port, forwarded_allow_ips=args.forwarded_allow_ips,
        server_header=False, timeout_graceful_shutdown=15, limit_concurrency=90,
    ))
    asyncio.run(server.serve(), loop_factory=asyncio.SelectorEventLoop if sys.platform == "win32" else None)


if __name__ == "__main__":
    main()
