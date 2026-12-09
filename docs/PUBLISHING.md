# GitHub, HACS, and updates

Repository: https://github.com/Dayrusher/ha-heatzone-pilot

## Published content

The repository contains one custom integration under `custom_components/heatzone_pilot`, the MIT license, English documentation, tests, and developer tools. HACS installs only the integration files. The standalone browser test is a separate release download. Internal working notes, personal HA configuration, downloaded dependencies, and credentials are excluded.

`hacs.json` defines the display name, README rendering, and minimum Core version. The manifest supplies documentation, issue tracker, maintainers, and version. Local branding lives in `custom_components/heatzone_pilot/brand`; it does not require inclusion in the central HA brands repository.

Use the project as a HACS custom repository. Default-list inclusion is a separate future step, not an implication of creating this repository.

## Maintainer release procedure

1. Implement and validate the changes.
2. Update version metadata together, for example `python tools/set_version.py 0.3.0b7`. This is a developer tool; users do not need Python.
3. Write English notes at `docs/releases/<version>.md` and update `CHANGELOG.md`. Describe behavior, changes, and actual validation scope.
4. Merge to `main` and verify **Software quality** and **HACS and Hassfest**.
5. Create the matching `v<version>` tag. The release workflow validates that revision again before publishing downloads. Versions containing `a`, `b`, or `rc` are marked as prereleases.

Alternatively use **Actions → Release → Run workflow**. The default creates an unpublished draft. Uncheck **Create an unpublished release draft** for direct publication. Do not overwrite an existing released software version; use a new version for new software. Documentation-only updates may update the default branch and published release descriptions without replacing old versioned binaries or tags.

A tag alone is not a published HACS release. Beta users must enable prereleases.

Future release packages use English source-archive and quick-start names. Existing versioned downloads remain available under their original names for link compatibility. Release text is maintained separately from immutable archived source snapshots.

## User updates

HACS offers published versions. Users read the notes, create an HA backup, install the update, and restart HA. Keep the existing integration entry: zones and settings are in separate HA storage. Storage-format changes require implemented and tested migrations.

HACS installs program files. It does not configure zones, replace the Shelly integration, or perform the user's setup. A successful release does not establish compatibility with every firmware or newer HA version.

## Automated checks

- **Software quality:** domain/device emulation, frontend, browser differential tests, HA adapter contracts, and isolated real-Core startup/restart scenarios. HA checks run against both Core 2026.11.3 and 2026.12.1 with matching frontends.
- **HACS and Hassfest:** upstream HACS validation and HA metadata checks on GitHub.
- **Release:** waits for both workflows, validates repository/version/tag, builds ZIPs and the browser demo, and publishes the release.

Where HACS/Hassfest cannot run locally without Docker, the actual GitHub Actions results are authoritative. Local preflight is not described as an official HACS pass.

## Upstream references

- [Publishing to HACS](https://hacs.dev/docs/publish/start/)
- [Integration requirements](https://hacs.dev/docs/publish/integration/)
- [HACS validation](https://hacs.dev/docs/publish/action/)
- [Local brand files](https://contributors.home-assistant.io/core/integrations/brands/)
