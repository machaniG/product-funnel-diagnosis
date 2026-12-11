-- Diagnosis Query to determine where inside checkout each top leak happens and how much revenue is lost per session.
-- identify the top candidates for Fix via Experiment vs. Deprioritize / Sunset)
SELECT 
  device_category,
  traffic_medium,
  visitor_type,
  SUM(sessions) AS sessions,
  SUM(add_to_cart_sessions) AS add_to_cart_sessions,
  SUM(begin_checkout_sessions) AS sum_begin_checkout_sessions,
  SUM(shipping_info_sessions) AS shipping_info_sessions,
  SUM(payment_info_sessions) AS payment_info_sessions,
  SUM(purchase_sessions) AS purchase_sessions,
  SUM(drop_after_cart_sessions) AS drop_after_cart_sessions,
  SUM(drop_in_checkout_sessions) AS drop_in_checkout_sessions,
  ROUND(SAFE_DIVIDE(SUM(purchase_sessions), SUM(begin_checkout_sessions)), 4) AS checkout_to_purchase_rate,
  ROUND(1 - SAFE_DIVIDE(SUM(purchase_sessions), SUM(begin_checkout_sessions)), 4) AS checkout_abandon_rate,
  ROUND(SUM(total_revenue_usd), 2) AS total_revenue_usd,
  ROUND(SAFE_DIVIDE(SUM(total_revenue_usd), SUM(sessions)), 4) AS revenue_per_session_usd
FROM `ds-portfolio-product.ds_portfolio_product.product_friction_segments` 
GROUP BY 1, 2, 3
HAVING sum_begin_checkout_sessions >= 50
ORDER BY drop_in_checkout_sessions DESC
LIMIT 50;