"""Sales analytics, executive KPI calculations, and business intelligence insights."""

from src.analytics.business_intelligence import BusinessInsight, generate_business_insights
from src.analytics.sales_analytics import (
    compute_executive_kpis,
    get_category_performance,
    get_channel_breakdown,
    get_product_performance,
    get_sales_dataframe,
    get_time_series_sales,
    record_sale_transaction,
)

__all__ = [
    "BusinessInsight",
    "compute_executive_kpis",
    "generate_business_insights",
    "get_category_performance",
    "get_channel_breakdown",
    "get_product_performance",
    "get_sales_dataframe",
    "get_time_series_sales",
    "record_sale_transaction",
]
