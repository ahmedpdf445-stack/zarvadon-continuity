# Technical notes

What the model is, why each failure category exists, what the numbers mean, and
where the whole thing stops being trustworthy.

## Scope

In scope: a single owner's dependency on third-party accounts, the ways those
accounts hold each other up, and whether a tested way out exists.

Out of scope, deliberately: account security hardening, breach response, legal
remedies, and anything that requires the provider's cooperation. Those matter.
They are just not what this measures.

## The model

`Inventory` holds three lists.

**Assets** are places a third party can revoke: `mail`, `domain`, `cloud`,
`appstore`, `ads`, `payments`, `code`. Each has a `criticality` from 1 to 5.
Criticality is "what stops if this is lost", not "what it costs": a personal ad
account is 2, the mailbox that receives every bill is 5.

**Edges** read `src -> dst` as "src needs dst", with a kind that decides the way
out:

| kind | meaning | what removes the dependency |
|---|---|---|
| `auth_recovery` | dst is how you get back into src | a credential held outside both, or a second mailbox |
| `dns` | dst serves src's name | a second provider that can serve the same zone |
| `billing` | dst pays for src | a second payment rail |
| `deploy` | dst ships src | an off-platform copy of the build |
| `sso` | dst is the front door to src | a direct credential that bypasses the front door |

**Controls** are what you hold outside a provider: `offplatform_credential`,
`secondary_mail_route`, `export_backup`, `second_provider`,
`documented_drill`. Each has `verified`, and `verified` can only be set by
`with_evidence()`, which reads results from checks that ran. A control can also
carry `depends_on`: the second mailbox route depends on the second mailbox. If
that mailbox is inside the blast radius, the route does not save you, and the
drill models it that way.

## Failure taxonomy

Six categories. Each exists because it needs a different fix, and because the
false positive looks identical to the real thing from a checklist.

### 1. Recovery-channel collapse

The reset path lives inside the thing that was locked. The mailbox is disabled,
so the reset for the cloud account cannot be received. Detection: any asset
whose `auth_recovery` edge points at a critical asset with no verified recovery
control. Evidence that resolves it: a credential held off-platform, or a second
mailbox that has actually received a message. False positive: the owner has the
credential in a browser profile signed into the same account, which is not
outside anything.

### 2. Circular recovery

A needs B to recover, B needs A. Two accounts that each hold the way back into
the other are one account with two passwords. Detection: cycles in the graph,
reported with the path. This is the most common real-world shape and the least
visible one, because both accounts look healthy on a normal day.

### 3. Name dependency

The name is held at a registrar whose account recovery runs through a mailbox
on that name, or the zone is delegated to an account that can be locked
independently of the registrar. Detection: `dns` edges plus the registrar's own
`auth_recovery` edge, which is what produces the loop in category 2. Evidence
that resolves it: a second domain serving the same content, and a nameserver
that answers for the zone with the AA bit set when asked directly. False
positive: registrar lock and an offline auth code reduce the risk of an
accidental transfer; they do not remove the registrar's power to hold the name.

### 4. Billing-rail concentration

One card, one merchant account, or one payment processor funds everything. When
it fails, the failure is simultaneous and total. Detection: assets whose
`billing` edges converge on one asset with no verified second rail. False
positive: a second card on the same processor is not a second rail.

### 5. Data gravity

The data exists only inside the platform. Detection: a critical asset with no
verified `export_backup`. Evidence that resolves it: an archive that opens, has
members, and is younger than the stated window. False positive: a backup job
that reports success into a zero-byte file, which is what the export check
exists to catch.

### 6. Human key

One person holds every credential and no written procedure exists. Detection:
`documented_drill` missing on critical assets. This is the one category the tool
refuses to score automatically: no check exists for "a human ran this while the
owner was unreachable", so the control stays unverified until a drill log does.
That is not an oversight. It is the tool declining to give credit for a claim.

## Scoring

Per asset: `100 * sum(weights of verified, applicable controls) / sum(weights of
applicable controls)`.

| control | weight |
|---|---|
| off-platform credential | 30 |
| second mailbox route | 25 |
| export backup | 20 |
| second provider | 15 |
| documented drill | 10 |

