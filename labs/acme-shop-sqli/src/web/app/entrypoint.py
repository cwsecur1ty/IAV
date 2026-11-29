"""Entrypoint for acme-shop-sqli/web: build the database, consume the flag, then exec the app.

Consume-and-scrub (lab-format §5): the flag arrives in IAV_FLAG_ADMIN_PANEL, is written into the database
row that only the admin panel shows, and the app is exec'd *without* any IAV_FLAG_* variable, so the flag
can't be read from /proc/1/environ — only through the intended login bypass.
"""

import os
import sys

from seed import build_database

DB_PATH = "/tmp/acme/shop.db"


def main() -> None:
    flag = os.environ.get("IAV_FLAG_ADMIN_PANEL")
    build_database(DB_PATH, flag)
    env = {k: v for k, v in os.environ.items() if not k.startswith("IAV_FLAG_")}
    env["ACME_DB"] = DB_PATH
    os.execve(sys.executable, [sys.executable, "/app/shop.py"], env)


if __name__ == "__main__":
    main()
