"""Generate realistic, clearly labeled SYNTHETIC grocery data and seed the database."""

from __future__ import annotations

import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

# Allow running directly as a script
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import get_settings
from src.database.connection import get_session
from src.database.init_db import init_database
from src.database.models import Category, Inventory, Product, Sale, StockMovement, Supplier
from src.utilities.logger import get_logger

logger = get_logger(__name__)

CATEGORIES_SEED = [
    ("Fresh Produce", "Fruits, vegetables, and fresh herbs", 34.0),
    ("Dairy & Eggs", "Milk, cheese, yogurt, butter, and eggs", 26.0),
    ("Bakery & Bread", "Artisan breads, rolls, and pastries", 40.0),
    ("Meat & Seafood", "Fresh poultry, beef, and seafood", 24.0),
    ("Pantry Staples", "Grains, pasta, oils, sauces, and canned goods", 30.0),
    ("Beverages", "Juices, coffee, tea, sparkling water, and soft drinks", 35.0),
    ("Frozen Foods", "Frozen meals, vegetables, and ice cream", 32.0),
    ("Snacks & Confectionery", "Chips, nuts, chocolates, and biscuits", 38.0),
]

SUPPLIERS_SEED = [
    ("GreenValley Farms Co.", "Anita Rao", "orders@greenvalley.example.com", "+1-555-0101", 2, 0.97),
    ("PureDairy Distributors", "Marcus Vance", "supply@puredairy.example.com", "+1-555-0102", 2, 0.96),
    ("GoldenCrust Bakery Supply", "Elena Rostova", "hello@goldencrust.example.com", "+1-555-0103", 1, 0.98),
    ("PrimeHarvest Meats & Fish", "David Kim", "logistics@primeharvest.example.com", "+1-555-0104", 3, 0.94),
    ("MetroPantry Wholesale", "Sarah Jenkins", "b2b@metropantry.example.com", "+1-555-0105", 5, 0.95),
    ("Fizz & Frost Logistics", "Carlos Mendez", "dispatch@fizzfrost.example.com", "+1-555-0106", 4, 0.92),
]

