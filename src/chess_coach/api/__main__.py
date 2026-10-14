import sys
import threading
import time

import uvicorn

from ..config import PROJECT_ROOT, settings

APP = "chess_coach.api.app:app"


def redirect_output_if_windowless() -> None:
    """pythonw has no console (stdout/stderr are None); send logs to a file instead."""
    if sys.stderr is not None and sys.stdout is not None:
        return
    log_dir = PROJECT_ROOT / "logs"
    log_dir.mkdir(exist_ok=True)
    sys.stdout = sys.stderr = open(log_dir / "server.log", "w", encoding="utf-8", buffering=1)  # noqa: SIM115


def watch_for_closed_window(server: uvicorn.Server) -> None:
    from .app import lifecycle

    while not server.should_exit:
        if lifecycle.should_exit():
            server.should_exit = True  # graceful: closes Stockfish through the app lifespan
        time.sleep(2)


def main() -> int:
    redirect_output_if_windowless()
    if settings.api_reload and not settings.exit_on_close:
        uvicorn.run(APP, host=settings.api_host, port=settings.api_port, reload=True)
        return 0
    server = uvicorn.Server(uvicorn.Config(APP, host=settings.api_host, port=settings.api_port))
    if settings.exit_on_close:
        threading.Thread(target=watch_for_closed_window, args=(server,), daemon=True).start()
    server.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
