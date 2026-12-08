-- One row per account: signup attributes, early behaviour in fixed windows and
-- later outcomes. Windows are days since signup (day 0 = signup date).
--   d0_2   : features available for activation prediction
--   d0_13  : activation label window
--   d0_29  : features available at the day-30 landmark
--   day 30+: outcomes
with events as (
    select e.*, e.event_date - a.signup_date as day
    from {{ ref('stg_feature_events') }} e
    join {{ ref('stg_accounts') }} a using (account_id)
    where e.event_date - a.signup_date between 0 and 29
),

early as (
    select
        account_id,
        coalesce(sum(event_count) filter (where day <= 2), 0)           as events_d0_2,
        count(distinct event_date) filter (where day <= 2)              as active_days_d0_2,
        count(distinct user_id) filter (where day <= 2)                 as active_users_d0_2,
        count(distinct feature) filter (where day <= 2)                 as features_used_d0_2,
        {% for f in ['dashboards', 'reports', 'integrations', 'automation', 'api_access', 'collaboration'] %}
        coalesce(max((feature = '{{ f }}' and day <= 2)::int), 0)       as used_{{ f }}_d0_2,
        coalesce(max((feature = '{{ f }}')::int), 0)                    as adopted_{{ f }},
        {% endfor %}
        count(distinct event_date) filter (where day <= 13)             as active_days_d0_13,
        count(distinct user_id) filter (where day <= 13)                as active_users_d0_13,
        coalesce(max((feature in ('integrations', 'automation', 'dashboards') and day <= 13)::int), 0)
                                                                        as used_core_d0_13,
        coalesce(sum(event_count), 0)                                   as events_d0_29,
        count(distinct event_date)                                      as active_days_d0_29,
        count(distinct user_id)                                         as active_users_d0_29
    from events
    group by account_id
),

tickets as (
    select t.account_id,
           count(*)                               as tickets_d0_29,
           count(*) filter (where not t.resolved) as unresolved_d0_29
    from {{ ref('stg_support_tickets') }} t
    join {{ ref('stg_accounts') }} a using (account_id)
    where t.opened_date - a.signup_date between 0 and 29
    group by 1
),

revenue as (
    select
        i.account_id,
        sum(i.amount) filter (where i.status = 'paid' and i.invoice_date - a.signup_date between 30 and 389)
            as revenue_m1_12,
        sum(i.amount) filter (where i.status = 'paid') as revenue_to_date
    from {{ ref('stg_invoices') }} i
    join {{ ref('stg_accounts') }} a using (account_id)
    group by 1
),

expansion as (
    select p.account_id, min(p.change_date) as first_expansion_date
    from {{ ref('stg_plan_changes') }} p
    group by 1
)

select
    a.*,
    a.initial_seats * pl.price_per_seat::numeric                  as initial_mrr,
    x.arm                                                         as experiment_arm,
    {{ early_columns() }},
    coalesce(t.tickets_d0_29, 0)                                  as tickets_d0_29,
    coalesce(t.unresolved_d0_29, 0)                               as unresolved_d0_29,

    case when a.signup_date + 13 <= date '{{ var("observation_cutoff") }}' then
        (e.active_days_d0_13 >= 3 and e.active_users_d0_13 >= 2 and e.used_core_d0_13 = 1)::int
    end                                                           as activated,

    c.cancelled_date,
    (c.cancelled_date is not null)::int                           as churned,
    coalesce(c.cancelled_date, date '{{ var("observation_cutoff") }}') - a.signup_date as tenure_days,

    case when a.signup_date + 210 <= date '{{ var("observation_cutoff") }}' then
        (c.cancelled_date is null or c.cancelled_date - a.signup_date >= 210)::int
    end                                                           as retained_6m,
    case when a.signup_date + 210 <= date '{{ var("observation_cutoff") }}' then
        (x2.first_expansion_date is not null and x2.first_expansion_date - a.signup_date < 210)::int
    end                                                           as expanded_6m,
    case when a.signup_date + 390 <= date '{{ var("observation_cutoff") }}' then
        coalesce(r.revenue_m1_12, 0) * {{ var("gross_margin") }}
    end                                                           as margin_m1_12,
    coalesce(r.revenue_to_date, 0) * {{ var("gross_margin") }}    as margin_to_date
from {{ ref('stg_accounts') }} a
join {{ source('raw', 'plans') }} pl on pl.plan = a.initial_plan
join early e using (account_id)
left join tickets t using (account_id)
left join revenue r using (account_id)
left join expansion x2 using (account_id)
left join {{ ref('stg_cancellations') }} c using (account_id)
left join {{ ref('stg_experiment_assignments') }} x using (account_id)
