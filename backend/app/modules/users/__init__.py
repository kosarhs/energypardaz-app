# Users module.
#
# The `users` table (models.py) now exists, owned by this module per the
# modular-monolith design (spec §4.2) - the `auth` module imports it but does
# not own it. Profile endpoints (GET/PATCH /users/me, router.py) let a
# logged-in user view/edit their own full_name, company_name,
# national_id_or_reg, and username. Role/is_active/organization_id are
# intentionally not user-editable here - those are admin-only concerns.
#
# POST /users/me/password lets a logged-in user create/change their own
# password directly (no OTP round-trip needed since they're already
# authenticated) - this is what lets a phone-only (OTP) signup upgrade
# themselves to also being able to log in with username+password.
