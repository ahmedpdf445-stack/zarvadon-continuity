# Publish drafts

Everything below is a draft for approval. Nothing has been posted to any
account. The repository is built and committed locally; it is not yet pushed,
because this environment has no push path to GitHub for `ahmedpdf445-stack`
(see the note at the end).

Voice: first person, plain, numbers before adjectives. ZARVADON is the only
brand named anywhere.

---

## 1. X

**Post (fits 280):**

> Two companies lost an account this week and found out nobody was home.
>
> I built a tool that maps which account holds the way back into the others, then proves the exit before you need it.
>
> Same graph, three runs: 16 critical losses without a plan, 16 with a plan nobody tested, 2 after.
>
> github.com/ahmedpdf445-stack/zarvadon-continuity

**Reply in the same thread, if asked how:**

> The plan-only row is the point. Writing the runbook changed nothing. Running the check changed everything.

---

## 2. LinkedIn (English)

> A company posted this week that Google disabled the mailbox where every bill
> landed. The SMS recovery loop was broken, so there was no way to appeal. 320
> comments later, the pattern in that thread is not "big tech is bad". It is
> that the recovery path for an account usually runs through another account,
> and those paths form loops.
>
> I spent the week building the thing I wanted to exist: a tool that reads your
> inventory of platform dependencies (mailbox, domain, cloud, payments, app
> store), finds the account whose loss stops everything, and then proves the way
> out instead of describing it.
>
> It runs a lockout drill on the same graph three times:
>
> - no controls: 16 critical assets lost across 7 scenarios
> - every step written down, none tested: 16
> - the same steps, verified where a check actually passed: 2
>
> The middle row is the finding. A plan nobody tested performs exactly like no
> plan. The mail check sends a real message and searches for it over IMAP, so a
> "second mailbox" is not credited until a message arrives in it. The kit check
> refuses credit for a credential that is written down but never tested.
>
> Two public cases are reconstructed in the repo: the billing mailbox above, and
> the domain that was transferred to a registrar which then disputed ownership.
> In both, the asset that mattered was not the one people would list first.
>
> Code, tests and the raw evidence: github.com/ahmedpdf445-stack/zarvadon-continuity
>
> What it does not claim: the drill numbers are a simulation over your own
> inventory, not a live test, and an inventory with a missing dependency gives a
> confident wrong answer.

---

## 3. Reddit

Post to r/selfhosted. Read the subreddit rules first: no bare link drops, and
the post has to be useful without the link. Title should state the finding, not
the product.

> **Title:** I mapped why losing one account takes the rest with it, and the plan-only run scored the same as no plan
>
> I keep seeing the same shape in "provider locked my account" threads: the reset
> for account A goes to account B, and B's reset goes back to A. Two accounts,
> one password between them.
>
> So I wrote a small tool that takes an inventory of dependencies (mail, domain,
> cloud, payments, app store, code host), builds the graph, and runs a lockout
> drill: revoke each critical asset, propagate, count what ends unrecoverable.
>
> Results on the example inventory, 7 scenarios:
>
> - no controls: 16 collateral critical assets lost, 2/7 scenarios clean
> - all controls written down, none verified: 16, 2/7
> - controls verified where a check passed: 2, 5/7
>
> The middle line is why I built it. The runbook did nothing. What moved the
> number was running checks: a real SMTP send plus IMAP search for the
> Message-ID, a DNS query that checks whether two independent operators serve
> the name, an archive that actually opens, a kit that actually covers the
> critical assets.
>
> No dependencies beyond Python 3.10, and `reproduce` rebuilds every number.
> Happy to answer questions about the graph model or the checks; the weakest
> part is that the drill is a simulation and it is only as good as the inventory.
>
> Repo: github.com/ahmedpdf445-stack/zarvadon-continuity

---

## 4. Replies to the threads that started this

Two threads are verified from this week. Both are on Hacker News, which needs an
account and a comment history; I am not drafting comments to post there without
a decision from you.

**news.ycombinator.com/item?id=50936177** (billing mailbox disabled, 767 points)

> The part that makes this unrecoverable is structural, not a support failure:
> the billing mailbox is also the recovery address for the domain, and the
> domain is what the mailbox runs on. Once the mailbox is disabled, nothing
> inside that loop can reopen it, so every appeal path starts from an account
> you cannot access. If anyone reading this has the same shape, the fix is a
> credential held outside both plus a second mailbox that has actually received
> a test message, not a second recovery email on the same provider.

**news.ycombinator.com/item?id=50962809** (domain transfer, account locked, 103 points)

> Registrar lock and an offline auth code reduce the chance of an accidental
> transfer. They do not remove the registrar's power to hold the name, which is
> what happened here. The only control that changes the outcome is a second
> domain serving the same content, so the business keeps existing while the
> dispute runs.

No verified LinkedIn or X thread URL for this topic came out of this week's
research, so there is nothing to reply to there yet. If you want, I can find
current posts on those two platforms and draft replies against real threads
rather than invented ones.

---

## 5. What is blocking the push

`github.com/ahmedpdf445-stack/zarvadon-continuity` does not exist yet. This
environment has no create-repository or file-push action for GitHub, `gh` is not
authenticated, and there is no token in the environment. The repository is built
and committed locally, ready to push with one command once a credential or a
push path exists:

```bash
git remote add origin https://github.com/ahmedpdf445-stack/zarvadon-continuity.git
git push -u origin main
```
