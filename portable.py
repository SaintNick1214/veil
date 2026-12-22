"""Run the portable comparator and its local playback services on loopback."""

import argparse
import os
import socket
import sys
import threading
import time
import webbrowser
from contextlib import ExitStack, suppress
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="VEIL · Video Encryption for Independent Libraries")
    parser.add_argument("--version", action="version", version="VEIL 6.2.0")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=8765, help="owner app port")
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--no-local-services",
        action="store_true",
        help="skip built-in Watch and signed storage for an external deployment",
    )
    group.add_argument(
        "--local-dir", type=Path, help="private local signed storage workspace"
    )
    opts = parser.parse_args()
    if not 1024 <= opts.port <= 65535:
        parser.error("Choose a port from 1024 to 65535.")
    os.environ.pop("OWNER_ORIGIN", None)
    os.environ["PORT"] = str(opts.port)
    here = Path(__file__).resolve().parent
    binary = here / "tools" / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    if binary.is_file():
        os.environ["ODRM_FFMPEG"] = str(binary)
    elif getattr(sys, "frozen", False) or (here.parent / "runtime" / "python.exe").is_file():
        raise SystemExit("Missing FFmpeg. Extract the complete app and try again.")

    import uvicorn

    import server
    from admin_checks import LOCAL
    from desktop_playback import Unavailable, services

    if any(not p.is_file() for p in server.files.values()):
        raise SystemExit("Missing files. Extract the complete app and try again.")
    with ExitStack() as stack:
        sock = stack.enter_context(socket.socket())
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        elif sys.platform in ("darwin", "linux"):
            # Rebind after shutdown with a previous TCP connection in TIME_WAIT.
            # Keep exclusive listeners. SO_REUSEPORT must remain off.
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", opts.port))
            sock.listen()
        except OSError:
            raise SystemExit(
                "The local port is in use. Close the other instance or specify --port 8766."
            ) from None

        # Reserve the owner address before creating files or auxiliary listeners.
        if not opts.no_local_services:
            try:
                profile, directory, note = stack.enter_context(
                    services(here, opts.local_dir, console=server.admin_console)
                )
            except Unavailable as exc:
                server.admin_console.desktop_start(LOCAL, None, str(exc))
                print(str(exc), flush=True)
            else:
                server.admin_console.desktop_start(profile, directory, note)
                print("Watch is ready at " + profile["watch"] + "/", flush=True)
                print("Signed storage is ready at " + profile["storage"], flush=True)

        url = f"http://127.0.0.1:{opts.port}/"
        config = uvicorn.Config(
            server.app,
            host="127.0.0.1",
            port=opts.port,
            loop="asyncio",
            http="h11",
            ws="none",
            proxy_headers=False,
            log_level="critical",
            access_log=False,
        )
        runner = uvicorn.Server(config)

        def ready():
            while not runner.started:
                time.sleep(0.08)
            print("VEIL is ready at " + url, flush=True)
            print(
                "Keep this window open. Press Ctrl+C to quit. Back up your movie key before switching browsers.",
                flush=True,
            )
            if not opts.no_browser:
                with suppress(webbrowser.Error, OSError):
                    webbrowser.open(url, new=2)

        threading.Thread(target=ready, daemon=True).start()
        try:
            runner.run(sockets=[sock])
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
