"""
Tests for admin-initiated notification campaigns (broadcasts) - spec §6
("notification_campaigns"), §7 ("Admin - Notification Campaigns"), and §8
("Admin broadcasts").

Every "/send" call runs the Celery fan-out synchronously in-process (see
`conftest.py`'s `task_always_eager=True`), so a campaign's resulting
`notifications` rows are already visible by the time the `/send` response
comes back - no polling or sleeping needed to assert on delivery.

`target_type="single_user"` is used wherever a test doesn't specifically
need `all_users`/`by_role` fan-out, since this suite runs against the
same shared dev Postgres every other test file does (see conftest.py's
module docstring) - `all_users` here would notify every user any test in
the whole suite has ever created, not just this test's own fixtures.
"""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient


def _campaign_payload(**overrides) -> dict:
    payload = {
        "title": "10% off your next purchase",
        "body": "Use code SUMMER10 before it's gone.",
        "category": "announcement",
        "channels": ["in_app"],
        "target_type": "all_users",
    }
    payload.update(overrides)
    return payload


def _me(api: TestClient, headers: dict) -> dict:
    r = api.get("/users/me", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def _notif_campaign_ids(api: TestClient, headers: dict) -> set[str]:
    r = api.get("/notifications", headers=headers)
    assert r.status_code == 200, r.text
    return {n["campaign_id"] for n in r.json() if n["campaign_id"]}


# ---------------------------------------------------------------------------
# RBAC - dept_admin AND super_admin allowed (spec §10 addendum), everyone else 403.
# ---------------------------------------------------------------------------


def test_create_campaign_is_forbidden_for_customer_and_support_agent(
    api: TestClient, auth_headers: dict, support_agent_headers: dict
) -> None:
    payload = _campaign_payload(target_type="single_user", target_value="00000000-0000-0000-0000-000000000000")
    assert api.post("/admin/notifications/campaigns", json=payload, headers=auth_headers).status_code == 403
    assert api.post("/admin/notifications/campaigns", json=payload, headers=support_agent_headers).status_code == 403


def test_create_campaign_allowed_for_dept_admin_and_super_admin(
    api: TestClient, dept_admin_headers: dict, super_admin_headers: dict, user_a: dict
) -> None:
    me_a = _me(api, {"Authorization": f"Bearer {user_a['access_token']}"})
    payload = _campaign_payload(target_type="single_user", target_value=me_a["id"])

    as_dept_admin = api.post("/admin/notifications/campaigns", json=payload, headers=dept_admin_headers)
    assert as_dept_admin.status_code == 201, as_dept_admin.text
    assert as_dept_admin.json()["status"] == "draft"

    as_super_admin = api.post("/admin/notifications/campaigns", json=payload, headers=super_admin_headers)
    assert as_super_admin.status_code == 201, as_super_admin.text


# ---------------------------------------------------------------------------
# Verification 1: by_role targeting only reaches that role.
# ---------------------------------------------------------------------------


def test_by_role_targeting_only_reaches_that_role(
    api: TestClient, auth_headers: dict, support_agent_headers: dict, super_admin_headers: dict
) -> None:
    """`auth_headers` is a plain `customer`; `support_agent_headers` is not - a campaign targeting `by_role: customer` must reach the former and never the latter."""
    payload = _campaign_payload(category="announcement", target_type="by_role", target_value="customer")
    created = api.post("/admin/notifications/campaigns", json=payload, headers=super_admin_headers)
    assert created.status_code == 201, created.text
    campaign_id = created.json()["id"]

    sent = api.post(f"/admin/notifications/campaigns/{campaign_id}/send", headers=super_admin_headers)
    assert sent.status_code == 200, sent.text
    assert sent.json()["status"] == "sent"

    assert campaign_id in _notif_campaign_ids(api, auth_headers)
    assert campaign_id not in _notif_campaign_ids(api, support_agent_headers)


def test_by_role_targeting_with_unknown_role_is_422(api: TestClient, super_admin_headers: dict) -> None:
    payload = _campaign_payload(target_type="by_role", target_value="not_a_real_role")
    r = api.post("/admin/notifications/campaigns", json=payload, headers=super_admin_headers)
    assert r.status_code == 422


def test_single_user_targeting_with_unknown_user_is_404(api: TestClient, super_admin_headers: dict) -> None:
    payload = _campaign_payload(target_type="single_user", target_value="00000000-0000-0000-0000-000000000000")
    r = api.post("/admin/notifications/campaigns", json=payload, headers=super_admin_headers)
    assert r.status_code == 404


def test_unknown_channel_is_422(api: TestClient, super_admin_headers: dict) -> None:
    payload = _campaign_payload(channels=["carrier_pigeon"])
    r = api.post("/admin/notifications/campaigns", json=payload, headers=super_admin_headers)
    assert r.status_code == 422


# ---------------------------------------------------------------------------
# Verification 2 & 3: promotional respects marketing_opt_in;
# transactional/announcement always bypass it.
# ---------------------------------------------------------------------------


def test_promotional_campaign_skips_opted_out_user(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    opt_out = api.patch("/users/me/notification-preferences", json={"marketing_opt_in": False}, headers=auth_headers)
    assert opt_out.status_code == 200
    assert opt_out.json()["marketing_opt_in"] is False

    me = _me(api, auth_headers)
    payload = _campaign_payload(category="promotional", target_type="single_user", target_value=me["id"])
    created = api.post("/admin/notifications/campaigns", json=payload, headers=super_admin_headers)
    campaign_id = created.json()["id"]

    sent = api.post(f"/admin/notifications/campaigns/{campaign_id}/send", headers=super_admin_headers)
    assert sent.status_code == 200, sent.text

    detail = api.get(f"/admin/notifications/campaigns/{campaign_id}", headers=super_admin_headers).json()
    assert detail["recipient_count"] == 0, "opted-out user must be excluded from a promotional campaign"

    assert campaign_id not in _notif_campaign_ids(api, auth_headers)


def test_promotional_campaign_reaches_opted_in_user(
    api: TestClient, auth_headers_b: dict, super_admin_headers: dict
) -> None:
    me_b = _me(api, auth_headers_b)
    assert me_b["marketing_opt_in"] is True, "default is opted-in"

    payload = _campaign_payload(category="promotional", target_type="single_user", target_value=me_b["id"])
    created = api.post("/admin/notifications/campaigns", json=payload, headers=super_admin_headers)
    campaign_id = created.json()["id"]

    sent = api.post(f"/admin/notifications/campaigns/{campaign_id}/send", headers=super_admin_headers)
    assert sent.status_code == 200, sent.text

    assert campaign_id in _notif_campaign_ids(api, auth_headers_b)


def test_transactional_campaign_always_reaches_opted_out_user(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    """NEVER apply the opt-out to `transactional` - spec §8's explicit rule."""
    api.patch("/users/me/notification-preferences", json={"marketing_opt_in": False}, headers=auth_headers)
    me = _me(api, auth_headers)

    payload = _campaign_payload(category="transactional", target_type="single_user", target_value=me["id"])
    created = api.post("/admin/notifications/campaigns", json=payload, headers=super_admin_headers)
    campaign_id = created.json()["id"]

    sent = api.post(f"/admin/notifications/campaigns/{campaign_id}/send", headers=super_admin_headers)
    assert sent.status_code == 200, sent.text

    detail = api.get(f"/admin/notifications/campaigns/{campaign_id}", headers=super_admin_headers).json()
    assert detail["recipient_count"] == 1

    assert campaign_id in _notif_campaign_ids(api, auth_headers)


def test_announcement_campaign_always_reaches_opted_out_user(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    """Only `promotional` is gated by the opt-out - `announcement` (e.g. maintenance notices) is not marketing and always goes through."""
    api.patch("/users/me/notification-preferences", json={"marketing_opt_in": False}, headers=auth_headers)
    me = _me(api, auth_headers)

    payload = _campaign_payload(category="announcement", target_type="single_user", target_value=me["id"])
    created = api.post("/admin/notifications/campaigns", json=payload, headers=super_admin_headers)
    campaign_id = created.json()["id"]

    api.post(f"/admin/notifications/campaigns/{campaign_id}/send", headers=super_admin_headers)

    assert campaign_id in _notif_campaign_ids(api, auth_headers)


# ---------------------------------------------------------------------------
# Verification 4: expired campaigns are correctly flagged.
# ---------------------------------------------------------------------------


def test_expired_campaign_is_flagged(api: TestClient, super_admin_headers: dict, super_admin: dict) -> None:
    me = _me(api, super_admin_headers)
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()

    payload = _campaign_payload(
        category="promotional",
        cta_label="Use this discount",
        cta_link="/purchase",
        target_type="single_user",
        target_value=me["id"],
        expires_at=past,
    )
    created = api.post("/admin/notifications/campaigns", json=payload, headers=super_admin_headers)
    assert created.status_code == 201, created.text
    campaign_id = created.json()["id"]
    assert created.json()["is_expired"] is True

    detail = api.get(f"/admin/notifications/campaigns/{campaign_id}", headers=super_admin_headers)
    assert detail.json()["is_expired"] is True

    preview = api.post(f"/admin/notifications/campaigns/{campaign_id}/preview", headers=super_admin_headers)
    assert preview.status_code == 200, preview.text
    assert preview.json()["cta_expired"] is True


def test_non_expired_campaign_is_not_flagged(api: TestClient, super_admin_headers: dict) -> None:
    me = _me(api, super_admin_headers)
    future = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()

    with_future_expiry = _campaign_payload(target_type="single_user", target_value=me["id"], expires_at=future)
    r1 = api.post("/admin/notifications/campaigns", json=with_future_expiry, headers=super_admin_headers)
    assert r1.json()["is_expired"] is False

    with_no_expiry = _campaign_payload(target_type="single_user", target_value=me["id"], expires_at=None)
    r2 = api.post("/admin/notifications/campaigns", json=with_no_expiry, headers=super_admin_headers)
    assert r2.json()["is_expired"] is False


# ---------------------------------------------------------------------------
# Preview sends/persists nothing.
# ---------------------------------------------------------------------------


def test_preview_does_not_send_or_change_status(api: TestClient, auth_headers: dict, super_admin_headers: dict) -> None:
    me = _me(api, auth_headers)
    payload = _campaign_payload(target_type="single_user", target_value=me["id"])
    created = api.post("/admin/notifications/campaigns", json=payload, headers=super_admin_headers)
    campaign_id = created.json()["id"]

    preview = api.post(f"/admin/notifications/campaigns/{campaign_id}/preview", headers=super_admin_headers)
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["title"] == payload["title"]
    assert body["estimated_recipient_count"] == 1

    assert campaign_id not in _notif_campaign_ids(api, auth_headers)
    still_draft = api.get(f"/admin/notifications/campaigns/{campaign_id}", headers=super_admin_headers)
    assert still_draft.json()["status"] == "draft"
    assert still_draft.json()["recipient_count"] == 0


# ---------------------------------------------------------------------------
# Status machine: send marks sent + fans out; scheduled defers; delete rules.
# ---------------------------------------------------------------------------


def test_send_with_no_scheduled_at_sends_immediately_and_stats_update(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    me = _me(api, auth_headers)
    payload = _campaign_payload(target_type="single_user", target_value=me["id"])
    created = api.post("/admin/notifications/campaigns", json=payload, headers=super_admin_headers)
    campaign_id = created.json()["id"]

    sent = api.post(f"/admin/notifications/campaigns/{campaign_id}/send", headers=super_admin_headers)
    assert sent.status_code == 200, sent.text
    assert sent.json()["status"] == "sent"
    assert sent.json()["sent_at"] is not None

    detail = api.get(f"/admin/notifications/campaigns/{campaign_id}", headers=super_admin_headers).json()
    assert detail["recipient_count"] == 1
    assert detail["delivered_count"] == 1
    assert detail["read_count"] == 0

    notifs = api.get("/notifications", headers=auth_headers).json()
    matches = [n for n in notifs if n["campaign_id"] == campaign_id]
    assert len(matches) == 1
    assert matches[0]["template_key"] == "campaign"
    assert matches[0]["channel"] == "in_app"

    # Marking it read should show up in the campaign's read_count.
    api.patch(f"/notifications/{matches[0]['id']}/read", headers=auth_headers)
    detail_after_read = api.get(f"/admin/notifications/campaigns/{campaign_id}", headers=super_admin_headers).json()
    assert detail_after_read["read_count"] == 1


def test_sending_a_future_scheduled_campaign_marks_scheduled_not_sent(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    me = _me(api, auth_headers)
    future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    payload = _campaign_payload(target_type="single_user", target_value=me["id"], scheduled_at=future)
    created = api.post("/admin/notifications/campaigns", json=payload, headers=super_admin_headers)
    campaign_id = created.json()["id"]

    sent = api.post(f"/admin/notifications/campaigns/{campaign_id}/send", headers=super_admin_headers)
    assert sent.status_code == 200, sent.text
    assert sent.json()["status"] == "scheduled"

    assert campaign_id not in _notif_campaign_ids(api, auth_headers)


def test_cannot_send_an_already_sent_campaign_again(api: TestClient, super_admin_headers: dict) -> None:
    me = _me(api, super_admin_headers)
    payload = _campaign_payload(target_type="single_user", target_value=me["id"])
    created = api.post("/admin/notifications/campaigns", json=payload, headers=super_admin_headers)
    campaign_id = created.json()["id"]

    api.post(f"/admin/notifications/campaigns/{campaign_id}/send", headers=super_admin_headers)
    again = api.post(f"/admin/notifications/campaigns/{campaign_id}/send", headers=super_admin_headers)
    assert again.status_code == 409


def test_delete_allowed_while_draft_but_not_after_sending(api: TestClient, super_admin_headers: dict) -> None:
    me = _me(api, super_admin_headers)
    payload = _campaign_payload(target_type="single_user", target_value=me["id"])

    draft = api.post("/admin/notifications/campaigns", json=payload, headers=super_admin_headers)
    draft_id = draft.json()["id"]
    delete_draft = api.delete(f"/admin/notifications/campaigns/{draft_id}", headers=super_admin_headers)
    assert delete_draft.status_code == 204
    assert api.get(f"/admin/notifications/campaigns/{draft_id}", headers=super_admin_headers).status_code == 404

    sent_one = api.post("/admin/notifications/campaigns", json=payload, headers=super_admin_headers)
    sent_id = sent_one.json()["id"]
    api.post(f"/admin/notifications/campaigns/{sent_id}/send", headers=super_admin_headers)
    delete_sent = api.delete(f"/admin/notifications/campaigns/{sent_id}", headers=super_admin_headers)
    assert delete_sent.status_code == 409


def test_notification_row_includes_campaign_summary_for_rich_rendering(
    api: TestClient, auth_headers: dict, super_admin_headers: dict
) -> None:
    """The frontend notification dropdown needs category/image/CTA/expiry on the `notifications` row itself, without a second request per campaign."""
    me = _me(api, auth_headers)
    future = (datetime.now(timezone.utc) + timedelta(days=10)).isoformat()
    payload = _campaign_payload(
        category="promotional",
        image_url="https://example.com/banner.png",
        cta_label="استفاده از تخفیف",
        cta_link="/purchase",
        target_type="single_user",
        target_value=me["id"],
        expires_at=future,
    )
    created = api.post("/admin/notifications/campaigns", json=payload, headers=super_admin_headers)
    campaign_id = created.json()["id"]
    api.post(f"/admin/notifications/campaigns/{campaign_id}/send", headers=super_admin_headers)

    notifs = api.get("/notifications", headers=auth_headers).json()
    match = next(n for n in notifs if n["campaign_id"] == campaign_id)
    assert match["campaign"] == {
        "id": campaign_id,
        "category": "promotional",
        "image_url": "https://example.com/banner.png",
        "cta_label": "استفاده از تخفیف",
        "cta_link": "/purchase",
        "is_expired": False,
    }
    assert match["payload"]["body"] == payload["body"]


def test_list_campaigns_includes_stats(api: TestClient, super_admin_headers: dict) -> None:
    me = _me(api, super_admin_headers)
    payload = _campaign_payload(target_type="single_user", target_value=me["id"])
    created = api.post("/admin/notifications/campaigns", json=payload, headers=super_admin_headers)
    campaign_id = created.json()["id"]

    listing = api.get("/admin/notifications/campaigns", headers=super_admin_headers)
    assert listing.status_code == 200
    match = next(c for c in listing.json() if c["id"] == campaign_id)
    assert {"recipient_count", "delivered_count", "read_count"} <= match.keys()


# ---------------------------------------------------------------------------
# Campaign banner image upload - spec §7's "optional image upload" for the
# admin campaign form.
# ---------------------------------------------------------------------------

# The smallest possible valid PNG (a 1x1 transparent pixel) - real bytes,
# not a placeholder, so this actually exercises image-file handling end to
# end rather than just checking a content-type header.
_TINY_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4"
    b"\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_upload_campaign_image_forbidden_for_customer_and_support_agent(
    api: TestClient, auth_headers: dict, support_agent_headers: dict
) -> None:
    files = {"file": ("banner.png", _TINY_PNG_BYTES, "image/png")}
    assert (
        api.post("/admin/notifications/campaigns/upload-image", files=files, headers=auth_headers).status_code
        == 403
    )
    assert (
        api.post(
            "/admin/notifications/campaigns/upload-image", files=files, headers=support_agent_headers
        ).status_code
        == 403
    )


def test_upload_campaign_image_returns_a_usable_url(api: TestClient, super_admin_headers: dict) -> None:
    files = {"file": ("banner.png", _TINY_PNG_BYTES, "image/png")}
    r = api.post("/admin/notifications/campaigns/upload-image", files=files, headers=super_admin_headers)
    assert r.status_code == 200, r.text
    url = r.json()["url"]
    assert url.startswith("http")
    assert "/uploads/campaigns/" in url
    assert url.endswith(".png")

    # The URL this returns is exactly what a later create-campaign call
    # should be able to put straight into `image_url`.
    me = _me(api, super_admin_headers)
    payload = _campaign_payload(
        category="promotional", image_url=url, target_type="single_user", target_value=me["id"]
    )
    created = api.post("/admin/notifications/campaigns", json=payload, headers=super_admin_headers)
    assert created.status_code == 201
    assert created.json()["image_url"] == url


def test_upload_campaign_image_rejects_non_image_file(api: TestClient, super_admin_headers: dict) -> None:
    files = {"file": ("not-a-banner.txt", b"just some text", "text/plain")}
    r = api.post("/admin/notifications/campaigns/upload-image", files=files, headers=super_admin_headers)
    assert r.status_code == 422
