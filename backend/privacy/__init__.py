# -*- coding: utf-8 -*-
"""DPDP-aligned Privacy Engineering Controls for EEClass India."""

from privacy.consent import (
    CURRENT_NOTICE_VERSION,
    VALID_PURPOSES,
    get_itemised_notice,
    record_consent,
    record_bulk_consents,
    get_user_consents,
    has_consent,
    withdraw_consent,
    withdraw_all_consents,
)
from privacy.children import (
    is_minor_by_age,
    set_minor_status,
    request_guardian_otp,
    verify_guardian_otp,
    is_guardian_verified,
    digilocker_guardian_verification,
    is_tracking_allowed,
)
from privacy.rights import (
    get_grievance_officer_info,
    export_user_data,
    cascade_erasure,
    create_grievance_ticket,
    list_grievance_tickets,
    resolve_grievance_ticket,
    set_nomination,
    get_nomination,
)
from privacy.retention import (
    DEFAULT_RETENTION_DAYS,
    get_retention_config,
    queue_retention_warnings,
    get_pending_retention_warnings,
    run_retention_purge,
)
from privacy.pii import redact_pii, contains_pii
from privacy.audit import (
    log_processing_action,
    check_cross_border_guard,
    record_breach_incident,
    update_breach_status,
    list_breach_incidents,
    get_affected_user_notification_template,
)

__all__ = [
    "CURRENT_NOTICE_VERSION",
    "VALID_PURPOSES",
    "get_itemised_notice",
    "record_consent",
    "record_bulk_consents",
    "get_user_consents",
    "has_consent",
    "withdraw_consent",
    "withdraw_all_consents",
    "is_minor_by_age",
    "set_minor_status",
    "request_guardian_otp",
    "verify_guardian_otp",
    "is_guardian_verified",
    "digilocker_guardian_verification",
    "is_tracking_allowed",
    "get_grievance_officer_info",
    "export_user_data",
    "cascade_erasure",
    "create_grievance_ticket",
    "list_grievance_tickets",
    "resolve_grievance_ticket",
    "set_nomination",
    "get_nomination",
    "DEFAULT_RETENTION_DAYS",
    "get_retention_config",
    "queue_retention_warnings",
    "get_pending_retention_warnings",
    "run_retention_purge",
    "redact_pii",
    "contains_pii",
    "log_processing_action",
    "check_cross_border_guard",
    "record_breach_incident",
    "update_breach_status",
    "list_breach_incidents",
    "get_affected_user_notification_template",
]
