select
    account_id,
    signup_date::date                    as signup_date,
    lower(channel)                       as channel,
    company_size,
    coalesce(industry, 'unknown')        as industry,
    initial_plan,
    initial_seats::int                   as initial_seats,
    has_technical_admin::boolean         as has_technical_admin,
    acquisition_cost::numeric            as acquisition_cost
from {{ source('raw', 'accounts') }}
