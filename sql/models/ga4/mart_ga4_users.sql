-- "First session" means first session inside the three-month sample. Some of
-- these users will have visited before it started.
{{ config(materialized='table') }}

with ranked as (
    select *, row_number() over (partition by user_pseudo_id order by session_start_us, session_key) as n
    from {{ ref('stg_ga4_sessions') }}
),
first as (select * from ranked where n = 1),
later as (
    select
        f.user_pseudo_id,
        count(r.session_key)                          as sessions_14d,
        coalesce(sum(r.purchases), 0)                 as purchases_14d,
        coalesce(sum(r.revenue), 0)                   as revenue_14d
    from first f
    left join ranked r
      on r.user_pseudo_id = f.user_pseudo_id and r.n > 1 and r.session_date <= f.session_date + 14
    group by 1
),
bounds as (select max(session_date) as last_date from {{ ref('stg_ga4_sessions') }})

select
    f.user_pseudo_id,
    f.session_date                 as first_date,
    f.channel,
    f.device,
    f.country,
    f.events,
    f.page_views,
    f.item_views,
    f.searches,
    f.add_to_carts,
    f.checkouts,
    f.purchases                    as first_session_purchases,
    f.revenue                      as first_session_revenue,
    f.engagement_seconds,
    (l.sessions_14d > 0)::int      as returned_14d,
    (l.purchases_14d > 0)::int     as purchased_later_14d,
    f.revenue + l.revenue_14d      as revenue_total_14d
from first f
join later l using (user_pseudo_id)
cross join bounds b
where f.session_date <= b.last_date - 14   -- everyone gets the full 14-day window
