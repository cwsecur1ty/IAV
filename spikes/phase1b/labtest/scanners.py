"""Scanner identification check for cachecade-redis (throwaway, slice 1B follow-up; decision D1-9).

    python spikes/phase1b/labtest/scanners.py <compose-project> [kanine-copy-dir]

Against a running labtest instance (see labtest.py --keep), on its internal `default` network, no egress:
1. raw responses from `cache` and `metrics` with the official redis-cli (same client for every build);
2. Nuclei (pinned image, templates from the `labtest-nuclei-templates` volume, `-duc -ni`, no update) with
   every network/javascript template that targets Redis-protocol services;
3. Kanine's own service_fingerprint check (kanine_fingerprint_run.py) from a read-only copy, if given.
"""

import json
import pathlib
import shutil
import subprocess
import sys

DOCKER = shutil.which("docker") or "docker"
HERE = pathlib.Path(__file__).resolve().parent
NUCLEI = "projectdiscovery/nuclei@sha256:582d5546902e67052097cb2d07296c642d50a1afc5e44623cb038845df9a32eb"
REDIS_CLI = "redis@sha256:2f66de68111e64c3927859f158f8e666066dae2b97d9f82770a6f37a5aa1c335"
TEMPLATES = [
    "network/detection/redis-detect.yaml",
    "network/exposures/exposed-redis.yaml",
    "network/honeypot/redis-honeypot-detect.yaml",
    "network/cves/2022/CVE-2022-0543.yaml",
    "network/cves/2020/CVE-2020-11981.yaml",
    "javascript/enumeration/redis/redis-info.yaml",
    "javascript/default-logins/redis-default-logins.yaml",
    "javascript/misconfiguration/apache-kvrocks-exposed.yaml",
    "javascript/cves/2025/CVE-2025-49844.yaml",
    "javascript/cves/2025/CVE-2025-46817.yaml",
    "javascript/cves/2025/CVE-2025-46818.yaml",
    "javascript/cves/2025/CVE-2025-46819.yaml",
]
HARDEN = ["--cap-drop", "ALL", "--security-opt", "no-new-privileges:true"]


def run(argv, stdin=None):
    return subprocess.run(argv, text=True, capture_output=True, stdin=stdin)


def main() -> int:
    project = sys.argv[1]
    net = f"{project}_default"
    print(f"== scanners against {project} (network {net})")

    print("-- 1. raw responses (redis-cli 7.2.17)")
    for host, cmd in [("cache", ["INFO", "server"]), ("cache", ["HELLO", "3"]),
                      ("metrics", ["INFO", "server"]), ("metrics", ["PING"])]:
        out = run([DOCKER, "run", "--rm", "--network", net, *HARDEN, "--entrypoint", "redis-cli", REDIS_CLI,
                   "-h", host, *cmd]).stdout.strip().splitlines()
        keep = [l for l in out if l.split(":")[0] in ("redis_version", "server_name", "valkey_version",
                                                      "valkey_release_stage", "redis_mode", "os")
                or "NOAUTH" in l or l.strip() in ("server", "version", "proto", "mode")]
        if cmd[0] == "HELLO":  # raw reply lines (map keys and values), first entries only
            keep = [" ".join(x.split()) for x in out[:10]]
        print(f"   {host} {' '.join(cmd)}: {keep or out[:3]}")

    print("-- 2. nuclei v3.11.1, Redis-protocol templates")
    argv = [DOCKER, "run", "--rm", "--network", net, *HARDEN, "-v", "labtest-nuclei-templates:/templates:ro",
            NUCLEI, "-u", "cache:6379,metrics:6379", "-duc", "-ni", "-jsonl", "-silent", "-nc", "-timeout", "5"]
    for t in TEMPLATES:
        argv += ["-t", f"/templates/{t}"]
    res = run(argv)
    hits = []
    for line in res.stdout.splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        cve = (r.get("info", {}).get("classification") or {}).get("cve-id")
        hits.append((r.get("host", ""), r.get("template-id"), r.get("info", {}).get("severity"),
                     cve, r.get("extracted-results")))
    for h in sorted(hits, key=lambda x: (x[0], x[1])):
        print(f"   MATCH {h[0]:<14} {h[1]:<24} severity={h[2]} cve={h[3]} extracted={h[4]}")
    if not hits:
        print("   (no matches)")
    errs = [l for l in res.stderr.splitlines() if "ERR" in l or "WRN" in l]
    print(f"   nuclei exit={res.returncode}, {len(hits)} matches, {len(errs)} warning/error lines"
          + (f"; first: {errs[0][:160]}" if errs else ""))

    if len(sys.argv) > 2:
        print("-- 3. Kanine service_fingerprint (Kanine's code, read-only copy)")
        with open(HERE / "kanine_fingerprint_run.py", encoding="utf-8") as script:
            res = run([DOCKER, "run", "--rm", "-i", "--network", net, *HARDEN, "--read-only",
                       "-v", f"{sys.argv[2]}:/kanine:ro", "-e", "PYTHONPATH=/kanine",
                       "-e", "PYTHONDONTWRITEBYTECODE=1", "localhost/iav-labtest-kanine:dev",
                       "python", "-", "cache", "metrics"], stdin=script)
        for line in res.stdout.splitlines():
            print("   " + line)
        if res.returncode:
            print(f"   kanine exit={res.returncode}: {res.stderr.strip()[-600:]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
