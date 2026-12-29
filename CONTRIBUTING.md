# Maintaining WhatsApp Unread Reminders

The only installable directory is `custom_components/whatsapp_reminders`. Keep the domain unchanged so existing configuration entries and pending reminders survive updates.

## Checks

Run `python tests/check_package.py` from the repository root. Pull requests and pushes to main also run the HACS validator.

The Docker smoke test uses synthetic messages and a throwaway Home Assistant configuration. Run it with `bash tests/smoke.sh` on a Docker host with Bash. The test creates an isolated network with no published ports and does not use a linked WhatsApp account.

## Release

1. Update `version` in `custom_components/whatsapp_reminders/manifest.json` and commit the tested change to main.
2. Run `python tests/check_package.py 1.2.2`, replacing the example with the new version.
3. Tag that commit with the exact version, without a leading v. For example, run `git tag 1.2.2` and `git push origin 1.2.2`.
4. Confirm the Publish release workflow created a GitHub release. HACS uses the tagged component directory directly. No separate ZIP asset is required.
