import uvicorn

from ..config import settings


def main() -> int:
    uvicorn.run(
        "chess_coach.api.app:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.app_env == "development",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
