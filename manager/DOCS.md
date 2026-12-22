# UniFi Access Manager

## First connection

1. In the app configuration, verify the CloudKey host and port. Enter your console IP address or hostname without a URL scheme. The default API port is 12445. Leave read_only enabled for setup.
2. Add your Home Assistant user ID to operators. The app shows your ID if you open it before authorization. Use one ID per entry. Every listed operator can perform every workflow, including assigning Administrator when writes are enabled. The sidebar is admin-only.
3. For a self-signed CloudKey certificate, enter its verified SHA-256 certificate fingerprint in certificate_sha256. Colons are optional. Obtain the fingerprint on a trusted network and verify it against your console before entering a token. A blank fingerprint uses normal CA and hostname validation.
4. Enter the UniFi Access token in api_token. Reading uses view:user and view:device. Enable view:credential, edit:user and edit:credential for enrollment and badge retirement. No policy editing or door unlock permissions are used. Restrict access to app options and backups.
5. Save and restart. Open Settings, select a dedicated online reader and save. Optionally put only approved reader IDs in reader_ids. Empty permits adopted UA-G3, UA-G3-Pro and UA-Ultra readers. A browser profile remembers its selection separately for this site.
6. Verify search, inactive filtering and role counts. To enable live badge operations, switch read_only off, save and restart. Use a designated test employee and spare card for initial validation. Verify status and card inventory in UniFi after each test.

## Operation

The employee directory loads into memory at startup. Searches use the last complete copy while it refreshes every five minutes. WebUI changes refresh the affected employee immediately. A failed directory refresh retries after 30 seconds. Access Manager authorization and checks before writes still use live UniFi data.

- Signup waits for a scan and final confirmation before creating an employee. Cancel returns to the draft. No employee is created on timeout or cancellation. A scanned card may remain in UniFi inventory. Existing cards are never forcibly transferred.
- Badge change verifies the new assignment before unassigning and deleting the selected old card. Other cards remain assigned.
- Termination keeps the employee record, deactivates it and removes all listed NFC cards. Check any remaining PINs and other non-card credentials in UniFi before rehiring.
- Settings → Employee Rehire searches deactivated records. Selecting one role replaces all direct group memberships. Direct access policies are left unchanged. The employee must have no remaining NFC cards. Activation follows successful role and card checks.
- The role selector excludes Contractor and Visitor. Corporate (Off Site) is last. Counts include direct group members as returned by UniFi. Search shows at most 30 matches.

## Recovery

UniFi does not offer a single transaction for these workflows. If a request times out, check the employee, roles and badge inventory in UniFi before retrying. A failed signup attempts to deactivate and remove only the newly created record. If a replacement partially succeeds, check both badges immediately. A failed termination cleanup can leave an inactive employee with badges. Resolve those in UniFi before rehiring. Sessions expire after 60 seconds without a scan or 90 seconds awaiting confirmation. Restarting discards pending scans. Controller certificate changes require independent verification before updating the pin.

## Badge preview

Open the app through Home Assistant once to install the original blank CardExchange background PNG. The app checks the exact file fingerprint and stores the artwork in its private data directory. All workstations use the same background. The preview overlays the name and optional employee number as you type. Employee details are never embedded in the stored artwork.

## UKG time clocks

Search and badge selection show the UKG number when available. During background lookups or for unsupported cards, the fallback UniFi ID is labeled “do not use for UKG.” The scan dialog and success message show a copyable badge number calculated from the raw four-byte NFC UID as an unsigned little-endian integer. Verify this format on your clock. The app never sends data to UKG. Unsupported or unavailable UIDs show an unavailable message. The UniFi display ID and alias are never substituted. Credential lookup requires view:credential.

## Standalone HTTPS

Open https://YOUR-HA-IP:8443/ in the workstation browser. No Home Assistant login is required on this workstation.

1. Click **Request Setup Code**. Match the workstation reference to the entry in the Home Assistant add-on log. Treat log access as permission to pair readers. Codes expire after five minutes, allow five attempts, and are limited to one request per minute per source IP.
2. Enter all five digits, including leading zeros. Select an online dedicated reader and pair it within those five minutes. This replaces any previous browser paired with that reader. Restrict reader_ids to dedicated desk readers. The browser remembers pairing for up to a year. Clearing cookies requires pairing again. On a paired browser, choose **Change desk reader** on the lock screen and scan an Access Manager badge on the replacement. Only online, unpaired readers are offered.
3. Click **Sign in** and present an assigned badge within 30 seconds. The employee must be active and directly in the exact UniFi role Access Manager. Manage this role in UniFi. The server rechecks membership and badge ownership on employee requests. Sign out when done. Sessions expire after five minutes.
4. Sign-in uses UniFi NFC enrollment sessions even in read-only mode and requires edit:credential and view:credential. It does not request a card reset or assign a badge. Use existing assigned badges only. Confirm your controller returns the assigned card token before relying on this feature. A new card may remain in inventory.

A self-signed certificate is generated once in the app data directory. Verify its SHA-256 fingerprint against the app log before trusting it. This certificate is separate from the CloudKey certificate. Keep the port on your trusted network. The port can be changed or disabled in the app network settings.

## Zebra ZC100 printing

1. The add-on build downloads Zebra Link-OS PC Card SDK 3.01.263 from Zebra, verifies its SHA-256 digest and compiles the printer integration. The [Zebra license](https://www.zebra.com/gb/en/support-downloads/software/printer-software/card-sdk.html) is included under /app/lib. Employee printing uses the existing background. For Contractor and Visitor designs, open the app through Home Assistant and select badge-artwork.zip once. Configured Ingress operators can use Settings → Temporary badges → Install badge artwork. Private artwork stays in the app data directory.
2. Enter the printer's private IPv4 address in the HA add-on configuration and restart when ready. Leave it blank for preview only. Use a ZC100 on a trusted wired LAN, TCP 9100, CR80 cards and a YMCKO ribbon. Java runs inside HA. No workstation print driver is needed.
3. Sign in, select Print badge after a successful employee workflow, or Reprint badge in Employee Badge Change. Check the 640 × 1006 preview, then confirm one card. The server checks the record again and submits a single front print with color, black and overlay panels. Previews expire after two minutes. If the outcome is unknown, check the printer before retrying. The application does not automatically resend.
4. In Settings → Temporary badges, choose Contractor or Visitor. The corresponding direct UniFi role supplies the list, using numbered last names such as #001. Select a number to print or replace. Replacement requires an existing card and an online reader. Inspect the badge being retired, scan a new one, then confirm. Existing status and role are retained. Printing alone does not register, activate or encode a credential.
5. For the first physical test, confirm card orientation, alignment, ribbon and output with a spare card. Do not put an unassigned card into service.
