# Lockout drill

**This is a simulation over the dependency graph, not a live test.** Each scenario revokes one asset and propagates the consequences through the edges. The numbers below are counts produced by `zarvadon-continuity drill`; anyone can re-run them.

4 scenarios, one per critical asset.

| phase | collateral critical assets unrecoverable (sum) | scenarios with zero collateral loss | mean steps | verified controls by evidence source |
|-------|------------------------------------|-----------------------------------|------------|--------------------------------------|
| before | 6 | 2/4 | 3.0 | none |
| plan_only | 6 | 2/4 | 3.0 | none |
| after | 6 | 2/4 | 3.0 | none |

## Per scenario

| scenario | before | plan only | after |
|----------|--------|-----------|-------|
| `lock-billing-mail` | 3 | 3 | 3 |
| `lock-cloud` | 0 | 0 | 0 |
| `lock-company-domain` | 3 | 3 | 3 |
| `lock-payments` | 0 | 0 | 0 |

Cells are the number of *other* critical assets that end unrecoverable when the scenario's asset is revoked. The revoked asset itself is gone by definition, so it is not counted; the question a drill answers is what it takes with it.

## What the cascade looks like

Worst case in the `before` phase, scenario `lock-billing-mail`:

- revoked: billing-mail
- cascaded: company-domain lost its only reset path (billing-mail)
- cascaded: cloud lost its only reset path (billing-mail)
- cascaded: payments lost its only reset path (billing-mail)
- cascaded: docs lost its only reset path (billing-mail)

## What this does not claim

- It does not claim any account is safe. It claims that named controls exist and that specific checks passed on a specific date.
- The drill numbers come from a simulation over the dependency graph in the inventory, not from live accounts. The graph is only as good as the inventory.
- A verified control can be revoked tomorrow: a second mailbox can be closed, a second registrar can lock a name, a card can expire. That is why checks are re-run, not run once.
- Coverage is not correctness. A kit that lists a credential proves the credential is written down, not that it still works.
- Nothing here predicts what a provider's support will do. The plan reduces what you lose; it does not win the argument for you.
