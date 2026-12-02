# Third-party notices

Agent Lease MCP is MIT-licensed (see [LICENSE](LICENSE)). The wheel and sdist contain **no
vendored third-party code**: dependencies are installed separately by the package manager, each
under its own license. This list is informational.

**Scope:** the full resolved runtime closure of `agent-lease-mcp` (including extras such as
`fastmcp-slim[client,server]`, `py-key-value-aio[filetree,keyring,memory]` and `pydantic[email]`),
computed on 2. 12. 2026 from installed package metadata of the deployed runtime on CPython 3.13.18,
Linux x86_64: **68 distributions**. Other platforms or Python versions may resolve a different set.
License names are SPDX-normalised from metadata; the generic "BSD License" entries (authlib, httpx,
joserfc, pyperclip) were checked against their bundled license text (BSD-3-Clause).

| Package | Version | License |
|---|---|---|
| aiofile | 3.12.3 | Apache-2.0 |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.15.1 | MIT |
| attrs | 26.1.0 | MIT |
| authlib | 1.9.1 | BSD-3-Clause |
| beartype | 0.22.9 | MIT |
| cachetools | 7.1.8 | MIT |
| caio | 0.12.4 | Apache-2.0 |
| certifi | 2026.10.23 | MPL-2.0 |
| cffi | 2.1.1 | MIT-0 |
| click | 8.5.0 | BSD-3-Clause |
| cryptography | 50.0.1 | Apache-2.0 OR BSD-3-Clause |
| cyclopts | 4.25.2 | Apache-2.0 |
| dnspython | 2.9.1 | ISC |
| docstring-parser | 0.18.0 | MIT |
| email-validator | 2.3.0 | Unlicense |
| exceptiongroup | 1.3.1 | MIT |
| fastmcp | 3.4.10 | Apache-2.0 |
| fastmcp-slim | 3.4.10 | Apache-2.0 |
| griffelib | 2.3.0 | ISC |
| h11 | 0.16.0 | MIT |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpx | 0.28.1 | BSD-3-Clause |
| httpx-sse | 0.4.3 | MIT |
| idna | 3.19 | BSD-3-Clause |
| jaraco-classes | 3.4.0 | MIT |
| jaraco-context | 6.1.2 | MIT |
| jaraco-functools | 4.6.0 | MIT |
| jeepney | 0.9.0 | MIT |
| joserfc | 1.7.7 | BSD-3-Clause |
| jsonref | 1.1.0 | MIT |
| jsonschema | 4.26.0 | MIT |
| jsonschema-path | 0.5.0 | Apache-2.0 |
| jsonschema-specifications | 2025.9.1 | MIT |
| keyring | 25.7.0 | MIT |
| markdown-it-py | 4.2.0 | MIT |
| mcp | 1.30.0 | MIT |
| mdurl | 0.1.2 | MIT |
| more-itertools | 11.1.0 | MIT |
| openapi-pydantic | 0.5.1 | MIT |
| opentelemetry-api | 1.45.2 | Apache-2.0 |
| packaging | 26.3 | Apache-2.0 OR BSD-2-Clause |
| pathable | 0.6.0 | Apache-2.0 |
| platformdirs | 4.11.8 | MIT |
| py-key-value-aio | 0.4.5 | Apache-2.0 |
| pycparser | 3.0 | BSD-3-Clause |
| pydantic | 2.13.5 | MIT |
| pydantic-core | 2.46.5 | MIT |
| pydantic-settings | 2.15.0 | MIT |
| pygments | 2.21.0 | BSD-2-Clause |
| pyjwt | 2.15.1 | MIT |
| pyperclip | 1.11.0 | BSD-3-Clause |
| python-dotenv | 1.2.3 | BSD-3-Clause |
| python-multipart | 0.0.32 | Apache-2.0 |
| pyyaml | 6.0.3 | MIT |
| referencing | 0.37.0 | MIT |
| rich | 15.0.0 | MIT |
| rich-rst | 2.1.0 | MIT |
| rpds-py | 2026.6.3 | MIT |
| secretstorage | 3.5.0 | BSD-3-Clause |
| sse-starlette | 3.4.11 | BSD-3-Clause |
| starlette | 1.6.0 | BSD-3-Clause |
| typing-extensions | 4.16.0 | PSF-2.0 |
| typing-inspection | 0.4.4 | MIT |
| uncalled-for | 0.4.0 | MIT |
| uvicorn | 0.52.4 | BSD-3-Clause |
| watchfiles | 1.2.0 | MIT |
| websockets | 17.1 | BSD-3-Clause |

No GPL/AGPL in the closure. Everything is permissive except **certifi (MPL-2.0)**, a file-level
copyleft license: it is used unmodified as a separate dependency and not redistributed by this project.

## Bundled assets

- `src/agent_lease_mcp/assets/ada.webp`, `nox.webp`: portraits resized from owner-supplied design assets
  (`Agent_Lease_KOMPLET_UI_Design_Assets_README.zip`, see `docs/ui/NEON_UI_PROPOSAL_2026-11-21.md`).
  **Original provenance and redistribution rights remain pending the owner's (Michal's) confirmation.**
- `favicon.svg`, `wave.svg`: files added in commits 46798df / f5b3319 / eed948e; git records their
  addition, not their authorship.
- The web UI loads no external fonts, scripts or styles (strict CSP).

## Development-only tools

Gitleaks, Semgrep, Ruff, pytest, Playwright and Node are used during development/CI as separate
executables and are not part of the distribution.
