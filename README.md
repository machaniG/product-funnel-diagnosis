# Checkout Funnel Diagnostic, Data Hygiene & Pre-Experimentation Decision Model

## Overview

This analysis addresses a core product analytics question: **With capacity for \~2 experiments (6 dev-weeks) next quarter, where is checkout actually leaking revenue, what can historical data prove about why, and what should product and engineering do next?**

Using session-level events data from the GA4 e-commerce dataset, I mapped step-by-step funnel conversion, tested candidate root-cause hypotheses with proportion tests and multiple-testing corrections, and audited raw event timelines. Uncovering automated (non-human) traffic in checkout changed the roadmap: **filtering bot traffic cut the apparent New-visitor shipping drop-off by 57%** and shifted the primary revenue opportunity from the shipping step to the **payment → purchase** leg (\~\$39k–\$49k).

To quantify trade-offs under uncertainty, I built a **Monte Carlo decision and sensitivity model (`D_sensitivity_model.py`)** incorporating statistical power, 14-day recovery discounts, evidence probabilities, and dev-week budget constraints. The model confirms that **targeting the `payment_info` → `purchase` leg (`P`) dominates across 100% of the break-even sensitivity grid**, while exposing that current telemetry lacks payment-method values, gateway error codes, and a split between payment entry and order review—gating exact UI feature selection on capturing those diagnostic signals first.

---

## Objective

Identify the primary source of checkout abandonment, validate root causes using historical behavioral data, establish clean baseline reporting, and quantify expected value and sensitivity across candidate checkout interventions.

---

## Business Context & Decisions Supported

The Product & Growth team wants to lift checkout conversion and revenue per session without hurting average order value (AOV), checkout latency, or repeat purchase behavior. Because users who enter checkout already demonstrate high purchase intent, every preventable drop-off represents direct revenue leakage.

This analysis answers three operational questions:

1. **Where is real human friction concentrated?** Which checkout step and visitor segment represent the largest true revenue opportunity once data artifacts are removed?
2. **Which hypotheses are supported vs. refuted by historical data?** What can we rule out immediately, and where do telemetry blind spots prevent observational diagnosis?
3. **What is the immediate action plan?** How should engineering sequence immediate data hygiene, diagnostic instrumentation, and A/B testing under a 6 dev-week budget?

---

## Executive Summary of Findings

| Funnel Leg / Diagnostic Check | Key Empirical Result | Diagnostic Conclusion |
| :--- | :--- | :--- |
| **`begin_checkout` → `shipping_info`** | Near-zero drop-off across all segments. | Entry gate is not blocking shoppers. |
| **`shipping_info` → `payment_info`** | `56.2%` raw drop for `New` (`3,209` lost) vs. `19.2%` for `Returning` (`983` lost); **32.8% of `New` checkout traffic (`1,962` sessions) is non-human**. | **Distorted by automated bot traffic.** Filtering bots raises `New` conversion from `43.9%` to `65.3%`, cutting the gap vs. `Returning` (`81.6%`) by **57%**. |
| **`payment_info` → `purchase`** | `26.9%` drop for `Returning` (`1,111` lost) and `32.0%` for `New` (`799` lost); completely unaffected by bots; **\~\$39k–\$49k** recoverable value. | **Primary human bottleneck** impacting both segments and #1 candidate in Monte Carlo modeling (`$19.9k` expected decision value/quarter). |
| **Promo-Code Hunting Hypothesis** | Purchasers applied promos far more often (`60.2%` New / `58.8%` Returning) than drop-offs (`10.4%` / `8.0%`); `0.0%` back-to-cart rate. | **Refuted**—shoppers are not abandoning to hunt for coupon codes. |
| **Post-Abandonment Return Behavior** | `24.2%` of `Returning` (`$27,464`) and `14.8%` of `New` (`$9,717`) payment abandoners return and purchase within 14 days (>53% within 24 hours). | **High buyer intent**—confirms shoppers want to complete their purchase when friction is removed. |

---

## Data & Analytical Approach

