![UniFi Access Manager](manager/logo.png)

# UniFi Access Manager

Home Assistant app for employee onboarding, NFC badge replacement, termination and rehire using the local UniFi Access developer API. The app uses existing roles and never edits access policies.

[![Add this repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fhubertpi%2Funifi-access-manager)

## Install from Home Assistant

1. In Settings → Apps → App store, open the menu and choose Repositories.
2. Add `https://github.com/hubertpi/unifi-access-manager`. Refresh the store.
3. Open UniFi Access Manager and select Install. Home Assistant builds the image locally on amd64 or aarch64.
4. Follow the [configuration guide](manager/DOCS.md). The first launch is read-only. Ingress uses authorized Home Assistant IDs. Standalone HTTPS uses workstation pairing and an Access Manager badge.

## Development

Run `python3 -B -m unittest discover -s tests` and `node --check manager/app.js` from this directory. Tests use fictional records. Set the release version in manager/config.yaml and add the corresponding entry in [the changelog](manager/CHANGELOG.md). The WebUI and startup log read the manifest version.
