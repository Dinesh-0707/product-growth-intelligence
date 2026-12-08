select
    account_id,
    change_date::date as change_date,
    old_plan,
    new_plan,
    old_seats::int    as old_seats,
    new_seats::int    as new_seats
from {{ source('raw', 'plan_changes') }}
