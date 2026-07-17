"""
Dashboard module - spec §7 ("Dashboard") and §8 behavior notes ("KPI cards:
monthly savings, cumulative savings, wallet balance, open ticket count" +
"consumption + payment charts, monthly/yearly").

Read-only and purely an aggregation layer over data owned by other modules
(`purchase` orders, `wallet`, `tickets`, `transactions`) - it creates no
tables of its own.

Not built: PDF/Excel export of the dashboard itself (§8 mentions this,
but it's a distinct, separate feature from the KPIs/charts requested here -
same pattern as the admin reports module, which already has real
Excel/PDF export if this is wanted later).
"""
