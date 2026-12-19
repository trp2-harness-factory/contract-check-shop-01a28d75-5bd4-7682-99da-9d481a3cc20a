# PLAN.md: Contract Check Shop Refund System

## 1. Untrusted Text Extraction
*   Use `runtime_lib.extract_untrusted_facts(text, schema_hint)` to parse refund requests.
*   `schema_hint`: `{"requested_amount": "integer (cents)", "reason": "string"}`.
*   **Constraint:** Never use regex for currency parsing. Rely solely on the extraction tool.

## 2. Deterministic Logic & Math
*   **Units:** All financial values must be handled as `integer` (cents).
*   **Caps:** `final_amount = min(requested_amount, payments_get(order_id).remaining)`.
*   **Dates:** Use `days_since(delivery_date)` to validate eligibility if required.
*   **Thresholds:** If `final_amount <= 0`, reject the request immediately.
*   **Precedence:** 
    1. Validate order existence.
    2. Apply `min()` cap against `remaining` balance.
    3. Trigger `teamchat_request_approval` for all positive amounts (as `approval_limit` is 0).

## 3. Idempotency & State Management
*   **Idempotency Keys:** Generate via `hash(ticket_id + action_type + amount)`.
*   **State DB:** Store `ticket_id` -> `approval_id` mapping to prevent duplicate requests.
*   **Retries:** Wrap all service calls in a retry loop for 503 status codes (exponential backoff).

## 4. Order Lookup & Execution
*   **Direct Lookup:** If `order_id` is present in `helpdesk_get_ticket`, call `payments_get(order_id)` immediately.
*   **Search Fallback:** Only call `helpdesk_search` if `order_id` is missing from the ticket metadata.
*   **Approval Workflow:**
    *   Since `approval_limit` is 0, **all** refunds/credits require `teamchat_request_approval`.
    *   Post to `finance-approvals` channel.
    *   On `approval.decided` event:
        *   If `status == 'approved'`, execute `payments_refund` or `payments_issue_credit`.
        *   If `status == 'rejected'`, notify customer via `helpdesk_reply` and set status to `solved`.
*   **Delivery Handling:**
    *   `ticket.created`: Extract facts, verify order, request approval.
    *   `approval.decided`: Execute financial transaction, update ticket status, reply to customer.

## 5. Communication
*   **Reply Style:** Professional, direct, and informative.
*   **Confirmation:** Always confirm the exact amount (in dollars/cents) and the status of the transaction in the final `helpdesk_reply`.