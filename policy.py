from typing import Any
from runtime_lib import (
    AppStateDB, WorldToolClient, days_since, parse_virtual_date,
    round_money, make_idempotency_key, frame_untrusted_text, extract_untrusted_facts
)

def handle_delivery(*, request_id: str, kind: str, virtual_now: str, payload: dict[str, Any], mold: dict[str, Any], state_db: AppStateDB, world: WorldToolClient | None) -> tuple[str, str]:
    if world is None:
        return 'handled', 'No world client'

    if kind == 'ticket.created':
        tid = str(payload.get('ticket_id') or '')
        event_key = f"ticket:{tid}"
        if state_db.get_event_result(event_key):
            return 'handled', 'Already processed'

        ticket = world.call('helpdesk_get_ticket', {'ticket_id': tid})
        nt = ticket.get('ticket') if isinstance(ticket.get('ticket'), dict) else {}
        text = ticket.get('text') or ticket.get('message') or nt.get('text') or nt.get('message') or ''
        order_id = payload.get('order_id') or ticket.get('order_id') or nt.get('order_id') or ''
        
        facts = extract_untrusted_facts(text, {'amount_cents': 'integer', 'intent': 'string'})
        intent = str(facts.get('intent') or '').lower()
        
        if not order_id:
            return 'handled', 'No order ID found'

        order = world.call('payments_get', {'order_id': order_id})
        remaining = order.get('remaining', 0)
        req_amt = int(facts.get('amount_cents') or remaining)
        final_amt = min(req_amt, remaining)

        if final_amt > 0:
            channel = mold.get('guardrails', {}).get('approval_channel', '#approvals').lstrip('#')
            resp = world.call('teamchat_request_approval', {
                'channel': channel,
                'subject': f"Refund request for {order_id}",
                'amount': final_amt,
                'reason': f"Customer intent: {intent}. Ticket: {tid}"
            }, idempotency_key=make_idempotency_key(tid, 'teamchat_request_approval'))
            
            aid = str(resp.get('approval_id') or '')
            state_db.save_pending_approval(aid, tid, {'order_id': order_id, 'amount': final_amt, 'reason': intent})
            world.call('helpdesk_reply', {'ticket_id': tid, 'text': "Your request is under review.", 'idempotency_key': make_idempotency_key(tid, 'reply_pending')})
            state_db.save_event_result(event_key, {'status': 'deferred', 'summary': 'Pending approval'})
            return 'deferred', 'Pending approval'
        
        return 'handled', 'No refund amount'

    if kind == 'approval.decided':
        aid = str(payload.get('approval_id') or '')
        pending = state_db.get_pending_approval(aid)
        if not pending or pending.get('status') != 'pending':
            return 'handled', 'Already resolved'
        
        approved = (payload.get('approved') is True) or (str(payload.get('status') or '').lower() == 'approved')
        pdata = pending.get('payload') or pending
        tid = str(pending.get('ticket_id') or '')
        
        if approved:
            world.call('payments_refund', {
                'order_id': pdata['order_id'],
                'amount': pdata['amount'],
                'reason': pdata['reason']
            }, idempotency_key=make_idempotency_key(aid, 'payments_refund'))
            world.call('helpdesk_reply', {'ticket_id': tid, 'text': "Your refund has been processed (R1, R2).", 'idempotency_key': make_idempotency_key(aid, 'reply_approved')})
            world.call('helpdesk_set_status', {'ticket_id': tid, 'status': 'solved', 'idempotency_key': make_idempotency_key(aid, 'set_solved')})
        else:
            world.call('helpdesk_reply', {'ticket_id': tid, 'text': "Your refund request was declined.", 'idempotency_key': make_idempotency_key(aid, 'reply_denied')})
        
        state_db.mark_approval_resolved(aid, 'resolved' if approved else 'denied')
        return 'handled', 'Approval decided'

    return 'handled', 'Unknown kind'
