select
    invoice_id,
    account_id,
    invoice_date::date as invoice_date,
    plan,
    seats::int         as seats,
    amount::numeric    as amount,
    status
from {{ source('raw', 'invoices') }}
