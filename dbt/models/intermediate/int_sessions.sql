{{ config(
    materialized='table',
    partition_by={
        'field': 'session_date',
        'data_type': 'date',
        'granularity': 'day'
    },
    cluster_by=['device_category', 'traffic_medium']
) }}

with keyed_events as (
    select
        *,
        concat(user_pseudo_id, '-', cast(ga_session_id as string)) as session_key
    from {{ ref('stg_events') }}
    where ga_session_id is not null
      and event_name in (
          {% for ev in var('funnel_events') %}
              '{{ ev }}'{% if not loop.last %}, {% endif %}
          {% endfor %}
      )
),

session_rollup as (
    select
        session_key,
        user_pseudo_id,
        ga_session_id,
        min(event_utc_date) as session_date,
        min(event_ts) as session_start_ts,
        max(event_ts) as session_end_ts,

        array_agg(device_category ignore nulls order by event_ts asc limit 1)[safe_offset(0)] as device_category,
        array_agg(operating_system ignore nulls order by event_ts asc limit 1)[safe_offset(0)] as operating_system,
        array_agg(browser ignore nulls order by event_ts asc limit 1)[safe_offset(0)] as browser,
        array_agg(traffic_source ignore nulls order by event_ts asc limit 1)[safe_offset(0)] as traffic_source,
        array_agg(traffic_medium ignore nulls order by event_ts asc limit 1)[safe_offset(0)] as traffic_medium,

        max(case when event_name = 'first_visit' then 1 else 0 end) as is_new_user_session,
        max(case when event_name = 'view_item' then 1 else 0 end) as reached_view_item,
        max(case when event_name = 'add_to_cart' then 1 else 0 end) as reached_add_to_cart,
        max(case when event_name = 'remove_from_cart' then 1 else 0 end) as had_remove_from_cart,
        max(case when event_name = 'view_cart' then 1 else 0 end) as reached_view_cart,
        max(case when event_name = 'begin_checkout' then 1 else 0 end) as reached_begin_checkout,
        max(case when event_name = 'add_shipping_info' then 1 else 0 end) as reached_shipping_info,
        max(case when event_name = 'add_payment_info' then 1 else 0 end) as reached_payment_info,
        max(case when event_name = 'purchase' then 1 else 0 end) as reached_purchase,

        countif(event_name = 'page_view') as page_views,
        countif(event_name = 'view_item') as item_views,
        countif(event_name = 'add_to_cart') as add_to_cart_events,
        sum(case when event_name = 'purchase' then purchase_revenue_usd else 0.0 end) as session_revenue_usd
    from keyed_events
    group by
        session_key,
        user_pseudo_id,
        ga_session_id
)

select
    *,
    case when reached_add_to_cart = 1 and reached_begin_checkout = 0 then 1 else 0 end as dropped_after_add_to_cart,
    case when reached_begin_checkout = 1 and reached_purchase = 0 then 1 else 0 end as dropped_in_checkout
from session_rollup
