# ZARVADON Continuity

Find the account whose loss stops the business, and prove the way out before it happens.

Working code, 51 tests, and every number in this file produced by one command on
19 December 2026. Re-run it and the numbers are yours, not mine.

---

## The problem

On 17 December 2026 a company posted to Hacker News that Google had disabled the
mailbox where every bill and subscription landed. The SMS recovery loop was
broken, so no appeal could be filed. The recovery email did not help. That post
drew 767 points and 320 comments from 193 distinct accounts; 25 of those comments
mention support, 14 mention SMS, 6 mention two-factor, and 4 use the phrase "no
recourse" ([thread](https://news.ycombinator.com/item?id=50936177)).

Two days later, a domain owner described transferring a name they had held for
years to a new registrar, having the transaction refunded, the account blocked,
and then being told the domain was no longer theirs
([thread](https://news.ycombinator.com/item?id=50962809), 103 points). In the same
week Canada passed Bill C-22, 2496 points and 1083 comments on Hacker News
([thread](https://news.ycombinator.com/item?id=50927980)), which is the same
problem at the level of the state rather than the vendor.

The shared mechanism is not that platforms are badly run. It is structural: the
way back into an account runs through another account, and those paths form
loops. A mailbox whose reset address is the domain it owns, a domain whose
registrant contact is that mailbox, a cloud account whose only recovery is that
mailbox. Revoke one node and the loop closes. Everything downstream becomes
unrecoverable at the same moment, and the owner discovers the shape of the graph
on the worst day.

Prevention is not a product anyone buys. A tested exit is.

## What this does

Three nouns and one measurement.

- **Assets**: mailbox, domain, cloud account, app store, ad account, payment
  processor, code host. Each carries a criticality from 1 to 5.
- **Dependencies**: "A needs B", typed by *how* it needs it: `auth_recovery`
  (B is how you get back into A), `dns`, `billing`, `deploy`, `sso`. The type
  matters because the way out differs per type.
- **Controls**: what you hold *outside* a provider, with a `verified` flag that
  only a check that ran can set: an off-platform credential, a second mailbox
  that has actually received a message, an export that actually opens, a second
  provider, a documented drill.

Then it runs a **lockout drill**: revoke each critical asset, propagate the
consequences through the edges, and count what ends unrecoverable. The same
graph is drilled three times, which is the core of the evidence:

| phase | what it represents | collateral critical assets lost (sum, 7 scenarios) | scenarios with zero collateral | mean steps |
|---|---|---|---|---|
| `before` | no controls: someone who never planned | 16 | 2/7 | 4.4 |
| `plan_only` | every step written down, none tested | 16 | 2/7 | 4.4 |
| `after` | the same steps, verified where a check passed | 2 | 5/7 | 3.4 |

The `plan_only` row is the finding people do not expect. A plan nobody tested
performs exactly like no plan. The gap between the second and third row is the
entire value of running the check instead of writing the document.

Per scenario, `before` to `after` (cells are *other* critical assets lost):

| revoked | before | plan only | after |
|---|---|---|---|
| `dns-zone` | 5 | 5 | 1 |
| `domain-primary` | 4 | 4 | 0 |
| `mail-primary` | 4 | 4 | 0 |
| `payments` | 2 | 2 | 1 |
| `cloud-prod` | 1 | 1 | 0 |
| `code-host` | 0 | 0 | 0 |
| `mail-secondary` | 0 | 0 | 0 |

## What was actually verified, and how

Seven controls carry evidence. Each row records what the check talked to, which
matters more than the pass mark:

| control | check | talked to | result |
|---|---|---|---|
| `mail-primary` secondary route | SMTP send + IMAP search for the Message-ID | local SMTP and IMAP servers speaking the real protocols | pass, delivered |
| `mail-primary`, `domain-primary`, `cloud-prod`, `payments`, `code-host` credentials | recovery kit coverage | a kit file in this repository | pass, 5/5 covered |
| `code-host` export | archive opens, not empty, under 30 days | a zip built by the reproduction | pass, 4 members |

Live network checks, read-only public data, no account touched:

| target | result |
|---|---|
| `github.com` | resolves, 5 independent DNS operators, certificate 39 days out |
| `example.com` | resolves, 1 DNS operator, certificate 65 days out |
| `cloudflare.com` | resolves, 1 DNS operator |
| `dns_failover` | a real authoritative server for the zone answers with SOA and the AA bit; `8.8.8.8` does not |

Four negative controls, because a check that cannot fail is not a check:

| check | pointed at | expected | observed |
|---|---|---|---|
| mail delivery | a Message-ID that was never sent | fail | fail |
| dns failover | a recursive resolver | fail | fail |
| recovery kit | a kit missing 3 assets and 2 secrets | fail | fail |
| export integrity | a zero-byte file named like an export | fail | fail |

## What this does not claim

- It does not claim any account is safe. It claims that named controls exist and
  that specific checks passed on a specific date.
- The drill numbers are a **simulation over the graph in the inventory**, not a
  live test. The graph is only as good as the inventory.
- The mail proof ran against local servers that speak SMTP and IMAP, not against
  a live mailbox, because that is what can be proven without your credentials.
  The same command with a real route file proves the real route.
- The recovery-kit evidence is a file in this repository. It proves the check
  discriminates. It does not prove your credentials still work.
- A verified control can be revoked tomorrow. That is why checks re-run.
- Nothing here predicts what a provider's support will do. The plan reduces what
  you lose; it does not win the argument for you.

## Demo

`docs/demo.mp4` (15 seconds) runs the tests, the audit, the reproduction and the
three-number summary. It is rendered from real command output rather than
screen-captured, and the title card says so.

## Reproduce it

```bash
python3 -m zarvadon_continuity reproduce --out evidence
```

No dependencies beyond Python 3.10. It runs the mail probe against local
servers, queries live DNS and TLS for three public domains, checks a kit and an
archive, drills three inventories, and writes `evidence/` with the reports, the
raw check output, and `summary.json` holding every number above. `make
reproduce` does the same thing.

```bash
make test        # 51 tests, no network required
make reproduce   # rebuild every number in this README
```

## Use it on your own accounts

```bash
cp fixtures/inventory.example.json inventory.json   # then replace every row
python3 -m zarvadon_continuity audit --inventory inventory.json --out AUDIT.md
python3 -m zarvadon_continuity plan  --inventory inventory.json --out EXIT_PLAN.md

# prove each control instead of asserting it
python3 -m zarvadon_continuity verify mail --route route.json \
    --from you@primary --to recovery@secondary \
    --control-id mail-primary--secondary_mail_route --evidence-out evidence.json
python3 -m zarvadon_continuity verify dns --domain yourdomain.com \
    --control-id domain-primary--second_provider --evidence-out evidence.json

python3 -m zarvadon_continuity drill --inventory inventory.json \
    --evidence evidence.json --out DRILL.md
```

`verify mail` exits non-zero when the message does not arrive. `drill` only
credits a control whose evidence entry passed, so the after-numbers cannot be
asserted into existence.

## Layout

```
zarvadon_continuity/
  model.py        assets, dependency edges, controls, validation
  graph.py        blast radius, recovery loops, single points of failure
  score.py        readiness, recoverable vs survivable, verified-only credit
  drill.py        the lockout simulation and its three phases
  plan.py         ordered exit plan with a verify command per step
  report.py       markdown reports, each ending in what it does not claim
  checks/         dns, tls, mail, kit, export: the only code that touches the network
  testing/        local SMTP and IMAP servers, for hermetic end-to-end tests
docs/
  TECHNICAL.md    the taxonomy, the scoring model, the limits
  CASE-STUDY.md   two real failures walked from input to cascade
  PUBLISH.md      drafts for the public posts
fixtures/         example inventory, two case reconstructions, kit samples
```

## Author

ZARVADON. MIT licensed.
