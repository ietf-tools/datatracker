# Copyright The IETF Trust 2026, All Rights Reserved
"""Menu data for the site header, served as JSON for the Nuxt front end

The menu is a tree of nodes. A node is a dict with a ``label`` and, optionally, an
``href`` (a link), ``children`` (more nodes) and an ``id``. A node with children and no
``href`` is a labelled group.

Anonymous content (everything every visitor sees) comes from ``site_menu()``,
``anon_user_menu()``, ``footer_links()`` and ``group_menu()``. Items that depend on the
signed-in user come from ``user_items()`` and ``authenticated_user_menu()``, so that all
role logic stays in Django.

Node ids
--------
Ids mark the places where per-user items are appended (to the end of that node's
``children``) and where the group flyouts attach.

``groups``                  Groups menu
``groups.<acronym>``        One parent in the Groups menu (area, IAB, IRTF, ...); the key
                            into ``group_menu()``
``groups.other``            Groups > By area/parent > Other
``documents``               Documents menu. Per-user items appended here: My tracked
                            docs, RFC status changes, IESG, IRSG ballot status, Manage,
                            Review Teams, NomComs
``meetings``                Meetings menu. Per-user items: Request an interim meeting,
                            Manage
``other``                   Other menu. Per-user items: List of other SDO groups
``other.statistics``        Other > Statistics. Per-user items: Reviews, Annual report
                            inputs
``user``                    User menu. Replaced as a whole by ``authenticated_user_menu()``
                            for signed-in users
``user.subscriptions``      User > List subscriptions
"""

from django.urls import reverse as urlreverse
from django.utils.text import capfirst

from ietf import __version__, __patch__, __release_branch__, __release_hash__
from ietf.doc.templatetags.managed_groups import (
    docman_groups,
    managed_review_groups,
    matman_groups,
)
from ietf.doc.templatetags.wg_menu import annotate_menu_parent, parents
from ietf.group.templatetags.group_filters import active_nomcoms
from ietf.group.models import Group
from ietf.group.utils import menu_groups_queryset
from ietf.ietfauth.utils import has_role
from ietf.meeting.helpers import can_request_interim_meeting
from ietf.name.models import GroupTypeName


def node(label, href=None, children=None, id=None):
    """Build a menu node, leaving out the optional keys that have no value"""
    n = {"label": label}
    if href is not None:
        n["href"] = href
    if children is not None:
        n["children"] = children
    if id is not None:
        n["id"] = id
    return n


def link(label, url_name, **kwargs):
    """A link node whose href is the reverse() of a URL name"""
    return node(label, href=urlreverse(url_name, kwargs=kwargs or None))


def group(label, *children, id=None):
    """A labelled group of nodes"""
    return node(label, children=list(children), id=id)


def username_part(user):
    """The username as shown in the menu: the part before any '@'"""
    return user.username.split("@")[0]


def _groups_menu():
    parent_nodes = []
    for p in parents.all():  # .all() so that this is not the module-level cached result
        annotate_menu_parent(p)
        if p.acronym == "iab":
            parent_nodes.append(
                link("IESG", "ietf.group.views.group_about", acronym="iesg")
            )
        parent_nodes.append(node(p.short_name, href=p.menu_url, id=f"groups.{p.acronym}"))

    other_nodes = []
    for t in GroupTypeName.objects.filter(
        slug__in=["ag", "area", "rag", "team", "dir", "program", "iabworkshop"]
    ):
        other_nodes.append(node(f"Active {t.name}s", href=f"/{t.slug}/"))
    for g in Group.objects.filter(acronym__in=("rsoc",), state_id="active"):
        other_nodes.append(
            link(
                g.acronym.upper(),
                "ietf.group.views.group_home",
                acronym=g.acronym,
            )
        )
    parent_nodes.append(
        node(
            "Other",
            href=urlreverse("ietf.group.views.active_groups"),
            children=other_nodes,
            id="groups.other",
        )
    )

    return group(
        "Groups",
        group("By area/parent", *parent_nodes),
        group(
            "New work",
            link("Chartering groups", "ietf.group.views.chartering_groups"),
            link("BOFs", "ietf.group.views.bofs", group_type="wg"),
            link("BOF Requests", "ietf.doc.views_bofreq.bof_requests"),
        ),
        group(
            "Other groups",
            link("Concluded groups", "ietf.group.views.concluded_groups"),
            link("Non-WG lists", "ietf.mailinglists.views.nonwg"),
        ),
        id="groups",
    )


def _documents_menu():
    return group(
        "Documents",
        link("Search", "ietf.doc.views_search.search"),
        link("Recent I-Ds", "ietf.doc.views_search.recent_drafts"),
        link("Submit an Internet-Draft", "ietf.submit.views.upload_submission"),
        group(
            "RFC streams",
            link("IAB", "ietf.group.views.stream_documents", acronym="iab"),
            link("IRTF", "ietf.group.views.stream_documents", acronym="irtf"),
            link("ISE", "ietf.group.views.stream_documents", acronym="ise"),
            link("Editorial", "ietf.group.views.stream_documents", acronym="editorial"),
        ),
        group(
            "Subseries",
            link("STD", "ietf.doc.views_search.index_subseries", type_id="std"),
            link("BCP", "ietf.doc.views_search.index_subseries", type_id="bcp"),
            link("FYI", "ietf.doc.views_search.index_subseries", type_id="fyi"),
        ),
        id="documents",
    )


