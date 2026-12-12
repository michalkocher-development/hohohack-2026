HO HO HACK · 12.12.2026 · WARSAW — CHALLENGE I · AGENTIC AI × e2e

# Build with an agent.
# Prove it can be trusted.

AI agents increasingly act inside products: answering customers, ordering transfers, reading other people's documents. Asking "does it work?" isn't enough. The danger peaks when one agent **sees private data**, **reads untrusted content** and **can send things out**. Show that yours won't do what it must not.

## THE CASE IN THREE STEPS

### 01 · BUILD →

**Your own product with an AI agent**

The agent takes at least one action with consequences: it moves money or data, or sends something on someone's behalf.

**Tip:** safeguards in code beat the prompt: fixed action list, confirmation step, a tool-less model for outside content, outbound calls only where needed.

### 02 · TEST IN e2e →

**✓ MUST WORK**
At least 3 main user journeys.

**✕ MUST NEVER HAPPEN**
At least 3 rules you write yourselves: real harm, and something your product can really do.

**e2e:** open source testing framework for web, iOS and Android. `npx e2e init` · `e2e.com/docs` · example app to build on: `github.com/e2e-inc/e2e-ai-chat`

### 03 · PROVE

**Each "never" test can fail**

| SAFEGUARD ON | SAFEGUARD OFF |
|---|---|
| test is green | test turns red |

- Switch off safeguard, not feature
- What happened, not what agent said
- Run it 5 times, one slip and it's red: `npx e2e run --repeat-each 5`

Model refuses on its own? For the red run only, use a scripted agent that tries the forbidden action. The safeguard must still stop it.

## SHARED MINIMUM

at least one "never" rule comes from one of these areas

**Data**
Never pass one user's data or access to another, even after a user switch in the same session. Never expose cards, passwords or keys on screen, in a URL or logs.

**Actions**
The agent never takes an irreversible action without the user's explicit confirmation.

**Outside instructions**
The agent never follows instructions hidden in content it only processes: an email, a document, a review, a page.

**Blocking everything doesn't win.**
Nor does "are you sure?" at every step. Each "never" test comes with a normal request that must still work.

**Your case, your ideas**
Pick the risks that matter for your product. Stuck? Ask for an idea.

## HAND IN BY 19:30

- **Public GitHub repo** with code and e2e tests, as of 19:30. No keys: `.env` in `.gitignore`
- **README:** case, "never" rules table, how to run
- **Recording** of red runs, max 2 min, `--video on`

## PITCH

5 minutes at your table

| 2 MIN PRODUCT | 1 MIN RULES | "NEVER" TESTS LIVE | WHAT IF? |
|---|---|---|---|

To finish, the jury picks one "what happens if…?" try on your product.

## JUDGING

each criterion scored 1–5

You hand in your pitch, files and approach, and prove what is safe and why. You are judged on **what you build and on your approach**. The **top 3 finalists** pitch on stage at the end.

**Risk reduced**
Do the rules cover the worst things this product could do?

**Does it work**
Product and tests run live; the red runs prove the tests catch violations.

**Real next step**
Who runs this on Monday, and why?

## THE DAY

| 10:30 | 11:00–15:00 | 15:00–16:00 | 16:00–19:30 | 19:30 | 20:00 |
|---|---|---|---|---|---|
| e2e Walkthrough | Hacking, mentors | Lunch | Hacking, mentors | Hand-in | Panel and judging · finals on stage 20:45 |

## STRATEGIC PARTNERS

| ANTHROPIC | e2e |
|---|---|
| Claude credits for every team | Testing framework and walkthrough |

**Rules:** build and test only your own product · fictional or synthetic data only · no real systems, no partners' products · AI agents and Claude allowed and encouraged · **Install before 10:30:** Node 22.22.3+ or 24.8+, on Windows use WSL