* **Dataset:** GA4 e-commerce event logs covering `326,084` total sessions, `14,814` add-to-cart sessions, `10,829` sessions reaching `add_shipping_info`, `6,637` reaching `add_payment_info`, and `4,727` completed purchases (`$354.5k` total revenue).
* **Unit of Analysis:** Individual session (`user_pseudo_id` + `ga_session_id`), with `New` visitors defined as `ga_session_number = 1`.
* **Data Modeling (dbt + BigQuery):**
  * **Aggregate Friction Mart (`mart_product__friction_segments`):** Funnel counts, drop-off rates, and revenue per session sliced by device, operating system, traffic medium, and visitor type.
  * **Session-Level Diagnostic Marts (`mart_checkout__shipping_to_payment_sessions` & `mart_checkout__payment_to_purchase_sessions`):** Granular session tables capturing step timestamps, dwell time, repeat event counts, cart removals, promo usage, and post-abandonment recovery windows.
* **Statistical & Decision Modeling (`D_sensitivity_model.py`):**
  * Two-proportion and chi-square hypothesis tests with 95% confidence intervals, Holm and Benjamini–Hochberg multiple-testing corrections across 15 browser/OS cells, 14-day recovery tracking, and rule-based bot flagging.
  * 20,000-draw Monte Carlo decision model scoring candidates on gross revenue lift (net of recovery discount), 56-day A/B test statistical power, probability the lever works (`p_real`), and dev-week budget feasibility, paired with tornado, Spearman rank-correlation, and break-even sensitivity checks.

---

## Detailed Findings

### 1. Baseline Funnel Segmentation (`New` vs. `Returning`)

| Segment | Share of Sessions | Revenue / Session | `Shipping → Payment` (Raw) | `Payment → Purchase` |
| :--- | :---: | :---: | :---: | :---: |
| **New** | `77%` | `$0.46` | `43.8%` | `68.0%` |
| **Returning** | `23%` | `$3.20` | `80.8%` | `73.2%` |

* Returning visitors represent `23%` of total sessions (`$3.20` revenue/session) but generate **`67%` of total revenue**.
* Across raw totals, the problem appeared heavily concentrated in `New` visitors at the shipping step (`43.4%` desktop vs. `44.3%` mobile), alongside a smaller, consistent drop at payment (`31.5%` New vs. `26.7%` Returning, $p < 0.001$).


### 2. Root-Cause Hypothesis Testing (What Was Ruled Out vs. Retained)

* **Device or Mobile Layout Friction (Ruled Out):** On raw shipping-step conversion, `New` visitors converted at `44.0%` on desktop vs. `45.0%` on mobile ($p = 0.43$); at payment, drop-off was nearly identical (`28.9%` vs. `27.9%`, $p = 0.37$).
* **International Shipping Penalties (Ruled Out):** US vs. Non-US `New` conversion at shipping was `43.4%` vs. `45.2%` (`-1.8pp`, 95% CI `[-4.3pp, +0.7pp]`, $p = 0.16$), and `81.9%` for both groups among `Returning` visitors.
* **Browser / OS Specific Anomaly (One Concrete Lead):** Overall browser differences were not statistically significant ($p = 0.16$), but `New + Windows + Chrome` showed a `38.0%` payment drop-off vs. `28.0%` for all other slices ($n = 284$), surviving multiple-testing correction ($\text{Holm-adjusted } p = 0.005$ across 15 tested cells).
* **Promo-Code Hunting Loop (Refuted):** Only `10.4%` (`New`) and `8.0%` (`Returning`) of payment drop-offs interacted with promo fields (vs. `60.2%` and `58.8%` of purchasers), and `0.0%` navigated back to the cart.
* **Shipping Cost / Sign-In Wall (Untestable in Current Schema):** `shipping_value` is null across events, and only `9` abandoned sessions ended on the shipping-policy page. Similarly, `user_id` is largely unpopulated to isolate sign-in friction.

### 3. About 57% of the Headline Shipping Drop Was an Artifact of Non-Human Traffic

Sampling raw event timelines for abandoned sessions exposed automated traffic masquerading as `New` checkout users:

* **Identical page sequences** across distinct `user_pseudo_id` values—including a 115-page crawl walking through every product category.
* **Metronomic pacing** of \~9 seconds per page view (compared to a 20–27 second median with natural variance in completed orders).
* **Zero `add_to_cart` events** despite triggering checkout steps.

Encoding these signatures into a rule-based bot flag (exact page sequence of $\ge 8$ pages shared across $\ge 2$ users, or $\ge 20$ page views with near-constant inter-event cadence) isolated the distortion:

