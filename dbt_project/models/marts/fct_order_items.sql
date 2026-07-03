with order_items as (
    select * from {{ ref('stg_order_items') }}
)

select
    order_item_id,
    order_id,
    product_id,
    quantity,
    unit_price_at_purchase,
    (quantity * unit_price_at_purchase)::decimal(12, 2) as line_total
from order_items
