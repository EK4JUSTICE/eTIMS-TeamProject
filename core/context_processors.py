from .models import Branch, Organization


def tenant_context(request):
    orgs = Organization.objects.order_by('name')
    active_org_id = request.session.get('active_org_id')
    active_org = orgs.filter(id=active_org_id).first() if active_org_id else orgs.first()
    branches = Branch.objects.filter(organization=active_org).order_by('name') if active_org else Branch.objects.none()
    return {
        'tenant_orgs': orgs,
        'tenant_branches': branches,
        'active_org_id': active_org.id if active_org else None,
        'active_branch_id': request.session.get('active_branch_id'),
    }
