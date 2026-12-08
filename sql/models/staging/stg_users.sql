select user_id, account_id, created_date::date as created_date, role
from {{ source('raw', 'users') }}