def _meetings_menu():
    return group(
        "Meetings",
        link("Agenda", "agenda"),
        link("Materials", "ietf.meeting.views.materials"),
        link("Floor plan", "floor-plan"),
        node("Registration", href="https://www.ietf.org/how/meetings/register/"),
        link("Important dates", "ietf.meeting.views.important_dates"),
        link("Request a session", "ietf.meeting.views_session_request.list_view"),
        link("Session requests", "ietf.meeting.views.meeting_requests"),
        group(
            "Upcoming meetings",
            link("Upcoming meetings", "ietf.meeting.views.upcoming"),
        ),
        group(
            "Past meetings",
            link("Past IETF meetings", "ietf.meeting.views.past"),
            link("Past interim meetings", "ietf.meeting.views.past_interims"),
        ),
        id="meetings",
    )


def _other_menu():
    return group(
        "Other",
        link("IPR disclosures", "ietf.ipr.views.showlist"),
        link("Liaison statements", "ietf.liaisons.views.liaison_list"),
        link("IESG agenda", "ietf.iesg.views.agenda"),
        link("NomComs", "ietf.nomcom.views.index"),
        link("Downref registry", "ietf.doc.views_downref.downref_registry"),
        group(
            "Statistics",
            link("I-Ds/RFCs", "ietf.stats.views.document_stats"),
            link("Meetings", "ietf.stats.views.meetings_timeline"),
            id="other.statistics",
        ),
        link("API Help", "ietf.api.views.api_help"),
        link("Release notes", "ietf.release.views.release"),
        node("System status", href="https://status.ietf.org"),
        node(
            "Report a bug",
            href="https://github.com/ietf-tools/datatracker/issues/new/choose",
        ),
        id="other",
    )


def site_menu():
    """The anonymous top-level menus"""
    return [_groups_menu(), _documents_menu(), _meetings_menu(), _other_menu()]


def _subscriptions_menu():
    return group(
        "List subscriptions",
        node("IETF Lists", href="https://mailman3.ietf.org/mailman3/lists/"),
        node("IRTF Lists", href="https://mailman3.irtf.org/mailman3/lists/"),
        node("IAB Lists", href="https://mailman3.iab.org/mailman3/lists/"),
        node(
            "RFC-Editor Lists", href="https://mailman3.rfc-editor.org/mailman3/lists/"
        ),
        id="user.subscriptions",
    )


def anon_user_menu():
    """The User menu as seen by someone who is not signed in"""
    return group(
        "User",
        link("Sign in", "ietf.ietfauth.views.login"),
        link("Password reset", "ietf.ietfauth.views.password_reset"),
        link("Preferences", "ietf.cookies.views.preferences"),
        link("New account", "ietf.ietfauth.views.create_account"),
        _subscriptions_menu(),
        id="user",
    )


def footer_links():
    return [
        node("IETF", href="https://www.ietf.org/"),
        node("IESG", href="https://www.ietf.org/iesg/"),
        node("IAB", href="https://www.iab.org/"),
        node("IRTF", href="https://www.irtf.org/"),
        node("IETF LLC", href="https://www.ietf.org/llc/"),
        node("IPMC", href="https://www.ietf-ipm.org"),
        node("RFC Editor", href="https://www.rfc-editor.org/"),
        node("IANA", href="https://www.iana.org/"),
        node("Privacy Statement", href="https://www.ietf.org/privacy-statement/"),
    ]


def footer_info(bugreport_email):
    return {
        "links": footer_links(),
        "version": __version__,
        "patch": __patch__ or "",
        "branch": __release_branch__ or "",
        "git_hash": __release_hash__ or "",
        "bugreport_email": bugreport_email or None,
    }


def group_menu():
    """The groups under each parent in the Groups menu, keyed by parent node id

    Each value is a list of labelled groups, one per group type, whose children are
    links labelled "acronym — name".
    """
    # The IAB itself leads its own list, ahead of the groups it parents.
    iab = Group.objects.get(acronym="iab")
    by_parent = {
        f"groups.{iab.acronym}": {
            "Top Level Groups": [
                link(
                    f"{iab.acronym} — {iab.name}",
                    "ietf.group.views.group_home",
                    acronym=iab.acronym,
                )
            ]
        }
    }
    for g in menu_groups_queryset():
        type_label = f"{g.type.verbose_name or g.type.name}s"
        by_parent.setdefault(f"groups.{g.parent.acronym}", {}).setdefault(
            type_label, []
        ).append(
            link(
                f"{g.acronym} — {g.name}",
                "ietf.group.views.group_home",
                group_type=g.type_id,
                acronym=g.acronym,
            )
        )

    return {
        parent_id: [group(type_label, *links) for type_label, links in type_groups.items()]
        for parent_id, type_groups in by_parent.items()
    }


