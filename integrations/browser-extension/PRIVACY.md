# VEIL browser extension privacy policy

Saint Nick LLC · VEIL 0.6.0 · December 31, 2026

VEIL encrypts videos locally and plays authorized VEIL videos on supported
websites. The extension has no analytics, advertising, tracking service or
developer-operated collection endpoint. Saint Nick LLC does not sell data
from the extension or use it for advertising. VEIL uses the information
described here only to provide the features you choose.

## On your device

- The file picker gives VEIL the file you select. The source video, access
  file and passwords stay on this device. The extension creates a new random
  viewing key for each video. Your video password protects the separate
  access file. Your vault password protects saved keys. VEIL does not save
  either password. It never uploads a video or automatically copies a key.
- The optional object-only export creates the encrypted .odrb file and
  password-protected access file without rendering a carrier. The separate
  Panel Grid script uses only that encrypted object, its original duration
  and locally installed tools. The extension never launches the script.
  Its fixed visual format marker contains no key, video ID or URL.
- The local vault stores generated and imported keys and saved Watch links
  as authenticated ciphertext in this browser profile. Reveal requires a
  fresh vault password check. A key generated here is visible for up to
  15 seconds. Leaving the popup or locking hides it. Anyone with a copy
  of an offline key can use it independently of the vault or any issuer.
- HTTP and HTTPS website access and scripting let VEIL check visible video
  on permitted top-level pages. It reads the page origin, relevant player
  and media information, visible frames and, where applicable, a library
  item identifier. Detection and frame recovery run locally. The host can
  observe player changes. VEIL keeps no browsing history and sends no
  sampled frames to the issuer or developer.
- A real invitation click or choosing Add to VEIL in the context menu
  starts a local review. The browser supplies selected text for the menu
  command. VEIL accepts a single viewing key and excludes editable fields.
  It does not scan page text or the clipboard for keys. Pending reviews
  expire within two minutes. The extension does not save access or enroll
  a device from the review until you unlock and confirm. A website can
  already see secrets in its own links and text. Use private channels.
- Storage also holds settings, approved sites and any saved library
  associations. Local IndexedDB contains grant and device identifiers,
  issuer and scope, non-exportable device keys and a receipt derived from
  the invitation for duplicate detection. This metadata can reveal viewing
  interests to someone with access to the profile. VEIL does not use
  browser sync. Protect your entire profile.

## When data leaves the device

A website or library still receives its normal requests for the page and
media. Reading a carrier with an offline viewing key needs no VEIL server.
The following optional features communicate with services selected by
you or the owner of the video.

- Trust and save sends a single-use invitation token, public device keys
  and proof to the displayed issuer. Check its address and the approved
  sites with the owner before accepting. A saved grant can automatically
  contact its issuer when the vault is unlocked and a matching video plays
  on an approved site. The issuer receives a device identifier, public
  video identifier and signed authorization proof. An approved library
  pairing can also send the site origin, item identifier and duration.
  The issuer can associate sessions with this device and video.
- Opening a signed Watch link or using approved storage playback requests
  encrypted data from the specified storage service. That service sees
  the object address, any signed path or query and byte ranges. Device and
  encrypted storage requests omit cookies and referrers. Services can
  receive ordinary network details such as your IP address and timing.
  VEIL does not send your passwords, private device keys or offline viewing
  keys to those services.
- A publisher may offer an HTTPS invitation page. Its host receives the
  page request. A URL fragment stays out of that HTTP request, but the
  receiving app, browser, other extensions and page code can read the link.
  Use only a trusted publisher. The extension registers no system handler.

## Your controls and retention

Pause detection in Settings, restrict website access in your browser or
lock your vault to stop private playback. Locking keeps your saved access.
Use Forget key or Forget device to remove an entry locally. Settings and
remaining entries persist until removed or the extension's local data is
cleared. Deleting the local copy does not revoke a device with an issuer
or erase copies, downloads or backups elsewhere. Keep your originals.
Your browser can retain download and navigation history.

Ask the issuer to revoke a grant or address data held by that service.
Revocation stops new sessions and cannot recall an already issued key.
External services and websites have their own privacy and retention rules.

For privacy questions, email contact@saintnickllc.com. Do not send video
files, passwords, keys, invitations or private links in a support request.
