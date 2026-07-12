# Security Policy

GhostDoctor is a read-only diagnostic tool. Every health check inspects the
system without modifying it, and only one repair (`termux-setup-storage`)
mutates state — and only after an explicit `Proceed? (y/N)` confirmation.

## Supported Versions

| Version | Supported |
|---------|-----------|
| 0.1.x   | Yes       |
| < 0.1   | No        |

## Reporting a Vulnerability

**Please do not file public issues for security problems.** Send a private
report to **security@ghostdoctor.dev** with:

- A clear description of the vulnerability and its impact.
- Steps to reproduce (or a proof-of-concept).
- The affected version(s).
- Any known mitigations.

We will acknowledge new reports within 72 hours and aim to ship a fix within
30 days for critical issues. You will be credited in the release notes unless
you ask to remain anonymous.

## Scope

- Command injection in any repair action (the project never uses
  `shell=True` and never runs `git config` or `pkg upgrade` automatically).
- Unsafe deserialisation of the config file (the loader rejects non-object
  roots, recovers from corrupt JSON, and writes defaults atomically).
- Information disclosure in logs (the logger records argv but never
  credentials, keys, or user-private paths).