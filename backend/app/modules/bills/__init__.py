# Bills module - "My Bills"
#
# The `bills` table (models.py) and CRUD endpoints (GET/POST /bills,
# PATCH/DELETE /bills/{id}, router.py) now exist - a user can save/edit/
# remove references to their own real-world electricity subscriptions.
#
# Still to come: the `POST /bills/extract` PDF-extraction endpoint, backed
# by the mock implementation in integrations/pdf_extraction (spec §9.1) -
# not built yet.
