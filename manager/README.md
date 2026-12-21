# UniFi Access Manager

## First connection

1. In the app configuration, verify the CloudKey host and port. Enter your console IP address or hostname without a URL scheme. The default API port is 12445. Leave read_only enabled for setup.
2. Add your Home Assistant user ID to operators. The app shows your ID if you open it before authorization. Use one ID per entry. Every listed operator can perform every workflow, including assigning Administrator when writes are enabled. The sidebar is admin-only.
3. For a self-signed CloudKey certificate, enter its verified SHA-256 certificate fingerprint in certificate_sha256. Colons are optional. Obtain the fingerprint on a trusted network and verify it against your console before entering a token. A blank fingerprint uses normal CA and hostname validation.
4. Enter the UniFi Access token in api_token. Reading uses view:user and view:device. Enable view:credential, edit:user and edit:credential for enrollment and badge retirement. No policy editing or door unlock permissions are used. Restrict access to app options and backups.
5. Save and restart. Open Settings, select a dedicated online reader and save. Optionally put only approved reader IDs in reader_ids. Empty permits adopted UA-G3, UA-G3-Pro and UA-Ultra readers. A browser profile remembers its selection separately for this site.
6. Verify search, inactive filtering and role counts. To enable live badge operations, switch read_only off, save and restart. Use a designated test employee and spare card for initial validation. Verify status and card inventory in UniFi after each test.

## Operation

- Signup waits for a scan and final confirmation before creating an employee. Cancel returns to the draft. No employee is created on timeout or cancellation. A scanned card may remain in UniFi inventory. Existing cards are never forcibly transferred.
- Badge change verifies the new assignment before unassigning and deleting the selected old card. Other cards remain assigned.
- Termination keeps the employee record, deactivates it and removes all listed NFC cards. Check any remaining PINs and other non-card credentials in UniFi before rehiring.
- Settings → Employee Rehire searches deactivated records. Selecting one role replaces all direct group memberships. Direct access policies are left unchanged. The employee must have no remaining NFC cards. Activation follows successful role and card checks.
- The role selector excludes Contractor and Visitor. Corporate (Off Site) is last. Counts include direct group members as returned by UniFi. Search shows at most 30 matches.

## Recovery

UniFi does not offer a single transaction for these workflows. If a request times out, check the employee, roles and badge inventory in UniFi before retrying. A failed signup attempts to deactivate and remove only the newly created record. If a replacement partially succeeds, check both badges immediately. A failed termination cleanup can leave an inactive employee with badges. Resolve those in UniFi before rehiring. Sessions expire after 60 seconds without a scan or 90 seconds awaiting confirmation. Restarting discards pending scans. Controller certificate changes require independent verification before updating the pin.

## Badge preview

Settings → Badge layout accepts a JSON file under 600 KB containing a "logo" PNG data URL and "lines", an array of up to six short strings. The preview uses a portrait badge with a centered name and optional number. The file stays in the current browser. No card printing or uploading is involved.

## UKG time clocks

The scan dialog and success message show a copyable badge number calculated from the raw four-byte NFC UID as an unsigned little-endian integer. Verify this format on your clock. The app never sends data to UKG. Unsupported or unavailable UIDs show an unavailable message. The UniFi display ID and alias are never substituted. Credential lookup requires view:credential.

## Standalone HTTPS

Open https://YOUR-HA-IP:8443/ directly on the local network. No Home Assistant account is needed to load the standalone page. This release keeps the page locked while badge authentication is in development. No employee, reader or API data is served on this port. The existing Ingress interface is unchanged.

A self-signed certificate is generated once in the app data directory. Verify its SHA-256 fingerprint against the app log before trusting it. This certificate is separate from the CloudKey certificate. Keep the port on your trusted network. The port can be changed or disabled in the app network settings.