# (sku, name, cat, supplier, uom, cost, sell, perishable, shelf_days, base_daily_demand, init_stock, min_s, reorder_s, max_s, status)
PRODUCTS_SEED = [
    ("PROD-1001", "Organic Hass Avocados (4-Pack)", "Fresh Produce", "GreenValley Farms Co.", "Pack", 2.80, 4.99, True, 6, 22.0, 18, 25, 45, 160, "Active"),
    ("PROD-1002", "Fresh Baby Spinach (250g)", "Fresh Produce", "GreenValley Farms Co.", "Bag", 1.40, 2.79, True, 5, 28.0, 42, 30, 55, 180, "Active"),
    ("PROD-1003", "Cavendish Bananas (1kg)", "Fresh Produce", "GreenValley Farms Co.", "Bunch", 0.75, 1.49, True, 5, 48.0, 110, 45, 90, 280, "Active"),
    ("PROD-1004", "Roma Tomatoes (500g)", "Fresh Produce", "GreenValley Farms Co.", "Punnet", 1.10, 2.29, True, 7, 30.0, 0, 30, 60, 200, "Active"),
    ("PROD-1005", "Heirloom Purple Carrots (500g)", "Fresh Produce", "GreenValley Farms Co.", "Bag", 1.50, 2.99, True, 10, 4.0, 145, 10, 20, 80, "Active"),

    ("PROD-2001", "Whole Pasture Milk (1L)", "Dairy & Eggs", "PureDairy Distributors", "Carton", 1.15, 1.99, True, 8, 52.0, 95, 50, 100, 320, "Active"),
    ("PROD-2002", "Free-Range Large Eggs (12ct)", "Dairy & Eggs", "PureDairy Distributors", "Carton", 2.40, 4.29, True, 21, 36.0, 28, 35, 75, 240, "Active"),
    ("PROD-2003", "Greek Strained Yogurt (500g)", "Dairy & Eggs", "PureDairy Distributors", "Tub", 1.90, 3.49, True, 14, 24.0, 74, 25, 50, 180, "Active"),
    ("PROD-2004", "Aged Sharp Cheddar Block (250g)", "Dairy & Eggs", "PureDairy Distributors", "Block", 2.60, 4.79, True, 45, 14.0, 68, 15, 35, 130, "Active"),
    ("PROD-2005", "Salted Cultured Butter (200g)", "Dairy & Eggs", "PureDairy Distributors", "Pack", 2.10, 3.89, True, 60, 18.0, 12, 20, 40, 150, "Active"),

    ("PROD-3001", "Artisan Sourdough Boule", "Bakery & Bread", "GoldenCrust Bakery Supply", "Loaf", 1.85, 4.49, True, 4, 26.0, 22, 20, 40, 120, "Active"),
    ("PROD-3002", "Whole Wheat Sandwich Loaf", "Bakery & Bread", "GoldenCrust Bakery Supply", "Loaf", 1.20, 2.89, True, 6, 32.0, 56, 25, 50, 150, "Active"),
    ("PROD-3003", "Butter Croissants (4-Pack)", "Bakery & Bread", "GoldenCrust Bakery Supply", "Box", 2.10, 4.99, True, 3, 19.0, 0, 18, 35, 100, "Active"),
    ("PROD-3004", "Multigrain Bagels (6-Pack)", "Bakery & Bread", "GoldenCrust Bakery Supply", "Bag", 1.65, 3.69, True, 6, 15.0, 44, 15, 30, 110, "Active"),

    ("PROD-4001", "Antibiotic-Free Chicken Breast (500g)", "Meat & Seafood", "PrimeHarvest Meats & Fish", "Tray", 3.90, 6.99, True, 5, 25.0, 31, 30, 65, 200, "Active"),
    ("PROD-4002", "Atlantic Salmon Fillets (300g)", "Meat & Seafood", "PrimeHarvest Meats & Fish", "Tray", 5.80, 9.99, True, 4, 12.0, 19, 15, 35, 110, "Active"),
    ("PROD-4003", "Grass-Fed Ground Beef (500g)", "Meat & Seafood", "PrimeHarvest Meats & Fish", "Pack", 4.10, 7.29, True, 5, 20.0, 52, 25, 55, 170, "Active"),
    ("PROD-4004", "Wild-Caught Tiger Prawns (400g)", "Meat & Seafood", "PrimeHarvest Meats & Fish", "Pack", 6.50, 11.49, True, 4, 3.5, 92, 10, 20, 60, "Seasonal"),

    ("PROD-5001", "Extra Virgin Olive Oil (750ml)", "Pantry Staples", "MetroPantry Wholesale", "Bottle", 6.20, 11.99, False, None, 11.0, 88, 20, 45, 160, "Active"),
    ("PROD-5002", "Aged Basmati Rice (2kg)", "Pantry Staples", "MetroPantry Wholesale", "Bag", 3.40, 6.49, False, None, 16.0, 125, 25, 65, 220, "Active"),
    ("PROD-5003", "Bronze-Die Spaghetti (500g)", "Pantry Staples", "MetroPantry Wholesale", "Pack", 0.95, 2.19, False, None, 24.0, 290, 35, 80, 240, "Active"),
    ("PROD-5004", "San Marzano Crushed Tomatoes (400g)", "Pantry Staples", "MetroPantry Wholesale", "Can", 1.15, 2.49, False, None, 20.0, 48, 30, 75, 220, "Active"),
    ("PROD-5005", "Raw Wildflower Honey (350g)", "Pantry Staples", "MetroPantry Wholesale", "Jar", 3.80, 7.49, False, None, 7.0, 64, 15, 30, 110, "Active"),
    ("PROD-5006", "Truffle Infused Risotto Mix (250g)", "Pantry Staples", "MetroPantry Wholesale", "Box", 3.90, 7.99, False, None, 2.2, 118, 8, 15, 60, "Active"),

    ("PROD-6001", "Cold-Pressed Orange Juice (1L)", "Beverages", "Fizz & Frost Logistics", "Bottle", 2.10, 4.29, True, 12, 27.0, 34, 30, 70, 210, "Active"),
    ("PROD-6002", "Arabica Whole Bean Coffee (500g)", "Beverages", "Fizz & Frost Logistics", "Bag", 6.40, 12.99, False, None, 14.0, 78, 20, 50, 180, "Active"),
    ("PROD-6003", "Sparkling Mineral Water (6x500ml)", "Beverages", "Fizz & Frost Logistics", "Pack", 2.30, 4.99, False, None, 31.0, 130, 40, 95, 300, "Active"),
    ("PROD-6004", "Organic Matcha Green Tea (100g)", "Beverages", "Fizz & Frost Logistics", "Tin", 5.50, 10.99, False, None, 3.0, 15, 10, 22, 80, "Active"),
    ("PROD-6005", "Electrolyte Sports Hydration (750ml)", "Beverages", "Fizz & Frost Logistics", "Bottle", 1.05, 2.49, False, None, 21.0, 0, 25, 65, 220, "Active"),

    ("PROD-7001", "Organic Mixed Berries (600g)", "Frozen Foods", "Fizz & Frost Logistics", "Bag", 2.90, 5.79, False, None, 15.0, 62, 20, 45, 160, "Active"),
    ("PROD-7002", "Wood-Fired Margherita Pizza (400g)", "Frozen Foods", "Fizz & Frost Logistics", "Box", 2.75, 5.99, False, None, 19.0, 45, 25, 55, 180, "Active"),
    ("PROD-7003", "Madagascar Vanilla Bean Ice Cream (500ml)", "Frozen Foods", "Fizz & Frost Logistics", "Tub", 2.60, 5.49, False, None, 17.0, 210, 20, 50, 150, "Active"),
    ("PROD-7004", "Edamame Soybeans Shelled (400g)", "Frozen Foods", "Fizz & Frost Logistics", "Bag", 1.45, 3.19, False, None, 9.0, 58, 15, 30, 120, "Active"),

    ("PROD-8001", "Sea Salt Kettle Potato Chips (150g)", "Snacks & Confectionery", "MetroPantry Wholesale", "Bag", 1.25, 2.99, False, None, 29.0, 82, 30, 80, 250, "Active"),
    ("PROD-8002", "72% Dark Chocolate Bar (100g)", "Snacks & Confectionery", "MetroPantry Wholesale", "Bar", 1.60, 3.79, False, None, 18.0, 96, 25, 60, 190, "Active"),
    ("PROD-8003", "Roasted Sea Salted Almonds (250g)", "Snacks & Confectionery", "MetroPantry Wholesale", "Pouch", 3.10, 6.49, False, None, 11.0, 26, 20, 45, 150, "Active"),
]


