"""`python -m chat_space login | serve | daily`"""

import sys

USAGE = "사용법: python -m chat_space login [--no-browser] | serve | daily"


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "serve"
    if cmd == "serve":
        from .server import mcp
        mcp.run("stdio")
        return 0
    if cmd == "login":
        from . import auth
        from .settings import Settings
        sys.stdout.write(auth.login(Settings.load(for_login=True), open_browser="--no-browser" not in argv) + "\n")
        return 0
    if cmd == "daily":
        from .server import _service
        from .daily import run_daily_check
        report = run_daily_check(_service()[0])
        sys.stdout.write(" · ".join(f"{k} {v}" for k, v in report.items()) + "\n")
        return 0
    sys.stderr.write(USAGE + "\n")
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
