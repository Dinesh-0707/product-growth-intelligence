-- Run against Google's public GA4 sample (BigQuery). One row per user session.
-- Real, obfuscated e-commerce data (Google Merchandise Store, Nov 2020 - Jan 2021).
-- It is NOT SaaS data and is never joined to the synthetic subscription tables.
with events as (
    select
        user_pseudo_id,
        (select value.int_value from unnest(event_params) where key = 'ga_session_id')        as session_id,
        (select value.int_value from unnest(event_params) where key = 'engagement_time_msec') as engagement_msec,
        parse_date('%Y%m%d', event_date)       as event_date,
        event_timestamp,
        event_name,
        traffic_source.source                  as first_source,
        traffic_source.medium                  as first_medium,
        device.category                        as device,
        geo.country                            as country,
        ecommerce.purchase_revenue_in_usd      as revenue
    from `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
    where _table_suffix between '20201101' and '20210131'
)
select
    user_pseudo_id,
    session_id,
    min(event_date)                                  as session_date,
    min(event_timestamp)                             as session_start_us,
    any_value(first_source)                          as first_source,
    any_value(first_medium)                          as first_medium,
    any_value(device)                                as device,
    any_value(country)                               as country,
    count(*)                                         as events,
    countif(event_name = 'page_view')                as page_views,
    countif(event_name = 'view_item')                as item_views,
    countif(event_name = 'view_search_results')      as searches,
    countif(event_name = 'add_to_cart')              as add_to_carts,
    countif(event_name = 'begin_checkout')           as checkouts,
    countif(event_name = 'purchase')                 as purchases,
    coalesce(sum(revenue), 0)                        as revenue,
    coalesce(sum(engagement_msec), 0) / 1000         as engagement_seconds
from events
group by user_pseudo_id, session_id
