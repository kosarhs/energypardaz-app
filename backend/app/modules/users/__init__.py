# Users module.
#
# The `users` table (models.py) now exists, owned by this module per the
# modular-monolith design (spec §4.2) - the `auth` module imports it but does
# not own it. Profile endpoints (GET/PATCH /users/me) are not built yet.
