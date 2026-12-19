# Exit plan - example-agency

Generated from `/home/sandbox/projects/zarvadon-continuity/fixtures/inventory.example.json` (9 assets, 7 critical). Ordered by what the drill says hurts most first, not by what is easiest.

## Order of work

| # | asset | provider | criticality | blast radius | readiness | steps |
|---|-------|----------|-------------|--------------|-----------|-------|
| 1 | `dns-zone` | Cloudflare | 4 | 7 asset(s) | 0/75 | 4 |
| 2 | `domain-primary` | Namecheap | 5 | 6 asset(s) | 0/55 | 3 |
| 3 | `mail-primary` | Google Workspace | 5 | 6 asset(s) | 0/65 | 3 |
| 4 | `payments` | Stripe | 5 | 4 asset(s) | 0/55 | 3 |
| 5 | `cloud-prod` | AWS | 5 | 1 asset(s) | 0/75 | 4 |
| 6 | `code-host` | GitHub | 4 | 0 asset(s) | 0/75 | 4 |
| 7 | `mail-secondary` | Migadu | 4 | 0 asset(s) | 0/65 | 3 |
| 8 | `appstore` | Apple Developer Program | 3 | 0 asset(s) | 0/60 | 3 |
| 9 | `ads` | Meta Ads | 2 | 0 asset(s) | 0/40 | 2 |

## dns-zone - Cloudflare

**Kind.** cloud, criticality 4/5.

**Why it matters.** Losing this takes 7 other asset(s) with it: `ads`, `appstore`, `cloud-prod`, `code-host`, `domain-primary`, `mail-primary`, `payments`.

**Readiness.** 0/75 - exposed. Recoverable: no. Survivable: no.

**Note.** authoritative DNS for domain-primary

### 1. Hold the credential outside the provider (30 pts, ~15 min, not verified)

Put the username, password, TOTP secret and any recovery codes for Cloudflare into a store that is reachable without that provider and without your primary mailbox: an offline password database, plus one printed copy kept off-site. If the only copy of the password lives in the browser profile signed into that same account, this control does not exist yet.

**Verify.** `zarvadon-continuity verify kit --kit kit.json --asset dns-zone  # must list dns-zone under "covered"`

**Rollback.** If the store leaks, rotate the password at Cloudflare first, then re-run the kit check so the evidence matches the new secret.

**What this does not fix.** A provider that has already decided you are not you. Credentials prove identity only while the provider still accepts them; that is why this is one control of five and not the whole plan.

### 2. Take an export that opens (20 pts, ~30 min, not verified)

Export everything Cloudflare holds that you could not recreate, write it to a medium outside the provider, and open one file from the archive. A backup job that reports success into a zero-byte file is the most common form of no backup.

**Verify.** `zarvadon-continuity verify export --archive dns-zone-export.zip  # must report members > 0, age under 30 days, and a digest`

**Rollback.** Keep the previous archive until the new one passes the check.

**What this does not fix.** What the provider never let you export: history, comments, and anything the export format quietly omits.

### 3. Keep the function alive without the account (15 pts, ~120 min, not verified)

Build a path that does not pass through Cloudflare: for a domain, a second domain name at a second registrar serving the same content, with the registry lock on and the auth code in the offline kit; for hosting, a deployable copy in a second registry plus infrastructure defined in a repository; for payments, a second processor account opened before it is needed, carrying at least one recurring charge.

**Verify.** `zarvadon-continuity verify dns-failover --domain <your-domain> --ns <ns-ip>  # the candidate nameserver must answer with the zone's SOA and the AA bit set`

**Rollback.** Keep the second path passive until an incident: two live providers billing you monthly is its own failure mode.

**What this does not fix.** A registrar can still hold your name. Nothing removes that except not depending on the name; the second domain is the actual exit, and it is the step people skip.

### 4. Write the procedure and run it once (10 pts, ~120 min, not verified)

Write down the recovery procedure for Cloudflare: the exact URL, the exact support path, the account identifiers, and what to say. Then run it once with the account owner unavailable, and record every step that failed. An untested procedure is a paragraph, not a control.

**Verify.** `No automated check exists for this one, by design: it stays unverified in the score until a human drill log exists.`

**Rollback.** Not applicable.

**What this does not fix.** The outcome of a real dispute. A drill proves your own steps work; it does not prove the provider will answer.

## domain-primary - Namecheap

**Kind.** domain, criticality 5/5.

**Why it matters.** Losing this takes 6 other asset(s) with it: `ads`, `appstore`, `cloud-prod`, `code-host`, `mail-primary`, `payments`.

