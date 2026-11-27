"""Consume-and-scrub entrypoint (lab-format §5) for skyforge-ssrf's metadata and storage mocks.

Every IAV_FLAG_* variable is written to a private file on the /tmp tmpfs, and the app named in argv[1] is
exec'd *without* them, so /proc/1/environ never shows a flag. The app reads the file once at start-up and
deletes it; after that the flags live only in its memory and are served only through the intended path.
"""

import json
import os
import sys

FLAGS_DIR = "/tmp/skyforge"
FLAGS_FILE = f"{FLAGS_DIR}/flags.json"


def main() -> None:
    flags = {k: v for k, v in os.environ.items() if k.startswith("IAV_FLAG_")}
    os.makedirs(FLAGS_DIR, mode=0o700, exist_ok=True)
    fd = os.open(FLAGS_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(flags, f)
    env = {k: v for k, v in os.environ.items() if not k.startswith("IAV_FLAG_")}
    env["SKYFORGE_FLAGS_FILE"] = FLAGS_FILE
    os.execve(sys.executable, [sys.executable, sys.argv[1]], env)


if __name__ == "__main__":
    main()
