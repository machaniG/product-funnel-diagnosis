# Checkout and Engagement Analysis: dbt Models, Dashboards and a Decision Model for the Product Roadmap

> A third of my headline problem was a data artifact. Owning the pipeline from raw events to the decision is what caught it.

**Case studies:** [[Product diagnostic](https://github.com/machaniG/product-funnel-diagnosis/blob/main/product-diagnostic-case_study.md)], [[Decision](https://github.com/machaniG/product-funnel-diagnosis/blob/main/decision-case-study.pdf)] · **Monitoring Dashboards:** [[Looker Studio link](https://datastudio.google.com/s/sNb7TNUgTTk)] · **dbt docs:** [link to be added after publishing] · **Data:** `bigquery-public-data.ga4_obfuscated_sample_ecommerce` (Google Merchandise Store, Nov 1, 2020 to Jan 31, 2021)

**Tools:** BigQuery, dbt, SQL, Python (pandas, scipy, numpy, matplotlib), Looker Studio

---

## The business problem

A store with heavy traffic (about 358k sessions and 268k users in three months, once automated traffic is removed) converts only about 1.35% of sessions. Most visitors are new and visit once, so the money is lost in the first visit and especially among people who reach the basket and show intent to buy. The growth team can run about two experiments next quarter (about 6 dev-weeks). They need to know where those shoppers drop out, whether the numbers can be trusted, and which fixes to test first.

## The answer in four lines

1. **Clean the data first.** About 33% of new-visitor sessions at the checkout info step were automated. Removing them cut the apparent new-vs-returning gap at that step by 57% (from 38 to 16 points).
2. **The leak is before and inside checkout, not in device or region.** Of visitors who view the basket, 12% of new and 27% of returning visitors buy. About 62% of that gap opens between the basket and the info page, 28% between info and payment, and 9% at payment.
3. **Largest measured prize:** the payment to purchase leg (about $39k to $49k per quarter at sample traffic), unaffected by bots and shared by both visitor types.
4. **Roadmap:** filter automated traffic now, instrument the payment leg, fix or test it first, and test guest checkout or deferred sign-in second if capacity allows. Deprioritize the info-form redesign and the mobile layout.


## My Approach: Monitor, Diagnose, Decide, Measure

I treated the project as one loop, from watching the data to checking whether a fix worked:

| Stage | Question | Where it lives |
|---|---|---|
| Monitor | Is the product healthy, where do users fall out, who comes back? | Three Looker Studio dashboards |
| Diagnose | Which hypotheses survive, and is the data clean? | Hypothesis tests and the automated-traffic audit |
| Decide | Which fixes, in what order, under a dev-week budget? | Monte Carlo decision model and action plan |
| Measure | Did the fix work, and did it hurt anything? | Dashboards again, as guardrails (order value, repeat purchase, step timing) |

```mermaid
flowchart LR
  A[GA4 events<br/>BigQuery] --> B[dbt staging]
  B --> C[Bot-flag model<br/>one definition of automated traffic]
  C --> D[Marts: sessions, funnel, cohorts, friction segments]
  D --> E[Dashboards: monitor]
  D --> F[Hypothesis tests: diagnose]
  D --> G[Monte Carlo model: decide]
  G --> H[Roadmap and experiment design]
  H -. guardrails .-> E
```


---

## Part 1: Decision Analysis

**Question.** With capacity for about two experiments, where is checkout leaking revenue, what can historical data prove about why, and what should product and engineering do next?

**Data and models.** Unit of analysis is a session (`user_pseudo_id` + `ga_session_id`); New means `ga_session_number = 1`. dbt marts: `mart_product__friction_segments` (funnel counts and rates by device, OS, medium and visitor type), plus `mart_checkout__shipping_to_payment_sessions` and `mart_checkout__payment_to_purchase_sessions` (step timestamps, dwell time, repeat events, promo usage and recovery windows).

| Funnel leg or check | Result | Conclusion |
|---|---|---|
| `begin_checkout` to `shipping_info` | Near-zero drop-off | Entry gate is not blocking shoppers |
| `shipping_info` to `payment_info` | 56.2% raw drop for New vs 19.2% for Returning; 32.8% of New checkout traffic (1,962 sessions) is non-human | Distorted by automated traffic; clean New conversion is 65.3% (was 43.9%) |
| `payment_info` to `purchase` | 26.9% drop for Returning, 32.0% for New; untouched by bots | Primary human bottleneck |
| Promo-code hunting | Purchasers used promos far more than drop-offs (60.2% vs 10.4% New) | Refuted |
| Post-abandonment return | 24.2% of Returning and 14.8% of New payment abandoners buy within 14 days | High buyer intent |

**Hypotheses tested.** Device or mobile layout, international shipping and browser differences were tested with two-proportion and chi-square tests, confidence intervals, and Holm and Benjamini-Hochberg correction. Device and region show no evidence of an effect. One cell (new visitors on Windows and Chrome at payment: 38.0% drop vs 28.0%, n = 284) survives correction (adjusted p = 0.005) and is the one browser-specific lead. Shipping cost and payment method cannot be tested because those fields are empty in the dataset.

**The automated-traffic finding.** Sampling raw event timelines exposed identical page sequences under different user IDs (including a 115-page category crawl) and metronomic pacing of about 9 seconds per page. A rule-based flag (the same page sequence of 8 or more pages shared by 2 or more users, or 20 or more page views at near-constant pace) isolated 1,962 of 5,974 new-visitor checkout sessions. Flagged sessions almost never reached payment; the 17 flagged returning sessions converted normally, which suggests the rule is specific.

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

## Part 2: Dashboards (Monitoring and Follow-up)

| Page | Question | Takeaway |
|---|---|---|
| 1. Product health | Is the product healthy? | Most visitors are new and visit once; conversion is about 1.3 to 1.4% on every device; automated traffic is only 0.65% of all sessions. |
| 2. Funnel and journey | Where do users fall out? | New visitors lose most ground before the info page (27% reach it vs 45% of returning); the stalls are real shoppers who rarely return (4.7% of new visitors reach the info page within 24 hours). |
| 3. Return and behavior | Who comes back, and what do buyers do? | About 4% of new users return the following week; about half of new buyers purchase in their first session; reaching the basket on a first visit goes with a 4.6% chance of buying later vs 0.5%. |

![Screenshots](assets/page1.png)
![Screenshots](assets/page2.png) 
![Screenshots](assets/page3.png)



### How Part 2 changed Part 1

- **It reproduced the headline independently.** The Page 2 data-trust tile shows new-visitor conversion at the info step going from 43.9% to 65.3% with returning unchanged (81.7% and 81.7%), and payment to purchase matches (67.9% and 73.2%).
- **It changed one conclusion.** Part 1 recorded the sign-in wall as untestable. The dashboards show stalls at the basket and sign-in pages are real shoppers who rarely return, which adds guest checkout or deferred sign-in as a candidate. It becomes the second-ranked fix and pushes the info-form fix to last.
- **It supplied the guardrails.** Order value (Page 1), repeat purchase (Page 3) and step timing (Page 2).
- **It exposed an unreliable definition.** A first funnel using add-to-cart events and the review page produced shares above 100%, so the funnel was rebuilt as a strict sequence from the basket page.


## Action plan

| Priority | Action | Type | Evidence |
|---|---|---|---|
| 1 | Filter automated traffic in reporting and block it at the site edge | Data hygiene, no experiment | Strong |
| 2 | Instrument the payment leg (payment-form vs order-review split, payment method, gateway errors, exit survey) and the sign-in step | Telemetry | High leverage |
| 3 | Fix or test the payment leg: ship directly if telemetry shows technical declines, browser bugs (for example new users on Windows and Chrome) or missing payment methods; run the sized A/B test if it shows review-screen hesitation | Fix or A/B test | Medium-high (leak proven, cause pending telemetry) |
| 4 | Test guest checkout or deferred sign-in when capacity allows | A/B test | Medium (stalls are real; cause untested) |
| 5 | Deprioritize the info-form redesign and the mobile layout | Roadmap governance | Strong |



## Definitions and reconciliation

| Term | Definition | Note |
|---|---|---|
| Session | `user_pseudo_id` + `ga_session_id` | |
| New visitor | `ga_session_number = 1` | |
| Funnel (Part 1) | Event-based: `begin_checkout`, `add_shipping_info`, `add_payment_info`, `purchase` | |
| Funnel (dashboards) | Strict page sequence from the basket page: basket, info, payment, purchase | Counts differ from Part 1 by design |
| Automated session | Shared 8+ page sequence across 2+ users, or 20+ page views at near-constant pace | Sessions under 8 page views cannot be flagged, so the share is a lower bound |
| Total sessions | Part 1: 326,084. Dashboards: about 360,129 raw (357.8k after filtering) | **Open item:** reconcile (I suspect sessions with no page view and purchase de-duplication) |


## Repository guide

| Path | Contents |
|---|---|
| `dbt/` | Staging, bot-flag, and mart models, with tests and exposures (`dbt_dashboard_models.yml`) |
| `sql/` | Analysis and dashboard queries (`dashboard_page1.sql`, `dashboard_page2.sql`, `dashboard_page3.sql`, `automated_traffic_check.sql`, `signin_stall_checks.sql`, and others) |
| `python/` | `significance_tests.py`, `decision_model.py` (`D_sensitivity_model.py` in Part 1) |
| `docs/` | Case study, one-page summary |
| `screenshots/` | Dashboard pages and the dbt lineage graph |


## How to reproduce

1. Build the dbt models (`dbt build`), then the dashboard tables from the SQL files in run order (page 1, page 2, page 3). Replace `your_project.your_dataset` throughout.
2. Run the validation queries at the end of each file before trusting a chart.
3. Export the aggregate tables for the Python scripts: `python significance_tests.py ...` and `python decision_model.py`.
4. Connect Looker Studio to the BigQuery tables and apply the chart settings in each file's mapping comments.


## Limitations

- **Observational data:** segment patterns show where drops concentrate, not why. Only an experiment can establish cause.
- **Telemetry gaps:** `payment_type`, `shipping_value` and processor error events are empty, so technical payment failures cannot be told apart from price hesitation.
- **Judgemental priors:** effort estimates and several effect sizes in the decision model are assumptions. Dollar values are scenarios at the sample's traffic, not forecasts.
- **Heuristic bot rules:** sessions with fewer than 8 page views cannot be flagged, and some bots may remain in the residual gap.
- **IDs are per browser:** recovery and return rates are lower bounds.
- **Session independence:** p-values treat sessions as independent, so they are somewhat optimistic.
- **Thin retention data:** about 13 weeks of data, so later cohort weeks are small.
