with source as (
    select * from {{ ref('products') }}
)

select
    product_id::bigint as product_id,
    trim(product_name) as product_name,
    trim(category) as category,
    unit_price::decimal(10, 2) as unit_price,
    is_active::boolean as is_active
from source
