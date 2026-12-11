{{ config(materialized='view') }}

with source_events as (
    select
        event_date,
        event_timestamp,
        event_name,
        user_pseudo_id,
        device.category as device_category,
        device.operating_system as operating_system,
        device.web_info.browser as browser,
        geo.country as country,
        traffic_source.source as traffic_source,
        traffic_source.medium as traffic_medium,
        ecommerce.purchase_revenue_in_usd as purchase_revenue_usd,
        ecommerce.tax_value_in_usd as tax_value_usd,
        ecommerce.shipping_value_in_usd as shipping_value_usd,
        ecommerce.total_item_quantity as total_item_quantity,
        ecommerce.transaction_id as transaction_id,
        event_params
    from {{ source('ga4_ecommerce', 'events') }}
    where _table_suffix between '{{ var("ga4_start_date") }}' and '{{ var("ga4_end_date") }}'
)

select
    event_date,
    timestamp_micros(event_timestamp) as event_ts,
    date(timestamp_micros(event_timestamp)) as event_utc_date,
    event_timestamp,
    event_name,
    user_pseudo_id,
    case
        when (
            select ep.value.int_value
            from unnest(event_params) as ep
            where ep.key = 'ga_session_number'
        ) = 1 then 'New'
        else 'Returning'
    end as visitor_type,
    (
        select ep.value.int_value
        from unnest(event_params) as ep
        where ep.key = 'ga_session_id'
    ) as ga_session_id,
    (
        select ep.value.string_value
        from unnest(event_params) as ep
        where ep.key = 'page_location'
    ) as page_location,
    (
        select ep.value.string_value
        from unnest(event_params) as ep
        where ep.key = 'shipping_tier'
    ) as shipping_tier,
    (
        select ep.value.string_value
        from unnest(event_params) as ep
        where ep.key = 'payment_type'
    ) as payment_type,
    (
        select ep.value.string_value
        from unnest(event_params) as ep
        where ep.key = 'coupon'
    ) as coupon_code,
    device_category,
    operating_system,
    browser,
    country,
    traffic_source,
    traffic_medium,
    transaction_id,
    coalesce(purchase_revenue_usd, 0.0) as purchase_revenue_usd,
    tax_value_usd,
    shipping_value_usd,
    total_item_quantity,
    event_params
from source_events