def generate_synthetic_sales_history(
    days: int = 365,
    end_date: date | None = None,
    seed: int = 42,
) -> pd.DataFrame:
    """Create 365 days of realistic synthetic grocery sales transactions."""
    rng = np.random.default_rng(seed)
    final_date = end_date or (date.today() - timedelta(days=1))
    start_date = final_date - timedelta(days=days - 1)
    date_range = pd.date_range(start=start_date, end=final_date, freq="D")

    channels = ["In-Store", "Online", "Express"]
    channel_probs = [0.55, 0.30, 0.15]

    rows: list[dict[str, object]] = []
    tx_counter = 100001

    for day_idx, ts in enumerate(date_range):
        d = ts.date()
        dow = ts.day_of_week  # 0=Mon, 6=Sun
        month = ts.month

        # Weekend surge + Friday uptick
        dow_mult = {0: 0.88, 1: 0.90, 2: 0.95, 3: 1.00, 4: 1.18, 5: 1.38, 6: 1.26}[dow]
        # Gradual annual business growth (+12% over the year)
        trend_mult = 0.94 + 0.12 * (day_idx / max(days - 1, 1))
        # Annual seasonal wave (summer & Q4 holiday bump)
        season_wave = 1.0 + 0.08 * np.sin(2 * np.pi * (ts.day_of_year - 80) / 365.0)
        holiday_bump = 1.15 if month in (11, 12) else 1.0

        for prod in PRODUCTS_SEED:
            (
                sku,
                _name,
                category,
                _supp,
                _uom,
                cost_price,
                selling_price,
                _perish,
                _shelf,
                base_daily,
                _init_stock,
                _min_s,
                _reord,
                _max_s,
                _status,
            ) = prod

            cat_season = 1.0
            if category in ("Beverages", "Frozen Foods") and month in (5, 6, 7, 8):
                cat_season = 1.24
            elif category == "Bakery & Bread" and month in (11, 12):
                cat_season = 1.18

            expected = base_daily * dow_mult * trend_mult * season_wave * holiday_bump * cat_season
            qty = int(rng.poisson(lam=max(expected, 0.4)))
            if qty <= 0:
                continue

            # Occasional weekend promo discount
            discount_pct = 0.0
            if dow in (4, 5) and rng.random() < 0.12:
                discount_pct = float(rng.choice([5.0, 10.0, 15.0]))

            channel = str(rng.choice(channels, p=channel_probs))
            net_unit_price = selling_price * (1.0 - discount_pct / 100.0)
            total_revenue = round(qty * net_unit_price, 2)
            gross_profit = round(total_revenue - (qty * cost_price), 2)

            rows.append(
                {
                    "transaction_id": f"SYN-TX-{tx_counter}",
                    "sku": sku,
                    "sale_date": d.isoformat(),
                    "quantity_sold": qty,
                    "unit_price": round(selling_price, 2),
                    "unit_cost": round(cost_price, 2),
                    "discount_pct": discount_pct,
                    "total_revenue": total_revenue,
                    "gross_profit": gross_profit,
                    "channel": channel,
                    "is_synthetic": True,
                }
            )
            tx_counter += 1

    return pd.DataFrame(rows)


