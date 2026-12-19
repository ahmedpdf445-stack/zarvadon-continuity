# Evidence register

One row per control that a check passed. `source` says what the check actually talked to: `live` (public internet or a real account), `test-double` (a local server that speaks the real protocol), or `fixture` (a file in this repository).

| control | check | source | target | result |
|---------|-------|--------|--------|--------|
| `cloud-prod--offplatform_credential` | recovery_kit | fixture | `fixtures/kit.example.json` | pass |
| `code-host--export_backup` | export_integrity | fixture | `raw/code-host-export.zip` | pass |
| `code-host--offplatform_credential` | recovery_kit | fixture | `fixtures/kit.example.json` | pass |
| `domain-primary--offplatform_credential` | recovery_kit | fixture | `fixtures/kit.example.json` | pass |
| `mail-primary--offplatform_credential` | recovery_kit | fixture | `fixtures/kit.example.json` | pass |
| `mail-primary--secondary_mail_route` | mail_delivery | test-double | `local SMTP + IMAP doubles` | pass |
| `payments--offplatform_credential` | recovery_kit | fixture | `fixtures/kit.example.json` | pass |
