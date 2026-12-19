# Continuity audit - example-agency

Inventory: `/home/sandbox/projects/zarvadon-continuity/fixtures/inventory.example.json`. 9 assets, 7 of them critical (4/5 or higher), 11 dependency edges, 0 controls (0 verified).

> EXAMPLE ONLY. A small studio's platform dependencies, invented to show the shape of a real inventory. Replace every row with your own.

**Weighted readiness: 0/100.**

## Findings

**1. `dns-zone` (Cloudflare) is a single point of failure.** Cloudflare is itself critical (4/5); losing it takes 5 other critical asset(s) with it; no verified off-platform way back in. Losing it affects 7 asset(s): `ads`, `appstore`, `cloud-prod`, `code-host`, `domain-primary`, `mail-primary`, `payments`.

**2. `domain-primary` (Namecheap) is a single point of failure.** Namecheap is itself critical (5/5); losing it takes 4 other critical asset(s) with it; no verified off-platform way back in. Losing it affects 6 asset(s): `ads`, `appstore`, `cloud-prod`, `code-host`, `mail-primary`, `payments`.

**3. `mail-primary` (Google Workspace) is a single point of failure.** Google Workspace is itself critical (5/5); losing it takes 4 other critical asset(s) with it; no verified off-platform way back in. Losing it affects 6 asset(s): `ads`, `appstore`, `cloud-prod`, `code-host`, `domain-primary`, `payments`.

**4. `payments` (Stripe) is a single point of failure.** Stripe is itself critical (5/5); losing it takes 2 other critical asset(s) with it; no verified off-platform way back in. Losing it affects 4 asset(s): `ads`, `appstore`, `cloud-prod`, `code-host`.

**5. `cloud-prod` (AWS) is a single point of failure.** AWS is itself critical (5/5); losing it takes 1 other critical asset(s) with it; no verified off-platform way back in. Losing it affects 1 asset(s): `code-host`.

**Recovery loops: 1.** Two accounts that each hold the way back into the other are one account, not two.

- domain-primary -> mail-primary -> domain-primary

## Readiness by asset

| asset | provider | crit | score | grade | recoverable | survivable | missing |
|-------|----------|------|-------|-------|-------------|------------|---------|
| `cloud-prod` | AWS | 5 | 0/75 | exposed | no | no | offplatform_credential, export_backup, second_provider, documented_drill |
| `domain-primary` | Namecheap | 5 | 0/55 | exposed | no | no | offplatform_credential, second_provider, documented_drill |
| `mail-primary` | Google Workspace | 5 | 0/65 | exposed | no | no | offplatform_credential, secondary_mail_route, documented_drill |
| `payments` | Stripe | 5 | 0/55 | exposed | no | no | offplatform_credential, second_provider, documented_drill |
| `code-host` | GitHub | 4 | 0/75 | exposed | no | no | offplatform_credential, export_backup, second_provider, documented_drill |
| `dns-zone` | Cloudflare | 4 | 0/75 | exposed | no | no | offplatform_credential, export_backup, second_provider, documented_drill |
| `mail-secondary` | Migadu | 4 | 0/65 | exposed | no | no | offplatform_credential, secondary_mail_route, documented_drill |
| `appstore` | Apple Developer Program | 3 | 0/60 | exposed | no | no | offplatform_credential, export_backup, documented_drill |
| `ads` | Meta Ads | 2 | 0/40 | exposed | no | no | offplatform_credential, documented_drill |

## Blast radius, worst first

| asset | assets affected | critical affected | kinds affected |
|-------|-----------------|-------------------|----------------|
| `dns-zone` | 7 | 5 | ads:1, appstore:1, cloud:1, code:1, domain:1, mail:1, payments:1 |
| `domain-primary` | 6 | 4 | ads:1, appstore:1, cloud:1, code:1, mail:1, payments:1 |
| `mail-primary` | 6 | 4 | ads:1, appstore:1, cloud:1, code:1, domain:1, payments:1 |
| `payments` | 4 | 2 | ads:1, appstore:1, cloud:1, code:1 |
| `cloud-prod` | 1 | 1 | code:1 |
| `code-host` | 0 | 0 | - |
| `mail-secondary` | 0 | 0 | - |
| `appstore` | 0 | 0 | - |
| `ads` | 0 | 0 | - |

## What this does not claim

- It does not claim any account is safe. It claims that named controls exist and that specific checks passed on a specific date.
- The drill numbers come from a simulation over the dependency graph in the inventory, not from live accounts. The graph is only as good as the inventory.
- A verified control can be revoked tomorrow: a second mailbox can be closed, a second registrar can lock a name, a card can expire. That is why checks are re-run, not run once.
- Coverage is not correctness. A kit that lists a credential proves the credential is written down, not that it still works.
- Nothing here predicts what a provider's support will do. The plan reduces what you lose; it does not win the argument for you.
