with months as (
    select generate_series(date '2024-01-01', date '{{ var("observation_cutoff") }}', interval '1 month')::date as month
)
select
    m.month,
    (select count(*) from {{ ref('stg_accounts') }} a
      where date_trunc('month', a.signup_date) = m.month)                 as new_accounts,
    (select count(*) from {{ ref('stg_cancellations') }} c
      where date_trunc('month', c.cancelled_date) = m.month)              as cancellations,
    count(distinct am.account_id)                                         as active_accounts,
    coalesce(sum(am.mrr), 0)                                              as mrr
from months m
left join {{ ref('fct_account_month') }} am
  on (m.month + interval '1 month - 1 day')::date between am.period_start and am.period_end
 and (am.cancelled_date is null or am.cancelled_date > (m.month + interval '1 month - 1 day')::date)
group by 1
order by 1
