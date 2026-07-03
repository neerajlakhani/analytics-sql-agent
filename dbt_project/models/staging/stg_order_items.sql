with source as (
    select * from {{ ref('order_items') }}
)

select
    order_item_id::bigint as order_item_id,
    order_id::bigint as order_id,
    product_id::bigint as product_id,
    quantity::integer as quantity,
    unit_price_at_purchase::decimal(10, 2) as unit_price_at_purchase
from source
