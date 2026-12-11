{{ config(materialized='table') }}

WITH base_events AS (
  SELECT
    user_pseudo_id,
    ga_session_id,
    event_name,
    event_timestamp,
    device_category,
    operating_system,
    browser,
    country,
    traffic_medium,
    visitor_type,
    purchase_revenue_usd,
    tax_value_usd,
    shipping_value_usd,
    total_item_quantity,
    payment_type,
    coupon_code
  FROM {{ ref('stg_events') }}
  WHERE ga_session_id IS NOT NULL
),

payment_sessions AS (
  SELECT
    user_pseudo_id,
    ga_session_id,
    ANY_VALUE(device_category) AS device_category,
    ANY_VALUE(operating_system) AS operating_system,
    ANY_VALUE(browser) AS browser,
    ANY_VALUE(country) AS country,
    ANY_VALUE(traffic_medium) AS traffic_medium,
    ANY_VALUE(visitor_type) AS visitor_type,

    MIN(CASE WHEN event_name = 'add_payment_info' THEN event_timestamp END) AS first_payment_ts,
    MIN(CASE WHEN event_name = 'purchase' THEN event_timestamp END) AS first_purchase_ts,

    MAX(IF(event_name = 'add_payment_info', 1, 0)) AS reached_payment_info,
    MAX(IF(event_name = 'purchase', 1, 0)) AS reached_purchase,

    COUNTIF(event_name = 'add_payment_info') AS payment_event_count,
    MAX(CASE WHEN event_name = 'add_payment_info' THEN total_item_quantity END) AS items_at_payment,
    MAX(CASE WHEN event_name = 'purchase' THEN purchase_revenue_usd END) AS order_revenue_usd,
    MAX(CASE WHEN event_name = 'purchase' THEN tax_value_usd END) AS order_tax_usd,
    MAX(CASE WHEN event_name = 'purchase' THEN shipping_value_usd END) AS order_shipping_usd,

    ANY_VALUE(CASE WHEN event_name = 'add_payment_info' THEN payment_type END) AS payment_type,
    MAX(IF(event_name = 'select_promotion' OR coupon_code IS NOT NULL, 1, 0)) AS used_or_viewed_promo
  FROM base_events
  GROUP BY 1, 2
  HAVING MAX(IF(event_name = 'add_payment_info', 1, 0)) = 1
),

post_payment_behavior AS (
  SELECT
    p.*,
    MAX(CASE
      WHEN e.event_timestamp > p.first_payment_ts AND e.event_name = 'remove_from_cart' THEN 1
      ELSE 0
    END) AS removed_items_after_payment,
    MAX(CASE
      WHEN e.event_timestamp > p.first_payment_ts AND e.event_name = 'view_cart' THEN 1
      ELSE 0
    END) AS returned_to_cart_after_payment,
    SAFE_DIVIDE(
      TIMESTAMP_DIFF(TIMESTAMP_MICROS(p.first_purchase_ts), TIMESTAMP_MICROS(p.first_payment_ts), SECOND),
      1.0
    ) AS sec_payment_to_purchase
  FROM payment_sessions p
  LEFT JOIN base_events e
    ON p.user_pseudo_id = e.user_pseudo_id
   AND p.ga_session_id = e.ga_session_id
  GROUP BY
    p.user_pseudo_id, p.ga_session_id, p.device_category, p.operating_system,
    p.browser, p.country, p.traffic_medium, p.visitor_type,
    p.first_payment_ts, p.first_purchase_ts, p.reached_payment_info,
    p.reached_purchase, p.payment_event_count, p.items_at_payment,
    p.order_revenue_usd, p.order_tax_usd, p.order_shipping_usd,
    p.payment_type, p.used_or_viewed_promo
)

SELECT
  user_pseudo_id,
  ga_session_id,
  device_category,
  operating_system,
  browser,
  country,
  traffic_medium,
  visitor_type,
  COALESCE(payment_type, '(not set)') AS payment_type,
  items_at_payment,
  payment_event_count,
  IF(payment_event_count > 1, 1, 0) AS had_payment_retry,
  used_or_viewed_promo,
  removed_items_after_payment,
  returned_to_cart_after_payment,
  sec_payment_to_purchase,
  reached_purchase,
  IF(reached_purchase = 0, 1, 0) AS dropped_pay_to_purchase,
  order_revenue_usd,
  first_payment_ts
FROM post_payment_behavior
