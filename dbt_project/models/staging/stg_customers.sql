with source as (
    select * from {{ ref('customers') }}
)

select
    customer_id::bigint as customer_id,
    trim(first_name) as first_name,
    trim(last_name) as last_name,
    lower(trim(email)) as email,
    trim(country) as country,
    signup_date::date as signup_date,
    lower(trim(plan_tier)) as plan_tier
from source
