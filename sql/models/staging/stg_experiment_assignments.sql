select account_id, experiment, arm, assigned_date::date as assigned_date
from {{ source('raw', 'experiment_assignments') }}