**Readiness.** 0/55 - exposed. Recoverable: no. Survivable: no.

**Note.** the product domain; the registrant contact is mail-primary

### 1. Hold the credential outside the provider (30 pts, ~15 min, not verified)

Put the username, password, TOTP secret and any recovery codes for Namecheap into a store that is reachable without that provider and without your primary mailbox: an offline password database, plus one printed copy kept off-site. If the only copy of the password lives in the browser profile signed into that same account, this control does not exist yet.

**Verify.** `zarvadon-continuity verify kit --kit kit.json --asset domain-primary  # must list domain-primary under "covered"`

**Rollback.** If the store leaks, rotate the password at Namecheap first, then re-run the kit check so the evidence matches the new secret.

**What this does not fix.** A provider that has already decided you are not you. Credentials prove identity only while the provider still accepts them; that is why this is one control of five and not the whole plan.

### 2. Keep the function alive without the account (15 pts, ~120 min, not verified)

Build a path that does not pass through Namecheap: for a domain, a second domain name at a second registrar serving the same content, with the registry lock on and the auth code in the offline kit; for hosting, a deployable copy in a second registry plus infrastructure defined in a repository; for payments, a second processor account opened before it is needed, carrying at least one recurring charge.

**Verify.** `zarvadon-continuity verify dns-failover --domain <your-domain> --ns <ns-ip>  # the candidate nameserver must answer with the zone's SOA and the AA bit set`

**Rollback.** Keep the second path passive until an incident: two live providers billing you monthly is its own failure mode.

**What this does not fix.** A registrar can still hold your name. Nothing removes that except not depending on the name; the second domain is the actual exit, and it is the step people skip.

### 3. Write the procedure and run it once (10 pts, ~120 min, not verified)

Write down the recovery procedure for Namecheap: the exact URL, the exact support path, the account identifiers, and what to say. Then run it once with the account owner unavailable, and record every step that failed. An untested procedure is a paragraph, not a control.

**Verify.** `No automated check exists for this one, by design: it stays unverified in the score until a human drill log exists.`

**Rollback.** Not applicable.

**What this does not fix.** The outcome of a real dispute. A drill proves your own steps work; it does not prove the provider will answer.

## mail-primary - Google Workspace

**Kind.** mail, criticality 5/5.

**Why it matters.** Losing this takes 6 other asset(s) with it: `ads`, `appstore`, `cloud-prod`, `code-host`, `domain-primary`, `payments`.

**Readiness.** 0/65 - exposed. Recoverable: no. Survivable: no.

**Note.** billing mail; every password reset lands here

### 1. Hold the credential outside the provider (30 pts, ~15 min, not verified)

Put the username, password, TOTP secret and any recovery codes for Google Workspace into a store that is reachable without that provider and without your primary mailbox: an offline password database, plus one printed copy kept off-site. If the only copy of the password lives in the browser profile signed into that same account, this control does not exist yet.

**Verify.** `zarvadon-continuity verify kit --kit kit.json --asset mail-primary  # must list mail-primary under "covered"`

**Rollback.** If the store leaks, rotate the password at Google Workspace first, then re-run the kit check so the evidence matches the new secret.

**What this does not fix.** A provider that has already decided you are not you. Credentials prove identity only while the provider still accepts them; that is why this is one control of five and not the whole plan.

### 2. Prove a second mailbox receives mail (25 pts, ~45 min, not verified)

Create a mailbox on a second mail host, on a domain registered at a second registrar, with DNS at a second provider. Add that address as the recovery address on every account in this inventory. Then send a message to it and confirm it lands: a recovery address that has never received a message is a guess, not a route.

**Verify.** `zarvadon-continuity verify mail --route route.json --from you@primary --to recovery@secondary  # must print "stage": "delivered"`

**Rollback.** If the second host starts bouncing, keep the address but move the mailbox; the value is the address being outside the first provider, not the host you chose.

**What this does not fix.** A provider that silently ignores your recovery address, which some do for accounts under review. Only a drill where you actually recover an account tests that.

### 3. Write the procedure and run it once (10 pts, ~120 min, not verified)

Write down the recovery procedure for Google Workspace: the exact URL, the exact support path, the account identifiers, and what to say. Then run it once with the account owner unavailable, and record every step that failed. An untested procedure is a paragraph, not a control.

**Verify.** `No automated check exists for this one, by design: it stays unverified in the score until a human drill log exists.`

**Rollback.** Not applicable.

**What this does not fix.** The outcome of a real dispute. A drill proves your own steps work; it does not prove the provider will answer.

## payments - Stripe

**Kind.** payments, criticality 5/5.

