{% macro early_columns() %}
    e.events_d0_2, e.active_days_d0_2, e.active_users_d0_2, e.features_used_d0_2,
    {% for f in ['dashboards', 'reports', 'integrations', 'automation', 'api_access', 'collaboration'] -%}
    e.used_{{ f }}_d0_2, e.adopted_{{ f }},
    {% endfor -%}
    e.active_days_d0_13, e.active_users_d0_13, e.used_core_d0_13,
    e.events_d0_29, e.active_days_d0_29, e.active_users_d0_29
{% endmacro %}
