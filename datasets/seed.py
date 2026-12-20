"""Deterministic, fictional Meridian Supply retail dataset."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from random import Random
from typing import Any

DATASET_VERSION = "meridian-retail-v1"
SEED = 3162026
START_DATE = date(2022, 1, 1)
REFERENCE_DATE = date(2026, 1, 1)
BASE_ORDERS = 66_000

REGIONS = (
    (1, "North", "Americas"), (2, "South", "Americas"), (3, "Europe", "EMEA"),
    (4, "Asia Pacific", "APAC"), (5, "West", "Americas"),
)
CATALOG = {
    "Electronics": ("Arc Headphones", "Orbit Dock", "Nova Camera", "Pulse Speaker", "Link Charger"),
    "Home & Living": ("Linen Throw", "Field Kettle", "Studio Lamp", "Slat Tray", "Bloom Planter"),
    "Apparel": ("Alpine Jacket", "Canvas Sneaker", "Everyday Tee", "Merino Crew", "Tempo Shorts"),
    "Outdoor": ("Ridge Pack", "Cairn Tent", "Trail Bottle", "Ember Stove", "Cloud Hammock"),
    "Beauty": ("Dew Serum", "Mineral Wash", "Slate Balm", "Mist Oil", "Soft Brush"),
    "Office": ("Frame Stand", "Focus Notebook", "Atlas Keyboard", "Grid Mat", "Paper Desk Set"),
}
CAMPAIGNS = (
    ("Search Always-on", "Paid Search", 5_900),
    ("Lifecycle Studio", "Email", 1_900),
    ("Creator Reach", "Social", 6_200),
    ("Partner Picks", "Referral", 3_200),
)
CHANNELS = ("Organic", "Paid Search", "Social", "Email", "Referral")
SEGMENTS = ("Consumer", "Small Business", "Enterprise")
CENT = Decimal("0.01")

COLUMNS = {
    "regions": "region_id region_name market",
    "categories": "category_id category_name",
    "customers": "customer_id region_id acquired_at acquisition_channel segment synthetic_email",
    "products": "product_id category_id product_name list_price_usd launch_date discontinued_at",
    "marketing_campaigns": "campaign_id campaign_name channel month_start spend_usd",
    "orders": "order_id customer_id region_id campaign_id order_date status",
    "order_items": "order_item_id order_id product_id quantity unit_price_usd discount_pct",
    "payments": "payment_id order_id paid_at payment_method amount_usd status",
    "returns": "return_id order_item_id returned_at quantity refund_usd reason",
    "web_sessions": "session_id customer_id region_id order_id campaign_id session_date device",
    "inventory": "inventory_id product_id region_id snapshot_date on_hand reorder_point",
}


def money(amount: Decimal | int) -> Decimal:
    return Decimal(amount).quantize(CENT, rounding=ROUND_HALF_UP)


def generate() -> dict[str, list[tuple[Any, ...]]]:
    rng = Random(SEED)
    tables: dict[str, list[tuple[Any, ...]]] = {name: [] for name in COLUMNS}
    tables["regions"].extend(REGIONS)
    product_weights = []
    for category_id, (category, products) in enumerate(CATALOG.items(), 1):
        tables["categories"].append((category_id, category))
        for index, name in enumerate(products):
            product_id = len(tables["products"]) + 1
            price = money((130, 65, 54, 71, 27, 45)[category_id - 1] + index * 8 + rng.randrange(15))
            tables["products"].append((product_id, category_id, name, price, START_DATE, None))
            product_weights.append((5.4, 3.2, 2.5, 5.0, 1.5)[index] * (1.4, 1.1, 0.9, 0.8, 0.7, 0.8)[category_id - 1])

    region_members = defaultdict(list)
    for customer_id in range(1, 10001):
        region = rng.choices(range(1, 6), weights=(23, 24, 20, 18, 15))[0]
        # Early customers make the complete first year available for cohort comparisons.
        day_offset = rng.randrange(-365, 1390) if customer_id > 2500 else rng.randrange(-730, 1)
        acquired = START_DATE + timedelta(days=day_offset)
        channel = rng.choices(CHANNELS, weights=(31, 25, 18, 12, 14))[0]
        segment = rng.choices(SEGMENTS, weights=(69, 24, 7))[0]
        churns = rng.random() < {"Social": .63, "Paid Search": .39, "Organic": .24,
                                 "Email": .19, "Referral": .16}[channel]
        last_day = acquired + timedelta(days=rng.randint(70, 270)) if churns else REFERENCE_DATE
        email = f"customer-{customer_id:05d}@example.invalid" if customer_id % 9 else None
        tables["customers"].append((customer_id, region, acquired, channel, segment, email))
        region_members[region].append((customer_id, acquired, last_day, segment))

    campaign_ids = {}
    days = [START_DATE + timedelta(days=offset) for offset in range((REFERENCE_DATE - START_DATE).days)]
    months = sorted({day.replace(day=1) for day in days})
    for month in months:
        for name, channel, baseline in CAMPAIGNS:
            spend = (baseline + rng.randrange(-500, 800)) * (2 if name == "Creator Reach" and month >= date(2025, 7, 1) else 1)
            new_campaign_id = len(tables["marketing_campaigns"]) + 1
            tables["marketing_campaigns"].append((new_campaign_id, name, channel, month, money(spend)))
            campaign_ids[(month, channel)] = new_campaign_id
        for product_id, *_ in tables["products"]:
            for region in range(1, 6):
                shortage = region == 2 and month >= date(2025, 9, 1) and product_id in (1, 2, 4, 6, 9)
                quantity = rng.randrange(0, 12) if shortage else rng.randrange(42, 270)
                tables["inventory"].append((len(tables["inventory"]) + 1, product_id, region, month, quantity, 40))

    day_weights = [
        (1 + .08 * (day.year - 2022)) * (1.34 if day.month in (11, 12) else 1)
        * (1.36 if day.weekday() >= 5 else 1) for day in days
    ]
    for day in sorted(rng.choices(days, weights=day_weights, k=BASE_ORDERS)):
        month = day.replace(day=1)
        late = day >= date(2025, 10, 1)
        region = rng.choices(range(1, 6), weights=(23, 8 if late else 24, 20, 18, 15))[0]
        while True:
            customer_id, acquired, expires, segment = rng.choice(region_members[region])
            if acquired <= day <= expires:
                break

        campaign_channel = rng.choices(CHANNELS, weights=(41, 24, 4 if late else 12, 13, 10))[0]
        campaign_id = campaign_ids.get((month, campaign_channel))
        order_id = len(tables["orders"]) + 1
        cancelled = rng.random() < .034
        tables["orders"].append((order_id, customer_id, region, campaign_id, day, "cancelled" if cancelled else "completed"))
        weights = product_weights
        if late:
            weights = [weight * (.48 if index < 5 else .68 if 10 <= index < 15 else 1)
                       for index, weight in enumerate(product_weights)]
        lines = rng.choices(range(len(weights)), weights=weights, k=rng.choices((1, 2, 3, 4), (44, 33, 19, 4))[0])
        order_total = Decimal(0)
        for index in lines:
            product_id, _, _, price, *_ = tables["products"][index]
            quantity = rng.choices((1, 2, 3, 4), (75, 18, 5, 2))[0]
            if segment == "Enterprise":
                quantity += rng.randint(1, 4)
            elif segment == "Small Business":
                quantity += rng.randint(0, 1)
            discount = rng.choices((0, 5, 10, 15, 25), (46, 15, 20, 15, 4))[0]
            order_item_id = len(tables["order_items"]) + 1
            tables["order_items"].append((order_item_id, order_id, product_id, quantity, price, discount))
            order_total += money(quantity * price * (100 - discount) / 100)
            rate = .27 if day >= date(2025, 4, 1) and product_id in (1, 11, 12, 16) else .046
            if not cancelled and rng.random() < rate:
                returned = day + timedelta(days=rng.randint(1, 25))
                if returned < REFERENCE_DATE:
                    return_quantity = rng.randint(1, quantity)
                    refund = money(return_quantity * price * (100 - discount) / 100)
                    reason = rng.choice(("Fit", "Changed mind", "Damaged", "Item mismatch", None))
                    tables["returns"].append((len(tables["returns"]) + 1, order_item_id, returned, return_quantity, refund, reason))
        method = rng.choices(("Card", "Wallet", "Bank transfer"), (62, 31, 7))[0]
        tables["payments"].append((order_id, order_id, day, method, money(0) if cancelled else order_total,
                                   "voided" if cancelled else "captured"))
        session_id = len(tables["web_sessions"]) + 1
        device = rng.choices(("Mobile", "Desktop", "Tablet"), (64, 31, 5))[0]
        tables["web_sessions"].append((session_id, customer_id, region, None if cancelled else order_id,
                                       campaign_id, day, device))

    for day in days:
        unconverted = rng.randrange(128, 209) + (94 if day >= date(2025, 10, 1) else 0)
        for _ in range(unconverted):
            region = rng.randint(1, 5)
            channel = rng.choices(CHANNELS, weights=(40, 21, 17, 11, 11))[0]
            device = rng.choices(("Mobile", "Desktop", "Tablet"), (66, 29, 5))[0]
            tables["web_sessions"].append((len(tables["web_sessions"]) + 1, None, region, None,
                                           campaign_ids.get((day.replace(day=1), channel)), day, device))
    return tables
