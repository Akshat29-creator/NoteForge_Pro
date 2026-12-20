# Security Policy

NoteForge Pro is designed as a **local-first, offline** multi-user application bound to `127.0.0.1:8080` by default.

## Supported Versions
| Version | Supported |
| --- | --- |
| `1.0.x` (`main`) | Yes |

## Reporting a Vulnerability
Please **do not** open a public GitHub issue for security vulnerabilities.

- Report privately via GitHub **Private Vulnerability Reporting** on this repository (if enabled), or email the maintainer (`TODO`: confirm preferred security contact address in `config/site.yaml`).
- Include reproduction steps, affected endpoint/file, impact, and whether authentication is required.

## Scope & Known Limitations
See [`docs/threat-model.md`](docs/threat-model.md) and [`docs/security.md`](docs/security.md) for the full threat model. Key boundaries to keep in mind:
- **Python code verification sandbox:** restricted subprocess (`tempdir`, timeout, no intentional network), intended **for your own notes only** — it is NOT a hardened multi-tenant VM sandbox.
- **Host compromise:** a local user with root/Docker socket access or `noteforge_owner` PostgreSQL credentials can read host files and bypass application controls.
- **LAN exposure:** off by default (`127.0.0.1:8080`); enabling LAN access requires authentication and HTTPS termination.
