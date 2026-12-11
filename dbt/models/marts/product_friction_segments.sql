{{ config(materialized='table') }}

select
    device_category,
    operating_system,
    traffic_medium,
    case when is_new_user_session = 1 then 'New' else 'Returning' end as visitor_type,

    count(*) as sessions,
    count(distinct user_pseudo_id) as users,

    sum(reached_view_item) as view_item_sessions,
    sum(reached_add_to_cart) as add_to_cart_sessions,
    sum(reached_begin_checkout) as begin_checkout_sessions,
    sum(reached_shipping_info) as shipping_info_sessions,
    sum(reached_payment_info) as payment_info_sessions,
    sum(reached_purchase) as purchase_sessions,

    sum(had_remove_from_cart) as cart_removal_sessions,
    sum(dropped_after_add_to_cart) as drop_after_cart_sessions,
    sum(dropped_in_checkout) as drop_in_checkout_sessions,

    round(sum(session_revenue_usd), 2) as total_revenue_usd,
    round(safe_divide(sum(session_revenue_usd), count(*)), 4) as revenue_per_session_usd,

    round(safe_divide(sum(reached_add_to_cart), nullif(sum(reached_view_item), 0)), 4) as item_to_cart_rate,
    round(safe_divide(sum(reached_begin_checkout), nullif(sum(reached_add_to_cart), 0)), 4) as cart_to_checkout_rate,
    round(safe_divide(sum(reached_purchase), nullif(sum(reached_begin_checkout), 0)), 4) as checkout_to_purchase_rate,
    round(safe_divide(sum(dropped_in_checkout), nullif(sum(reached_begin_checkout), 0)), 4) as checkout_abandon_rate
from {{ ref('int_sessions') }}
group by
    device_category,
    operating_system,
    traffic_medium,
    visitor_type
having count(*) >= {{ var('min_segment_sessions') }}
