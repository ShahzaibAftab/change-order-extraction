"""Output field names, in output order."""

FIELDS = (
    "project_name",
    "contract_number",
    "change_order_number",
    "date",
    "requested_by",
    "description",
    "amount",
    "schedule_impact_days",
    "approval_status",
)

# A change order cannot be processed without these; if any is missing the
# record goes to review even when we are confident it is truly absent.
REQUIRED_FOR_PROCESSING = ("change_order_number", "description", "amount")
