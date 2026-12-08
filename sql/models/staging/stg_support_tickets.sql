select
    ticket_id,
    account_id,
    opened_date::date          as opened_date,
    category,
    resolved::boolean          as resolved,
    hours_to_response::numeric as hours_to_response
from {{ source('raw', 'support_tickets') }}
