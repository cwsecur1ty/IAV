# IAV - IAmVulnerable
Purposefully vulnerable web applications, hosted locally for testing self developed security tools and automations.

> **Status:** Phase 1 (walking skeleton), slice 1B — three labs, TTLs, live status, full linter, per-instance flags. Design docs: [docs/](docs/);
> phases and decisions: [docs/roadmap.md](docs/roadmap.md).

## Run it locally (Windows + Docker Desktop)

Everything binds to `127.0.0.1`. Labs are vulnerable on purpose and run on internal Docker networks with no
internet access.

```powershell
.\iav.ps1 labs build      # build the lab images with your local Docker (nothing is pushed)
.\iav.ps1 up              # build and start the control plane
.\iav.ps1 setup-code      # one-time code for the first-run screen
start http://127.0.0.1:8470
```

`.\iav.ps1 doctor` runs the preflight checks (Windows excluded port ranges, ports already in use, host and VPN
routes overlapping IAV's address ranges) that `up` also runs. `.\iav.ps1 login` then `instances`, `launch <lab>`,
`extend`, `reset` and `stop <id>` drive instances from the terminal.
`.\iav.ps1 status`, `.\iav.ps1 logs api` and `.\iav.ps1 down` do what they say. Settings (ports, address
ranges) can be overridden in a git-ignored `iav.local.env`; see `tools/iav/__main__.py` for the list.
