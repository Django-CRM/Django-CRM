# Lead scoring

Give each lead points for what you know about it, and work the highest scores first.

Org admins set the rules under **Settings, Lead scoring**, on the web and in the phone app. Everyone
sees the scores of the leads they can open.

## What a rule is

| Part | Meaning |
| --- | --- |
| `name` | Shown on every lead the rule fits, beside its points. |
| `match` | `all` (every condition holds) or `any` (at least one does). |
| `conditions` | One to 20 `{"field", "op", "value"}` checks, with the same operators as [automation rules](../integrations/automation.md#conditions). |
| `points` | A whole number from -100 to 100, but not 0. A negative number takes points away. |
| `is_active` | Whether the rule counts. |
| `problem` | Read only. Why a rule is being skipped, or `null`. |

A lead's score is the points of every rule that fits it, added up. For example: 20 for a source of
Referral, 15 for an estimated value above 5,000, and -30 when the last contact was more than 60 days
ago.

A condition can read the lead fields automation rules offer, custom fields included, plus:

- **Tags**
- **Days since last contact**, which is empty for a lead nobody has contacted
- **Days since created**

People fields (assignees) cannot be used. An organization can have up to 30 rules.

## Where the score shows

- The **lead list** shows it, and **Best score** puts the highest first. Saved views and the CSV
  export keep that order.
- The **pipeline board** shows it on each card.
- **A lead's page** shows the score and which rules gave the points.

The score is worked out each time leads are read, so a changed rule, a new tag or a passing day shows
at once. Changing a score is not an edit of the lead: it sets off no automation rule or webhook.

With no rule switched on, no score is shown anywhere. A rule on a field that is no longer there is
skipped; Settings marks it and says why.

## API

| Endpoint | Methods |
| --- | --- |
| `/api/automation/scoring-rules/` | GET, POST |
| `/api/automation/scoring-rules/{id}/` | GET, PATCH, DELETE |

Only org admins can use these, from a signed-in session. Like the rest of `/api/automation/`, they
refuse personal access tokens and the org API key. The list also returns `fields`: what a condition
may read, in the shape of the automation catalogue.

`GET /api/leads/` gives each lead a `score`, or `null` while no rule counts, and `scoring`, whether any
rule does. `?sort=score` puts the highest first, newest first among equals. `GET /api/leads/{id}/`
adds `score_rules`, the `name` and `points` of each rule that fits.
