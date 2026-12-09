# Copyright The IETF Trust 2026, All Rights Reserved
"""Menu data for the site header, served as JSON to the Nuxt front end.

A menu node is a dict with a ``label`` and optionally ``href``, ``children`` and ``id``. A node
with children and no ``href`` is a labelled group.

The anonymous builders (``build_site_menu``, ``build_anonymous_user_menu``,
``build_footer_links``, ``build_group_menus_by_parent_id``) MUST NOT depend on the user.
``build_user_menu_items_by_node_id`` and ``build_authenticated_user_menu`` hold all role logic.

``build_user_menu_items_by_node_id`` returns nodes keyed by the ``id`` of the node they are
appended to, so a node MUST have an ``id`` wherever per-user items attach.
``build_group_menus_by_parent_id`` is keyed by the ``groups.<acronym>`` ids of the Groups menu
parents.

The node id values are part of the JSON contract with the Nuxt front end. Do not change them.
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
from ietf.group.utils import get_menu_groups_queryset
from ietf.ietfauth.utils import has_role
from ietf.meeting.helpers import can_request_interim_meeting
from ietf.name.models import GroupTypeName

# Absolute URLs of off-site pages linked from the menus and footer.
MEETING_REGISTRATION_URL = "https://www.ietf.org/how/meetings/register/"
SYSTEM_STATUS_URL = "https://status.ietf.org"
BUG_REPORT_URL = "https://github.com/ietf-tools/datatracker/issues/new/choose"
IETF_MAILING_LISTS_URL = "https://mailman3.ietf.org/mailman3/lists/"
IRTF_MAILING_LISTS_URL = "https://mailman3.irtf.org/mailman3/lists/"
IAB_MAILING_LISTS_URL = "https://mailman3.iab.org/mailman3/lists/"
RFC_EDITOR_MAILING_LISTS_URL = "https://mailman3.rfc-editor.org/mailman3/lists/"
IETF_HOME_URL = "https://www.ietf.org/"
IESG_HOME_URL = "https://www.ietf.org/iesg/"
IAB_HOME_URL = "https://www.iab.org/"
IRTF_HOME_URL = "https://www.irtf.org/"
IETF_LLC_HOME_URL = "https://www.ietf.org/llc/"
IPMC_HOME_URL = "https://www.ietf-ipm.org"
RFC_EDITOR_HOME_URL = "https://www.rfc-editor.org/"
IANA_HOME_URL = "https://www.iana.org/"
PRIVACY_STATEMENT_URL = "https://www.ietf.org/privacy-statement/"

IAB_ACRONYM = "iab"
IESG_ACRONYM = "iesg"
RSOC_ACRONYM = "rsoc"
# Group types listed as "Active <type>s" in the Other flyout of the Groups menu.
OTHER_GROUP_TYPE_SLUGS = ["ag", "area", "rag", "team", "dir", "program", "iabworkshop"]
# Acronyms of groups listed individually in the Other flyout, in addition to the types.
OTHER_GROUP_ACRONYMS = (RSOC_ACRONYM,)

GROUPS_NODE_ID = "groups"
GROUPS_NODE_ID_PREFIX = "groups."
GROUPS_OTHER_NODE_ID = "groups.other"
DOCUMENTS_NODE_ID = "documents"
MEETINGS_NODE_ID = "meetings"
OTHER_NODE_ID = "other"
OTHER_STATISTICS_NODE_ID = "other.statistics"
USER_NODE_ID = "user"
USER_SUBSCRIPTIONS_NODE_ID = "user.subscriptions"

# Role names that gate per-user menu items.
RFC_STATUS_CHANGE_ROLE_NAMES = ["Area Director", "Secretariat"]
DOCUMENT_MANAGER_ROLE_NAMES = ["WG Chair", "RG Chair"]
REVIEW_TEAM_ROLE_NAMES = ["Review Team Secretary"]
OTHER_SDO_GROUP_ROLE_NAMES = ["Secretariat", "IAB", "Liaison Manager", "Liaison Coordinator"]
ANNUAL_REPORT_ROLE_NAMES = ["LLC Staff"]
REVIEWER_ROLE_NAMES = ["Reviewer"]
AREA_DIRECTOR_ROLE_NAMES = ["Area Director"]
SECRETARIAT_ROLE_NAMES = ["Secretariat"]


def build_menu_node(label, href=None, children=None, node_id=None):
    """Builds a menu node, omitting optional keys that have no value."""
    menu_node = {"label": label}
    if href is not None:
        menu_node["href"] = href
    if children is not None:
        menu_node["children"] = children
    if node_id is not None:
        menu_node["id"] = node_id
    return menu_node


def build_menu_link_node(label, url_name, **url_kwargs):
    """Link node whose href is the reverse() of ``url_name``."""
    return build_menu_node(label, href=urlreverse(url_name, kwargs=url_kwargs or None))


def build_menu_group_node(label, *children, node_id=None):
    """Labelled group of nodes."""
    return build_menu_node(label, children=list(children), node_id=node_id)


def get_username_without_domain(user):
    """Username without the domain part ('@' and after)."""
    return user.username.split("@")[0]


def _build_groups_menu():
    parent_nodes = []
    for parent_group in parents.all():  # .all() avoids the queryset result cached at module level
        annotate_menu_parent(parent_group)
        if parent_group.acronym == IAB_ACRONYM:
            parent_nodes.append(
                build_menu_link_node("IESG", "ietf.group.views.group_about", acronym=IESG_ACRONYM)
            )
        parent_nodes.append(build_menu_node(parent_group.short_name, href=parent_group.menu_url, node_id=f"{GROUPS_NODE_ID_PREFIX}{parent_group.acronym}"))

    other_nodes = []
    for group_type in GroupTypeName.objects.filter(slug__in=OTHER_GROUP_TYPE_SLUGS):
        other_nodes.append(
            build_menu_node(f"Active {group_type.name}s", href=f"/{group_type.slug}/")
        )
    for group in Group.objects.filter(acronym__in=OTHER_GROUP_ACRONYMS, state_id="active"):
        other_nodes.append(
            build_menu_link_node(
                group.acronym.upper(),
                "ietf.group.views.group_home",
                acronym=group.acronym,
            )
        )
    parent_nodes.append(
        build_menu_node(
            "Other",
            href=urlreverse("ietf.group.views.active_groups"),
            children=other_nodes,
            node_id=GROUPS_OTHER_NODE_ID,
        )
    )

    return build_menu_group_node(
        "Groups",
        build_menu_group_node("By area/parent", *parent_nodes),
        build_menu_group_node(
            "New work",
            build_menu_link_node("Chartering groups", "ietf.group.views.chartering_groups"),
            build_menu_link_node("BOFs", "ietf.group.views.bofs", group_type="wg"),
            build_menu_link_node("BOF Requests", "ietf.doc.views_bofreq.bof_requests"),
        ),
        build_menu_group_node(
            "Other groups",
            build_menu_link_node("Concluded groups", "ietf.group.views.concluded_groups"),
            build_menu_link_node("Non-WG lists", "ietf.mailinglists.views.nonwg"),
        ),
        node_id=GROUPS_NODE_ID,
    )


def _build_documents_menu():
    return build_menu_group_node(
        "Documents",
        build_menu_link_node("Search", "ietf.doc.views_search.search"),
        build_menu_link_node("Recent I-Ds", "ietf.doc.views_search.recent_drafts"),
        build_menu_link_node("Submit an Internet-Draft", "ietf.submit.views.upload_submission"),
        build_menu_group_node(
            "RFC streams",
            build_menu_link_node("IAB", "ietf.group.views.stream_documents", acronym=IAB_ACRONYM),
            build_menu_link_node("IRTF", "ietf.group.views.stream_documents", acronym="irtf"),
            build_menu_link_node("ISE", "ietf.group.views.stream_documents", acronym="ise"),
            build_menu_link_node("Editorial", "ietf.group.views.stream_documents", acronym="editorial"),
        ),
        build_menu_group_node(
            "Subseries",
            build_menu_link_node("STD", "ietf.doc.views_search.index_subseries", type_id="std"),
            build_menu_link_node("BCP", "ietf.doc.views_search.index_subseries", type_id="bcp"),
            build_menu_link_node("FYI", "ietf.doc.views_search.index_subseries", type_id="fyi"),
        ),
        node_id=DOCUMENTS_NODE_ID,
    )


def _build_meetings_menu():
    return build_menu_group_node(
        "Meetings",
        build_menu_link_node("Agenda", "agenda"),
        build_menu_link_node("Materials", "ietf.meeting.views.materials"),
        build_menu_link_node("Floor plan", "floor-plan"),
        build_menu_node("Registration", href=MEETING_REGISTRATION_URL),
        build_menu_link_node("Important dates", "ietf.meeting.views.important_dates"),
        build_menu_link_node("Request a session", "ietf.meeting.views_session_request.list_view"),
        build_menu_link_node("Session requests", "ietf.meeting.views.meeting_requests"),
        build_menu_group_node(
            "Upcoming meetings",
            build_menu_link_node("Upcoming meetings", "ietf.meeting.views.upcoming"),
        ),
        build_menu_group_node(
            "Past meetings",
            build_menu_link_node("Past IETF meetings", "ietf.meeting.views.past"),
            build_menu_link_node("Past interim meetings", "ietf.meeting.views.past_interims"),
        ),
        node_id=MEETINGS_NODE_ID,
    )


def _build_other_menu():
    return build_menu_group_node(
        "Other",
        build_menu_link_node("IPR disclosures", "ietf.ipr.views.showlist"),
        build_menu_link_node("Liaison statements", "ietf.liaisons.views.liaison_list"),
        build_menu_link_node("IESG agenda", "ietf.iesg.views.agenda"),
        build_menu_link_node("NomComs", "ietf.nomcom.views.index"),
        build_menu_link_node("Downref registry", "ietf.doc.views_downref.downref_registry"),
        build_menu_group_node(
            "Statistics",
            build_menu_link_node("I-Ds/RFCs", "ietf.stats.views.document_stats"),
            build_menu_link_node("Meetings", "ietf.stats.views.meetings_timeline"),
            node_id=OTHER_STATISTICS_NODE_ID,
        ),
        build_menu_link_node("API Help", "ietf.api.views.api_help"),
        build_menu_link_node("Release notes", "ietf.release.views.release"),
        build_menu_node("System status", href=SYSTEM_STATUS_URL),
        build_menu_node(
            "Report a bug",
            href=BUG_REPORT_URL,
        ),
        node_id=OTHER_NODE_ID,
    )


def build_site_menu():
    """Anonymous top-level menus."""
    return [_build_groups_menu(), _build_documents_menu(), _build_meetings_menu(), _build_other_menu()]


def _build_subscriptions_menu():
    return build_menu_group_node(
        "List subscriptions",
        build_menu_node("IETF Lists", href=IETF_MAILING_LISTS_URL),
        build_menu_node("IRTF Lists", href=IRTF_MAILING_LISTS_URL),
        build_menu_node("IAB Lists", href=IAB_MAILING_LISTS_URL),
        build_menu_node(
            "RFC-Editor Lists", href=RFC_EDITOR_MAILING_LISTS_URL
        ),
        node_id=USER_SUBSCRIPTIONS_NODE_ID,
    )


def build_anonymous_user_menu():
    """User menu for an anonymous visitor."""
    return build_menu_group_node(
        "User",
        build_menu_link_node("Sign in", "ietf.ietfauth.views.login"),
        build_menu_link_node("Password reset", "ietf.ietfauth.views.password_reset"),
        build_menu_link_node("Preferences", "ietf.cookies.views.preferences"),
        build_menu_link_node("New account", "ietf.ietfauth.views.create_account"),
        _build_subscriptions_menu(),
        node_id=USER_NODE_ID,
    )


def build_footer_links():
    return [
        build_menu_node("IETF", href=IETF_HOME_URL),
        build_menu_node("IESG", href=IESG_HOME_URL),
        build_menu_node("IAB", href=IAB_HOME_URL),
        build_menu_node("IRTF", href=IRTF_HOME_URL),
        build_menu_node("IETF LLC", href=IETF_LLC_HOME_URL),
        build_menu_node("IPMC", href=IPMC_HOME_URL),
        build_menu_node("RFC Editor", href=RFC_EDITOR_HOME_URL),
        build_menu_node("IANA", href=IANA_HOME_URL),
        build_menu_node("Privacy Statement", href=PRIVACY_STATEMENT_URL),
    ]


def build_footer_info(bug_report_email_address):
    return {
        "links": build_footer_links(),
        "version": __version__,
        "patch": __patch__ or "",
        "branch": __release_branch__ or "",
        "git_hash": __release_hash__ or "",
        "bug_report_email_address": bug_report_email_address or None,
    }


def build_group_menus_by_parent_id():
    """Groups under each Groups menu parent, keyed by parent node id.

    Each value is a list of labelled groups, one per group type. Each link is labelled with the
    group's acronym and name.
    """
    # The IAB group is listed first in its own flyout.
    iab_group = Group.objects.get(acronym=IAB_ACRONYM)
    by_parent = {
        f"{GROUPS_NODE_ID_PREFIX}{iab_group.acronym}": {
            "Top Level Groups": [
                build_menu_link_node(
                    f"{iab_group.acronym} — {iab_group.name}",
                    "ietf.group.views.group_home",
                    acronym=iab_group.acronym,
                )
            ]
        }
    }
    for group in get_menu_groups_queryset():
        type_label = f"{group.type.verbose_name or group.type.name}s"
        by_parent.setdefault(f"{GROUPS_NODE_ID_PREFIX}{group.parent.acronym}", {}).setdefault(
            type_label, []
        ).append(
            build_menu_link_node(
                f"{group.acronym} — {group.name}",
                "ietf.group.views.group_home",
                group_type=group.type_id,
                acronym=group.acronym,
            )
        )

    return {
        parent_id: [build_menu_group_node(type_label, *links) for type_label, links in type_groups.items()]
        for parent_id, type_groups in by_parent.items()
    }


def build_user_menu_items_by_node_id(user):
    """Per-user nodes to append to the site menu, as {node id: [nodes]}.

    Ids with nothing to add are omitted.
    """
    items = {}
    if not (user and user.is_authenticated):
        return items

    documents = [
        build_menu_node(
            "My tracked docs",
            href=urlreverse("ietf.community.views.view_list", args=[user.username]),
        )
    ]
    if has_role(user, RFC_STATUS_CHANGE_ROLE_NAMES):
        documents.append(
            build_menu_link_node("RFC status changes", "ietf.doc.views_status_change.rfc_status_changes")
        )
    documents.append(
        build_menu_group_node(
            "IESG",
            build_menu_link_node("IESG appeals", "ietf.group.views.appeals", acronym=IESG_ACRONYM),
            build_menu_link_node("IESG dashboard", "ietf.doc.views_search.ad_workload"),
            build_menu_link_node("IESG decisions", "ietf.iesg.views.review_decisions"),
            build_menu_link_node("IESG statements", "ietf.group.views.statements", acronym=IESG_ACRONYM),
        )
    )
    documents.append(build_menu_link_node("IRSG ballot status", "ietf.doc.views_ballot.irsg_ballot_status"))
    if has_role(user, DOCUMENT_MANAGER_ROLE_NAMES):
        manage = [build_menu_link_node("Approve an I-D", "ietf.submit.views.approvals")]
        for group in docman_groups(user):
            manage.append(
                build_menu_link_node(
                    f"{group.acronym} {group.type_id} docs",
                    "ietf.group.views.group_documents",
                    acronym=group.acronym,
                )
            )
        documents.append(build_menu_group_node("Manage", *manage))
    if has_role(user, REVIEW_TEAM_ROLE_NAMES):
        documents.append(
            build_menu_group_node(
                "Review Teams",
                *[
                    build_menu_link_node(
                        f"{group.acronym} reviews",
                        "ietf.group.views.review_requests",
                        acronym=group.acronym,
                    )
                    for group in managed_review_groups(user)
                ],
            )
        )
    nomcoms = active_nomcoms(user)
    if nomcoms:
        documents.append(
            build_menu_group_node(
                "NomComs",
                *[
                    build_menu_link_node(
                        capfirst(str(nomcom)),
                        "ietf.nomcom.views.private_index",
                        year=nomcom.year,
                    )
                    for nomcom in nomcoms
                ],
            )
        )
    items[DOCUMENTS_NODE_ID] = documents

    meetings = []
    if can_request_interim_meeting(user):
        meetings.append(
            build_menu_link_node("Request an interim meeting", "ietf.meeting.views.interim_request")
        )
    manageable = matman_groups(user)
    if manageable:
        meetings.append(
            build_menu_group_node(
                "Manage",
                *[
                    build_menu_link_node(
                        f"{group.acronym} {group.type_id} meetings",
                        "ietf.group.views.meetings",
                        acronym=group.acronym,
                    )
                    for group in manageable
                ],
            )
        )
    if meetings:
        items[MEETINGS_NODE_ID] = meetings

    if has_role(user, OTHER_SDO_GROUP_ROLE_NAMES):
        items[OTHER_NODE_ID] = [
            build_menu_link_node("List of other SDO groups", "ietf.liaisons.views.list_other_sdo")
        ]

    statistics = [build_menu_link_node("Reviews", "ietf.stats.views.review_stats")]
    if has_role(user, ANNUAL_REPORT_ROLE_NAMES):
        statistics.append(
            build_menu_link_node("Annual report inputs", "ietf.stats.views.annual_report_inputs")
        )
    items[OTHER_STATISTICS_NODE_ID] = statistics
    return items


def build_authenticated_user_menu(user):
    """User menu for a signed-in user, replacing the anonymous one.

    Sign out is excluded because it is a POST that needs a CSRF token (see MyHeaderView).
    """
    person = getattr(user, "person", None)
    children = [build_menu_link_node("Account info", "ietf.ietfauth.views.profile")]
    if person:
        children.append(
            build_menu_link_node(
                "Public profile page",
                "ietf.person.views.profile",
                email_or_name=person.name,
            )
        )
    children += [
        build_menu_link_node("Preferences", "ietf.cookies.views.preferences"),
        build_menu_link_node("Change password", "ietf.ietfauth.views.change_password"),
        build_menu_link_node("Change username", "ietf.ietfauth.views.change_username"),
        _build_subscriptions_menu(),
    ]
    if has_role(user, REVIEWER_ROLE_NAMES):
        children.append(build_menu_link_node("My reviews", "ietf.ietfauth.views.review_overview"))
    if has_role(user, AREA_DIRECTOR_ROLE_NAMES):
        children.append(
            build_menu_group_node(
                "AD dashboard",
                build_menu_link_node(
                    "My docs",
                    "ietf.doc.views_search.docs_for_ad",
                    name=person.full_name_as_key(),
                ),
                build_menu_link_node("Next telechat", "ietf.iesg.views.agenda_documents"),
                build_menu_link_node("Discusses", "ietf.iesg.views.discusses"),
                build_menu_link_node("Milestone review", "ietf.iesg.views.milestones_needing_review"),
                build_menu_link_node("Last Call docs", "ietf.doc.views_search.drafts_in_last_call"),
            )
        )
    if has_role(user, SECRETARIAT_ROLE_NAMES):
        children.append(
            build_menu_group_node(
                "IETF secretariat",
                build_menu_link_node("Telechat dates", "admin:iesg_telechatdate_changelist"),
                build_menu_link_node("Management items", "admin:iesg_telechatagendaitem_changelist"),
                build_menu_link_node("Milestones", "ietf.iesg.views.milestones_needing_review"),
            )
        )
    return build_menu_group_node(get_username_without_domain(user), *children, node_id=USER_NODE_ID)
