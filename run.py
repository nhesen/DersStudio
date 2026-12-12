"""Start DərsStudio on the loopback interface only."""
import argparse
import socket
import threading
import webbrowser

import uvicorn

from studio.app import create_app


def main():
    cli = argparse.ArgumentParser(description="DərsStudio")
    cli.add_argument("--port", type=int, default=8765)
    cli.add_argument("--no-browser", action="store_true")
    args = cli.parse_args()
    if not 1 <= args.port <= 65535:
        cli.error("Port 1–65535 aralığında olmalıdır.")
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", args.port))
    except OSError:
        cli.error(f"{args.port} portu məşğuldur. --port {args.port+1} ilə yenidən sınayın.")
    url = f"http://127.0.0.1:{args.port}/"
    app = create_app()
    print(f"DərsStudio  {url}    Ctrl+C")
    if not args.no_browser:
        threading.Timer(1, webbrowser.open, args=(url,)).start()
    try:
        uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False,
                                     proxy_headers=False)).run(sockets=[sock])
    finally:
        sock.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
