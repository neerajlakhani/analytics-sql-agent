with customers as (
    select * from {{ ref('stg_customers') }}
)

select
    customer_id,
    first_name || ' ' || last_name as customer_name,
    email,
    country,
    signup_date,
    plan_tier,
    date_diff('day', signup_date, current_date) as customer_tenure_days
from customers
