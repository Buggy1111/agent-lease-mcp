# Third-party notices

Agent Lease MCP is MIT-licensed (see [LICENSE](LICENSE)). The wheel and sdist contain **no
vendored third-party code**: dependencies are installed separately by the package manager, each
under its own license. This list is informational; it records the resolved runtime closure of
the deployed build (runtime `bbb3f95`, audited 2. 12. 2026 from installed package metadata).

| Package | Version | License |
|---|---|---|
| annotated-types | 0.8.0 | MIT |
| authlib | 1.9.1 | BSD-3-Clause |
| certifi | 2026.10.23 | MPL-2.0 (used unmodified, not redistributed) |
| cffi | 2.1.1 | MIT-0 |
| cryptography | 50.0.1 | Apache-2.0 OR BSD-3-Clause |
| dnspython | 2.9.1 | ISC |
| fastmcp / fastmcp-slim | 3.4.10 | Apache-2.0 |
| joserfc | 1.7.7 | BSD-3-Clause |
| markdown-it-py | 4.2.0 | MIT |
| mdurl | 0.1.2 | MIT |
| opentelemetry-api | 1.45.2 | Apache-2.0 |
| platformdirs | 4.11.8 | MIT |
| pycparser | 3.0 | BSD-3-Clause |
| pydantic / pydantic-core / pydantic-settings | 2.13.5 / 2.46.5 / 2.15.0 | MIT |
| pygments | 2.21.0 | BSD-2-Clause |
| pyjwt | 2.15.1 | MIT |
| python-dotenv | 1.2.3 | BSD-3-Clause |
| rich | 15.0.0 | MIT |
| typing-extensions | 4.16.0 | PSF-2.0 |
| typing-inspection | 0.4.4 | MIT |

All are permissive and compatible with distributing Agent Lease under MIT. No GPL/AGPL in the
runtime closure.

## Bundled assets

`src/agent_lease_mcp/assets/` (`ada.webp`, `nox.webp`, `favicon.svg`, `wave.svg`) were created
for this project from the owner's UI mockups (commits 46798df, f5b3319, eed948e). The web UI loads
no external fonts, scripts or styles (strict CSP).

## Development-only tools

Gitleaks, Semgrep, Ruff, pytest, Playwright and Node are used during development/CI as separate
executables and are not part of the distribution.
