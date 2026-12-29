# Checkout and Engagement Analysis: dbt Models, Dashboards and a Decision Model for the Product Roadmap

> A third of my headline problem was a data artifact. Owning the pipeline from raw events to the decision  with dbt models and my own checks is what caught it.

**Case studies:** [[Product diagnostic](https://github.com/machaniG/product-funnel-diagnosis/blob/main/product-diagnostic-case_study.md)], [[Decision](https://github.com/machaniG/product-funnel-diagnosis/blob/main/decision-case-study.pdf)] · **Monitoring Dashboards:** [[Looker Studio link](https://datastudio.google.com/s/sNb7TNUgTTk)] · **dbt docs:** [link to be added after publishing] · **Data:** `bigquery-public-data.ga4_obfuscated_sample_ecommerce` (Google Merchandise Store, Nov 1, 2020 to Jan 31, 2021)

**Tools:** BigQuery, dbt, SQL, Python (pandas, scipy, numpy, matplotlib), Looker Studio

---

## The business problem

A store with heavy traffic (about 358k sessions and 268k users in three months, once automated traffic is removed) converts only about 1.35% of sessions. Most visitors reach the basket and show intent to buy but walk way during checking out, failing to complete the purchase so revenue is lost. The growth team can run about two experiments next quarter. They need to know where those shoppers drop out, whether the numbers can be trusted, and which fixes to test first.


## Solution

- **Clean the data first.** About a third of new-visitor sessions at the checkout info step were automated. Removing them cut the apparent new-vs-returning gap at that step by 57% (from 38 to 16 points).
- **The leak is before and inside checkout, not in device or region.** Of visitors who view the basket, 12% of new and 27% of returning visitors buy, and most of that gap opens before the info page.
- **Roadmap.** Filter automated traffic now. Instrument the payment step and fix or test it first (the largest measured prize, about $39k to $49k per quarter at sample traffic), then test guest checkout or deferred sign-in. Deprioritize the info-form redesign and the mobile layout.


## My Approach: Monitor, Diagnose, Decide, Measure

I treated the project as one loop, from watching the data to checking whether a fix worked:


| Stage | Question | What I did |
|---|---|---|
| Monitor | Is the product healthy, where do users fall out, who comes back? | I built three Looker Studio dashboards that answers these|
| Diagnose | Which hypotheses survive, and is the data clean? | Hypothesis tests and the automated-traffic audit |
| Decide | Which fixes, in what order, under a dev-week budget? | Monte Carlo decision model and action plan |
| Measure | Did the fix work, and did it hurt anything? | Dashboards again (not done within this project), as guardrails (order value, repeat purchase, step timing) |


To investigate why users do not complete checkout, I mapped step-by-step funnel conversion by divice type, traffic source, and visitor type; tested candidate root-cause hypotheses with proportion tests and multiple-testing corrections; and audited raw event timelines. I then we dug deeper into the checkout sub-steps and pinpointed payment to purchase funnel stage as the most leaking and primary revenue opportunity (about $39k to $49k per quarter at sample traffic). 

For product diagnostic and monitoring, I created self-updating analytical marts in bigquery using dbt, connected the marts to Looker Studio and designed executive BI dashoards with daily automatic refreshing to help the product manager monitor the key metrics without needing an analyst. 

---

## Dashboards (Monitoring and Follow-up)

### 1. Product health: is the product healthy?

![Product health dashboard](assets/page1.png)

Most visitors are new and visit once, and conversion is about 1.3 to 1.4% on every device.

### 2. Funnel and journey: where do users fall out?

![Funnel and journey dashboard](assets/page2.png)

New visitors lose most ground before the info page, and the sessions that stall at the basket and sign-in pages rarely come back.

### 3. Return and behavior: who comes back, and what do buyers do?

![Return and behavior dashboard](assets/page3.png)

About 4% of new users return the following week, and about half of new buyers purchase in their first session.

----

## What the dashboards changed in the first analysis

- **They reproduced the headline independently.** The Page 2 data-trust tile shows new-visitor conversion at the info step rising from 43.9% to 65.3% once automated traffic is removed, with returning visitors unchanged at 81.7%. Payment to purchase also matches (67.9% new, 73.2% returning).
- **They changed one conclusion.** The first analysis recorded the sign-in wall as untestable. The dashboards showed that stalls at the basket and sign-in pages are real shoppers who rarely return, so guest checkout or deferred sign-in became the second-ranked fix and the info-form fix moved to last.


## Decision Analysis


| Funnel leg or check | Result | Conclusion |
|---|---|---|
| `begin_checkout` to `shipping_info` | Near-zero drop-off | Entry gate is not blocking shoppers |
| `shipping_info` to `payment_info` | 56.2% raw drop for New vs 19.2% for Returning; 32.8% of New checkout traffic (1,962 sessions) is non-human | Distorted by automated traffic; clean New conversion is 65.3% (was 43.9%) |
| `payment_info` to `purchase` | 26.9% drop for Returning, 32.0% for New; untouched by bots | Primary human bottleneck |
| Promo-code hunting | Purchasers used promos far more than drop-offs (60.2% vs 10.4% New) | Refuted |
| Post-abandonment return | 24.2% of Returning and 14.8% of New payment abandoners buy within 14 days | High buyer intent |

**Hypotheses tested.** Device or mobile layout, international shipping and browser differences were tested with two-proportion and chi-square tests, confidence intervals, and Holm and Benjamini-Hochberg correction. Device and region show no evidence of an effect. Shipping cost and payment method could not be tested because those fields are empty in the dataset.

**The automated-traffic finding.** Sampling raw event timelines exposed that 1,962 of 5,974 new-visitor sessions at info step (32.8%) were automated. After filtering non-human taffic, new-visitor conversion at that step moves from 44% to 65%, and the gap to returning visitors shrinks from 38 to 16 points.

**Monte Carlo prioritization** (20,000 draws, 8-week maximum test, 6 dev-week budget). A fix creates value only if the lever works and the test can detect it. Current run with five candidates:

| Candidate | Chance it works | Mean value per quarter | Best single fix in |
|---|---|---|---|
| Payment-leg improvement | 65% | about $19.8k | about 59% of scenarios |
| Guest checkout or deferred sign-in | 50% | about $9.9k | about 24% |
| Returning-visitor express checkout | 40% | about $3.8k | about 9% |
| New-visitor info-form fix | 60% | about $1.7k | about 7% |
| Mobile-specific layout | 10% | about $0.7k | about 2% |

The payment fix leads on traffic (96% test power in 8 weeks) and on value per dev-week. The second slot depends on capacity: payment plus guest checkout fits a 6-week budget only about 13% of the time, but at 8 dev-weeks the pair is worth about $25.9k against about $19.8k for the payment test alone. Effort estimates and the effect sizes for guest checkout, express checkout and the mobile fix are judgement-based priors, explicitly labeled as such, and are stress-tested with tornado, rank-correlation and break-even analysis.

----


## Action plan

| Priority | Action | Type | Evidence |
|---|---|---|---|
| 1 | Filter automated traffic in reporting and block it at the site edge | Data hygiene, no experiment | Strong |
| 2 | Instrument the payment leg (payment-form vs order-review split, payment method, gateway errors, exit survey) and the sign-in step | Telemetry | High leverage |
| 3 | Fix or test the payment leg: ship directly if telemetry shows technical declines, browser bugs (for example new users on Windows and Chrome) or missing payment methods; run the sized A/B test if it shows review-screen hesitation | Fix or A/B test | Medium-high (leak proven, cause pending telemetry) |
| 4 | Test guest checkout or deferred sign-in when capacity allows | A/B test | Medium (stalls are real; cause untested) |
| 5 | Deprioritize the info-form redesign and the mobile layout | Roadmap governance | Strong |


## Limitations

- **Observational data:** it shows where drops concentrate, not why. Only an experiment can establish cause.
- **Gaps and placeholders:** payment method, shipping cost and error fields are empty, so several causes cannot be tested. Development efforts and several effect sizes in the decision model are placeholders, and dollar values are scenarios, not forecasts.
- **Lower bounds:** the automated-traffic rule misses sessions under 8 page views, and IDs are per browser, so return rates are lower bounds.
- **Status:** the first analysis, tests and decision model are built; moving the dashboard tables into dbt is in progress. See the [full list](docs/results_in_detail.md#limitations).