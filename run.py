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
    cli.add_argument("--local-studio", action="store_true")
    args = cli.parse_args()
    if not 1 <= args.port <= 65535:
        cli.error("Port 1–65535 aralığında olmalıdır.")
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", args.port))
    except OSError:
        sock.close()
        cli.error(f"{args.port} portu məşğuldur. Açıq DərsStudio pəncərəsini yoxlayın və ya başqa port seçin.")
    url = f"http://127.0.0.1:{args.port}/"

    if args.local_studio:
        url += "?local=mp4#studio"

    def ready():
        print(f"DərsStudio  {url}    Ctrl+C", flush=True)
        if not args.no_browser:
            threading.Timer(1, webbrowser.open, args=(url,)).start()

    try:
        server = uvicorn.Server(uvicorn.Config(create_app(on_ready=ready), log_level="warning",
                                               access_log=False, proxy_headers=False, lifespan="on"))
        server.run(sockets=[sock])
        if not server.started:
            raise SystemExit(1)
    finally:
        sock.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