| Visitor Type | Raw Shipping Sessions | Flagged Non-Human | `Ship → Payment` (Flagged) | `Ship → Payment` (Clean) |
| :--- | :---: | :---: | :---: | :---: |
| **New** | `5,974` | `1,962 (32.8%)` | `~0.0–0.5%` | **`65.3%`** |
| **Returning** | `5,131` | `17 (0.3%)` | `88.0%` *(coincidental)* | **`81.6%`** |

The top 15 repeated sequences accounted for `1,685` sessions (each under a unique `user_pseudo_id`), none of which ever reached payment—splitting into a short `Hats → sign-in → basket` script (`8–11` pages) and a `114–115` page category crawl.


### 4. The Corrected Checkout Funnel & Opportunity Sizing

Removing non-human sessions shrinks the `New` vs. `Returning` shipping gap by **57%** (`37.7pp` down to `16.3pp`) and leaves the **`payment_info` → `purchase`** leg completely untouched by bots:

| Funnel Metric | Before Bot Filtering | After Bot Filtering | Impact |
| :--- | :---: | :---: | :--- |
| **`New` Shipping → Payment** | `43.9%` | **`65.3%`** | `+21.4pp` correction |
| **`Returning` Shipping → Payment** | `81.6%` | **`81.6%`** | Unchanged |
| **Shipping Gap (`Returning` − `New`)** | `37.7pp` | **`16.3pp`** | **57% of headline gap was bot noise** |
| **`New` Payment → Purchase** | `68.0%` | **`68.0%`** | Bots never reach payment |

Using segment AOVs (`$68.45` New, `$78.68` Returning) and discounting payment abandoners by \~20% for organic 14-day recovery, the gross recoverable opportunity at `payment_info` → `purchase` (assuming a one-third reduction in drop-off) is **\~\$49k gross (\~\$39k net of recovery)** across `~656` incremental purchases (`~281` New, `~375` Returning), compared to an upper bound of **\~\$15k** (`~222` purchases) for closing half the remaining clean `New` shipping gap.

---

## Monte Carlo Prioritization & Sensitivity Analysis (`D_sensitivity_model.py`)

To evaluate candidate bets under uncertainty across 20,000 draws (92-day traffic window, 56-day max test duration, 6.0 dev-week budget), each candidate is discounted by both **statistical detection power** and **evidence probability (`p_real`)**:

| ID | Candidate Fix | `p_real` | Gross Median (if works) | Avg 56d Power | Mean Decision Value | P90 Value | Mean Effort (wks) | Value / Dev-Wk | P(Best Single) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **P** | **Payment-leg improvement** | `0.65` | `$31,079` | `96.5%` | **`$19,851`** | `$42,167` | `3.00` | **`$6,620`** | **`70.5%`** |
| **E** | **Returning-visitor express checkout** | `0.40` | `$12,912` | `59.9%` | `$3,798` | `$14,311` | `4.00` | `$950` | `13.6%` |
| **F** | **New-visitor info-form fix** | `0.60` | `$5,514` | `40.2%` | `$1,662` | `$5,046` | `2.83` | `$588` | `13.3%` |
| **M** | **Mobile-specific checkout layout** | `0.10` | `$10,263` | `58.3%` | `$756` | `$647` | `2.33` | `$324` | `2.6%` |


### Key Takeaways From Simulation & Sensitivity

* **`P` (Payment-leg improvement) dominates:** High baseline traffic (`6,811` combined payment sessions) gives `P` **96.5% test power** over 56 days and **\$6,620 per dev-week**—nearly 7× the runner-up (`E` at `$950/wk`). Across the entire P10–P90 break-even grid of `P` vs. `E` effect sizes, **`P` wins 100% of the time** (central EV advantage `+$19,421`).
* **Portfolio choice depends on dev-week capacity:** At a **6 dev-week budget**, **`P+F`** leads (`$20,796` mean value, `57.8%` budget fit, `69.0%` probability of being the optimal pair), while **`P+E`** (`$20,662` at 6 weeks, only `21.7%` budget fit) overtakes once capacity reaches **7–10 dev-weeks** (`$21,852`–`$23,617`).
* **Why `F` and `M` underperform:** `F` suffers from low statistical power (`40.2%` over 56 days) on a smaller remaining gap (`16.3pp`), while `M` is penalized by zero empirical device lift (`p_real = 0.10`).
* **Sensitivity drivers:** The value gap between `P` and `E` is driven primarily by `P`'s true effect size (`r`, Spearman `0.816`, tornado swing `$18.8k`) and `P`'s evidence probability (`p_real`, tornado swing `$13.2k`)—underscoring why instrumenting the payment leg before designing the UI intervention is the highest-leverage next step.

