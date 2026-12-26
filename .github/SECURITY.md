# Security policy

## Reporting a vulnerability

Please report security issues **privately**, not in a public issue with exploit details or secrets. Once the repository is public, use GitHub's **Report a vulnerability** (Security → Advisories → Privately report a vulnerability). If private reporting is unavailable, open a minimal public issue asking the maintainer for a private channel without disclosing details.

Useful reports include the affected version (`Voltpebble.exe --probe`, or `RazerBatteryTray.exe --probe` on pre-2.1.0 installs), Windows version, impact, and reproduction steps. Never attach `keys\oss_access.json`, `keys\update_ed25519.key`, a GitHub token, or unredacted personal log data.

## Scope

In scope: the desktop application and update client in this repository, its local WebView2 panel bridge, installer/release scripts, and signature/verification logic.

Out of scope: vulnerabilities in Razer Synapse, Microsoft Edge WebView2, Windows or third-party dependencies themselves (report them upstream); physical-access attacks; issues requiring a compromised machine or stolen private key.

## Secrets and supply chain

- `keys/` is git-ignored. OSS credentials and the Ed25519 signing private key are never shipped in release archives. Only the **public** verification key is embedded in the updater.
- Update packages are verified with Ed25519-signed manifests and SHA-256 before being applied. A maintainer compromise or leaked signing key is a security incident: revoke/rotate keys, publish an advisory, and stop distributing affected builds.
- Forks MUST replace the update URL and signing key pair; never reuse the maintainer's private key.
- Please avoid pasting tokens into issues, pull requests or chat logs. Revoke any token that may have been exposed.

## Supported versions

Security fixes target the latest published release line. The current source version is **2.1.0** (Voltpebble, formerly RazerBatteryTray); check GitHub Releases or the installed app for the latest published version. Older Tk-only builds and pre-rename installs are historical and only updated through the same signed channel.
