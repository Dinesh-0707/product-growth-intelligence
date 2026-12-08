{{ config(materialized='view') }}

select
    user_pseudo_id::text || '-' || session_id::bigint::text as session_key,
    user_pseudo_id::text                 as user_pseudo_id,
    session_date::date                   as session_date,
    session_start_us::bigint             as session_start_us,
    -- The sample is obfuscated: several values are placeholders, not channels.
    case
        when first_medium = 'organic'  then 'organic_search'
        when first_medium = 'cpc'      then 'paid_search'
        when first_medium = 'referral' then 'referral'
        when first_medium = '(none)'   then 'direct'
        else 'unknown_or_obfuscated'
    end                                  as channel,
    coalesce(device, 'unknown')          as device,
    coalesce(nullif(country, ''), 'unknown') as country,
    events::int                          as events,
    page_views::int                      as page_views,
    item_views::int                      as item_views,
    searches::int                        as searches,
    add_to_carts::int                    as add_to_carts,
    checkouts::int                       as checkouts,
    purchases::int                       as purchases,
    greatest(revenue::numeric, 0)        as revenue,
    engagement_seconds::numeric          as engagement_seconds
from {{ source('raw_ga4', 'sessions') }}
where session_id is not null and user_pseudo_id is not null
