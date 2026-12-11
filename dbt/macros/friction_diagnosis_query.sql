-- queries product_friction_segments marts to spot where high volume meets high drop-off 
-- or weak revenue per session 
select
    device_category,
    traffic_medium,
    visitor_type,
    sessions,
    begin_checkout_sessions,
    checkout_abandon_rate,
    revenue_per_session_usd,
    total_revenue_usd
from `ds-portfolio-product.ds_portfolio_product.product_friction_segments`
order by drop_in_checkout_sessions desc
limit 15;