**Why it matters.** Losing this takes 4 other asset(s) with it: `ads`, `appstore`, `cloud-prod`, `code-host`.

**Readiness.** 0/55 - exposed. Recoverable: no. Survivable: no.

**Note.** all revenue

### 1. Hold the credential outside the provider (30 pts, ~15 min, not verified)

Put the username, password, TOTP secret and any recovery codes for Stripe into a store that is reachable without that provider and without your primary mailbox: an offline password database, plus one printed copy kept off-site. If the only copy of the password lives in the browser profile signed into that same account, this control does not exist yet.

**Verify.** `zarvadon-continuity verify kit --kit kit.json --asset payments  # must list payments under "covered"`

**Rollback.** If the store leaks, rotate the password at Stripe first, then re-run the kit check so the evidence matches the new secret.

**What this does not fix.** A provider that has already decided you are not you. Credentials prove identity only while the provider still accepts them; that is why this is one control of five and not the whole plan.

### 2. Keep the function alive without the account (15 pts, ~120 min, not verified)

Build a path that does not pass through Stripe: for a domain, a second domain name at a second registrar serving the same content, with the registry lock on and the auth code in the offline kit; for hosting, a deployable copy in a second registry plus infrastructure defined in a repository; for payments, a second processor account opened before it is needed, carrying at least one recurring charge.

**Verify.** `zarvadon-continuity verify dns-failover --domain <your-domain> --ns <ns-ip>  # the candidate nameserver must answer with the zone's SOA and the AA bit set`

**Rollback.** Keep the second path passive until an incident: two live providers billing you monthly is its own failure mode.

**What this does not fix.** A registrar can still hold your name. Nothing removes that except not depending on the name; the second domain is the actual exit, and it is the step people skip.

### 3. Write the procedure and run it once (10 pts, ~120 min, not verified)

Write down the recovery procedure for Stripe: the exact URL, the exact support path, the account identifiers, and what to say. Then run it once with the account owner unavailable, and record every step that failed. An untested procedure is a paragraph, not a control.

**Verify.** `No automated check exists for this one, by design: it stays unverified in the score until a human drill log exists.`

**Rollback.** Not applicable.

**What this does not fix.** The outcome of a real dispute. A drill proves your own steps work; it does not prove the provider will answer.

## cloud-prod - AWS

**Kind.** cloud, criticality 5/5.

**Why it matters.** Losing this takes 1 other asset(s) with it: `code-host`.

**Readiness.** 0/75 - exposed. Recoverable: no. Survivable: no.

**Note.** application hosting

### 1. Hold the credential outside the provider (30 pts, ~15 min, not verified)

Put the username, password, TOTP secret and any recovery codes for AWS into a store that is reachable without that provider and without your primary mailbox: an offline password database, plus one printed copy kept off-site. If the only copy of the password lives in the browser profile signed into that same account, this control does not exist yet.

**Verify.** `zarvadon-continuity verify kit --kit kit.json --asset cloud-prod  # must list cloud-prod under "covered"`

**Rollback.** If the store leaks, rotate the password at AWS first, then re-run the kit check so the evidence matches the new secret.

**What this does not fix.** A provider that has already decided you are not you. Credentials prove identity only while the provider still accepts them; that is why this is one control of five and not the whole plan.

### 2. Take an export that opens (20 pts, ~30 min, not verified)

Export everything AWS holds that you could not recreate, write it to a medium outside the provider, and open one file from the archive. A backup job that reports success into a zero-byte file is the most common form of no backup.

**Verify.** `zarvadon-continuity verify export --archive cloud-prod-export.zip  # must report members > 0, age under 30 days, and a digest`

**Rollback.** Keep the previous archive until the new one passes the check.

**What this does not fix.** What the provider never let you export: history, comments, and anything the export format quietly omits.

### 3. Keep the function alive without the account (15 pts, ~120 min, not verified)

Build a path that does not pass through AWS: for a domain, a second domain name at a second registrar serving the same content, with the registry lock on and the auth code in the offline kit; for hosting, a deployable copy in a second registry plus infrastructure defined in a repository; for payments, a second processor account opened before it is needed, carrying at least one recurring charge.

**Verify.** `zarvadon-continuity verify dns-failover --domain <your-domain> --ns <ns-ip>  # the candidate nameserver must answer with the zone's SOA and the AA bit set`

**Rollback.** Keep the second path passive until an incident: two live providers billing you monthly is its own failure mode.

**What this does not fix.** A registrar can still hold your name. Nothing removes that except not depending on the name; the second domain is the actual exit, and it is the step people skip.