Only applicable controls are counted, so a payment processor is not punished for
lacking a DNS failover. Inventory readiness is weighted by criticality.

Two properties are reported separately and never merged:

- **recoverable**: a verified control gets you back into the account.
- **survivable**: a verified control keeps the function alive while the account
  is gone.

A domain held at a bad registrar can be survivable and not recoverable. An ad
account can be recoverable and not survivable. Merging them into one number is
how an audit becomes reassurance.

Unverified controls are worth zero, not half. The `plan_only` phase exists to
show what that rule costs: on the example inventory it scores the same as no
plan at all.

## The drill

A deterministic state machine over the graph. Each asset is `ok`, `degraded`,
`locked` or `lost`. A scenario revokes one asset. Then, for every edge whose
target is down:

| edge kind | without a verified control | with one |
|---|---|---|
| `auth_recovery` | src becomes `locked` | src stays `ok`, one recovery step |
| `sso` | src becomes `locked` | src stays `ok` with a direct credential |
| `dns` | src becomes `lost` | src becomes `degraded` |
| `billing` | src becomes `lost` | src becomes `degraded` |
| `deploy` | src becomes `lost` | src becomes `degraded` |

Propagation repeats until nothing changes, so a cascade is followed to the end.
Each evaluation counts one step.

Two decisions worth stating:

- **The revoked asset is not counted as collateral.** It is gone by definition.
  The question a drill answers is what it takes with it.
- **A recovery control on the wrong side does nothing.** Recovery controls are
  read from the asset being recovered, not from the asset that failed. That is
  why the fix is a credential on every asset, not one credential for the mailbox.

Limits: the graph is the inventory, so an optimistic inventory produces
optimistic numbers. The tool cannot know about a dependency you did not write
down. This is the single largest source of error in the whole system, and it is
why `audit` prints the graph rather than only the score.

## The checks

Each check reports `pass`, the reasons, and the raw evidence. None of them
proves more than it says.

| check | proves | cannot prove | false negative risk |
|---|---|---|---|
| `dns` | the name resolves through named resolvers; how many independent DNS operators serve it; MX, SPF, DMARC, CAA exist | that the registrar will release the name | a resolver outage looks like a broken domain |
| `dns_failover` | a candidate nameserver holds the zone (SOA plus AA bit) | that the registry points at it | a firewall blocking port 53 |
| `mail_delivery` | a message was accepted by SMTP and found by IMAP search for its Message-ID | that a human reads that mailbox | greylisting delays beyond the confirm window |
| `recovery_kit` | every critical asset has an entry with a username and a secret reference; warns when the kit sits in a synced folder | that the secret works | a kit kept somewhere the path does not reveal |
| `export_integrity` | the archive exists, opens, has members, and is younger than the window | that the contents are complete or restorable | a large archive that is stale but still useful |
| `tls` | the certificate validates and its expiry | anything about renewal automation | a CDN terminating TLS hides the origin |

The mail check is the only one that is end to end in both directions, and it is
the model for the others: send, then find. A send without a find is a guess with
a log line.

## Extending

To add a check: implement `check_x(**kwargs) -> dict` returning at least `check`,
`pass`, and `reasons`; register it in `checks/registry.py`; add a `verify`
subcommand that calls it with `--evidence-out`. To add an asset kind: add it to
`ASSET_KINDS`, decide its applicable controls in `APPLICABLE_CONTROLS`, and add
a step spec in `plan.py`. The drill needs no change unless the new kind
introduces a new edge kind.

## Threat model of the tool

The tool can be wrong in three ways, and it says so where it can:

1. **A missing edge.** The most likely failure, and the one that produces false
   comfort. Mitigation: the audit prints the graph, and the plan names what each
   control does not fix.
2. **A control that passed once.** A second mailbox can be closed next month.
   Mitigation: evidence records a timestamp, and the report states that checks
   re-run rather than run once.
3. **A check that measures the wrong thing.** The kit check measures coverage,
   not correctness. Mitigation: every check has a "cannot prove" line above, and
   the report repeats the ones that matter.
