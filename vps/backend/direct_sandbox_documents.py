"""Native owner operations on saved Sandbox invoices and provider receipts."""
from datetime import datetime, timezone

from lhdn_protocol_candidate import Receipt, submission_path, validation_link, require
import lhdn_lifecycle_candidate as lifecycle


def now():
    return datetime.now(timezone.utc)


def result(record):
    return {
        "environment": "sandbox", "state": record["state"],
        "submission_uid": record["submission"], "uuid": record["uuid"],
        "validation_url": validation_link("sandbox", record["uuid"], record["long_id"],
                                          "Valid" if record["state"] == "valid" else ""),
    }


def handle(conn, scope, owner, version, body, vault):
    action = body["action"]
    fields = {"action", "p_company_id", "p_invoice_id", "environment"}
    if action == "submit_invoice":
        fields.update(("p_version", "confirmed_total_sen", "consent"))
    require(set(body) == fields and body["environment"] == "sandbox", "Invalid invoice request")
    key = lifecycle.scoped(scope.tenant, body["p_invoice_id"], "sandbox")
    if action == "submit_invoice":
        require(body["consent"] is True and type(body["p_version"]) is int
                and body["p_version"] == version, "Invoice confirmation required")
    else:
        record = lifecycle.row(conn, key, lock=False)
        require(record["tin"] == scope.tin, "Company identity changed")
        if action == "invoice_status" or record["state"] != "accepted":
            return result(record)

    with vault.document_session(scope, now()) as session:
        require(session.login() in ("login_verified", "cached_login"), "Sandbox login unavailable")
        if action == "submit_invoice":
            lifecycle.prepare(conn, *key, version, owner, body["confirmed_total_sen"], now())
            payload = lifecycle.reserve(conn, *key, version, now())
            # Other requests see this reservation even if the process loses its receipt.
            conn.commit()
            status, data = session.document_request("POST", "/api/v1.0/documentsubmissions/", payload)
            try:
                lifecycle.accept(conn, *key, status, data, now())
            except (ValueError, TypeError, KeyError):
                lifecycle.outcome_unknown(conn, *key, now())
        elif action == "refresh_invoice":
            receipt = Receipt(record["submission"], record["uuid"], record["code"])
            status, data = session.document_request("GET", submission_path(receipt))
            if status == 200:
                lifecycle.sync(conn, *key, data, now())
        return result(lifecycle.row(conn, key))
