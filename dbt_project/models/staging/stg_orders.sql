with source as (
    select * from {{ ref('orders') }}
)

select
    order_id::bigint as order_id,
    customer_id::bigint as customer_id,
    order_date::date as order_date,
    lower(trim(status)) as status,
    lower(trim(order_channel)) as order_channel
from source
