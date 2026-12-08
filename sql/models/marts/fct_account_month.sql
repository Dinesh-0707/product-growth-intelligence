-- One row per account per 30-day billing period that was invoiced.
-- Trailing features only look backwards, so a row is a valid as-of snapshot
-- at period_end.
with periods as (
    select
        i.account_id,
        ((i.invoice_date - a.signup_date) / 30)  as month_index,
        i.invoice_date                           as period_start,
        i.invoice_date + 29                      as period_end,
        i.plan,
        i.seats,
        i.amount                                 as mrr,
        (i.status = 'failed')::int               as failed_payment
    from {{ ref('stg_invoices') }} i
    join {{ ref('stg_accounts') }} a using (account_id)
),

usage as (
    select
        e.account_id,
        ((e.event_date - a.signup_date) / 30)    as month_index,
        sum(e.event_count)                       as events,
        count(distinct e.user_id)                as active_users,
        count(distinct e.event_date)             as active_days,
        count(distinct e.feature)                as features_used
    from {{ ref('stg_feature_events') }} e
    join {{ ref('stg_accounts') }} a using (account_id)
    group by 1, 2
),

support as (
    select
        t.account_id,
        ((t.opened_date - a.signup_date) / 30)   as month_index,
        count(*)                                 as tickets,
        count(*) filter (where not t.resolved)   as unresolved_tickets
    from {{ ref('stg_support_tickets') }} t
    join {{ ref('stg_accounts') }} a using (account_id)
    group by 1, 2
),

joined as (
    select
        p.*,
        coalesce(u.events, 0)              as events,
        coalesce(u.active_users, 0)        as active_users,
        coalesce(u.active_days, 0)         as active_days,
        coalesce(u.features_used, 0)       as features_used,
        coalesce(s.tickets, 0)             as tickets,
        coalesce(s.unresolved_tickets, 0)  as unresolved_tickets,
        (c.cancelled_date between p.period_start and p.period_end) is true as cancelled_in_period,
        c.cancelled_date
    from periods p
    left join usage u using (account_id, month_index)
    left join support s using (account_id, month_index)
    left join {{ ref('stg_cancellations') }} c using (account_id)
)

select
    j.*,
    (j.period_end <= date '{{ var("observation_cutoff") }}')                      as is_complete,
    lag(events) over w                                                            as events_prev,
    avg(events) over (w rows between 3 preceding and 1 preceding)                 as events_avg_prev3,
    avg(active_days) over (w rows between 2 preceding and current row)            as active_days_avg3,
    sum(tickets) over (w rows between 2 preceding and current row)                as tickets_3m,
    sum(unresolved_tickets) over (w rows between 2 preceding and current row)     as unresolved_3m,
    sum(failed_payment) over (w rows between 2 preceding and current row)         as failed_payments_3m,
    seats - first_value(seats) over w                                             as seats_added
from joined j
window w as (partition by account_id order by month_index)
