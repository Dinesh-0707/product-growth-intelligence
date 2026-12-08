select account_id, cancelled_date::date as cancelled_date, reason
from {{ source('raw', 'cancellations') }}
