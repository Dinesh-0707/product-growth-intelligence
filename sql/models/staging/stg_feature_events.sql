-- The source contains exact duplicate rows (simulated double delivery).
select distinct
    event_id,
    account_id,
    user_id,
    event_date::date  as event_date,
    feature,
    event_count::int  as event_count
from {{ source('raw', 'feature_events') }}
