-- Fails (returns rows) if any of these invariants is broken.
select 'duplicate account-month' as failure, account_id
from {{ ref('fct_account_month') }}
group by account_id, month_index
having count(*) > 1

union all
select 'cancellation before day 30', c.account_id
from {{ ref('stg_cancellations') }} c
join {{ ref('stg_accounts') }} a using (account_id)
where c.cancelled_date < a.signup_date + 30

union all
select 'usage after cancellation', e.account_id
from {{ ref('stg_feature_events') }} e
join {{ ref('stg_cancellations') }} c using (account_id)
where e.event_date > c.cancelled_date

union all
select 'record after observation cutoff', account_id
from {{ ref('stg_invoices') }}
where invoice_date > date '{{ var("observation_cutoff") }}'

union all
select 'churn snapshot after cancellation', account_id
from {{ ref('fct_churn_snapshots') }}
where cancelled_date <= snapshot_date
