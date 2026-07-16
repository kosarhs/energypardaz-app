"""
Transactions module - spec §7 ("Transactions").

Contains: the PaymentTransaction model (the payment-gateway-level audit
trail shared by `wallet` and `purchase`), the record/resolve helpers
(service.py), and the read-only, filterable `GET /transactions` listing.
The "recheck status" action mentioned in spec §8 isn't built yet - there's
no real gateway to actually recheck against until one is chosen.
"""
