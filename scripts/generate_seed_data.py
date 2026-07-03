"""Generate a small, reproducible synthetic e-commerce dataset as dbt seed CSVs.

Run once: `python scripts/generate_seed_data.py`
Output already committed to dbt_project/seeds/, so re-running is optional
unless you want to regenerate with different volumes.
"""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

from faker import Faker

SEED_VALUE = 42
N_CUSTOMERS = 200
N_PRODUCTS = 30
N_ORDERS = 1500
SIGNUP_START = date(2023, 1, 1)
SIGNUP_END = date(2026, 6, 30)

random.seed(SEED_VALUE)
fake = Faker()
Faker.seed(SEED_VALUE)

OUT_DIR = Path(__file__).resolve().parent.parent / "dbt_project" / "seeds"
OUT_DIR.mkdir(parents=True, exist_ok=True)

COUNTRIES = ["Germany", "France", "Netherlands", "Austria", "Switzerland", "Poland", "Spain"]
PLAN_TIERS = ["free", "starter", "pro", "enterprise"]
CATEGORIES = ["Electronics", "Home & Garden", "Sports", "Books", "Toys", "Apparel"]
ORDER_STATUSES = ["completed", "completed", "completed", "completed", "refunded", "cancelled"]
CHANNELS = ["web", "mobile_app", "marketplace"]


def random_date(start: date, end: date) -> date:
    delta_days = (end - start).days
    return start + timedelta(days=random.randint(0, delta_days))


def generate_customers():
    rows = []
    for i in range(1, N_CUSTOMERS + 1):
        signup = random_date(SIGNUP_START, SIGNUP_END)
        rows.append({
            "customer_id": i,
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "email": fake.unique.email(),
            "country": random.choice(COUNTRIES),
            "signup_date": signup.isoformat(),
            "plan_tier": random.choices(PLAN_TIERS, weights=[35, 30, 25, 10])[0],
        })
    return rows


def generate_products():
    rows = []
    for i in range(1, N_PRODUCTS + 1):
        rows.append({
            "product_id": i,
            "product_name": fake.unique.catch_phrase(),
            "category": random.choice(CATEGORIES),
            "unit_price": round(random.uniform(5.0, 500.0), 2),
            "is_active": random.choices([True, False], weights=[85, 15])[0],
        })
    return rows


def generate_orders(customers):
    rows = []
    for i in range(1, N_ORDERS + 1):
        customer = random.choice(customers)
        signup = date.fromisoformat(customer["signup_date"])
        order_date = random_date(max(signup, SIGNUP_START), SIGNUP_END)
        rows.append({
            "order_id": i,
            "customer_id": customer["customer_id"],
            "order_date": order_date.isoformat(),
            "status": random.choice(ORDER_STATUSES),
            "order_channel": random.choice(CHANNELS),
        })
    return rows


def generate_order_items(orders, products):
    rows = []
    item_id = 1
    for order in orders:
        n_items = random.randint(1, 5)
        chosen_products = random.sample(products, k=min(n_items, len(products)))
        for product in chosen_products:
            rows.append({
                "order_item_id": item_id,
                "order_id": order["order_id"],
                "product_id": product["product_id"],
                "quantity": random.randint(1, 4),
                "unit_price_at_purchase": product["unit_price"],
            })
            item_id += 1
    return rows


def write_csv(filename: str, rows: list[dict]):
    path = OUT_DIR / filename
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} rows -> {path}")


def main():
    customers = generate_customers()
    products = generate_products()
    orders = generate_orders(customers)
    order_items = generate_order_items(orders, products)

    write_csv("customers.csv", customers)
    write_csv("products.csv", products)
    write_csv("orders.csv", orders)
    write_csv("order_items.csv", order_items)


if __name__ == "__main__":
    main()
