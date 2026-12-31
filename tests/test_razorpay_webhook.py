import hashlib
import hmac
import json
from decimal import Decimal

import pytest

from apps.billing.models import Invoice, Payment


def _sign_payload(body: bytes, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


@pytest.mark.django_db
def test_webhook_rejects_missing_signature(api_client, settings):
    settings.RAZORPAY_WEBHOOK_SECRET = "test_secret"
    body = json.dumps({"event": "payment.captured"}).encode("utf-8")

    response = api_client.post(
        "/api/v1/webhooks/razorpay/",
        data=body,
        content_type="application/json",
    )
    assert response.status_code == 400


@pytest.mark.django_db
def test_webhook_rejects_invalid_signature(api_client, settings):
    settings.RAZORPAY_WEBHOOK_SECRET = "test_secret"
    body = json.dumps({"event": "payment.captured"}).encode("utf-8")

    response = api_client.post(
        "/api/v1/webhooks/razorpay/",
        data=body,
        content_type="application/json",
        HTTP_X_RAZORPAY_SIGNATURE="bad_signature",
    )
    assert response.status_code == 400


@pytest.mark.django_db
def test_webhook_payment_captured_updates_invoice_and_is_idempotent(api_client, settings, invoice_a):
    secret = "test_webhook_secret"
    settings.RAZORPAY_WEBHOOK_SECRET = secret

    payload = {
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": "pay_test_001",
                    "order_id": invoice_a.razorpay_order_id,
                    "amount": 2500000,  # 25000.00 INR in paise
                }
            }
        },
    }
    body = json.dumps(payload).encode("utf-8")
    signature = _sign_payload(body, secret)

    resp1 = api_client.post(
        "/api/v1/webhooks/razorpay/",
        data=body,
        content_type="application/json",
        HTTP_X_RAZORPAY_SIGNATURE=signature,
    )
    assert resp1.status_code == 200
    assert resp1.data["status"] == "processed"

    invoice_a.refresh_from_db()
    assert invoice_a.status == Invoice.Status.PAID
    assert invoice_a.amount_paid == Decimal("25000.00")
    assert invoice_a.paid_at is not None
    assert Payment.objects.filter(razorpay_payment_id="pay_test_001").count() == 1

    # Sending the same event again should be idempotent
    resp2 = api_client.post(
        "/api/v1/webhooks/razorpay/",
        data=body,
        content_type="application/json",
        HTTP_X_RAZORPAY_SIGNATURE=signature,
    )
    assert resp2.status_code == 200
    assert resp2.data["status"] == "duplicate"
    assert Payment.objects.filter(razorpay_payment_id="pay_test_001").count() == 1


@pytest.mark.django_db
def test_webhook_payment_failed_records_failure(api_client, settings, invoice_a):
    secret = "test_webhook_secret"
    settings.RAZORPAY_WEBHOOK_SECRET = secret

    payload = {
        "event": "payment.failed",
        "payload": {
            "payment": {
                "entity": {
                    "id": "pay_failed_001",
                    "order_id": invoice_a.razorpay_order_id,
                    "amount": 2500000,
                    "error_description": "Insufficient funds",
                }
            }
        },
    }
    body = json.dumps(payload).encode("utf-8")
    signature = _sign_payload(body, secret)

    resp = api_client.post(
        "/api/v1/webhooks/razorpay/",
        data=body,
        content_type="application/json",
        HTTP_X_RAZORPAY_SIGNATURE=signature,
    )
    assert resp.status_code == 200
    assert resp.data["status"] == "processed"

    payment = Payment.objects.get(razorpay_payment_id="pay_failed_001")
    assert payment.status == Payment.Status.FAILED
    assert payment.failure_reason == "Insufficient funds"
