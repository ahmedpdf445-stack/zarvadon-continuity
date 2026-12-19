# Case study: two lockouts, walked from inventory to cascade

Both cases are reconstructions from public posts, not the posters' real data.
Each is rebuilt as an inventory, run through `audit` and `drill`, and then given
the plan the tool would have produced before the incident. Every number here
comes from `zarvadon-continuity reproduce`; the raw output sits in
`evidence/case-registrar.md` and `evidence/case-billing-mail.md`.

## Case 1: the domain that changed hands

**Source.** "Wix refunded my com domain transfer, locked my account, and now
claims ownership", Hacker News, 19 December 2026, 103 points, 17 comments
([thread](https://news.ycombinator.com/item?id=50962809)). As posted: a domain
held for years was transferred to a new registrar; the transaction was refunded,
the account blocked, ID and card photos were requested over ordinary email, and
the registrar then disputed ownership.

**The inventory that would have been written the week before.**

| asset | provider | criticality | note |
|---|---|---|---|
| `domain-new` | the new registrar | 5 | the name, just transferred in |
| `mail` | Google Workspace | 4 | the registrant contact address |
| `site` | the registrar's hosting | 4 | the site served on that name |

Edges: `domain-new -> mail` (registrant contact, `auth_recovery`), `site ->
domain-new` (`dns`).

**What the audit says.** Two single points of failure, and the first one is the
mailbox, not the domain:

> `mail` (Google Workspace) is a single point of failure. Losing it takes 2 other
> critical asset(s) with it; no verified off-platform way back in.

That line is the whole case. The domain was the asset everyone would list. The
mailbox was the asset that held the way back into it.

**What the drill says.** Three scenarios, one per critical asset. Revoking the
mailbox loses the domain and then the site: 2 collateral critical assets.
Revoking the domain loses the site: 1. Revoking the site loses nothing.

**What the plan says.** For `domain-new`, five steps, in this order: hold the
registrar credential off-platform; prove a second mailbox receives mail; keep a
deployable copy of the site; put a second domain at a second registrar; write
and run the recovery procedure. The step that matters for this case is the
fourth, and the plan says plainly what it does not fix: *a registrar can still
hold your name; the second domain is the actual exit, and it is the step people
skip.*

**What remains impossible.** If a registrar decides to dispute ownership, no
inventory prevents it. What a tested exit changes is the cost of that decision:
the site keeps serving from a second name, the contact address is not inside the
dispute, and the support conversation starts from a position where the business
still exists.

## Case 2: the billing mailbox

**Source.** "Ask HN: Google disabled my company's billing mail out of the
blue", 17 December 2026, 767 points, 320 comments from 193 distinct accounts
([thread](https://news.ycombinator.com/item?id=50936177)). As posted: the billing
mailbox was disabled; the SMS recovery loop was broken, so no appeal could be
filed; the recovery email did not help; the company's bills and subscriptions
all landed there.

**The inventory.** Five assets: `billing-mail` (5), `company-domain` (4),
`cloud` (4), `payments` (5), `docs` (3). Everything points at the mailbox for
recovery, and the mailbox points at the domain, which points back at the
mailbox.

**What the audit says.** One recovery loop, and two single points of failure
that are really one:

> `billing-mail` ... losing it takes 3 other critical asset(s) with it; no
> verified off-platform way back in.
>
> Recovery loops: 1. `billing-mail -> company-domain -> billing-mail`

**What the drill says.** Four scenarios, six collateral critical assets in
total. Revoking `billing-mail` loses the domain, the cloud account and payments.
Revoking `company-domain` loses the same three from the other direction. Two of
the four scenarios end with nothing else lost, which is the honest picture: some
failures are contained, and saying so is part of being believed about the rest.

**What the plan changes, and what it cannot.** Off-platform credentials on all
five assets break the loop, because each asset stops depending on a mailbox it
cannot reach. A second mailbox that has actually received a message turns the
SMS loop from a single point of failure into one of two paths. Neither of those
gets the mailbox back. The provider still has to answer, and the plan says so in
the "what this does not fix" line under the credential step: *a provider that
has already decided you are not you.*

## What the tool got right, and what it could not know

Right, and reproducible: the identity of the asset that mattered (the mailbox,
not the domain), the loop, and the order of the cascade. Those are structural
facts that follow from the graph, and they are the facts nobody writes down
before the incident.

Could not know: whether the recovery email was reachable, whether the SMS number
belonged to someone who had left, whether the registrar had ever been told about
the transfer. Those are inventory errors, not model errors, and they are the
reason `audit` prints the graph instead of only a score. An inventory with a
missing edge produces a confident, wrong answer, and the tool's own threat model
says so.