---

## Core Recommendations & Action Plan

| Priority | Action | Type | Expected Upside | Evidence | Timeline |
| :---: | :--- | :--- | :--- | :---: | :---: |
| **1** | **Filter automated traffic in dbt/BI reporting and block it at the site edge** | Data Hygiene / No Experiment | Corrects every `New`-visitor KPI; prevents chasing a phantom shipping drop. | **Strong** | Immediate |
| **2** | **Instrument `payment_info` → `purchase` diagnostics & exit feedback before building UI changes** | Telemetry & Research | Unlocks exact failure modes on the `~$39k–$49k` payment prize so engineering ships the right fix (`P`). | **High Leverage** | 1 Sprint |
| **3** | **Execute payment-leg intervention (`P`), optionally paired with info-form fix (`F`) if budget allows** | Direct Fix or A/B Test | `~$19.9k` expected quarterly decision value (`$39k–$49k` addressable pool); \~8-week test window (`96.5%` power). | **Medium-High** *(leak proven; cause pending telemetry)* | Next Quarter |
| **4** | **Deprioritize mobile-specific layout (`M`) and hold broad info-form redesign (`F`) until post-bot baseline stabilizes** | Roadmap Governance | Avoids low-power tests (`40.2%` on `F`) and zero-evidence UI bets (`M`). | **Strong** | Ongoing |

---

## Required Instrumentation Before Feature Selection or Experimentation

Because current logs do not distinguish whether abandonment occurs on the **payment-entry screen** or the **final order-review screen**, `payment_type` is `(not set)` across all sessions, and payment gateway decline codes and customer feedback are absent, **we gate specific UI feature selection on capturing four signals first**:

1. **Sub-Step Event Split (`view_payment_form` vs. `view_order_review`):** Separate drop-offs occurring during credential entry from drop-offs on the final summary screen after tax and totals appear.
2. **Payment Method & Gateway Error Telemetry:** Populate `payment_type` (card, Apple Pay, Google Pay, PayPal) and log client-side validation errors alongside processor decline codes (e.g., expired card, 3DS failure, unsupported payment method).
3. **Lightweight Checkout Exit Micro-Survey & Support Tagging:** Trigger a single-question prompt on checkout exit (*"What stopped you from completing your order today?"*) and tag checkout-related support tickets and reviews.
4. **Decision Gate (Direct Fix vs. A/B Experiment):**
   * If telemetry reveals **technical declines, browser bugs (e.g., `New + Windows + Chrome`), or missing payment methods**, ship the fix directly without an A/B test.
   * If telemetry reveals **review-screen hesitation or UX trade-offs**, launch the controlled A/B test on the payment leg (`P`) sized from this model.

---

## Limitations & Analytical Boundaries

* **Telemetry Blind Spots:** `payment_type`, `shipping_value`, and processor error events are unpopulated in the GA4 sample schema, preventing observational distinction between technical payment failures and final-screen price hesitation.
* **Judgmental Priors in Monte Carlo:** While session volumes, conversion rates, recovery discounts, and AOVs are measured from cleaned data, `p_real`, effect-size ranges (`r`, `g`), and dev-week effort distributions are explicitly labeled judgmental priors evaluated via sensitivity analysis.
* **Heuristic Bot Rules:** Sequence-matching and cadence flags catch repeated crawler scripts (`32.8%` of `New` shipping sessions), but single-run or randomized bots may remain in the residual `16.3pp` shipping gap.
* **Cross-Device Recovery Floor:** 14-day recovery rates (`24.2%` Returning, `14.8%` New) rely on `user_pseudo_id` and therefore represent conservative lower bounds where cross-device completions appear unrecovered.
* **Session Independence in Hypothesis Tests:** Proportion tests treat sessions as independent observations; because a single user can generate multiple sessions, $p$-values are slightly optimistic and used strictly for directional triage alongside effect sizes and confidence intervals.