def export_synthetic_csv_datasets(sales_df: pd.DataFrame) -> dict[str, Path]:
    """Save synthetic CSV files into data/sample/ with explicit provenance."""
    settings = get_settings()
    sample_dir = settings.sample_data_dir
    sample_dir.mkdir(parents=True, exist_ok=True)

    products_df = pd.DataFrame(
        [
            {
                "sku": p[0],
                "name": p[1],
                "category": p[2],
                "supplier": p[3],
                "unit_of_measure": p[4],
                "cost_price": p[5],
                "selling_price": p[6],
                "is_perishable": p[7],
                "shelf_life_days": p[8],
                "status": p[14],
                "data_source": "synthetic",
            }
            for p in PRODUCTS_SEED
        ]
    )

    inventory_df = pd.DataFrame(
        [
            {
                "sku": p[0],
                "current_stock": p[10],
                "min_stock_level": p[11],
                "reorder_level": p[12],
                "max_stock_level": p[13],
                "warehouse_location": f"ZONE-{p[2][:3].upper()}",
                "data_source": "synthetic",
            }
            for p in PRODUCTS_SEED
        ]
    )

    products_path = sample_dir / "synthetic_grocery_products.csv"
    inventory_path = sample_dir / "synthetic_grocery_inventory.csv"
    sales_path = sample_dir / "synthetic_grocery_sales.csv"

    products_df.to_csv(products_path, index=False)
    inventory_df.to_csv(inventory_path, index=False)
    sales_df.to_csv(sales_path, index=False)

    logger.info("Exported synthetic sample datasets to %s", sample_dir)
    return {
        "products": products_path,
        "inventory": inventory_path,
        "sales": sales_path,
    }


