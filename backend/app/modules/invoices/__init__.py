"""
Invoices module - spec §7 ("Invoices").

Contains: the Invoice model, unique tracking-number generation
(numbering.py), on-demand PDF rendering (pdf.py), and the proforma/list/pdf
endpoints. Auto-converting `proforma` -> `final` on real payment
confirmation isn't wired up yet (depends on a real gateway webhook).
"""
