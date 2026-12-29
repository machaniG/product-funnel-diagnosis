# Product Diagnostic, Monitoring and Follow-up 

## Business Context

The product manager wanted a monitoring view she would open every week and immediately answer the key questions:
1. Is the product healthy
2. Where do users fall out
3. Who comes back, and 
4. What do successful users do differently?

## Solution

I created self-updating analytical marts in bigquery using dbt, connected the marts to Looker Studio and designed executive BI dashoards with daily automatic refreshing to help the product manager monitor the key metrics without needing an analyst. 


## 1. Product Health:	Is the product healthy?

This is a high-traffic, low-loyalty store where most visitors are new, visit about once, and convert at roughly 1.3–1.4% whatever device they use. Growth opportunity is therefore in the first visit and the checkout, not about device or habit.

![Product health](assets/page1.png)


Analysis of shows

- **Mostly one-time visitors:** 268k users generated 357.8k sessions, about 1.3 sessions per user. About 72% of sessions are from new visitors (returning share is 27.6%).
- **Low habit:** stickiness is 2–8%, so on a typical day only a small slice of the month's users is active. That's normal for a store, but it means little repeat usage to build on.
- **Conversion is flat:** 1.3–1.4% on desktop, mobile and tablet, so device isn't the lever.
- **Channel quality differs more than device does:** referral traffic earns the most per session of any identifiable source, and paid search the least.
- **Clean data:** automated traffic is only 0.65% of all sessions, so the top-level numbers are trustworthy.


If the device does not matter and the typical visitor is new, the next question is where those visitors fall out of the purchase flow. 

----

## 2. Funnel and Journey: Where do users fall out?

Users fall out mostly before the info page. Of visitors who view the basket, 12% of new and 27% of returning visitors buy. About 62% of that gap opens between the basket and the info page, 28% between info and payment, and 9% at payment. The stalls at the basket and sign-in pages are real shoppers who rarely return. Automated traffic had made the info step look far worse than it is: new-visitor conversion there moves from 44% to 65% once it's removed.

![Funnel and journey](assets/page2.png)

---

## 3. Return and behavior:	Who comes back, and what do successful users do?

**Few users return, about 4% the following week**. About half of new buyers purchase in their first session, and the rest come back first. Reaching the basket on a first visit goes with a 4.6% chance of buying later, against 0.5% otherwise. Search and promotion clicks don't go with higher conversion among long sessions.

![Return behavior](assets/page3.png)

---

[Looker Studio link](https://datastudio.google.com/s/sNb7TNUgTTk)

---

## Part 2: 

This section answers: A growth team can run about two experiments next quarter. Where do high-intent shoppers fall 
out of checkout, which two fixes should be tested first, and what is each worth? 

[Part 2 link](https://github.com/machaniG/product-funnel-diagnosis) 