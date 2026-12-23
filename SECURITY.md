# Security boundaries

Port Desk is a local, owner-operated preview forwarding tool, not an internet-facing service. Keep the dashboard bound to loopback, use verified SSH host keys and authenticated accounts, and never publish a dashboard code, SSH profile store, private key path, or application credentials. Application sign-in remains independent from SSH forwarding.

Treat listener ownership, connection counts, and warning labels as incomplete observations. Do not infer an intrusion or the absence of an intrusion from this tool. Never disable independent listeners or modify remote services to troubleshoot Port Desk.

Report vulnerabilities privately to the project maintainers through the repository's private reporting facilities if enabled. Avoid publishing credentials or private endpoints in issues. No independent security audit or production hardening certification is claimed.
