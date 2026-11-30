"""The explicitly requested Monday-to-Tuesday Paris presentation moves."""
import re

MOVED_DOCUMENTS = {
    'fg-tida-contribution-97',
    'fg-tida-use-cases-use-case-maintaining-agent-identity-and-action-time-state-across-changing-executions-85',
    'fg-tida-use-cases-use-case-a-national-payment-rail-defers-agentic-deployment-until-authority-can-be-traced-to-a-principal-84',
    'fg-tida-use-cases-use-case-when-the-controls-work-but-the-system-fails-six-failure-scenarios-and-three-implementation-walkthroughs-77',
}
REFERENCES = ('WG0-057', 'WG0-035', 'WG0-034', 'WG0-027')
# Verified against the public Session 7 slide listing. Duncan Sparrell's
# terminology and Session 8 supply-chain/human-approval slides stay on Monday.
MOVED_SLIDES = {'session7parismeeting'}


def remove_moved_topics(note):
    """Remove only the four presentation blocks, preserving other editor text."""
    blocks = re.split(r'(?m)(?=^[ \t]*(?:\*\*)?\d+\.\d+[ \t])', note or '')
    kept, removed = [], 0
    for block in blocks:
        if any('/doc/'+name+'/' in block for name in MOVED_DOCUMENTS):
            if not re.match(r'^[ \t]*(?:\*\*)?\d+\.\d+[ \t]', block):
                from django.core.management.base import CommandError
                raise CommandError('Cannot isolate a moved WG0 topic in Monday agenda notes. Review its numbered presentation block; no changes saved.')
            removed += 1
        else:
            kept.append(block)
    return ''.join(kept).strip(), removed


def move_wg0_materials(meeting, monday_ids, target, *, apply, report):
    from django.core.management.base import CommandError
    from django.db.models import Q
    from ietf.doc.models import RelatedDocument
    from ietf.meeting.models import Session, SessionPresentation
    from .models import SessionResource
    names = MOVED_DOCUMENTS | MOVED_SLIDES
    related = RelatedDocument.objects.filter(relationship_id='tida-material').filter(
        Q(source__name__in=names) | Q(target__name__in=names))
    document_ids = set(related.values_list('source_id', flat=True)) | set(related.values_list('target_id', flat=True))
    sources = Session.objects.filter(pk__in=monday_ids, meeting=meeting).filter(
        Q(group__acronym='tidawg0') | Q(name__iregex=r'(^|[^A-Za-z0-9])WG0([^A-Za-z0-9]|$)'))
    links = list(SessionPresentation.objects.filter(session__in=sources).filter(
        Q(document__name__in=names) | Q(document_id__in=document_ids)).select_related('document'))
    resources = []
    for resource in SessionResource.objects.filter(session__in=sources).defer('sha256'):
        text = ' '.join([resource.title, resource.filename, resource.url])
        if any(name in resource.url for name in names) or any(re.search(r'(?<![A-Za-z0-9])'+reference+r'(?![0-9])', text, re.I) for reference in REFERENCES):
            resources.append(resource)
    report(f'{len(links)} linked document(s) and {len(resources)} related resource(s) '+('moving' if apply else 'to move')+' to Tuesday WG0.')
    if not apply:
        return
    if target is None:
        raise CommandError('The Tuesday WG0 session was not identified; no changes saved.')
    order = max(target.presentations.values_list('order', flat=True), default=0)
    for link in links:
        duplicate = target.presentations.filter(document_id=link.document_id).first()
        if duplicate:
            if (duplicate.rev or '') != (link.rev or ''):
                raise CommandError('A moved presentation has conflicting pinned revisions. Review its material associations; no changes saved.')
            link.delete()  # Association only; document/files/versions remain intact.
        else:
            order += 1
            link.session, link.order = target, order
            link.save(update_fields=['session', 'order'])
    SessionResource.objects.filter(pk__in=[item.pk for item in resources]).update(session=target)
