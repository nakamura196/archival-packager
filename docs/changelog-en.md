---
lang: en
home_url: /en.html
image: /assets/ogp/ogp-en.png
title: What's new
description: What changed in each version of Archival Packager.
eyebrow: Archival Packager
alternate: { title: 日本語, url: changelog.html, lang: ja }
footer: "Contact: nakamura.satoru@mail.u-tokyo.ac.jp"
nav:
  - { title: Home, url: en.html }
  - { title: Getting started, url: guide/en.html }
  - { title: Using the window, url: manual/en.html }
  - { title: Full manual, url: usage-en.html }
  - { title: GitHub, url: "https://github.com/nakamura196/archival-packager" }
---

<!--
Add each new version at the top. Keep this in step with changelog.md (Japanese).
Readers use the application: say what changes on screen and in the packages, not in the code.
-->

Get the latest version from the Microsoft Store (Windows) or from the [GitHub releases](https://github.com/nakamura196/archival-packager/releases/latest) (Mac).
See [Getting started](guide/en.html) for how to install it.

## 0.2.0 (2026-12-16)

### Highlights

- **Added "Send to catalogue" (DIP creation and publishing for ArchivesSpace and AtoM).**
  You can build access copies (DIP, JPEG up to 3000 px on the long edge) from an AIP and register them in a catalogue system without modifying the AIP.
  - Use "Dry run (do not register)" to check which record will be linked before writing anything.
  - Use "Withdraw registration" to remove the uploaded images and digital object while keeping the archival description.
  - Passwords and API keys are stored in the OS keychain rather than in plain text files.
- **Added a "Conversion rules" screen and support for Archivematica FPR JSON rules.**
  You can view active conversion rules, open your user rule file (`rules.json` / `rules.toml`), and reload rules without restarting the application.
- **Added organization metadata templates and a Settings screen.**
  In addition to the standard Dublin Core fields, institutions can define reusable local metadata fields (such as original record numbers) and add ad-hoc key-value fields. These are stored in METS (`dmdSec`) and in a SIP CSV file.
- **Strengthened operational workflows and PII scanning.**
  - Partial split provenance links (PREMIS) are now supported when splitting an accession into multiple packages.
  - PII scanning now extracts text from Office documents and email (`.eml`) files.
  - The viewer now shows a bulk PII summary and lets you filter and copy lists of review items (errors and unidentified files).

### Window and layout

- **Added a persistent left navigation rail.**
  Switch in one click between Create, View, Send to catalogue, Conversion rules, Settings, and About.
- **BagIt packaging is now enabled by default in the GUI.**
- The Overview tab now displays dates, scope and content, and local fields, with improved tree readability and navigation between SIP and AIP creation.

## 0.1.11 (2026-11-08)

### Highlights

- **Original WAVE (audio) and GIF (image) files are now checked with JHOVE.**
  Until now, only original TIFF and PDF files were checked.
  An original that fails the check is handled as before: it is kept, a warning is shown, and the result is recorded.

### Security updates

- **The component used to read PDF files (pypdf) has been updated to a version with fixes.**
  A specially crafted PDF could make processing never finish or use too much memory.
- **A component included in the application framework (oauthlib) has also been updated to a version with fixes.**
  The problem does not affect how this application works, but the old version should not stay in the distributed files.

## 0.1.10 (2026-10-29)

### Fixes

- **Long folder names in the "Package contents" tree no longer run over the pane next to it.**
  A name that does not fit is cut short with "…". Hover over it to see the full name.

## 0.1.9 (2026-10-28)

### Highlights

- **TIFF and PDF files are now checked with JHOVE.**
  JHOVE checks that a file is well formed according to its format. It is bundled with the application, together with Java, which makes the application about 50 MB larger.
  - If a preservation copy made by conversion fails the check, that copy is not used and the original is preserved instead.
  - If an original fails the check, it is still kept. A warning is shown and the result is recorded.
  - If JHOVE could not run, this is recorded as "not checked" with a warning, never as "no problems".
- **What happens when a SIP is created is now carried into the AIP.**
  The virus scan, format identification and other steps are recorded as PREMIS events (a standard format for processing records) when the SIP is created.
  When you build the AIP, those events are carried over with their original dates, and you can see them in the AIP viewer.
- **The SIP now has its own METS document** (a standard inventory of the package), `sip-mets.xml`, which is carried into the AIP.
  The AIP's METS structure follows the same layout as Archivematica.
- **The Japanese screen now uses plainer words**, for people who are not preservation specialists.

### On screen

- In "Description of the materials", the required title now comes first and is marked in red.
- The viewer tabs are now called "Items" and "Package contents".
  "Items" shows each original on the same row as its preservation copy.
- "Package contents" shows CSV files as tables and images inline.
- After "Build an AIP from this SIP", the window points you to the left pane.
- Each option now has a short explanation.
- On the English screen, the virus-definition status and the details of the processing records were still in Japanese. They are now translated.

### In the packages

- The processing records now include the versions of ClamAV (virus scan) and Siegfried (format identification).
- `accession.csv` now also shows the path after a file was renamed.
- Item identifiers in `atom-import.csv` are now zero-padded serial numbers (`0001` and so on).

### Requirements and other changes

- The Mac version runs on macOS 12 or later.
- The bundled components (Pillow, pypdf and others) were updated to versions with known problems fixed.
  The build now uses fixed component versions, so every build contains the same ones.
- This site moved to [https://ap.ldas.jp](https://ap.ldas.jp).
  The links in the application's About section point there too.
- The contact address is now nakamura.satoru@mail.u-tokyo.ac.jp.

## 0.1.8 (2026-09-23)

- Added a "Workflow" tab that shows the processing as a diagram, stage by stage.
- Fixed a bug where choosing a destination inside the source folder wrote the SIP into the original folder (this is now refused and shown in red).
- After a SIP is created, a "Build an AIP from this SIP" button appears.
- Choosing a folder that is not a SIP as the AIP input is now shown in red.
- On the English screen, progress, warnings and categories were still in Japanese. They are now translated.
- Published [Getting started](guide/en.html), with videos.

For earlier changes, see the [history on GitHub](https://github.com/nakamura196/archival-packager/commits/main).
