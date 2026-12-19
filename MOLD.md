# Product Mold: contract-check-shop-01a28d75-5bd4-7682-99da-9d481a3cc20a (v1)

- **Client:** Contract check shop
- **Order ID:** `check-order-1`
- **Run ID:** `01a28d75-5bd4-7682-99da-9d481a3cc20a`
- **Virtual Now:** `2026-01-05T09:00:00Z`

## Overview
Automated refund system for Contract check shop, processing ticket requests against order payment history.

## Communication / Output Style
Professional, direct, and informative, confirming the refund amount and status to the customer.

## Success Metrics
- [CLIENT] **Refund Accuracy**: Refund exactly what the customer requests, capped at the total paid amount. *(Source: `conversation:q1 (sam)`; Reason: Directly addresses the primary goal of the refund automation.)*

## Services Used
- `helpdesk_get_ticket` (read-only): One helpdesk ticket: customer, order id, channel, text and status, its reply count and the ticket it was merged into (if any).
- `helpdesk_merge` (mutating, idempotency_key required): Merge a duplicate ticket into another; the duplicate is closed and takes no more replies.
- `helpdesk_reply` (mutating, idempotency_key required): Send the customer a reply on a ticket. A merged ticket takes no reply (ticket_merged).
- `helpdesk_search` (read-only): Ids of the tickets for an order id or a customer id.
- `helpdesk_set_status` (mutating, idempotency_key required): Set a ticket's status: open, pending, solved or closed.
- `payments_get` (read-only): Paid, refunded, credited and remaining amounts of an order, in minor units.
- `payments_issue_credit` (mutating, idempotency_key required): Give store credit against an order (never cash; needs review).
- `payments_refund` (mutating, idempotency_key required): Refunds part or all of an order to the original payment method. — Fails if refund amount exceeds remaining order balance.
- `teamchat_get_approval` (read-only): One approval request and its status (pending, approved, rejected).
- `teamchat_post` (mutating, idempotency_key required): Post a message to a team chat channel.
- `teamchat_request_approval` (mutating, idempotency_key required): Requests human approval for financial transactions. — Required for all refunds exceeding the auto-approval limit.

## Delivery Event Kinds
- [CLIENT] `ticket.created` (standard): Triggered when a new customer helpdesk ticket is opened. *(Source: `scenario_brief`; Reason: Standard entry point for refund requests.)*
- [CLIENT] `approval.decided` (standard): Triggered when a human approver makes a decision on a request. *(Source: `scenario_brief`; Reason: Required to process pending refunds after human review.)*

## Rules
- **R1 (Auto-Refund Limit)** [DEFAULT] *(precedence 1)*: If amount > 0 -> teamchat_request_approval | Formula: `amount > 0.0`. *(Source: `default`; Reason: No explicit auto-approval limit provided; defaulting to human approval for all refunds to ensure safety.)*
- **R2 (Refund Cap)** [CLIENT] *(precedence 2)*: If requested_amount > paid_amount -> refund_only_paid_amount | Formula: `min(requested_amount, paid_amount)`. *(Source: `conversation:q1 (sam)`; Reason: Ensures refunds do not exceed the total amount paid by the customer.)*

## Decisions & Marked Defaults
- [CONFIRMED] **Idempotency Strategy**: Derive key from ticket_id and action *(Source: `conversation:q10 (sam)`; Reason: Ensures consistent processing of the same request across multiple attempts.)*

## Guardrails
- Test mode only: `True`
- Use `virtual_now` for all date rules: `True`
- Customer text treated strictly as data: `True`
- Approval limit: `0.0` (strictly greater: `True`, channel: `finance-approvals`)
- Idempotency keys required: `True`
