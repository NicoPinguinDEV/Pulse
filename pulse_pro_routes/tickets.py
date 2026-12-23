"""Tickets routes for pulse_pro."""

from pulse_pro import (
    Cookie,
    Form,
    HTTPException,
    Request,
    db,
    render_pro_page,
)
from pulse_registration_identity import preserve_endpoint_names


def register(cctx, ws):
    async def tickets_v5(request: Request, user_session: str=Cookie(None)):
        # Guided case handling: triage, filters, pagination and the existing /tickets/action route.
        c=cctx(request,user_session)
        # AUTHZ-2: the list exposes names, claimers and close reasons of every ticket -> ticket management only
        # (the former webserver route required can_manage_tickets before remove_and_add replaced it).
        if not (c.perms.get('can_manage_tickets') or c.perms.get('can_promote') or c.perms.get('is_admin')):
            raise HTTPException(403,'Dafür fehlt dir die Berechtigung.')
        from pulse_ticket_center import render_ticket_center
        return render_ticket_center(ws, c, request, render_pro_page)

    async def ticket_update_v5(request: Request, ticket_id: str=Form(...), priority: str=Form(...), user_session: str=Cookie(None)):
        c=cctx(request,user_session); manager=c.perms.get('can_manage_tickets') or c.perms.get('can_promote') or c.perms.get('is_admin')
        if not manager: raise HTTPException(403,'Dafür fehlt dir die Berechtigung.')
        if priority not in ('low','normal','high','urgent'): raise HTTPException(400,'Ungültige Priorität.')
        # AUTHZ-1: guild + category check after loading the ticket (no write for a ticket the viewer may not see).
        if not ws.pulse_ticket_access.can_access_ticket(c,db.get_ticket(ticket_id=ticket_id)): return ws.back('/tickets','Ticket nicht gefunden.',False)
        if not db.update_ticket_priority(ticket_id,priority,c.user['id'],c.user.get('global_name') or 'Team'): return ws.back('/tickets','Ticket nicht gefunden.',False)
        ws.log_audit(c.user.get('global_name'),c.user['id'],'Ticket Priorität geändert',f'{ticket_id} → {priority}')
        return ws.back('/tickets','Ticket aktualisiert.')

    # ---------------- Voice-Support / Bereitschaft ----------------

    preserve_endpoint_names((tickets_v5, ticket_update_v5,), "pulse_pro")
    return (ticket_update_v5, tickets_v5,)
