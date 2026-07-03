with orders as (
    select * from {{ ref('stg_orders') }}
),

customers as (
    select * from {{ ref('dim_customers') }}
),

order_items as (
    select * from {{ ref('fct_order_items') }}
),

order_totals as (
    select
        order_id,
        sum(line_total) as revenue,
        sum(quantity) as item_count
    from order_items
    group by order_id
)

select
    o.order_id,
    o.customer_id,
    c.country as customer_country,
    c.plan_tier as customer_plan_tier,
    o.order_date,
    o.status,
    o.order_channel,
    coalesce(t.revenue, 0)::decimal(12, 2) as revenue,
    coalesce(t.item_count, 0) as item_count
from orders o
left join customers c on o.customer_id = c.customer_id
left join order_totals t on o.order_id = t.order_id
