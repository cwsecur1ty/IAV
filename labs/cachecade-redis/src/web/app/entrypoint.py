"""Entrypoint for cachecade-redis/web: consume the flag, then exec the dashboard without it.

Consume-and-scrub (lab-format §5): the flag arrives in IAV_FLAG_ADMIN_SESSION and is written to a private
file on the /tmp tmpfs. The dashboard is exec'd *without* any IAV_FLAG_* variable (so /proc/1/environ never
shows it), reads the file once at start-up and deletes it. After that the flag lives only in the dashboard's
memory and is shown only on /admin, so session forgery is the way to it.
"""

import os
import sys

FLAG_DIR = "/tmp/cachecade"
FLAG_FILE = f"{FLAG_DIR}/admin-flag"


def main() -> None:
    flag = os.environ.get("IAV_FLAG_ADMIN_SESSION", "(no flag injected)")
    os.makedirs(FLAG_DIR, mode=0o700, exist_ok=True)
    fd = os.open(FLAG_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(flag)
    env = {k: v for k, v in os.environ.items() if not k.startswith("IAV_FLAG_")}
    env["CC_FLAG_FILE"] = FLAG_FILE
    os.execve(sys.executable, [sys.executable, "/app/dashboard.py"], env)


if __name__ == "__main__":
    main()