### 4. Write the procedure and run it once (10 pts, ~120 min, not verified)

Write down the recovery procedure for AWS: the exact URL, the exact support path, the account identifiers, and what to say. Then run it once with the account owner unavailable, and record every step that failed. An untested procedure is a paragraph, not a control.

**Verify.** `No automated check exists for this one, by design: it stays unverified in the score until a human drill log exists.`

**Rollback.** Not applicable.

**What this does not fix.** The outcome of a real dispute. A drill proves your own steps work; it does not prove the provider will answer.

## code-host - GitHub

**Kind.** code, criticality 4/5.

**Why it matters.** Nothing else depends on it; the loss is contained.

**Readiness.** 0/75 - exposed. Recoverable: no. Survivable: no.

**Note.** source, CI, release artefacts

### 1. Hold the credential outside the provider (30 pts, ~15 min, not verified)

Put the username, password, TOTP secret and any recovery codes for GitHub into a store that is reachable without that provider and without your primary mailbox: an offline password database, plus one printed copy kept off-site. If the only copy of the password lives in the browser profile signed into that same account, this control does not exist yet.

**Verify.** `zarvadon-continuity verify kit --kit kit.json --asset code-host  # must list code-host under "covered"`

**Rollback.** If the store leaks, rotate the password at GitHub first, then re-run the kit check so the evidence matches the new secret.

**What this does not fix.** A provider that has already decided you are not you. Credentials prove identity only while the provider still accepts them; that is why this is one control of five and not the whole plan.

### 2. Take an export that opens (20 pts, ~30 min, not verified)

Export everything GitHub holds that you could not recreate, write it to a medium outside the provider, and open one file from the archive. A backup job that reports success into a zero-byte file is the most common form of no backup.

**Verify.** `zarvadon-continuity verify export --archive code-host-export.zip  # must report members > 0, age under 30 days, and a digest`

**Rollback.** Keep the previous archive until the new one passes the check.

**What this does not fix.** What the provider never let you export: history, comments, and anything the export format quietly omits.

### 3. Keep the function alive without the account (15 pts, ~120 min, not verified)

Build a path that does not pass through GitHub: for a domain, a second domain name at a second registrar serving the same content, with the registry lock on and the auth code in the offline kit; for hosting, a deployable copy in a second registry plus infrastructure defined in a repository; for payments, a second processor account opened before it is needed, carrying at least one recurring charge.

**Verify.** `zarvadon-continuity verify dns-failover --domain <your-domain> --ns <ns-ip>  # the candidate nameserver must answer with the zone's SOA and the AA bit set`

**Rollback.** Keep the second path passive until an incident: two live providers billing you monthly is its own failure mode.

**What this does not fix.** A registrar can still hold your name. Nothing removes that except not depending on the name; the second domain is the actual exit, and it is the step people skip.

### 4. Write the procedure and run it once (10 pts, ~120 min, not verified)

Write down the recovery procedure for GitHub: the exact URL, the exact support path, the account identifiers, and what to say. Then run it once with the account owner unavailable, and record every step that failed. An untested procedure is a paragraph, not a control.

**Verify.** `No automated check exists for this one, by design: it stays unverified in the score until a human drill log exists.`

**Rollback.** Not applicable.

**What this does not fix.** The outcome of a real dispute. A drill proves your own steps work; it does not prove the provider will answer.

## mail-secondary - Migadu

**Kind.** mail, criticality 4/5.

**Why it matters.** Nothing else depends on it; the loss is contained.

**Readiness.** 0/65 - exposed. Recoverable: no. Survivable: no.

**Note.** a second mailbox exists on a domain at a second registrar, but it is not wired as a recovery route anywhere

### 1. Hold the credential outside the provider (30 pts, ~15 min, not verified)

Put the username, password, TOTP secret and any recovery codes for Migadu into a store that is reachable without that provider and without your primary mailbox: an offline password database, plus one printed copy kept off-site. If the only copy of the password lives in the browser profile signed into that same account, this control does not exist yet.

**Verify.** `zarvadon-continuity verify kit --kit kit.json --asset mail-secondary  # must list mail-secondary under "covered"`

**Rollback.** If the store leaks, rotate the password at Migadu first, then re-run the kit check so the evidence matches the new secret.

**What this does not fix.** A provider that has already decided you are not you. Credentials prove identity only while the provider still accepts them; that is why this is one control of five and not the whole plan.

### 2. Prove a second mailbox receives mail (25 pts, ~45 min, not verified)

Create a mailbox on a second mail host, on a domain registered at a second registrar, with DNS at a second provider. Add that address as the recovery address on every account in this inventory. Then send a message to it and confirm it lands: a recovery address that has never received a message is a guess, not a route.

