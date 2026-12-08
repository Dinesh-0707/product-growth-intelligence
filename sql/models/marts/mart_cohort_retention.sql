-- Logo retention by signup month. A cell is reported only when every account in
-- the cohort has had the chance to reach that month.
with cohorts as (
    select account_id, date_trunc('month', signup_date)::date as cohort_month,
           signup_date, tenure_days, churned
    from {{ ref('fct_account_early') }}
),
months as (select generate_series(0, 12) as month_number)

select
    c.cohort_month,
    m.month_number,
    count(*)                                                              as accounts,
    avg((c.churned = 0 or c.tenure_days >= 30 * (m.month_number + 1))::int) as retention
from cohorts c
cross join months m
group by 1, 2
having max(c.signup_date) + 30 * (max(m.month_number) + 1) <= date '{{ var("observation_cutoff") }}'
