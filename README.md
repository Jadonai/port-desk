# Paraibis Port Desk R8

A local desktop and private browser toolkit for managing **explicit SSH loopback development-preview forwards** across Windows and Linux. Free toolkit candidate under Apache-2.0. Ports and applications remain on their original machines; Port Desk uses OpenSSH to forward only the explicitly selected destination to a local loopback port.

## What it does

- Save named SSH endpoints and local-to-remote development port mappings. Turn a single owned tunnel on/off, open a verified local preview URL, edit an inactive mapping, or stop all owned tunnels together.
- Observe local TCP listener ownership, occupied ports, and selected-port connection counts. Warnings about non-loopback listeners/peers are metadata observations, not intrusion alerts or a security verdict.
- Identify the managing machine and optionally inspect one exact saved remote Linux listener for same-user process and working-directory metadata. This is read-only; it does not fetch source or inspect command lines, traffic payloads, environment variables, or credentials.
- Add an **Access guide** (owner-declared environment and application sign-in method) using fixed choices only. It provides non-secret guidance for entering application credentials in the application's own authorized UI. It does not authenticate applications or grant access.
- Provide a private, local-only browser dashboard for headless Windows or Linux, with registry, mapping edit, bulk-off, selected details and optional local refresh.
- Optionally run owner-reviewed pinned local Linux rehearsal recipes (disabled by default), with exact checksum, Git revision and clean checkout checks. Only approved static local recipe files are supported; there is no browser command-line input. Private example recipes are deliberately not included in public source.

## Prerequisites and operation

Python 3, OpenSSH client, and Tkinter with a graphical display for desktop mode. Linux uses `ss` (iproute2); Windows uses its native netstat utility and OpenSSH client. Use your operating system's approved installation mechanism if dependencies are absent. Port Desk does not install or enable an SSH server or change firewall settings.

- Windows desktop: run `Start-Port-Desk.cmd`. The optional Windows EXE builder is `Build-Windows-Executable.cmd`.
- Linux desktop: run `./Start-Port-Desk.sh`. The optional local builder is `./Build-Ubuntu-Executable.sh`.
- Linux/Windows headless browser: run `./Start-Web-Mode.sh` or `Start-Web-Mode.cmd` (or `python3 portdesk_web.py` / `py -3 portdesk_web.py`).

Create a profile for a machine you are authorized to administer, with a pre-established authenticated SSH account and verified host key. Add a remote port and a free local port, label it, and explicitly start it. Merely saving a profile does not connect. The desktop can start a chosen mapping immediately if explicitly selected; browser Add port starts unchecked. Use the viewer's own Port Desk for each application preview.

For example, if an authorized development server listens on loopback port 8080 on a remote SSH host, choose a free local port such as 18080. Turn the mapping ON, then open the local preview. ON means Port Desk verified its owned SSH listener; it does not mean the upstream app is healthy. External listeners remain untouched.

## Private headless dashboard over SSH

On the machine where Port Desk will own its tunnels, run:

```bash
python3 portdesk_web.py --port 8765 --viewer-port 28765
```

This starts the dashboard **only** at loopback 127.0.0.1:8765. Use your existing authenticated local SSH forward from remote port 8765 to free local port 28765 on your viewer. Open http://127.0.0.1:28765/ and privately enter the temporary code shown in the owner terminal. Never place the code in a URL or share it with anyone. On the same machine, run without arguments and open http://127.0.0.1:8765/.

The managing-machine header identifies the server, not the viewer. Profiles are local to that specific machine. The dashboard never proxies your web application; use separate, explicitly approved SSH forwards for the preview ports. Browser sign-out invalidates the memory-only session without stopping tunnels; Ctrl+C stops only that manager's own SSH and explicitly launched rehearsal children. No auto-start, public binding, reverse proxy or cloud route is provided.

## Persistence and compatibility

Default profiles are stored in `%LOCALAPPDATA%/Paraibis/PortDesk/profiles.json` on Windows and `${XDG_CONFIG_HOME:-~/.config}/paraibis/portdesk/profiles.json` on Linux. Version-1 profile files remain compatible. Only one manager owns a profile store at a time. Close the previous manager normally before updating. Back up your profile locally, but do not publish machine identities, user aliases, key paths or saved mappings.

R8 stores only fixed environment and sign-in choices in a separate `profiles.access.json` sidecar keyed by an exact mapping fingerprint. Keys/passwords/tokens and custom access text are not accepted. A changed mapping's guide is reset by R8. Malformed guidance is held instead of overwritten. Older versions ignore the sidecar. Metadata is advisory only; never rely on it to authorize production activity.

## Security boundaries and limitations

- Loopback-only SSH forwards, strict host key checking, OS public-key authentication, no password prompts and no inherited SSH config or arbitrary command injection.
- Only original manager-owned child processes may be stopped. No independent listener or remote application is terminated, adopted or restarted. The optional local Linux rehearsal launcher has its own explicit local recipe allowlist and ownership verification.
- Private browser binds loopback only, checks exact Host and Origin, uses a random process-lifetime temporary code and revocable memory-only token, no cookies, no web storage, no framing or cross-origin access. The browser never serves credentials. Do not publicly expose it or reverse-proxy it.
- No VPN, cloud-managed access, arbitrary browser shell, denial-of-service detector, packet inspection, automatic threat response, AI engine, Telegram Mini App, cloud synchronization or multi-tenant team access is implemented.
- The free toolkit is source code; no precompiled target binaries, production deployment, independent security audit or guarantee that an upstream application is secure.

## Tests

From the repository directory:

```bash
python3 -m unittest discover -v
node --check web/app.js
```

Tests use synthetic fixture interfaces and local HTTP only, never real remote machines, live services, credentials or production data. `qa_browser_r8.py` is an optional Chromium + Playwright local synthetic UI smoke exercise. It does not make real remote SSH connections. This R8 candidate's new native GUI and browser controls still require target-device qualification. See SECURITY.md.

## License

Copyright 2026 Paraibis. Released under the Apache License, Version 2.0. See LICENSE and NOTICE.
