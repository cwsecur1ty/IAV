# IAV - IAmVulnerable
Purposefully vulnerable web applications, hosted locally for testing self developed security tools and automations.

> **Status:** Phase 1 (walking skeleton) is done: three labs, CI with solvers, isolation and deny tests, and secret
> scanning. Phase 2 (benchmark mode) is planned. Design docs: [docs/](docs/);
> phases and decisions: [docs/roadmap.md](docs/roadmap.md).

## Run it locally (Windows + Docker Desktop)

Everything binds to `127.0.0.1`. Labs are vulnerable on purpose and run on internal Docker networks with no
internet access and no address on the host. IAV needs Docker Engine 28 or later (any current Docker Desktop);
`up` and `doctor` check it.

```powershell
.\iav.ps1 labs build      # build the lab images with your local Docker (nothing is pushed)
.\iav.ps1 up              # build and start the control plane
.\iav.ps1 setup-code      # one-time code for the first-run screen
start http://127.0.0.1:8470
```

`.\iav.ps1 doctor` runs the preflight checks (Windows excluded port ranges, ports already in use, host and VPN
routes overlapping IAV's address ranges) that `up` also runs. `.\iav.ps1 login` then `instances`, `launch <lab>`,
`extend`, `reset` and `stop <id>` drive instances from the terminal; `.\iav.ps1 lab test` runs every lab's
solver against its vulnerable and patched variants.
`.\iav.ps1 status`, `.\iav.ps1 logs api` and `.\iav.ps1 down` do what they say. Settings (ports, address
ranges) can be overridden in a git-ignored `iav.local.env`; see `tools/iav/__main__.py` for the list.
Lab pages open at `http://<instance>-<service>.iav.localhost` on port 80. If something else uses port 80, or
Docker runs rootless on Linux, put `IAV_LABS_HTTP_PORT=8080` (any free port) in `iav.local.env`: lab URLs in
the UI and the CLI then end in `:8080`.

## Contributing

Install the pre-commit hook once per clone — it runs gitleaks (pinned image) on what you stage and refuses
secrets, Windows user-profile paths and private-LAN addresses outside IAV's ranges:

```powershell
git config core.hooksPath tools/git-hooks
```

CI (`.github/workflows/ci.yml`) runs the same scan on the full history, then ruff, pytest and `tsc`, then
builds every image, runs `iav lab test` and the integration tests in `tests/integration/`.

To run the integration tests locally the same way, on a throwaway data volume and a throwaway account (your
stack is stopped for the run and started again afterwards; your data and saved token aren't touched), install
`tests/integration/requirements.txt` into a virtual environment and run, with its Python:

```powershell
python tools/ci/integration_local.py                  # every integration test
python tools/ci/integration_local.py test_bench.py    # only the benchmark end-to-end test
python tools/ci/integration_local.py --lab-test       # iav lab test first, as CI does
```

On Windows the lock file lacks pytest's `colorama` (it was compiled on Linux): `pip install colorama==0.4.6`
first. The browser tests need `IAV_BROWSER_CHANNEL=chrome` unless Playwright's own Chromium is installed.

