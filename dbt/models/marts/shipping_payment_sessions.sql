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
    transaction_id,
    purchase_revenue_usd,
    shipping_value_usd,
    total_item_quantity,
    shipping_tier,
    page_location
  FROM {{ ref('stg_events') }}
  WHERE ga_session_id IS NOT NULL
),

session_milestones AS (
  SELECT
    user_pseudo_id,
    ga_session_id,
    ANY_VALUE(device_category) AS device_category,
    ANY_VALUE(operating_system) AS operating_system,
    ANY_VALUE(browser) AS browser,
    ANY_VALUE(country) AS country,
    ANY_VALUE(traffic_medium) AS traffic_medium,
    ANY_VALUE(visitor_type) AS visitor_type,

    MIN(CASE WHEN event_name = 'add_shipping_info' THEN event_timestamp END) AS first_shipping_ts,
    MIN(CASE WHEN event_name = 'add_payment_info' THEN event_timestamp END) AS first_payment_ts,
    MIN(CASE WHEN event_name = 'purchase' THEN event_timestamp END) AS first_purchase_ts,

    MAX(IF(event_name = 'add_shipping_info', 1, 0)) AS reached_shipping_info,
    MAX(IF(event_name = 'add_payment_info', 1, 0)) AS reached_payment_info,
    MAX(IF(event_name = 'purchase', 1, 0)) AS reached_purchase,

    COUNTIF(event_name = 'add_shipping_info') AS shipping_event_count,
    MAX(CASE WHEN event_name = 'add_shipping_info' THEN total_item_quantity END) AS items_at_shipping,
    MAX(CASE WHEN event_name = 'add_shipping_info' THEN shipping_value_usd END) AS shipping_cost_at_event,
    MAX(CASE WHEN event_name = 'purchase' THEN shipping_value_usd END) AS order_shipping_usd,
    MAX(CASE WHEN event_name = 'purchase' THEN purchase_revenue_usd END) AS order_revenue_usd,

    ANY_VALUE(CASE WHEN event_name = 'add_shipping_info' THEN shipping_tier END) AS shipping_tier
  FROM base_events
  GROUP BY 1, 2
  HAVING MAX(IF(event_name = 'add_shipping_info', 1, 0)) = 1
),

post_shipping_behavior AS (
  SELECT
    m.*,
    -- Did the shopper remove items or view cart/promo pages AFTER first add_shipping_info?
    MAX(CASE
      WHEN e.event_timestamp > m.first_shipping_ts AND e.event_name = 'remove_from_cart' THEN 1
      ELSE 0
    END) AS removed_items_after_shipping,
    MAX(CASE
      WHEN e.event_timestamp > m.first_shipping_ts
       AND e.event_name IN ('view_cart', 'view_item') THEN 1
      ELSE 0
    END) AS returned_to_cart_or_item_after_shipping,
    SAFE_DIVIDE(
      TIMESTAMP_DIFF(TIMESTAMP_MICROS(m.first_payment_ts), TIMESTAMP_MICROS(m.first_shipping_ts), SECOND),
      1.0
    ) AS sec_shipping_to_payment
  FROM session_milestones m
  LEFT JOIN base_events e
    ON m.user_pseudo_id = e.user_pseudo_id
   AND m.ga_session_id = e.ga_session_id
  GROUP BY
    m.user_pseudo_id, m.ga_session_id, m.device_category, m.operating_system,
    m.browser, m.country, m.traffic_medium, m.visitor_type,
    m.first_shipping_ts, m.first_payment_ts, m.first_purchase_ts,
    m.reached_shipping_info, m.reached_payment_info, m.reached_purchase,
    m.shipping_event_count, m.items_at_shipping, m.shipping_cost_at_event,
    m.order_shipping_usd, m.order_revenue_usd, m.shipping_tier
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
  COALESCE(shipping_tier, '(not set)') AS shipping_tier,
  items_at_shipping,
  shipping_event_count,
  IF(shipping_event_count > 1, 1, 0) AS had_shipping_retry,
  removed_items_after_shipping,
  returned_to_cart_or_item_after_shipping,
  sec_shipping_to_payment,
  reached_payment_info,
  reached_purchase,
  IF(reached_payment_info = 0, 1, 0) AS dropped_ship_to_payment,
  order_revenue_usd
FROM post_shipping_behavior