def seed_database_with_synthetic_data(
    database_url: str | None = None,
    days: int = 365,
    reset_existing: bool = True,
) -> dict[str, int]:
    """Initialize schema and populate database with synthetic grocery records."""
    init_database(database_url=database_url, drop_existing=reset_existing)

    sales_df = generate_synthetic_sales_history(days=days)
    export_synthetic_csv_datasets(sales_df)

    with get_session(database_url) as session:
        cat_map: dict[str, Category] = {}
        for name, desc, margin in CATEGORIES_SEED:
            cat = Category(name=name, description=desc, target_margin_pct=margin)
            session.add(cat)
            session.flush()
            cat_map[name] = cat

        supp_map: dict[str, Supplier] = {}
        for name, person, email, phone, lead_days, rel in SUPPLIERS_SEED:
            supp = Supplier(
                name=name,
                contact_person=person,
                email=email,
                phone=phone,
                lead_time_days=lead_days,
                reliability_score=rel,
                is_active=True,
            )
            session.add(supp)
            session.flush()
            supp_map[name] = supp

        prod_map: dict[str, Product] = {}
        for p in PRODUCTS_SEED:
            (
                sku,
                name,
                cat_name,
                supp_name,
                uom,
                cost_p,
                sell_p,
                perishable,
                shelf_days,
                _base_d,
                init_stock,
                min_s,
                reorder_s,
                max_s,
                status,
            ) = p
            product = Product(
                sku=sku,
                name=name,
                category_id=cat_map[cat_name].id,
                supplier_id=supp_map[supp_name].id,
                unit_of_measure=uom,
                cost_price=cost_p,
                selling_price=sell_p,
                is_perishable=perishable,
                shelf_life_days=shelf_days,
                status=status,
                data_source="synthetic",
            )
            session.add(product)
            session.flush()
            prod_map[sku] = product

            inv = Inventory(
                product_id=product.id,
                current_stock=init_stock,
                min_stock_level=min_s,
                reorder_level=reorder_s,
                max_stock_level=max_s,
                warehouse_location=f"ZONE-{cat_name[:3].upper()}",
                last_counted_at=datetime.now(),
            )
            session.add(inv)

            movement = StockMovement(
                product_id=product.id,
                movement_type="STOCK_IN",
                quantity_change=init_stock,
                previous_stock=0,
                new_stock=init_stock,
                unit_cost=cost_p,
                reference_no="SYN-OPENING-BAL",
                reason="Initial synthetic opening stock balance",
                created_by="seed_script",
            )
            session.add(movement)

        # Bulk insert sales records
        sale_objects = [
            Sale(
                transaction_id=str(row.transaction_id),
                product_id=prod_map[str(row.sku)].id,
                sale_date=date.fromisoformat(str(row.sale_date)),
                quantity_sold=int(row.quantity_sold),
                unit_price=float(row.unit_price),
                unit_cost=float(row.unit_cost),
                discount_pct=float(row.discount_pct),
                total_revenue=float(row.total_revenue),
                gross_profit=float(row.gross_profit),
                channel=str(row.channel),
                is_synthetic=True,
            )
            for row in sales_df.itertuples(index=False)
        ]
        session.bulk_save_objects(sale_objects)

    counts = {
        "categories": len(CATEGORIES_SEED),
        "suppliers": len(SUPPLIERS_SEED),
        "products": len(PRODUCTS_SEED),
        "sales": len(sales_df),
    }
    logger.info("Seeded synthetic grocery database: %s", counts)
    return counts


if __name__ == "__main__":
    summary = seed_database_with_synthetic_data(reset_existing=True)
    print(f"Synthetic database initialized successfully: {summary}")
