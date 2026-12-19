# Lockout drill

**This is a simulation over the dependency graph, not a live test.** Each scenario revokes one asset and propagates the consequences through the edges. The numbers below are counts produced by `zarvadon-continuity drill`; anyone can re-run them.

7 scenarios, one per critical asset.

| phase | collateral critical assets unrecoverable (sum) | scenarios with zero collateral loss | mean steps | verified controls by evidence source |
|-------|------------------------------------|-----------------------------------|------------|--------------------------------------|
| before | 16 | 2/7 | 4.4 | none |
| plan_only | 16 | 2/7 | 4.4 | none |
| after | 2 | 5/7 | 3.4 | fixture:6, test-double:1 |

## Per scenario

| scenario | before | plan only | after |
|----------|--------|-----------|-------|
| `lock-cloud-prod` | 1 | 1 | 0 |
| `lock-code-host` | 0 | 0 | 0 |
| `lock-dns-zone` | 5 | 5 | 1 |
| `lock-domain-primary` | 4 | 4 | 0 |
| `lock-mail-primary` | 4 | 4 | 0 |
| `lock-mail-secondary` | 0 | 0 | 0 |
| `lock-payments` | 2 | 2 | 1 |

Cells are the number of *other* critical assets that end unrecoverable when the scenario's asset is revoked. The revoked asset itself is gone by definition, so it is not counted; the question a drill answers is what it takes with it.

## What the cascade looks like

Worst case in the `before` phase, scenario `lock-dns-zone`:

- revoked: dns-zone
- lost: domain-primary has no name without dns-zone
- cascaded: mail-primary lost its only reset path (domain-primary)
- cascaded: cloud-prod lost its only reset path (mail-primary)
- cascaded: code-host lost its only reset path (mail-primary)
- cascaded: payments lost its only reset path (mail-primary)
- cascaded: appstore lost its only reset path (mail-primary)
- lost: ads unpaid and gone

## What this does not claim

- It does not claim any account is safe. It claims that named controls exist and that specific checks passed on a specific date.
- The drill numbers come from a simulation over the dependency graph in the inventory, not from live accounts. The graph is only as good as the inventory.
- A verified control can be revoked tomorrow: a second mailbox can be closed, a second registrar can lock a name, a card can expire. That is why checks are re-run, not run once.
- Coverage is not correctness. A kit that lists a credential proves the credential is written down, not that it still works.
- Nothing here predicts what a provider's support will do. The plan reduces what you lose; it does not win the argument for you.
