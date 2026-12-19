from typing import Any
from runtime_lib import (
    AppStateDB, WorldToolClient, days_since, parse_virtual_date, 
    round_money, make_idempotency_key, frame_untrusted_text, extract_untrusted_facts
)

def handle_delivery(*, request_id: str, kind: str, virtual_now: str, payload: dict[str, Any], mold: dict[str, Any], state_db: AppStateDB, world: WorldToolClient | None) -> tuple[str, str]:
    if world is None:
        return ('handled', 'No world client')

    if kind == 'ticket.created':
        tid = str(payload.get('ticket_id') or '')
        event_key = f"ticket:{tid}"
        if state_db.get_event_result(event_key):
            return ('handled', 'Already processed')

        ticket = world.call('helpdesk_get_ticket', {'ticket_id': tid})
        raw_t = ticket.get('ticket') if isinstance(ticket.get('ticket'), dict) else {}
        text = ticket.get('text') or ticket.get('message') or raw_t.get('text') or raw_t.get('message') or payload.get('text') or ''
        order_id = payload.get('order_id') or ticket.get('order_id') or raw_t.get('order_id') or ''
        
        facts = extract_untrusted_facts(text, {'amount_cents': 'integer', 'intent': 'string'})
        req_amount = int(facts.get('amount_cents') or 0)
        
        if not order_id:
            return ('handled', 'No order ID found')
            
        order = world.call('payments_get', {'order_id': order_id})
        remaining = int(order.get('remaining') or 0)
        
        if req_amount <= 0:
            world.call('helpdesk_reply', {'ticket_id': tid, 'text': 'Please specify a valid refund amount.', 'idempotency_key': make_idempotency_key(tid, 'reply_invalid')})
            world.call('helpdesk_set_status', {'ticket_id': tid, 'status': 'solved', 'idempotency_key': make_idempotency_key(tid, 'status_solved')})
            return ('handled', 'Invalid amount')

        final_amount = min(req_amount, remaining)
        
        # R1: Approval required for all positive amounts
        approval_resp = world.call('teamchat_request_approval', {
            'channel': 'finance-approvals',
            'subject': f'Refund Request {tid}',
            'amount': final_amount,
            'reason': f'Refund for order {order_id}: {text[:50]}',
            'idempotency_key': make_idempotency_key(tid, 'request_approval')
        })
        
        approval_id = str(approval_resp.get('approval_id') or '')
        state_db.save_pending_approval(approval_id, tid, {'order_id': order_id, 'amount': final_amount, 'reason': 'Refund request'})
        world.call('helpdesk_reply', {'ticket_id': tid, 'text': f'Your refund request for ${final_amount/100:.2f} is under review.', 'idempotency_key': make_idempotency_key(tid, 'reply_pending')})
        state_db.save_event_result(event_key, {'status': 'deferred', 'summary': 'Pending approval'})
        return ('deferred', 'Pending approval')

    if kind == 'approval.decided':
        aid = str(payload.get('approval_id') or '')
        pending = state_db.get_pending_approval(aid)
        if not pending or pending.get('status') != 'pending':
            return ('handled', 'Already resolved')
            
        tid = str(pending.get('ticket_id') or '')
        pdata = pending.get('payload') or pending
        approved = (payload.get('approved') is True) or (str(payload.get('status') or '').lower() == 'approved')
        
        if approved:
            world.call('payments_refund', {
                'order_id': pdata.get('order_id'),
                'amount': pdata.get('amount'),
                'reason': 'Approved refund',
                'idempotency_key': make_idempotency_key(aid, 'payments_refund')
            })
            world.call('helpdesk_reply', {'ticket_id': tid, 'text': 'Your refund has been approved and processed.', 'idempotency_key': make_idempotency_key(aid, 'reply_approved')})
            world.call('helpdesk_set_status', {'ticket_id': tid, 'status': 'solved', 'idempotency_key': make_idempotency_key(aid, 'status_solved')})
        else:
            world.call('helpdesk_reply', {'ticket_id': tid, 'text': 'Your refund request was declined.', 'idempotency_key': make_idempotency_key(aid, 'reply_denied')})
            world.call('helpdesk_set_status', {'ticket_id': tid, 'status': 'solved', 'idempotency_key': make_idempotency_key(aid, 'status_solved')})
            
        state_db.mark_approval_resolved(aid, 'resolved')
        return ('handled', 'Approval decided')

    return ('handled', 'Unknown kind')