**Verify.** `zarvadon-continuity verify mail --route route.json --from you@primary --to recovery@secondary  # must print "stage": "delivered"`

**Rollback.** If the second host starts bouncing, keep the address but move the mailbox; the value is the address being outside the first provider, not the host you chose.

**What this does not fix.** A provider that silently ignores your recovery address, which some do for accounts under review. Only a drill where you actually recover an account tests that.

### 3. Write the procedure and run it once (10 pts, ~120 min, not verified)

Write down the recovery procedure for Migadu: the exact URL, the exact support path, the account identifiers, and what to say. Then run it once with the account owner unavailable, and record every step that failed. An untested procedure is a paragraph, not a control.

**Verify.** `No automated check exists for this one, by design: it stays unverified in the score until a human drill log exists.`

**Rollback.** Not applicable.

**What this does not fix.** The outcome of a real dispute. A drill proves your own steps work; it does not prove the provider will answer.

## appstore - Apple Developer Program

**Kind.** appstore, criticality 3/5.

**Why it matters.** Nothing else depends on it; the loss is contained.

**Readiness.** 0/60 - exposed. Recoverable: no. Survivable: no.

**Note.** mobile app distribution

### 1. Hold the credential outside the provider (30 pts, ~15 min, not verified)

Put the username, password, TOTP secret and any recovery codes for Apple Developer Program into a store that is reachable without that provider and without your primary mailbox: an offline password database, plus one printed copy kept off-site. If the only copy of the password lives in the browser profile signed into that same account, this control does not exist yet.

**Verify.** `zarvadon-continuity verify kit --kit kit.json --asset appstore  # must list appstore under "covered"`

**Rollback.** If the store leaks, rotate the password at Apple Developer Program first, then re-run the kit check so the evidence matches the new secret.

**What this does not fix.** A provider that has already decided you are not you. Credentials prove identity only while the provider still accepts them; that is why this is one control of five and not the whole plan.

### 2. Take an export that opens (20 pts, ~30 min, not verified)

Export everything Apple Developer Program holds that you could not recreate, write it to a medium outside the provider, and open one file from the archive. A backup job that reports success into a zero-byte file is the most common form of no backup.

**Verify.** `zarvadon-continuity verify export --archive appstore-export.zip  # must report members > 0, age under 30 days, and a digest`

**Rollback.** Keep the previous archive until the new one passes the check.

**What this does not fix.** What the provider never let you export: history, comments, and anything the export format quietly omits.

### 3. Write the procedure and run it once (10 pts, ~120 min, not verified)

Write down the recovery procedure for Apple Developer Program: the exact URL, the exact support path, the account identifiers, and what to say. Then run it once with the account owner unavailable, and record every step that failed. An untested procedure is a paragraph, not a control.

**Verify.** `No automated check exists for this one, by design: it stays unverified in the score until a human drill log exists.`

**Rollback.** Not applicable.

**What this does not fix.** The outcome of a real dispute. A drill proves your own steps work; it does not prove the provider will answer.

## ads - Meta Ads

**Kind.** ads, criticality 2/5.

**Why it matters.** Nothing else depends on it; the loss is contained.

**Readiness.** 0/40 - exposed. Recoverable: no. Survivable: no.

**Note.** paid acquisition

### 1. Hold the credential outside the provider (30 pts, ~15 min, not verified)

Put the username, password, TOTP secret and any recovery codes for Meta Ads into a store that is reachable without that provider and without your primary mailbox: an offline password database, plus one printed copy kept off-site. If the only copy of the password lives in the browser profile signed into that same account, this control does not exist yet.

**Verify.** `zarvadon-continuity verify kit --kit kit.json --asset ads  # must list ads under "covered"`

**Rollback.** If the store leaks, rotate the password at Meta Ads first, then re-run the kit check so the evidence matches the new secret.

**What this does not fix.** A provider that has already decided you are not you. Credentials prove identity only while the provider still accepts them; that is why this is one control of five and not the whole plan.

### 2. Write the procedure and run it once (10 pts, ~120 min, not verified)

Write down the recovery procedure for Meta Ads: the exact URL, the exact support path, the account identifiers, and what to say. Then run it once with the account owner unavailable, and record every step that failed. An untested procedure is a paragraph, not a control.

**Verify.** `No automated check exists for this one, by design: it stays unverified in the score until a human drill log exists.`

**Rollback.** Not applicable.

**What this does not fix.** The outcome of a real dispute. A drill proves your own steps work; it does not prove the provider will answer.
