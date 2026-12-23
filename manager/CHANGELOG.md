## 0.2.7

- Move Test badge to Settings. Show the assigned record name and active status for employee and temporary cards, plus the scanned card’s UKG number when available.

## 0.2.6

- Test a physical card at the selected reader and show its live numbered temporary badge assignment and active/inactive status.

- Offer Activate badge for numbered Contractor and Visitor records with no assigned card. Existing cards use Replace badge. Assignment preserves the current access status.

## 0.2.5

- Show live Zebra alarms and job numbers on the print screen. Continue monitoring while a ribbon or card jam is cleared.

## 0.2.4

- Change desk reader from the lock screen on a paired browser. Sign in with an Access Manager badge on the replacement to save it. First-time setup still requires a code.

## 0.2.3

- Include HarfBuzz for Java text rendering and verify all three badge layouts during the image build using synthetic artwork.

## 0.2.2

- Install fontconfig for badge rendering. Check Contractor and Visitor previews on startup when artwork is installed and log the results without badge details.

## 0.2.1

- Include Zebra printing in the add-on build. Employee printing needs only the existing background and printer configuration. The optional temporary badge upload contains only artwork and fonts with their license.

## 0.2.0

- Preview and confirm one Zebra ZC100 Ethernet print after registration, replacement or rehire. Reprint from employee search.
- Add numbered Contractor and Visitor printing and replacement in Settings, preserving existing activation status.
- Enlarge employee names with automatic fitting and position the ID using the CardExchange template.
- Store the licensed printing package and temporary artwork privately in Home Assistant. Printing stays disabled until configured.

## 0.1.6

- Use a static badge background across workstations with the employee name and optional number overlaid as you type.
- Remove the browser-specific badge layout import.

## 0.1.5

- Prefer UKG badge numbers in employee searches and badge dialogs. Mark fallback UniFi IDs as unsuitable for UKG.
- Load employees at startup and refresh in the background every five minutes.
- Update affected search results immediately after WebUI changes. Keep the last complete directory if a refresh fails.

## 0.1.4

- Show a larger badge sign-in prompt and a spinner while waiting for a scan.
- Keep Cancel available throughout polling and discard a simultaneous sign-in on cancellation.

## 0.1.3

- Pair a desk reader from the standalone WebUI using a five-digit code in the add-on log.
- Require an active employee with an assigned badge and direct Access Manager membership for standalone login.
- Reserve the Access Manager role for assignment in UniFi.

## 0.1.2

- Add a standalone HTTPS landing page on port 8443. Employee data and operations remain locked on this port pending staff badge authentication.
- Keep the existing Ingress interface and operator checks separate.

## 0.1.1

- Show a copyable UKG number for four-byte NFC badges during enrollment, replacement and rehire.
- Label the masked UniFi API token and explain permissions in Home Assistant.

## 0.1.0

Initial local app with registration, badge change, termination and rehire.