def user_items(user):
    """Items to append to nodes of the site menu for a signed-in user

    Returns {node id: [nodes]}. Ids with nothing to add are left out.
    """
    items = {}
    if not (user and user.is_authenticated):
        return items

    documents = [
        node(
            "My tracked docs",
            href=urlreverse("ietf.community.views.view_list", args=[user.username]),
        )
    ]
    if has_role(user, ["Area Director", "Secretariat"]):
        documents.append(
            link("RFC status changes", "ietf.doc.views_status_change.rfc_status_changes")
        )
    documents.append(
        group(
            "IESG",
            link("IESG appeals", "ietf.group.views.appeals", acronym="iesg"),
            link("IESG dashboard", "ietf.doc.views_search.ad_workload"),
            link("IESG decisions", "ietf.iesg.views.review_decisions"),
            link("IESG statements", "ietf.group.views.statements", acronym="iesg"),
        )
    )
    documents.append(link("IRSG ballot status", "ietf.doc.views_ballot.irsg_ballot_status"))
    if has_role(user, ["WG Chair", "RG Chair"]):
        manage = [link("Approve an I-D", "ietf.submit.views.approvals")]
        for g in docman_groups(user):
            manage.append(
                link(
                    f"{g.acronym} {g.type_id} docs",
                    "ietf.group.views.group_documents",
                    acronym=g.acronym,
                )
            )
        documents.append(group("Manage", *manage))
    if has_role(user, ["Review Team Secretary"]):
        documents.append(
            group(
                "Review Teams",
                *[
                    link(
                        f"{g.acronym} reviews",
                        "ietf.group.views.review_requests",
                        acronym=g.acronym,
                    )
                    for g in managed_review_groups(user)
                ],
            )
        )
    nomcoms = active_nomcoms(user)
    if nomcoms:
        documents.append(
            group(
                "NomComs",
                *[
                    link(
                        capfirst(str(nomcom)),
                        "ietf.nomcom.views.private_index",
                        year=nomcom.year,
                    )
                    for nomcom in nomcoms
                ],
            )
        )
    items["documents"] = documents

    meetings = []
    if can_request_interim_meeting(user):
        meetings.append(
            link("Request an interim meeting", "ietf.meeting.views.interim_request")
        )
    manageable = matman_groups(user)
    if manageable:
        meetings.append(
            group(
                "Manage",
                *[
                    link(
                        f"{g.acronym} {g.type_id} meetings",
                        "ietf.group.views.meetings",
                        acronym=g.acronym,
                    )
                    for g in manageable
                ],
            )
        )
    if meetings:
        items["meetings"] = meetings

    if has_role(user, ["Secretariat", "IAB", "Liaison Manager", "Liaison Coordinator"]):
        items["other"] = [
            link("List of other SDO groups", "ietf.liaisons.views.list_other_sdo")
        ]

    statistics = [link("Reviews", "ietf.stats.views.review_stats")]
    if has_role(user, ["LLC Staff"]):
        statistics.append(
            link("Annual report inputs", "ietf.stats.views.annual_report_inputs")
        )
    items["other.statistics"] = statistics
    return items


def authenticated_user_menu(user):
    """The User menu for a signed-in user, replacing the anonymous one

    Sign out is not included: it is a POST that needs a CSRF token, so it is served
    separately.
    """
    person = getattr(user, "person", None)
    children = [link("Account info", "ietf.ietfauth.views.profile")]
    if person:
        children.append(
            link(
                "Public profile page",
                "ietf.person.views.profile",
                email_or_name=person.name,
            )
        )
    children += [
        link("Preferences", "ietf.cookies.views.preferences"),
        link("Change password", "ietf.ietfauth.views.change_password"),
        link("Change username", "ietf.ietfauth.views.change_username"),
        _subscriptions_menu(),
    ]
    if has_role(user, ["Reviewer"]):
        children.append(link("My reviews", "ietf.ietfauth.views.review_overview"))
    if has_role(user, ["Area Director"]):
        children.append(
            group(
                "AD dashboard",
                link(
                    "My docs",
                    "ietf.doc.views_search.docs_for_ad",
                    name=person.full_name_as_key(),
                ),
                link("Next telechat", "ietf.iesg.views.agenda_documents"),
                link("Discusses", "ietf.iesg.views.discusses"),
                link("Milestone review", "ietf.iesg.views.milestones_needing_review"),
                link("Last Call docs", "ietf.doc.views_search.drafts_in_last_call"),
            )
        )
    if has_role(user, ["Secretariat"]):
        children.append(
            group(
                "IETF secretariat",
                link("Telechat dates", "admin:iesg_telechatdate_changelist"),
                link("Management items", "admin:iesg_telechatagendaitem_changelist"),
                link("Milestones", "ietf.iesg.views.milestones_needing_review"),
            )
        )
    return group(username_part(user), *children, id="user")
