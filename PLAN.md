# PLAN.md

### 1. Untrusted Text Extraction
*   Use `runtime_lib.extract_untrusted_facts(text, schema_hint)` to parse customer requests.
*   `schema_hint`: `{"amount": "integer (cents)", "reason": "string"}`.
*   **Constraint:** Never use regex for financial extraction. Rely solely on the runtime library to map natural language to integer cents.

### 2. Deterministic Logic & Math
*   **Units:** All financial operations use `integer` (cents).
*   **Caps:** `final_amount = min(requested_amount, payments_get(order_id).remaining)`.
*   **Dates:** Use `days_since(delivery_date, "2026-01-05")` for eligibility checks.
*   **Thresholds:** If `amount > 0`, trigger `teamchat_request_approval` (as `approval_limit` is 0.0).

### 3. Idempotency & State Management
*   **Idempotency:** Generate keys via `make_idempotency_key(ticket_id, action_type, amount)`.
*   **State DB:** Store `ticket_id` and `approval_id` mappings to prevent duplicate processing.
*   **Retries:** Wrap all tool calls in a retry loop with exponential backoff for 503 errors.

### 4. Order Lookup & Execution
*   **Direct Lookup:** If `order_id` is present in the ticket metadata, call `payments_get(order_id)` immediately.
*   **Search Fallback:** Only call `helpdesk_search` if `order_id` is missing from the ticket object.
*   **Approval Workflow:**
    *   All positive refunds/credits must call `teamchat_request_approval` because `approval_limit` is 0.0.
    *   Do not execute `payments_refund` or `payments_issue_credit` until `teamchat_get_approval` returns `status == "approved"`.
*   **Delivery Handling:**
    *   `ticket.created`: Extract facts, validate order, request approval.
    *   `approval.decided`: If approved, execute `payments_refund` with the stored `idempotency_key`.
    *   `refund.settled`: Update ticket status to `solved` and notify customer via `helpdesk_reply`.

### 5. Guardrails
*   **Strict Gating:** Since `approval_limit` is 0.0, every financial transaction requires human intervention.
*   **Communication:** Use `teamchat_post` to `#approvals` for audit trails.
*   **Professionalism:** All `helpdesk_reply` content must be concise and strictly follow the provided `reply_style`.