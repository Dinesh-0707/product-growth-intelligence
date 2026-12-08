-- Modelling table for churn: at the end of a billing period, will the account
-- cancel within the next three periods (90 days)?
-- A label exists only when the whole 90-day window has been observed, for
-- churners and survivors alike, so recent churners are not over-represented.
select
    m.account_id,
    m.month_index,
    m.period_end                                           as snapshot_date,
    a.channel,
    a.company_size,
    a.industry,
    m.plan,
    a.has_technical_admin::int                             as has_technical_admin,
    m.seats,
    m.mrr,
    m.events,
    m.active_users,
    m.active_days,
    m.features_used,
    coalesce(m.events_prev, 0)                             as events_prev,
    m.events / (coalesce(m.events_avg_prev3, m.events) + 1.0) as usage_trend,
    m.active_days_avg3,
    m.tickets_3m,
    m.unresolved_3m,
    m.failed_payments_3m,
    m.seats_added,
    e.adopted_dashboards,
    e.adopted_reports,
    e.adopted_integrations,
    e.adopted_automation,
    e.adopted_api_access,
    e.adopted_collaboration,
    m.cancelled_date,
    case
        when m.period_end + 90 <= date '{{ var("observation_cutoff") }}'
            then (m.cancelled_date is not null and m.cancelled_date <= m.period_end + 90)::int
    end                                                    as churn_90d
from {{ ref('fct_account_month') }} m
join {{ ref('stg_accounts') }} a using (account_id)
join {{ ref('fct_account_early') }} e using (account_id)
where m.month_index >= 1
  and m.is_complete
  and (m.cancelled_date is null or m.cancelled_date > m.period_end)
