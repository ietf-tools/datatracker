# Copyright The IETF Trust 2016-2024, All Rights Reserved
# -*- coding: utf-8 -*-
import datetime
import itertools
from contextlib import suppress
from dataclasses import dataclass

import json
import jsonschema
import os
import requests

import pytz
import subprocess

from collections import defaultdict
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.core.cache import caches
from django.core.cache.utils import make_template_fragment_key
from django.core.files.base import ContentFile
from django.db import IntegrityError
from django.db.models import Exists, OuterRef, Subquery, TextField, Q, Value, Max
from django.db.models.functions import Coalesce
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.encoding import smart_str
from django.utils.text import slugify

import debug                            # pyflakes:ignore

from ietf.dbtemplate.models import DBTemplate
from ietf.doc.storage_utils import store_bytes, store_str, retrieve_bytes, AlreadyExistsError
from ietf.meeting.models import (
    SlideSubmission,
    Session,
    SchedulingEvent,
    TimeSlot,
    Constraint,
    SchedTimeSessAssignment,
    SessionPresentation,
    Attended,
    Registration,
    Meeting,
    RegistrationTicket,
)
from ietf.blobdb.models import ResolvedMaterial
from ietf.doc.models import (
    Document,
    State,
    NewRevisionDocEvent,
    StateDocEvent,
    StoredObject,
)
from ietf.doc.models import DocEvent
from ietf.group.models import Group
from ietf.group.utils import can_manage_materials
from ietf.ietfauth.utils import has_role
from ietf.name.models import SessionStatusName, ConstraintName, DocTypeName
from ietf.person.models import Person
from ietf.utils import markdown
from ietf.utils.html import clean_html
from ietf.utils.log import log
from ietf.utils.meetecho import MeetechoAPIError, SlidesManager
from ietf.utils.timezone import date_today


class SaveMaterialsError(Exception):
    """Indicates failure saving session materials"""
    pass


def session_time_for_sorting(session, use_meeting_date):
    if hasattr(session, "_otsa"):
        official_timeslot=session._otsa.timeslot
    else:
        official_timeslot = TimeSlot.objects.filter(sessionassignments__session=session, sessionassignments__schedule__in=[session.meeting.schedule, session.meeting.schedule.base if session.meeting.schedule else None]).first()
    if official_timeslot:
        return official_timeslot.time
    elif use_meeting_date and session.meeting.date:
        return session.meeting.tz().localize(
            datetime.datetime.combine(session.meeting.date, datetime.time.min)
        )
    else:
        first_event = SchedulingEvent.objects.filter(session=session).order_by('time', 'id').first()
        if first_event:
            return first_event.time
        else:
            # n.b. cannot interpret this in timezones west of UTC. That is not expected to be necessary,
            # but could probably safely add a day to the minimum datetime to make that possible.
            return pytz.utc.localize(datetime.datetime.min)

def session_requested_by(session):
    first_event = SchedulingEvent.objects.filter(session=session).order_by('time', 'id').first()
    if first_event:
        return first_event.by

    return None

def current_session_status(session):
    last_event = SchedulingEvent.objects.filter(session=session).select_related('status').order_by('-time', '-id').first()
    if last_event:
        return last_event.status

    return None


def group_sessions(sessions):
    status_names = {n.slug: n.name for n in SessionStatusName.objects.all()}
    for s in sessions:
        s.time = session_time_for_sorting(s, use_meeting_date=True)
        s.current_status_name = status_names.get(s.current_status, s.current_status)

    sessions = sorted(sessions,key=lambda s:s.time)

    future = []
    in_progress = []
    recent = []
    past = []

    for s in sessions:
        today = date_today(s.meeting.tz())
        if s.meeting.date > today:
            future.append(s)
        elif s.meeting.end_date() >= today:
            in_progress.append(s)
        elif not getattr(s, "cached_is_cutoff", lambda: s.is_material_submission_cutoff):
            recent.append(s)
        else:
            past.append(s)

    # List future and in_progress meetings with ascending time, but past
    # meetings with descending time
    recent.reverse()
    past.reverse()


    return future, in_progress, recent, past

def can_add_material_to_session(user, doc, session):
    """Can user add an existing meeting materials document to session?

    The user must be able to manage the session's materials. Those who can
    are able to replace or remove any materials document the session presents,
    so the document must also be one of these: a document of the session's
    own group, or a document that user can already manage through a session
    that presents it. The Secretariat can add any document.
    """
    if not session.can_manage_materials(user):
        return False
    if doc.group_id is not None and doc.group_id == session.group_id:
        return True
    if has_role(user, "Secretariat"):
        return True
    return any(
        presentation.session.can_manage_materials(user)
        for presentation in doc.presentations.select_related("session__group")
    )


def get_upcoming_manageable_sessions(user):
    """  Find all the sessions for meetings that haven't ended that the user could affect """

    # Consider adding an argument that has some Qs to append to the queryset
    # to allow filtering to a particular group, etc. if we start seeing a lot of code
    # that calls this function and then immediately starts whittling down the returned list

    # Note the days=15 - this allows this function to find meetings in progress that last up to two weeks.
    # This notion of searching by end-of-meeting is also present in Document.future_presentations.
    # It would be nice to make it easier to use querysets to talk about meeting endings wthout a heuristic like this one

    # We can in fact do that with something like
    # .filter(date__gte=today - F('days')), but unfortunately, it
    # doesn't work correctly with Django 1.11 and MySQL/SQLite

    today = date_today()

    candidate_sessions = add_event_info_to_session_qs(
        Session.objects.filter(meeting__date__gte=today - datetime.timedelta(days=15))
    ).exclude(
        current_status__in=['canceled', 'disappr', 'notmeet', 'deleted']
    ).prefetch_related('meeting')

    return [
        sess for sess in candidate_sessions if sess.meeting.end_date() >= today and can_manage_materials(user, sess.group)
    ]

def sort_sessions(sessions):
    return sorted(sessions, key=lambda s: (s.meeting.number, s.group.acronym, session_time_for_sorting(s, use_meeting_date=False)))

def create_proceedings_templates(meeting):
    '''Create DBTemplates for meeting proceedings'''  
    # Make copy of default IETF Overview template
    if not meeting.overview:
        path = '/meeting/proceedings/%s/overview.rst' % (meeting.number, )
        try:
            template = DBTemplate.objects.get(path=path)
        except DBTemplate.DoesNotExist:
            template = DBTemplate.objects.get(path='/meeting/proceedings/defaults/overview.rst')
            template.id = None
            template.path = path
            template.title = 'IETF %s Proceedings Overview' % (meeting.number)
            template.save()
        meeting.overview = template
        meeting.save()


def bluesheet_data(session):
    attendance = (
        Attended.objects.filter(session=session)
        .annotate(
            affiliation=Coalesce(
                Subquery(
                    Registration.objects.filter(
                        Q(meeting=session.meeting),
                        Q(person=OuterRef("person")) | Q(email=OuterRef("person__email")),
                    ).values("affiliation")[:1]
                ),
                Value(""),
                output_field=TextField(),
            )
        ).distinct()
        .order_by("time")
    )

    return [
        {
            "name": attended.person.plain_name(),
            "affiliation": attended.affiliation,
        }
        for attended in attendance
    ]


def save_bluesheet(request, session, file, by, encoding='utf-8'):
    """Store a bluesheet upload as a new revision of the session's document

    Raises SaveMaterialsError if it cannot be saved.
    """
    bluesheet_sp = session.presentations.filter(document__type='bluesheets').first()
    _, ext = os.path.splitext(file.name)

    if bluesheet_sp:
        doc = bluesheet_sp.document
        doc.rev = '%02d' % (int(doc.rev)+1)
        bluesheet_sp.rev = doc.rev
        bluesheet_sp.save()
    else:
        ota = session.official_timeslotassignment()
        sess_time = ota and ota.timeslot.time
        if sess_time is None:
            raise SaveMaterialsError("Could not find official timeslot for session")

        if session.meeting.type_id=='ietf':
            name = 'bluesheets-%s-%s-%s' % (session.meeting.number, 
                                            session.group.acronym, 
                                            sess_time.strftime("%Y%m%d%H%M"))
            title = 'Bluesheets IETF%s: %s : %s' % (session.meeting.number, 
                                                    session.group.acronym, 
                                                    sess_time.strftime("%a %H:%M"))
        else:
            name = 'bluesheets-%s-%s' % (session.meeting.number, sess_time.strftime("%Y%m%d%H%M"))
            title = 'Bluesheets %s: %s' % (session.meeting.number, sess_time.strftime("%a %H:%M"))
        doc = Document.objects.create(
                  name = name,
                  type_id = 'bluesheets',
                  title = title,
                  group = session.group,
                  rev = '00',
              )
        doc.states.add(State.objects.get(type_id='bluesheets',slug='active'))
        session.presentations.create(document=doc,rev='00')
    filename = '%s-%s%s'% ( doc.name, doc.rev, ext)
    doc.uploaded_filename = filename
    e = NewRevisionDocEvent.objects.create(doc=doc, rev=doc.rev, by=by, type='new_revision', desc='New revision available: %s'%doc.rev)
    handle_upload_file(file, filename, session.meeting, 'bluesheets', request=request, encoding=encoding)
    doc.save_with_history([e])
    resolve_uploaded_material(meeting=session.meeting, doc=doc)


def generate_bluesheet(request, session, by):
    """Render the session's attendance into a new bluesheet revision

    Does nothing if the session has no attendance recorded. Raises
    SaveMaterialsError if the bluesheet cannot be saved.
    """
    data = bluesheet_data(session)
    if not data:
        return
    text = render_to_string('meeting/bluesheet.txt', {
            'session': session,
            'data': data,
        })
    save_bluesheet(request, session, ContentFile(text.encode("utf-8"), name="unusednamepartsothereisanextension.txt"), by)


def finalize(request, meeting):
    end_date = meeting.end_date()
    end_time = meeting.tz().localize(
        datetime.datetime.combine(
            end_date,
            datetime.time.min,
        )
    ).astimezone(pytz.utc) + datetime.timedelta(days=1)
    for session in meeting.session_set.all():
        for sp in session.presentations.filter(document__type='draft',rev=None):
            rev_before_end = [e for e in sp.document.docevent_set.filter(newrevisiondocevent__isnull=False).order_by('-time') if e.time <= end_time ]
            if rev_before_end:
                sp.rev = rev_before_end[-1].newrevisiondocevent.rev
            else:
                sp.rev = '00'
            sp.save()

        # Don't try to generate a bluesheet if it's before we had Attended records.
        if int(meeting.number) >= 108:
            try:
                generate_bluesheet(request, session, request.user.person)
            except SaveMaterialsError as err:
                messages.error(request, str(err))
    
    create_proceedings_templates(meeting)
    expire_pending_slide_proposals(meeting)
    meeting.proceedings_final = True
    meeting.save()
    return


def expire_pending_slide_proposals(meeting, dry_run=False):
    """Expire every slide proposal for the meeting that is still pending; returns how many (would be)"""
    pending = SlideSubmission.objects.filter(session__meeting=meeting, status_id="pending")
    if dry_run:
        return pending.count()
    count = 0
    for submission in pending:
        submission.expire()
        count += 1
    return count

def sort_accept_tuple(accept):
    tup = []
    if accept:
        accept_types = accept.split(',')
        for at in accept_types:
            keys = at.split(';', 1)
            q = 1.0
            if len(keys) != 1:
                qlist = keys[1].split('=', 1)
                if len(qlist) == 2:
                    try:
                        q = float(qlist[1])
                    except ValueError:
                        q = 0.0
            tup.append((keys[0], q))
        return sorted(tup, key = lambda x: float(x[1]), reverse = True)
    return tup

def condition_slide_order(session):
    qs = session.presentations.filter(document__type_id='slides').order_by('order')
    order_list = qs.values_list('order',flat=True)
    if list(order_list) != list(range(1,qs.count()+1)):
        for num, sp in enumerate(qs, start=1):
            sp.order=num
            sp.save()

def add_event_info_to_session_qs(qs, current_status=True, requested_by=False, requested_time=False):
    """Take a session queryset and add attributes computed from the
    scheduling events. A queryset is returned and the added attributes
    can be further filtered on.
    
    Treat this method as deprecated. Use the SessionQuerySet methods directly, chaining if needed.
    """
    if current_status:
        qs = qs.with_current_status()

    if requested_by:
        qs = qs.with_requested_by()

    if requested_time:
        qs = qs.with_requested_time()

    return qs


# Keeping this as a note that might help when returning Customization to the /meetings/upcoming page
#def group_parents_from_sessions(sessions):
#    group_parents = list()
#    parents = {}
#    for s in sessions:
#        if s.group.parent_id not in parents:
#            parent = s.group.parent
#            parent.group_list = set()
#            group_parents.append(parent)
#            parents[s.group.parent_id] = parent
#        parent.group_list.add(s.group)
#
#    for p in parents.values():
#        p.group_list = list(p.group_list)
#        p.group_list.sort(key=lambda g: g.acronym)
#
#    return group_parents


def clear_past_meetings_cache():
    """Drop the cached content of the past meetings page

    meeting/past.html caches its list of plenary meetings in "slowpages", varying
    on whether the viewer is secretariat.
    """
    for is_secretariat in (True, False):
        caches["slowpages"].delete(make_template_fragment_key("pastmeetings-plenaries", [is_secretariat]))


def data_for_meetings_overview(meetings, interim_status=None):
    """Return filtered meetings with sessions and group hierarchy (for the
    interim menu)."""

    # filter
    if interim_status == "apprw":
        session_status_condition = Q(current_status="apprw")
    elif interim_status == "scheda":
        session_status_condition = Q(current_status="scheda")
    else:
        session_status_condition = ~Q(
            current_status__in=["apprw", "scheda", "canceledpa"]
        )

    meetings = meetings.filter(
        ~Q(type_id="interim")
        | Exists(
            Session.objects.filter(meeting=OuterRef("pk"))
            .with_current_status()
            .filter(session_status_condition)
        )
    )

    # extract sessions
    for m in meetings:
        m.sessions = []

    sessions = (
        Session.objects.filter(
            meeting__in=meetings,
            meeting__type_id="interim",
        )
        .order_by("meeting", "pk")
        .with_current_status()
        .select_related("group", "group__parent")
    )

    meeting_dict = {m.pk: m for m in meetings}
    for s in sessions.iterator():
        meeting_dict[s.meeting_id].sessions.append(s)

    ietf_group = (
        Group.objects.get(acronym="ietf")
        if any(m.type_id != "interim" for m in meetings)
        else None
    )

    # set some useful attributes
    for m in meetings:
        m.end = m.date + datetime.timedelta(days=m.days)
        m.responsible_group = (
            (m.sessions[0].group if m.sessions else None)
            if m.type_id == "interim"
            else ietf_group
        )
        m.interim_meeting_cancelled = m.type_id == "interim" and all(
            s.current_status == "canceled" for s in m.sessions
        )

    return meetings


def preprocess_constraints_for_meeting_schedule_editor(meeting, sessions):
    # process constraint names - we synthesize extra names to be able
    # to treat the concepts in the same manner as the modelled ones
    constraint_names = {n.pk: n for n in meeting.enabled_constraint_names()}

    joint_with_groups_constraint_name = ConstraintName(
        slug='joint_with_groups',
        name="Joint session with",
        order=8,
    )
    constraint_names[joint_with_groups_constraint_name.slug] = joint_with_groups_constraint_name

    ad_constraint_name = ConstraintName(
        slug='responsible_ad',
        name="Responsible AD",
        order=9,
    )
    constraint_names[ad_constraint_name.slug] = ad_constraint_name
    
    for n in list(constraint_names.values()):
        # add reversed version of the name
        reverse_n = ConstraintName(
            slug=n.slug + "-reversed",
            name="{} - reversed".format(n.name),
        )
        constraint_names[reverse_n.slug] = reverse_n

    # convert human-readable rules in the database to constraints on actual sessions
    constraints = list(meeting.enabled_constraints().prefetch_related('target', 'person', 'timeranges'))

    # synthesize AD constraints - we can treat them as a special kind of 'bethere'
    responsible_ad_for_group = {}
    session_groups = set(s.group for s in sessions if s.group and s.group.parent and s.group.parent.type_id == 'area')
    meeting_time = meeting.tz().localize(
        datetime.datetime.combine(meeting.date, datetime.time(0, 0, 0))
    )

    # dig up historic AD names
    for group_id, history_time, pk in Person.objects.filter(rolehistory__name='ad', rolehistory__group__group__in=session_groups, rolehistory__group__time__lte=meeting_time).values_list('rolehistory__group__group', 'rolehistory__group__time', 'pk').order_by('rolehistory__group__time'):
        responsible_ad_for_group[group_id] = pk
    for group_id, pk in Person.objects.filter(role__name='ad', role__group__in=session_groups, role__group__time__lte=meeting_time).values_list('role__group', 'pk'):
        responsible_ad_for_group[group_id] = pk

    ad_person_lookup = {p.pk: p for p in Person.objects.filter(pk__in=set(responsible_ad_for_group.values()))}
    for group in session_groups:
        ad = ad_person_lookup.get(responsible_ad_for_group.get(group.pk))
        if ad is not None:
            constraints.append(Constraint(meeting=meeting, source=group, person=ad, name=ad_constraint_name))

    # process must not be scheduled at the same time constraints
    constraints_for_sessions = defaultdict(list)

    person_needed_for_groups = {cn.slug: defaultdict(set) for cn in constraint_names.values()}
    for c in constraints:
        if c.person_id is not None:
            person_needed_for_groups[c.name_id][c.person_id].add(c.source_id)

    sessions_for_group = defaultdict(list)
    for s in sessions:
        if s.group_id is not None:
            sessions_for_group[s.group_id].append(s.pk)

    def add_group_constraints(g1_pk, g2_pk, name_id, person_id):
        if g1_pk != g2_pk:
            for s1_pk in sessions_for_group.get(g1_pk, []):
                for s2_pk in sessions_for_group.get(g2_pk, []):
                    if s1_pk != s2_pk:
                        constraints_for_sessions[s1_pk].append((name_id, s2_pk, person_id))

    reverse_constraints = []
    seen_forward_constraints_for_groups = set()

    for c in constraints:
        if c.target_id and c.name_id != 'wg_adjacent':
            add_group_constraints(c.source_id, c.target_id, c.name_id, c.person_id)
            seen_forward_constraints_for_groups.add((c.source_id, c.target_id, c.name_id))
            reverse_constraints.append(c)

        elif c.person_id:
            for g in person_needed_for_groups[c.name_id].get(c.person_id):
                add_group_constraints(c.source_id, g, c.name_id, c.person_id)

    for c in reverse_constraints:
        # suppress reverse constraints in case we have a forward one already
        if (c.target_id, c.source_id, c.name_id) not in seen_forward_constraints_for_groups:
            add_group_constraints(c.target_id, c.source_id, c.name_id + "-reversed", c.person_id)

    # formatted constraints
    def format_constraint(c):
        if c.name_id == "time_relation":
            return c.get_time_relation_display()
        elif c.name_id == "timerange":
            return ", ".join(t.desc for t in c.timeranges.all())
        elif c.person:
            return c.person.plain_name()
        elif c.target:
            return c.target.acronym
        else:
            return "UNKNOWN"

    formatted_constraints_for_sessions = defaultdict(dict)
    for (group_pk, cn_pk), cs in itertools.groupby(sorted(constraints, key=lambda c: (c.source_id, constraint_names[c.name_id].order, c.name_id, c.pk)), key=lambda c: (c.source_id, c.name_id)):
        cs = list(cs)
        for s_pk in sessions_for_group.get(group_pk, []):
            formatted_constraints_for_sessions[s_pk][constraint_names[cn_pk]] = [format_constraint(c) for c in cs]

    # synthesize joint_with_groups constraints
    for s in sessions:
        joint_groups = s.joint_with_groups.all()
        if joint_groups:
            formatted_constraints_for_sessions[s.pk][joint_with_groups_constraint_name] = [g.acronym for g in joint_groups]

    return constraints_for_sessions, formatted_constraints_for_sessions, constraint_names


def diff_meeting_schedules(from_schedule, to_schedule):
    """Compute the difference between the two meeting schedules as a list
    describing the set of actions that will turn the schedule of from into
    the schedule of to, like:

    [
      {'change': 'schedule', 'session': session_id, 'to': timeslot_id},
      {'change': 'move', 'session': session_id, 'from': timeslot_id, 'to': timeslot_id2},
      {'change': 'unschedule', 'session': session_id, 'from': timeslot_id},
    ]

    Uses .assignments.all() so that it can be prefetched.
    """
    diffs = []

    from_session_timeslots = {
        a.session_id: a.timeslot_id
        for a in from_schedule.assignments.all()
    }

    session_ids_in_to = set()

    for a in to_schedule.assignments.all():
        session_ids_in_to.add(a.session_id)

        from_timeslot_id = from_session_timeslots.get(a.session_id)

        if from_timeslot_id is None:
            diffs.append({'change': 'schedule', 'session': a.session_id, 'to': a.timeslot_id})
        elif a.timeslot_id != from_timeslot_id:
            diffs.append({'change': 'move', 'session': a.session_id, 'from': from_timeslot_id, 'to': a.timeslot_id})

    for from_session_id, from_timeslot_id in from_session_timeslots.items():
        if from_session_id not in session_ids_in_to:
            diffs.append({'change': 'unschedule', 'session': from_session_id, 'from': from_timeslot_id})

    return diffs


def prefetch_schedule_diff_objects(diffs):
    session_ids = set()
    timeslot_ids = set()

    for d in diffs:
        session_ids.add(d['session'])

        if d['change'] == 'schedule':
            timeslot_ids.add(d['to'])
        elif d['change'] == 'move':
            timeslot_ids.add(d['from'])
            timeslot_ids.add(d['to'])
        elif d['change'] == 'unschedule':
            timeslot_ids.add(d['from'])

    session_lookup = {s.pk: s for s in Session.objects.filter(pk__in=session_ids)}
    timeslot_lookup = {t.pk: t for t in TimeSlot.objects.filter(pk__in=timeslot_ids).prefetch_related('location')}

    res = []
    for d in diffs:
        d_objs = {
            'change': d['change'],
            'session': session_lookup.get(d['session'])
        }

        if d['change'] == 'schedule':
            d_objs['to'] = timeslot_lookup.get(d['to'])
        elif d['change'] == 'move':
            d_objs['from'] = timeslot_lookup.get(d['from'])
            d_objs['to'] = timeslot_lookup.get(d['to'])
        elif d['change'] == 'unschedule':
            d_objs['from'] = timeslot_lookup.get(d['from'])

        res.append(d_objs)

    return res

def swap_meeting_schedule_timeslot_assignments(schedule, source_timeslots, target_timeslots, source_target_offset):
    """Swap the assignments of the two meeting schedule timeslots in one
    go, automatically matching them up based on the specified offset,
    e.g. timedelta(days=1). For timeslots where no suitable swap match
    is found, the sessions are unassigned. Doesn't take tombstones into
    account."""

    assignments_by_timeslot = defaultdict(list)

    for a in SchedTimeSessAssignment.objects.filter(schedule=schedule, timeslot__in=source_timeslots + target_timeslots):
        assignments_by_timeslot[a.timeslot_id].append(a)

    timeslots_to_match_up = [(source_timeslots, target_timeslots, source_target_offset), (target_timeslots, source_timeslots, -source_target_offset)]
    for lhs_timeslots, rhs_timeslots, lhs_offset in timeslots_to_match_up:
        timeslots_by_location = defaultdict(list)
        for rts in rhs_timeslots:
            timeslots_by_location[rts.location_id].append(rts)

        for lts in lhs_timeslots:
            lts_assignments = assignments_by_timeslot.pop(lts.pk, [])
            if not lts_assignments:
                continue

            swapped = False

            most_overlapping_rts, max_overlap = max([
                (rts, max(datetime.timedelta(0), min(lts.end_time() + lhs_offset, rts.end_time()) - max(lts.time + lhs_offset, rts.time)))
                for rts in timeslots_by_location.get(lts.location_id, [])
            ] + [(None, datetime.timedelta(0))], key=lambda t: t[1])

            if max_overlap > datetime.timedelta(minutes=5):
                for a in lts_assignments:
                    a.timeslot = most_overlapping_rts
                    a.modified = timezone.now()
                    a.save()
                swapped = True

            if not swapped:
                for a in lts_assignments:
                    a.delete()

def bulk_create_timeslots(meeting, times, locations, other_props):
    """Creates identical timeslots for Cartesian product of times and locations"""
    for time in times:
        for loc in locations:
            properties = dict(time=time, location=loc)
            properties.update(other_props)
            meeting.timeslot_set.create(**properties)

def preprocess_meeting_important_dates(meetings):
    for m in meetings:
        # cached_updated must be present, set it to 1970-01-01 if necessary
        m.cached_updated = m.updated() or pytz.utc.localize(datetime.datetime(1970, 1, 1, 0, 0, 0))
        m.important_dates = m.importantdate_set.prefetch_related("name")
        for d in m.important_dates:
            d.midnight_cutoff = "UTC 23:59" in d.name.name
    

def get_meeting_sessions(num, acronym):
    """The group's sessions at the meeting, in any state, annotated with current_status and in schedule order"""
    types = ['regular','plenary','other']
    sessions = Session.objects.filter(
        meeting__number=num,
        group__acronym=acronym,
        type__in=types,
    )
    if not sessions:
        sessions = Session.objects.filter(
            meeting__number=num,
            short=acronym,
            type__in=types,
        )
    return sorted(
        sessions.with_current_status(),
        key=lambda s: session_time_for_sorting(s, use_meeting_date=False)
    )


def scheduled_only(sessions):
    """The sessions from get_meeting_sessions() that are currently in the 'sched' state, in the same order

    Cancelled sessions and the tombstones left by rescheduling keep their timeslot assignment, so
    get_meeting_sessions() still returns them. Anything that treats "all of the group's sessions" as a unit,
    such as material uploads that apply to every session, must use this subset instead.
    """
    return [s for s in sessions if s.current_status == "sched"]


INACTIVE_SESSION_STATUSES = Session.CANCELED_STATUSES + ["resched"]


def session_is_inactive(session):
    """Whether the session was cancelled or is the tombstone a rescheduling left behind

    Such a session will not happen. Its materials stay visible but can no longer be changed,
    except that slides may be dragged out of it to a session that will happen.
    """
    status = getattr(session, "current_status", None)
    if status is None:
        current = current_session_status(session)
        status = current.slug if current else None
    return status in INACTIVE_SESSION_STATUSES


def sessions_covered_by_apply_to_all(session):
    """The sessions an "apply to all" change to session's materials covers, and session's number among them

    Returns (sessions, session_number). The list always includes session itself and is in schedule
    order. A session that is not scheduled is covered alone: unscheduled sessions are not part of any
    "all sessions" group, even with each other. session_number is None when the session is alone.
    """
    sessions = scheduled_only(get_meeting_sessions(session.meeting.number, session.group.acronym))
    if session not in sessions:
        sessions = [session]
    session_number = 1 + sessions.index(session) if len(sessions) > 1 else None
    return sessions, session_number


class SessionNotScheduledError(Exception):
    """Indicates failure because operation requires a scheduled session"""
    pass


def material_session_label(session, session_number=None):
    """How the material pages name a session: "Session 2: Tue 09:30", or the time if it has no number

    A session without a number is either the group's only scheduled one, named by its time alone, or
    one that is not scheduled, whose status is the point: "Tue 14:00 (canceled)".
    """
    if session_number is None:
        _, session_number = sessions_covered_by_apply_to_all(session)
    ota = session.official_timeslotassignment()
    when = ota.timeslot.local_start_time().strftime("%a %H:%M") if ota else "unscheduled"
    if session_number:
        return f"Session {session_number}: {when}"
    status = current_session_status(session)
    return f"{when} ({status.name.lower()})" if status and status.slug != "sched" else when


@dataclass
class MaterialSessionChoice:
    """Another session a material upload could also apply to"""
    session: Session
    label: str
    current_doc: Document | None  # its document of the upload's type, which applying would unlink


def apply_to_choices(session, doc_type, exclude=()):
    """The other scheduled sessions an upload of doc_type to session could also apply to, and whether to preselect them

    Returns (choices, select_all). Preselect only when every scheduled session holds the same documents of
    this type, counting none anywhere as the same: the sessions are being run as one set. Any difference
    means they are not, and pre-checking would silently unlink or spread material. Sessions in exclude
    (already linked to the document being revised) get no choice. Slides are added beside existing decks,
    so applying them never unlinks anything and current_doc is always None for them.
    """
    scheduled, _ = sessions_covered_by_apply_to_all(session)
    if len(scheduled) < 2 or session.type_id != "regular":
        return [], False
    docs_by_session = [
        frozenset(
            s.presentations.filter(document__type_id=doc_type)
            .exclude(document__states__slug="deleted")
            .values_list("document_id", flat=True)
        )
        for s in scheduled
    ]
    select_all = len(set(docs_by_session)) == 1
    choices = []
    for number, other in enumerate(scheduled, start=1):
        if other == session or other in exclude:
            continue
        current_doc = None
        if doc_type != "slides":
            current_sp = other.presentations.filter(document__type_id=doc_type).first()
            current_doc = current_sp.document if current_sp else None
        choices.append(MaterialSessionChoice(other, material_session_label(other, number), current_doc))
    return choices, select_all


def material_upload_choices(session, doc_type, existing_sp):
    """What an upload page for doc_type offers: (choices, select_all, shared_with)

    existing_sp is the session's presentation of that type, if any. Revising it offers only the sessions
    its document is not linked to, unchecked; the sessions it is linked to are named in shared_with.
    """
    linked = []
    if existing_sp is not None:
        linked = list(sessions_linked_to(existing_sp.document, session.meeting).exclude(pk=session.pk))
    choices, select_all = apply_to_choices(session, doc_type, exclude=linked)
    if existing_sp is not None:
        select_all = False  # the document's current sessions are the truth about where it belongs
    return choices, select_all, [material_session_label(s) for s in linked]


def group_wide_material_name(session, also_sessions):
    """Whether material for session and also_sessions is named for the group rather than for the session

    The group-wide name is what "apply to all" always produced, and later uploads with the same title
    reuse it, so once anything is scheduled it must mean every scheduled session, and a session in any
    other state gets its own name. Before anything is scheduled there is nothing to protect, and each
    session's upload is named for the group as it always was.
    """
    if session.type_id != "regular":
        return False
    scheduled = scheduled_only(get_meeting_sessions(session.meeting.number, session.group.acronym))
    if not scheduled:
        return True
    return session in scheduled and all(s == session or s in also_sessions for s in scheduled)


def sessions_linked_to(doc, meeting):
    """The meeting's sessions that present doc, except deleted ones, which keep their links but are gone"""
    return Session.objects.filter(presentations__document=doc, meeting=meeting).not_deleted()


def link_material_to_sessions(doc, session, also_sessions=()):
    """Point session, also_sessions and every session already linked to doc at doc's current revision

    A revision reaches every session already linked, chosen or not: there is one document to show.
    For one-per-session types such as agendas and minutes, doc displaces what the session had of that type.
    """
    targets = [session, *also_sessions]
    for linked in sessions_linked_to(doc, session.meeting):
        if linked not in targets:
            targets.append(linked)
    for target in targets:
        sp = target.presentations.filter(document=doc).first()
        if sp is not None:
            sp.rev = doc.rev
            sp.save()
        else:
            target.presentations.filter(document__type=doc.type).delete()
            target.presentations.create(document=doc, rev=doc.rev)


def material_document_name(session, doc_type, group_wide, title=None):
    """(name, title) for a new agenda, minutes or slides document uploaded to session

    Only an IETF meeting has a group-wide name; interim material is always named for its session.
    Agendas and slides carry the session's docname token and minutes its start time, as they always
    have. A session with no timeslot gets the token for minutes too, so a copy can always be named.
    Slides take their title from the uploader and add its slug to the name.
    """
    typename = DocTypeName.objects.get(slug=doc_type)
    meeting = session.meeting
    ota = session.official_timeslotassignment()
    sess_time = ota.timeslot.time if ota else None
    if doc_type in ("minutes", "narrativeminutes") and sess_time:
        suffix = sess_time.strftime("%Y%m%d%H%M")
    else:
        suffix = session.docname_token()
    when = f": {sess_time.strftime('%a %H:%M')}" if sess_time else ""
    if meeting.type_id == "ietf":
        name = f"{typename.prefix}-{meeting.number}-{session.group.acronym}"
        doc_title = f"{typename.name} IETF{meeting.number}: {session.group.acronym}"
        if not group_wide:
            name += f"-{suffix}"
            doc_title += when
    else:
        name = f"{typename.prefix}-{meeting.number}-{suffix}"
        doc_title = f"{typename.name} {meeting.number}{when}"
    if doc_type == "slides":
        name += "-" + slugify(title).replace("_", "-")[:128]
        doc_title = title
    return name, doc_title


def reclaim_material_name(doc, session, by, keep=(), _in_progress=frozenset()):
    """Give every other session linked to doc its own copy, so session can reuse doc's name for new content

    doc carries session's own name, so it belongs to session. Each other session linked to it, except
    those in keep, gets doc's current content as a new revision of the document named for that session,
    created at 00 if need be, and is relinked to the copy. Cancelled and rescheduled sessions are
    included so that what they show does not change. Returns (warnings, relinked): warnings to show
    the uploader, and (presentation, document it was moved off) for each session now pointing at a
    copy, for whoever must announce the change.

    The copy's own document may in turn be shared with further sessions, so it is reclaimed for its
    owner first, recursively. A document already being reclaimed further up is left alone: that reclaim
    gives it new content and relinks its owner.
    """
    meeting = session.meeting
    in_progress = _in_progress | {doc.pk}
    warnings = []
    relinked = []
    kind = doc.type.name.lower()
    others = [o for o in sessions_linked_to(doc, meeting).exclude(pk=session.pk) if o not in keep]
    content = material_content(doc, meeting)
    if not content:  # the blob store hands back empty bytes when it is disabled
        # Leave them linked rather than lose the record of what they showed; the uploader is told.
        return [
            f"{material_session_label(other)} shared this {kind}, but its current file could not be found, "
            f"so no copy was made. It will show the new revision until a {kind} is uploaded to it."
            for other in others
        ], []
    ext = Path(doc.uploaded_filename).suffix
    for other in others:
        name, title = material_document_name(other, doc.type_id, group_wide=False, title=doc.title)
        copy = Document.objects.filter(name=name).first()
        if copy is None:
            copy = Document.objects.create(name=name, type_id=doc.type_id, title=title, group=doc.group, rev="00")
            if doc.type_id == "slides":
                copy.set_state(State.objects.get(type_id="reuse_policy", slug="single"))
        elif copy.pk in in_progress:
            continue
        else:
            more_warnings, more_relinked = reclaim_material_name(copy, other, by, _in_progress=in_progress)
            warnings += more_warnings
            relinked += more_relinked
            copy.rev = "%02d" % (int(copy.rev) + 1)
        copy.set_state(State.objects.get(type_id=doc.type_id, slug="active"))
        copy.uploaded_filename = f"{copy.name}-{copy.rev}{ext}"
        target_dir = Path(meeting.get_materials_path()) / doc.type_id
        target_dir.mkdir(parents=True, exist_ok=True)
        (target_dir / copy.uploaded_filename).write_bytes(content)
        store_bytes(doc.type_id, copy.uploaded_filename, content)
        events = [
            NewRevisionDocEvent.objects.create(doc=copy, by=by, type="new_revision", rev=copy.rev, desc=f"New revision available: {copy.rev}"),
            DocEvent.objects.create(doc=copy, by=by, type="added_comment", rev=copy.rev,
                                    desc=f"Copied from {doc.name}-{doc.rev}, which is being revised for its own session"),
        ]
        copy.save_with_history(events)
        resolve_uploaded_material(meeting=meeting, doc=copy)
        # Anything still presenting the copy target, such as a session skipped above, follows its revision
        SessionPresentation.objects.filter(document=copy).update(rev=copy.rev)
        if other.presentations.filter(document=copy).exists():
            other.presentations.filter(document=doc).delete()  # it held both; one link to the copy is enough
        else:
            other.presentations.filter(document=doc).update(document=copy, rev=copy.rev)
        relinked.append((other.presentations.get(document=copy), doc))
    return warnings, relinked


def link_slides_to_sessions(doc, session, also_sessions=()):
    """Present doc at session, at also_sessions and at every session already presenting it, at its current revision

    A revision reaches every session already linked to the document, chosen or not: there is one
    document to show. A new link goes at the end of the session's deck order.
    Returns (added, revised) presentations.
    """
    sessions = [session, *also_sessions]
    for linked in sessions_linked_to(doc, session.meeting):
        if linked not in sessions:
            sessions.append(linked)
    added = []
    revised = []
    for sess in sessions:
        sp = sess.presentations.filter(document=doc).first()
        if sp is not None:
            sp.rev = doc.rev
            sp.save()
            revised.append(sp)
        else:
            max_order = sess.presentations.filter(document__type="slides").aggregate(Max("order"))["order__max"] or 0
            added.append(sess.presentations.create(document=doc, rev=doc.rev, order=max_order + 1))
    return added, revised


def tell_meetecho_about_slides(session, doc, added=(), revised=(), relinked=()):
    """Send Meetecho the deck changes for the sessions it runs, which are the scheduled ones

    relinked holds (presentation, document it was moved off) pairs from reclaim_material_name().
    """
    if not hasattr(settings, "MEETECHO_API_CONFIG"):
        return
    scheduled_sessions = scheduled_only(get_meeting_sessions(session.meeting.number, session.group.acronym))
    sm = SlidesManager(api_config=settings.MEETECHO_API_CONFIG)
    for sp, moved_off in relinked:
        if sp.session not in scheduled_sessions:
            continue
        try:
            sm.delete(session=sp.session, slides=moved_off)
            sm.add(session=sp.session, slides=sp.document, order=sp.order)
        except MeetechoAPIError as err:
            log(f"Error in SlidesManager while replacing a deck with its copy: {err}")
    for sp in added:
        if sp.session not in scheduled_sessions:
            continue
        try:
            sm.add(session=sp.session, slides=doc, order=sp.order)
        except MeetechoAPIError as err:
            log(f"Error in SlidesManager.add(): {err}")
    for sp in revised:
        if sp.session not in scheduled_sessions:
            continue
        try:
            sm.revise(session=sp.session, slides=doc)
        except MeetechoAPIError as err:
            log(f"Error in SlidesManager.revise(): {err}")


def material_content(doc, meeting):
    """The bytes of doc's current revision from disk or the blob store, or None if neither has them"""
    if not doc.uploaded_filename:
        return None
    source = Path(meeting.get_materials_path()) / doc.type_id / doc.uploaded_filename
    if source.exists():
        return source.read_bytes()
    try:
        return retrieve_bytes(doc.type_id, doc.uploaded_filename)
    except Exception:
        return None


def save_session_minutes_revision(session, file, ext, request, encoding=None, also_sessions=(), replace=False, narrative=False):
    """Creates or updates session minutes records

    This updates the database models to reflect a new version. It does not handle
    storing the new file contents, that should be handled via handle_upload_file()
    or similar.

    The minutes are linked to session, to also_sessions, and to every session already linked to the
    document, displacing whatever minutes those sessions had. With replace, a session that already has
    minutes gets new ones instead of a revision, and the old ones are unlinked here only.

    If the session does not already have minutes, it must be a scheduled
    session. If not, SessionNotScheduledError will be raised.

    The file is stored first; if that raises SaveMaterialsError nothing has changed. Returns warnings
    to show the uploader.
    """
    document_type = DocTypeName.objects.get(slug= 'narrativeminutes' if narrative else 'minutes')
    minutes_sp = session.presentations.filter(document__type=document_type).first()
    reclaim = False
    if minutes_sp and not replace:
        doc = minutes_sp.document
        name, title = doc.name, doc.title
    else:
        ota = session.official_timeslotassignment()
        sess_time = ota and ota.timeslot.time
        if not sess_time:
            raise SessionNotScheduledError
        apply_to_all = group_wide_material_name(session, also_sessions) and not replace
        name, title = material_document_name(session, document_type.slug, group_wide=apply_to_all)
        doc = Document.objects.filter(name=name).first()
        # A document carrying this session's own name belongs to it, whatever the reason the name came up
        reclaim = doc is not None and name == material_document_name(session, document_type.slug, group_wide=False)[0]
    rev = '%02d' % (int(doc.rev)+1) if doc is not None else '00'
    filename = f'{name}-{rev}{ext}'

    # The way this function builds the filename it will never trigger the file delete in handle_file_upload.
    handle_upload_file(
        file=file,
        filename=filename,
        meeting=session.meeting,
        subdir=document_type.slug,
        request=request,
        encoding=encoding,
    )

    warnings, _ = reclaim_material_name(doc, session, request.user.person, keep=also_sessions) if reclaim else ([], [])
    if doc is None:
        doc = Document.objects.create(name=name, type=document_type, title=title, group=session.group, rev=rev)
        doc.set_state(State.objects.get(type_id=document_type.slug,slug='active'))
    else:
        doc.rev = rev
    doc.uploaded_filename = filename
    e = NewRevisionDocEvent.objects.create(
        doc=doc,
        by=request.user.person,
        type='new_revision',
        desc=f'New revision available: {doc.rev}',
        rev=doc.rev,
    )
    doc.save_with_history([e])
    link_material_to_sessions(doc, session, also_sessions)
    return warnings


def handle_upload_file(file, filename, meeting, subdir, request=None, encoding=None):
    """Accept an uploaded materials file

    This function takes a _binary mode_ file object, a filename and a meeting object and subdir as string.
    It saves the file to the appropriate directory, get_materials_path() + subdir.

    Raises SaveMaterialsError if the file cannot be saved.
    """
    filename = Path(filename)

    path = Path(meeting.get_materials_path()) / subdir
    path.mkdir(parents=True, exist_ok=True)

    with (path / filename).open('wb+') as destination:
        # prep file for reading
        if hasattr(file, "chunks"):
            chunks = file.chunks()
        else:
            try:
                file.seek(0)
            except AttributeError:
                pass
            chunks = [file.read()]  # pretend we have chunks

        if filename.suffix in settings.MEETING_VALID_MIME_TYPE_EXTENSIONS['text/html']:
            text = b"".join(chunks)
            if encoding:
                try:
                    text = text.decode(encoding)
                except LookupError as e:
                    raise SaveMaterialsError(
                        f"Failure trying to save '{filename}': "
                        f"Could not identify the file encoding, got '{str(e)[:120]}'. "
                        f"Hint: Try to upload as UTF-8."
                    )
            else:
                try:
                    text = smart_str(text)
                except UnicodeDecodeError as e:
                    raise SaveMaterialsError(
                        "Failure trying to save '%s'. Hint: Try to upload as UTF-8: %s..."
                        % (filename, str(e)[:120])
                    )
            # Whole file sanitization; add back what's missing from a complete
            # document (sanitize will remove these).
            clean = clean_html(text)
            clean_bytes = clean.encode('utf8')
            destination.write(clean_bytes)
            # Assumes contents of subdir are always document type ids
            # TODO-BLOBSTORE: see if we can refactor this so that the connection to the document isn't lost
            # In the meantime, consider faking it by parsing filename (shudder).
            store_bytes(subdir, filename.name, clean_bytes)
            if request and clean != text:
                messages.warning(request,
                                 (
                                     f"Uploaded html content is sanitized to prevent unsafe content. "
                                     f"Your upload {filename} was changed by the sanitization; "
                                     f"please check the resulting content.  "
                                 ))
        else:
            for chunk in chunks:
                destination.write(chunk)
            file.seek(0)
            if hasattr(file, "chunks"):
                chunks = file.chunks()
            # TODO-BLOBSTORE: See above question about refactoring
            store_bytes(subdir, filename.name, b"".join(chunks))


def new_doc_for_session(type_id, session):
    typename = DocTypeName.objects.get(slug=type_id)
    ota = session.official_timeslotassignment()
    if ota is None:
        return None
    sess_time = ota.timeslot.local_start_time()
    if session.meeting.type_id == "ietf":
        name = f"{typename.prefix}-{session.meeting.number}-{session.group.acronym}-{sess_time.strftime('%Y%m%d%H%M')}"
        title = f"{typename.name} IETF{session.meeting.number}: {session.group.acronym}: {sess_time.strftime('%a %H:%M')}"
    else:
        name = f"{typename.prefix}-{session.meeting.number}-{sess_time.strftime('%Y%m%d%H%M')}"
        title = f"{typename.name} {session.meeting.number}: {sess_time.strftime('%a %H:%M')}"
    doc = Document.objects.create(
                name = name,
                type_id = type_id,
                title = title,
                group = session.group,
                rev = '00',
            )
    doc.states.add(State.objects.get(type_id=type_id, slug='active'))
    session.presentations.create(document=doc,rev='00')
    return doc


def save_session_json_doc(session, type_id, data, by):
    """Store a chatlog or polls upload as a new revision of the session's document

    Raises SaveMaterialsError if it cannot be stored.
    """
    presentation = session.presentations.filter(document__type=type_id).first()
    if presentation:
        doc = presentation.document
        doc.rev = f"{(int(doc.rev)+1):02d}"
        presentation.rev = doc.rev
        presentation.save()
    else:
        doc = new_doc_for_session(type_id, session)
        if doc is None:
            raise SaveMaterialsError("Could not find official timeslot for session")
    filename = f"{doc.name}-{doc.rev}.json"
    doc.uploaded_filename = filename
    write_doc_for_session(session, type_id, filename, json.dumps(data))
    e = NewRevisionDocEvent.objects.create(
        doc=doc,
        rev=doc.rev,
        by=by,
        type="new_revision",
        desc="New revision available: %s" % doc.rev,
    )
    doc.save_with_history([e])
    resolve_uploaded_material(meeting=session.meeting, doc=doc)


# TODO-BLOBSTORE - consider adding doc to this signature and factoring away type_id
def write_doc_for_session(session, type_id, filename, contents):
    filename = Path(filename)
    path = Path(session.meeting.get_materials_path()) / type_id
    path.mkdir(parents=True, exist_ok=True)
    with open(path / filename, "wb") as file:
        file.write(contents.encode('utf-8'))
    store_str(type_id, filename.name, contents)
    return None


@dataclass
class BlobSpec:
    bucket: str
    name: str


def resolve_one_material(
    doc: Document, rev: str | None, ext: str | None
) -> BlobSpec | None:
    if doc.type_id is None:
        log(f"Cannot resolve a doc with no type: {doc.name}")
        return None

    # Get the Document's base name. It may or may not have an extension.
    if rev is None:
        basename = Path(doc.get_base_name())
    else:
        basename = Path(f"{doc.name}-{int(rev):02d}")

    # If the document's file exists, the blob is _always_ named with this stem,
    # even if it's different from the original.
    blob_stem = Path(f"{doc.name}-{rev or doc.rev}")

    # If we have an extension, either from the URL or the Document's base name, look up
    # the blob or file or return 404. N.b. the suffix check needs adjustment to handle
    # a bare "." extension when we reach py3.14.
    if ext or basename.suffix != "": 
        if ext:
            blob_name = str(blob_stem.with_suffix(ext))
        else:
            blob_name = str(blob_stem.with_suffix(basename.suffix))

        # See if we have a stored object under that name
        preferred_blob = (
            StoredObject.objects.exclude_deleted()
            .filter(store=doc.type_id, name=blob_name)
            .first()
        )
        if preferred_blob is not None:
            return BlobSpec(
                bucket=preferred_blob.store,
                name=preferred_blob.name,
            )
        # No stored object, fall back to the file system.
        filename = Path(doc.get_file_path()) / basename  # use basename for file
        if filename.is_file():
            return BlobSpec(
                bucket=doc.type_id,
                name=str(blob_stem.with_suffix(filename.suffix)),
            )
        else:
            return None

    # No extension has been specified so far, so look one up.
    matching_stored_objects = (
        StoredObject.objects.exclude_deleted()
        .filter(
            store=doc.type_id,
            name__startswith=f"{blob_stem}.",  # anchor to end with trailing "."
        )
        .order_by("name")
    )  # orders by suffix
    blob_ext_choices = {
        Path(stored_obj.name).suffix: stored_obj
        for stored_obj in matching_stored_objects
    }

    # Short-circuit to return pdf if present
    if ".pdf" in blob_ext_choices:
        pdf_blob = blob_ext_choices[".pdf"]
        return BlobSpec(
            bucket=pdf_blob.store,
            name=str(blob_stem.with_suffix(".pdf")),
        )

    # Now look for files
    filename = Path(doc.get_file_path()) / basename
    file_ext_choices = {
        # Construct a map from suffix to full filename
        fn.suffix: fn.name
        for fn in sorted(filename.parent.glob(filename.stem + ".*"))
    }

    # Short-circuit to return pdf if we have the file
    if ".pdf" in file_ext_choices:
        return BlobSpec(
            bucket=doc.type_id,
            name=str(blob_stem.with_suffix(".pdf")),
        )

    all_exts = set(blob_ext_choices.keys()).union(file_ext_choices.keys())
    if len(all_exts) > 0:
        preferred_ext = sorted(all_exts)[0]
        if preferred_ext in blob_ext_choices:
            preferred_blob = blob_ext_choices[preferred_ext]
            return BlobSpec(
                bucket=preferred_blob.store,
                name=preferred_blob.name,
            )
        else:
            return BlobSpec(
                bucket=doc.type_id,
                name=str(blob_stem.with_suffix(preferred_ext)),
            )

    return None


def resolve_materials_for_one_meeting(meeting: Meeting):
    start_time = timezone.now()
    meeting_documents = (
        Document.objects.filter(
            type_id__in=settings.MATERIALS_TYPES_SERVED_BY_WORKER
        ).filter(
            Q(session__meeting=meeting) | Q(proceedingsmaterial__meeting=meeting)
        )
    ).distinct()
    
    resolved = []
    for doc in meeting_documents:
        # request by doc name with no rev
        blob = resolve_one_material(doc, rev=None, ext=None)
        if blob is not None:
            resolved.append(
                ResolvedMaterial(
                    name=doc.name,
                    meeting_number=meeting.number,
                    bucket=blob.bucket,
                    blob=blob.name,
                )
            )
        # request by doc name + rev
        blob = resolve_one_material(doc, rev=doc.rev, ext=None)
        if blob is not None:
            resolved.append(
                ResolvedMaterial(
                    name=f"{doc.name}-{doc.rev:02}",
                    meeting_number=meeting.number,
                    bucket=blob.bucket,
                    blob=blob.name,
                )
            )
        # for other revisions, only need request by doc name + rev
        other_revisions = doc.revisions_by_newrevisionevent()
        other_revisions.remove(doc.rev)
        for rev in other_revisions:
            blob = resolve_one_material(doc, rev=rev, ext=None)
            if blob is not None:
                resolved.append(
                    ResolvedMaterial(
                        name=f"{doc.name}-{rev:02}",
                        meeting_number=meeting.number,
                        bucket=blob.bucket,
                        blob=blob.name,
                    )
                )
    ResolvedMaterial.objects.bulk_create(
        resolved,
        update_conflicts=True,
        unique_fields=["name", "meeting_number"],
        update_fields=["bucket", "blob"],
    )
    # Warn if any files were updated during the above process
    last_update = meeting_documents.aggregate(Max("time"))["time__max"]
    if last_update and last_update > start_time:
        log(
            f"Warning: materials for meeting {meeting.number} "
            "changed during ResolvedMaterial update"
        )

def resolve_uploaded_material(meeting: Meeting, doc: Document):
    resolved: list[ResolvedMaterial] = []
    remove = ResolvedMaterial.objects.none()
    blob = resolve_one_material(doc, rev=None, ext=None)
    if blob is None:
        # Versionless file does not exist. Remove the versionless ResolvedMaterial
        # if it existed. This is to avoid leaving behind a stale link to a replaced
        # version. This comes up e.g. if a ProceedingsMaterial is changed from having
        # an uploaded file to being an external URL.
        remove = ResolvedMaterial.objects.filter(
            name=doc.name, meeting_number=meeting.number
        )
    else:
        resolved.append(
            ResolvedMaterial(
                name=doc.name,
                meeting_number=meeting.number,
                bucket=blob.bucket,
                blob=blob.name,
            )
        )
    # request by doc name + rev
    blob = resolve_one_material(doc, rev=doc.rev, ext=None)
    if blob is not None:
        resolved.append(
            ResolvedMaterial(
                name=f"{doc.name}-{doc.rev:02}",
                meeting_number=meeting.number,
                bucket=blob.bucket,
                blob=blob.name,
            )
        )
    # Create the new record(s) 
    ResolvedMaterial.objects.bulk_create(
        resolved,
        update_conflicts=True,
        unique_fields=["name", "meeting_number"],
        update_fields=["bucket", "blob"],
    )
    # and remove one if necessary (will be a none() queryset if not)
    remove.delete()


def store_blob_for_one_material_file(doc: Document, rev: str, filepath: Path):
    if not settings.ENABLE_BLOBSTORAGE:
        raise RuntimeError("Cannot store blobs: ENABLE_BLOBSTORAGE is False")

    bucket = doc.type_id
    if bucket not in settings.MATERIALS_TYPES_SERVED_BY_WORKER:
        raise ValueError(f"Bucket {bucket} not found for doc {doc.name}.")
    blob_stem = f"{doc.name}-{rev}"
    suffix = filepath.suffix  # includes leading "."

    # Store the file
    try:
        file_bytes = filepath.read_bytes()
    except Exception as err:
        log(f"Failed to read {filepath}: {err}")
        raise
    with suppress(AlreadyExistsError):
        store_bytes(
            kind=bucket,
            name= blob_stem + suffix,
            content=file_bytes,
            mtime=datetime.datetime.fromtimestamp(
                filepath.stat().st_mtime,
                tz=datetime.UTC,
            ),
            allow_overwrite=False,
            doc_name=doc.name,
            doc_rev=rev,
        )

    # Special case: pre-render markdown into HTML as .md.html
    if suffix == ".md":
        try:
            markdown_source = file_bytes.decode("utf-8")
        except UnicodeDecodeError as err:
            log(f"Unable to decode {filepath} as UTF-8, treating as latin-1: {err}")
            markdown_source = file_bytes.decode("latin-1")
        # render the markdown
        try:
            html = render_to_string(
                "minimal.html",
                {
                    "content": markdown.markdown(markdown_source),
                    "title": blob_stem,
                    "static_ietf_org": settings.STATIC_IETF_ORG,
                },
            )
        except Exception as err:
            log(f"Failed to render markdown for {filepath}: {err}")
        else:
            # Don't overwrite, but don't fail if the blob exists
            with suppress(AlreadyExistsError):
                store_str(
                    kind=bucket,
                    name=blob_stem + ".md.html",
                    content=html,
                    allow_overwrite=False,
                    doc_name=doc.name,
                    doc_rev=rev,
                    content_type="text/html;charset=utf-8",
                )


def store_blobs_for_one_material_doc(doc: Document):
    """Ensure that all files related to a materials Document are in the blob store"""
    if doc.type_id not in settings.MATERIALS_TYPES_SERVED_BY_WORKER:
        log(f"This method does not handle docs of type {doc.name}")
        return

    # Store files for current Document / rev
    file_path = Path(doc.get_file_path())
    base_name = Path(doc.get_base_name())
    # .stem would remove directories, so use .with_suffix("")
    base_name_stem = str(base_name.with_suffix(""))
    if base_name_stem.endswith(".") and base_name.suffix == "":
        # In Python 3.14, a trailing "." is a valid suffix, but in prior versions
        # it is left as part of the stem. The suffix check ensures that either way,
        # only a single "." will be removed.
        base_name_stem = base_name_stem[:-1]
    # Add any we find without the rev
    for file_to_store in file_path.glob(base_name_stem + ".*"):
        if not (file_to_store.is_file()):
            continue
        try:
            store_blob_for_one_material_file(doc, doc.rev, file_to_store)
        except Exception as err:
            log(
                f"Failed to store blob for {doc} rev {doc.rev} "
                f"from {file_to_store}: {err}"
            )

    # Get other revisions
    for rev in doc.revisions_by_newrevisionevent():
        if rev == doc.rev:
            continue  # already handled this

        # Add some that have the rev
        for file_to_store in file_path.glob(doc.name + f"-{rev}.*"):
            if not file_to_store.is_file():
                continue
            try:
                store_blob_for_one_material_file(doc, rev, file_to_store)
            except Exception as err:
                log(
                    f"Failed to store blob for {doc} rev {rev} "
                    f"from {file_to_store}: {err}"
                )


def store_blobs_for_one_meeting(meeting: Meeting):
    meeting_documents = (
        Document.objects.filter(
            type_id__in=settings.MATERIALS_TYPES_SERVED_BY_WORKER
        ).filter(
            Q(session__meeting=meeting) | Q(proceedingsmaterial__meeting=meeting)
        )
    ).distinct()

    for doc in meeting_documents:
        store_blobs_for_one_material_doc(doc)


def save_session_video_url(session, url, by):
    """Point the session's video recording at url

    Updates the newest existing video recording, or creates one. Raises
    SaveMaterialsError if there is no timeslot to name a new recording after.
    """
    recordings = [r for r in session.recordings() if "video" in r.title.lower()]
    if recordings:
        doc = recordings[-1]
        if doc.external_url != url:
            e = DocEvent.objects.create(
                doc=doc,
                rev=doc.rev,
                type="added_comment",
                by=by,
                desc="External url changed from %s to %s" % (doc.external_url, url),
            )
            doc.external_url = url
            doc.save_with_history([e])
        return
    ota = session.official_timeslotassignment()
    if ota is None:
        raise SaveMaterialsError("Could not find official timeslot for session")
    time = ota.timeslot.time
    title = "Video recording for %s on %s at %s" % (
        session.group.acronym,
        time.date(),
        time.time(),
    )
    create_recording(session, url, title=title, user=by)


def create_recording(session, url, title=None, user=None):
    '''
    Creates the Document type=recording, setting external_url and creating
    NewRevisionDocEvent
    '''
    sequence = get_next_sequence(session.group,session.meeting,'recording')
    name = 'recording-{}-{}-{}'.format(session.meeting.number,session.group.acronym,sequence)
    time = session.official_timeslotassignment().timeslot.time.strftime('%Y-%m-%d %H:%M')
    if not title:
        if url.endswith('mp3'):
            title = 'Audio recording for {}'.format(time)
        else:
            title = 'Video recording for {}'.format(time)
        
    doc = Document.objects.create(name=name,
                                  title=title,
                                  external_url=url,
                                  group=session.group,
                                  rev='00',
                                  type_id='recording')
    doc.set_state(State.objects.get(type='recording', slug='active'))
    
    # create DocEvent
    NewRevisionDocEvent.objects.create(type='new_revision',
                                       by=user or Person.objects.get(name='(System)'),
                                       doc=doc,
                                       rev=doc.rev,
                                       desc='New revision available',
                                       time=doc.time)
    pres = SessionPresentation.objects.create(session=session,document=doc,rev=doc.rev)
    session.presentations.add(pres)

    return doc

def delete_recording(session_presentation, user=None):
    """Delete a session recording"""
    document = session_presentation.document
    if document.type_id != "recording":
        raise ValueError(f"Document {document.pk} is not a recording (type_id={document.type_id})")
    recording_state = document.get_state("recording")
    deleted_state = State.objects.get(type_id="recording", slug="deleted")
    if recording_state != deleted_state:
        # Update the recording state and create a history event 
        document.set_state(deleted_state)
        StateDocEvent.objects.create(
            type="changed_state",
            by=user or Person.objects.get(name="(System)"),
            doc=document,
            rev=document.rev,
            state_type=deleted_state.type,
            state=deleted_state,
        )
    session_presentation.delete()

def get_next_sequence(group, meeting, type):
    '''
    Returns the next sequence number to use for a document of type = type.
    Takes a group=Group object, meeting=Meeting object, type = string
    '''
    docs = Document.objects.filter(name__startswith='{}-{}-{}-'.format(type, meeting.number, group.acronym))
    if not docs:
        return 1
    docs = docs.order_by('name')
    sequence = int(docs.last().name.split('-')[-1]) + 1
    return sequence

def get_activity_stats(sdate, edate):
    '''
    This function takes a date range and produces a dictionary of statistics / objects for
    use in an activity report.  Generally the end date will be the date of the last meeting
    and the start date will be the date of the meeting before that.

    Data between midnight UTC on the specified dates are included in the stats.
    '''
    sdatetime = pytz.utc.localize(datetime.datetime.combine(sdate, datetime.time()))
    edatetime = pytz.utc.localize(datetime.datetime.combine(edate, datetime.time()))

    data = {}
    data['sdate'] = sdate
    data['edate'] = edate

    events = DocEvent.objects.filter(doc__type='draft', time__gte=sdatetime, time__lt=edatetime)
    
    data['actions_count'] = events.filter(type='iesg_approved').count()
    data['last_calls_count'] = events.filter(type='sent_last_call').count()
    new_draft_events = events.filter(newrevisiondocevent__rev='00')
    new_drafts = list(set([e.doc_id for e in new_draft_events]))
    data['new_docs'] = list(set([e.doc for e in new_draft_events]))
    data['new_drafts_count'] = len(new_drafts)
    data['new_drafts_updated_count'] = events.filter(doc__id__in=new_drafts,newrevisiondocevent__rev='01').count()
    data['new_drafts_updated_more_count'] = events.filter(doc__id__in=new_drafts,newrevisiondocevent__rev='02').count()
    
    update_events = events.filter(type='new_revision').exclude(doc__id__in=new_drafts)
    data['updated_drafts_count'] = len(set([e.doc_id for e in update_events]))
    
    # Calculate Final Four Weeks stats (ffw)
    ffwdate = edatetime - datetime.timedelta(days=28)
    ffw_new_count = events.filter(time__gte=ffwdate, newrevisiondocevent__rev='00').count()
    try:
        ffw_new_percent = format(ffw_new_count / float(data['new_drafts_count']), '.0%')
    except ZeroDivisionError:
        ffw_new_percent = 0
        
    data['ffw_new_count'] = ffw_new_count
    data['ffw_new_percent'] = ffw_new_percent
    
    ffw_update_events = events.filter(time__gte=ffwdate, type='new_revision').exclude(doc__id__in=new_drafts)
    ffw_update_count = len(set([e.doc_id for e in ffw_update_events]))
    try:
        ffw_update_percent = format(ffw_update_count / float(data['updated_drafts_count']),'.0%')
    except ZeroDivisionError:
        ffw_update_percent = 0
    
    data['ffw_update_count'] = ffw_update_count
    data['ffw_update_percent'] = ffw_update_percent

    rfcs_events = DocEvent.objects.filter(doc__type='rfc', time__gte=sdatetime, time__lt=edatetime)
    rfcs = rfcs_events.filter(type='published_rfc')
    data['rfcs'] = rfcs.select_related('doc').select_related('doc__group').select_related('doc__std_level')

    data['counts'] = {'std': rfcs.filter(doc__std_level__in=('ps', 'ds', 'std')).count(),
                      'bcp': rfcs.filter(doc__std_level='bcp').count(),
                      'exp': rfcs.filter(doc__std_level='exp').count(),
                      'inf': rfcs.filter(doc__std_level='inf').count()}

    data['new_groups'] = Group.objects.filter(
        type='wg',
        groupevent__changestategroupevent__state='active',
        groupevent__time__gte=sdatetime,
        groupevent__time__lt=edatetime)
        
    data['concluded_groups'] = Group.objects.filter(
        type='wg',
        groupevent__changestategroupevent__state='conclude',
        groupevent__time__gte=sdatetime,
        groupevent__time__lt=edatetime)

    return data

def is_powerpoint(doc):
    '''
    Returns true if document is a Powerpoint presentation
    '''
    return doc.file_extension() in ('ppt', 'pptx')

def post_process(doc):
    '''
    Does post processing on uploaded file.
    - Convert PPT to PDF
    '''
    if is_powerpoint(doc) and hasattr(settings, 'PPT2PDF_COMMAND'):
        try:
            cmd = list(settings.PPT2PDF_COMMAND)   # Don't operate on the list actually in settings
            cmd.append(doc.get_file_path())                                 # outdir
            cmd.append(os.path.join(doc.get_file_path(), doc.uploaded_filename))  # filename
            subprocess.check_call(cmd)
        except (subprocess.CalledProcessError, OSError) as error:
            log("Error converting PPT: %s" % (error))
            return
        # change extension
        base, ext = os.path.splitext(doc.uploaded_filename)
        doc.uploaded_filename = base + '.pdf'

        e = DocEvent.objects.create(
            type='changed_document',
            by=Person.objects.get(name="(System)"),
            doc=doc,
            rev=doc.rev,
            desc='Converted document to PDF',
        )
        doc.save_with_history([e])


def generate_proceedings_content(meeting, force_refresh=False):
    """Render proceedings content for a meeting and update cache
    
    Caches its value for 25 hours to ensure that the cache never expires if
    we recompute the value daily.

    :meeting: meeting whose proceedings should be rendered
    :force_refresh: true to force regeneration and cache refresh
    """
    cache = caches["proceedings"]
    key_components = [
        "proceedings",
        str(meeting.number),
    ]
    if meeting.proceedings_final:
        # Freeze the cache key once proceedings are finalized. Further changes will
        # not be picked up until the cache expires or is refreshed by the
        # proceedings_content_refresh_task()
        key_components.append("final")
    else:
        # Build a cache key that changes when materials are modified. For all but drafts,
        # use the last modification time of the document. Exclude drafts from this because
        # revisions long after the meeting ends will otherwise show up as changes and
        # incorrectly invalidate the cache. Instead, include an ordered list of the
        # drafts linked to the meeting so adding or removing drafts will trigger a
        # recalculation. The list is long but that doesn't matter because we hash it into
        # a fixed-length key.
        meeting_docs = Document.objects.filter(session__meeting__number=meeting.number)
        last_materials_update = (
            meeting_docs.exclude(type_id="draft")
            .filter(session__meeting__number=meeting.number)
            .aggregate(Max("time"))["time__max"]
        )
        draft_names = (
            meeting_docs
            .filter(type_id="draft")
            .order_by("name")
            .values_list("name", flat=True)
        )
        key_components += [
            last_materials_update.isoformat() if last_materials_update else "-",
            ",".join(draft_names),
        ]

    # Key is potentially long, but the "proceedings" cache hashes it to a fixed
    # length. If that changes, hash it separately here first.
    cache_key = ".".join(key_components)
    if not force_refresh:
        cached_content = cache.get(cache_key, None)
        if cached_content is not None:
            return cached_content

    def area_and_group_acronyms_from_session(s):
        area = s.group_parent_at_the_time()
        if area == None:
            area = s.group.parent
        group = s.group_at_the_time()
        return (area.acronym, group.acronym)

    schedule = meeting.schedule
    sessions  = (
        meeting.session_set.with_current_status()
        .filter(Q(timeslotassignments__schedule__in=[schedule, schedule.base if schedule else None])
                | Q(current_status='notmeet'))
        .select_related()
        .prefetch_related("meetecho_recording")
        .order_by('-current_status')
    )

    plenaries, _ = organize_proceedings_sessions(
        sessions.filter(name__icontains='plenary')
        .exclude(current_status='notmeet')
    )
    irtf_meeting, irtf_not_meeting = organize_proceedings_sessions(
        sessions.filter(group__parent__acronym = 'irtf').order_by('group__acronym')
    )
    # per Colin (datatracker #5010) - don't report not meeting rags
    irtf_not_meeting = [item for item in irtf_not_meeting if item["group"].type_id != "rag"]
    irtf = {"meeting_groups":irtf_meeting, "not_meeting_groups":irtf_not_meeting}

    training, _ = organize_proceedings_sessions(
        sessions.filter(group__acronym__in=['edu','iaoc'], type_id__in=['regular', 'other',])
        .exclude(current_status='notmeet')
    )
    iab, _ = organize_proceedings_sessions(
        sessions.filter(group__parent__acronym = 'iab')
        .exclude(current_status='notmeet')
    )
    editorial, _ = organize_proceedings_sessions(
        sessions.filter(group__acronym__in=['rsab','rswg'])
        .exclude(current_status='notmeet')
    )

    ietf = sessions.filter(group__parent__type__slug = 'area').exclude(group__acronym__in=['edu','iepg','tools'])
    ietf = list(ietf)
    ietf.sort(key=lambda s: area_and_group_acronyms_from_session(s))
    ietf_areas = []
    for area, area_sessions in itertools.groupby(ietf, key=lambda s: s.group_parent_at_the_time()):
        meeting_groups, not_meeting_groups = organize_proceedings_sessions(area_sessions)
        ietf_areas.append((area, meeting_groups, not_meeting_groups))

    with timezone.override(meeting.tz()):
        rendered_content = render_to_string(
            "meeting/proceedings.html", 
            {
                'meeting': meeting,
                'plenaries': plenaries,
                'training': training,
                'irtf': irtf,
                'iab': iab,
                'editorial': editorial,
                'ietf_areas': ietf_areas,
                'meetinghost_logo': {
                    'max_height': settings.MEETINGHOST_LOGO_MAX_DISPLAY_HEIGHT,
                    'max_width': settings.MEETINGHOST_LOGO_MAX_DISPLAY_WIDTH,
                }
            },
        )
    cache.set(
        cache_key,
        rendered_content,
        timeout=3600 + 86400,  # one day + one hour, in seconds
    )
    return rendered_content


def _session_has_attendance(session):
    """Whether any attendance is recorded for the session

    Uses the has_attendance annotation from SessionQuerySet.with_has_attendance() when present.
    """
    if hasattr(session, 'has_attendance'):
        return session.has_attendance
    return Attended.objects.filter(session=session).exists()


def organize_proceedings_sessions(sessions):
    # Collect sessions by Group, then bin by session name (including sessions with blank names).
    # If all of a group's sessions are 'notmeet', the processed data goes in not_meeting_sessions.
    # Otherwise, the data goes in meeting_sessions.
    meeting_groups = []
    not_meeting_groups = []
    for group_acronym, group_sessions in itertools.groupby(sessions, key=lambda s: s.group.acronym):
        by_name = {}
        is_meeting = False
        all_canceled = True
        group = None
        for s in sorted(
                group_sessions,
                key=lambda gs: (
                        gs.official_timeslotassignment().timeslot.time
                        if gs.official_timeslotassignment() else datetime.datetime(datetime.MAXYEAR, 1, 1)
                ),
        ):
            group = s.group
            if s.current_status != 'notmeet':
                is_meeting = True
            if s.current_status != 'canceled':
                all_canceled = False
            by_name.setdefault(s.name, [])
            if s.current_status != 'notmeet' or s.presentations.exists():
                by_name[s.name].append(s)  # for notmeet, only include sessions with materials
        for sess_name, ss in by_name.items():
            session = ss[0] if ss else None
            def _format_materials(items):
                """Format session/material for template

                Input is a list of (session, materials) pairs. The materials value can be a single value or a list.
                """
                material_times = {}  # key is material, value is first timestamp it appeared
                for s, mats in items:
                    tsa = s.official_timeslotassignment()
                    timestamp = tsa.timeslot.time if tsa else None
                    if not isinstance(mats, list):
                        mats = [mats]
                    for mat in mats:
                        if mat and mat not in material_times:
                            material_times[mat] = timestamp
                n_mats = len(material_times)
                result = []
                if n_mats == 1:
                    result.append({'material': list(material_times)[0]})  # no 'time' when only a single material
                elif n_mats > 1:
                    for mat, timestamp in material_times.items():
                        result.append({'material': mat, 'time': timestamp})
                return result

            entry = {
                'group': group,
                'name': sess_name,
                'session': session,
                'canceled': all_canceled,
                'has_materials': any(s.presentations.exists() for s in ss),
                'agendas': _format_materials((s, s.agenda()) for s in ss),
                'minutes': _format_materials((s, s.minutes()) for s in ss),
                'bluesheets': _format_materials((s, s.bluesheets()) for s in ss),
                'recordings': _format_materials((s, s.recordings()) for s in ss),
                'meetecho_recordings': _format_materials((s, [s.session_recording_url()]) for s in ss),
                'chatlogs': _format_materials((s, s.chatlogs()) for s in ss),
                'slides': _format_materials((s, s.slides()) for s in ss),
                'drafts': _format_materials((s, s.drafts()) for s in ss),
                'last_update': session.last_update if hasattr(session, 'last_update') else None
            }
            if session and session.meeting.type_id == 'ietf' and not session.meeting.proceedings_final:
                entry['attendances'] = _format_materials((s, s) for s in ss if _session_has_attendance(s))
            if is_meeting:
                meeting_groups.append(entry)
            else:
                not_meeting_groups.append(entry)
    return meeting_groups, not_meeting_groups


import_registration_json_validator = jsonschema.Draft202012Validator(
    schema={
        "type": "object",
        "properties": {
            "objects": {
                "type": "object",
                "patternProperties": {
                    # Email address as key (simplified pattern or just allow any key)
                    ".*": {
                        "type": "object",
                        "properties": {
                            "first_name": {"type": "string"},
                            "last_name": {"type": "string"},
                            "email": {"type": "string", "format": "email"},
                            "affiliation": {"type": "string"},
                            "country_code": {"type": "string", "minLength": 2, "maxLength": 2},
                            "meeting": {"type": "string"},
                            "checkedin": {"type": "boolean"},
                            "cancelled": {"type": "boolean"},
                            "is_nomcom_volunteer": {"type": "boolean"},
                            "tickets": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "attendance_type": {"type": "string"},
                                        "ticket_type": {"type": "string"}
                                    },
                                    "required": ["attendance_type", "ticket_type"]
                                }
                            }
                        },
                        "required": [
                            "first_name", "last_name", "email",
                            "country_code", "meeting", 'affiliation',
                            "checkedin", "is_nomcom_volunteer", "tickets",
                            "cancelled",
                        ]
                    }
                },
                "additionalProperties": False
            }
        },
        "required": ["objects"]
    }
)


def get_registration_data(meeting):
    '''Retrieve data from registation system for meeting'''
    url = settings.REGISTRATION_PARTICIPANTS_API_URL
    key = settings.REGISTRATION_PARTICIPANTS_API_KEY
    params = {'meeting': meeting.number, 'apikey': key}
    try:
        response = requests.get(url, params=params, timeout=settings.DEFAULT_REQUESTS_TIMEOUT)
    except requests.Timeout as e:
        log(f'GET request timed out for [{url}]: {e}')
        raise Exception("Timeout retrieving data from registration API") from e
    if response.status_code == 200:
        try:
            decoded = response.json()
        except ValueError as e:
            raise ValueError(f'Could not decode response from registration API: {e}')
    else:
        raise Exception(f'Bad response from registration API: {response.status_code}, {response.content[:64]}')

    # validate registration data
    import_registration_json_validator.validate(decoded)
    return decoded


def sync_registration_data(meeting):
    """"Sync meeting.Registration with registration system.

    Registration records are created in realtime as people register for a
    meeting. This function serves as an audit / reconciliation. Most records are
    expected to already exist. The function has been optimized with this in mind.

    - Creates new registrations if they don't exist
    - Updates existing registrations if fields differ
    - Updates tickets as needed
    - Deletes registrations that exist in the database but not in the JSON data

    Returns:
        dict: Summary of changes made (created, updated, deleted counts)
    """
    reg_data = get_registration_data(meeting)

    # Get the meeting ID from the first registration, the API only deals with one meeting at a time
    first_email = next(iter(reg_data['objects']))
    meeting_number = reg_data['objects'][first_email]['meeting']
    try:
        Meeting.objects.get(number=meeting_number)
    except Meeting.DoesNotExist:
        raise Exception(f'meeting does not exist {meeting_number}')

    # Get all existing registrations for this meeting
    existing_registrations = meeting.registration_set.all()
    existing_emails = set(reg.email for reg in existing_registrations if reg.email)

    # Track changes for reporting
    stats = {
        'created': 0,
        'updated': 0,
        'deleted': 0,
        'processed': 0,
    }

    # Process registrations from reg_data
    reg_emails = set()
    for email, data in reg_data['objects'].items():
        stats['processed'] += 1
        reg_emails.add(email)

        # Process this registration
        _, action_taken = process_single_registration(data, meeting)

        # Update stats
        if action_taken == 'created':
            stats['created'] += 1
        elif action_taken == 'updated':
            stats['updated'] += 1

    # Delete registrations that exist in the DB but not in registration data, they've been cancelled
    emails_to_delete = existing_emails - reg_emails
    if emails_to_delete:
        log(f"sync_reg: emails marked for deletion: {emails_to_delete}")
        result = Registration.objects.filter(
            email__in=emails_to_delete,
            meeting=meeting
        ).delete()
        if 'meeting.Registration' in result[1]:
            deleted_count = result[1]['meeting.Registration']
        else:
            deleted_count = 0
        stats['deleted'] = deleted_count
    # set meeting.attendees
    count = Registration.objects.onsite().filter(meeting=meeting, checkedin=True).count()
    if meeting.attendees != count:
        meeting.attendees = count
        meeting.save()

    return stats


def process_single_registration(reg_data, meeting):
    """
    Process a single registration record - create, update, or leave unchanged as needed.

    Args:
        reg_data (dict): Registration data
        meeting (obj): The IETF meeting

    Returns:
        tuple: (registration, action_taken)
            - registration: Registration object
            - action_taken: String indicating 'created', 'updated', or None
    """
    # import here to avoid circular imports
    from ietf.nomcom.models import Volunteer, NomCom

    action_taken = None
    fields_updated = False
    tickets_modified = False

    # handle deleted
    # should not see cancelled records during nightly sync but can see
    # them from realtime notifications
    if reg_data['cancelled']:
        try:
            registration = Registration.objects.get(meeting=meeting, email=reg_data['email'])
        except Registration.DoesNotExist:
            return (None, None)
        for ticket in reg_data['tickets']:
            target = registration.tickets.filter(
                attendance_type__slug=ticket['attendance_type'],
                ticket_type__slug=ticket['ticket_type']).first()
            if target:
                target.delete()
        if registration.tickets.count() == 0:
            registration.delete()
        log(f"sync_reg: cancelled registration {reg_data['email']}")
        return (None, 'deleted')

    person = Person.objects.filter(email__address=reg_data['email']).first()
    if not person:
        log(f"ERROR: meeting registration email unknown {reg_data['email']}")

    registration, created = Registration.objects.get_or_create(
        email=reg_data['email'],
        meeting=meeting,
        defaults={
            'first_name': reg_data['first_name'],
            'last_name': reg_data['last_name'],
            'person': person,
            'affiliation': reg_data['affiliation'],
            'country_code': reg_data['country_code'],
            'checkedin': reg_data['checkedin'],
        }
    )

    # If not created, check if we need to update
    if not created:
        for field in ['first_name', 'last_name', 'affiliation', 'country_code', 'checkedin']:
            if getattr(registration, field) != reg_data[field]:
                log(f"sync_reg: found update {reg_data['email']}, {field} different, data from reg: {reg_data}")
                setattr(registration, field, reg_data[field])
                fields_updated = True

    if fields_updated:
        registration.save()

    # Process tickets - handle counting properly for multiple same-type tickets
    # Build count dictionaries for existing and new tickets
    existing_ticket_counts = {}
    for ticket in registration.tickets.all():
        key = (ticket.attendance_type.slug, ticket.ticket_type.slug)
        existing_ticket_counts[key] = existing_ticket_counts.get(key, 0) + 1

    # Get new tickets from reg_data and count them
    reg_data_ticket_counts = {}
    for ticket_data in reg_data.get('tickets', []):
        key = (ticket_data['attendance_type'], ticket_data['ticket_type'])
        reg_data_ticket_counts[key] = reg_data_ticket_counts.get(key, 0) + 1

    # Calculate tickets to add and remove
    all_ticket_types = set(existing_ticket_counts.keys()) | set(reg_data_ticket_counts.keys())

    for ticket_type in all_ticket_types:
        existing_count = existing_ticket_counts.get(ticket_type, 0)
        new_count = reg_data_ticket_counts.get(ticket_type, 0)

        # Delete excess tickets
        if existing_count > new_count:
            tickets_to_delete = existing_count - new_count
            # Get all tickets of this type
            matching_tickets = registration.tickets.filter(
                attendance_type__slug=ticket_type[0],
                ticket_type__slug=ticket_type[1]
            ).order_by('id')  # Use a consistent order for deterministic deletion

            # Delete the required number
            log(f"sync_reg: deleting {tickets_to_delete} of {ticket_type[0]}:{ticket_type[1]} of {reg_data['email']}")
            for ticket in matching_tickets[:tickets_to_delete]:
                ticket.delete()
            tickets_modified = True

        # Add missing tickets
        elif new_count > existing_count:
            tickets_to_add = new_count - existing_count

            # Create the new tickets
            log(f"sync_reg: adding {tickets_to_add} of {ticket_type[0]}:{ticket_type[1]} of {reg_data['email']}")
            for _ in range(tickets_to_add):
                try:
                    RegistrationTicket.objects.create(
                        registration=registration,
                        attendance_type_id=ticket_type[0],
                        ticket_type_id=ticket_type[1],
                    )
                    tickets_modified = True
                except IntegrityError as e:
                    log(f"Error adding RegistrationTicket {e}")
    # handle nomcom volunteer
    if reg_data['is_nomcom_volunteer'] and person:
        try:
            nomcom = NomCom.objects.get(is_accepting_volunteers=True)
        except (NomCom.DoesNotExist, NomCom.MultipleObjectsReturned):
            nomcom = None
        if nomcom:
            Volunteer.objects.get_or_create(
                nomcom=nomcom,
                person=person,
                defaults={
                    "affiliation": reg_data["affiliation"],
                    "origin": "registration"
                }
            )

    # set action_taken
    if created:
        log(f"sync_reg: created record. {reg_data['email']}")
        action_taken = 'created'
    elif fields_updated or tickets_modified:
        action_taken = 'updated'

    return registration, action_taken


def fix_missing_registrations(meeting=None):    # pragma: no cover
    """Recreate legacy registrations dropped by the meeting.Registration migration.

    For meetings before 100 the legacy stats.MeetingRegistration system allowed
    several registrations under one email with different names. The migration to
    meeting.Registration keyed on (meeting, email) and kept only one, so the
    extra legacy records - which are genuine registrations - were lost. This adds
    a Registration for any legacy (meeting, email, name) with no matching row.

    The migration also piled the extra legacy rows' tickets onto that single
    surviving Registration instead of splitting them across records. For each
    such duplicate email this trims the surviving record back to a single ticket
    (the recreated registrations get their own tickets above).

    If meeting (a meeting number) is given, only that meeting is checked;
    otherwise all of meetings 72 through 99 are checked.

    Returns (created, removed): the number of Registration records created and
    the number of surplus tickets removed.
    """
    # import here to avoid a circular import with ietf.stats.models
    from ietf.stats.models import MeetingRegistration

    def norm(value):
        return (value or "").strip().lower()

    numbers = [int(meeting)] if meeting is not None else list(range(72, 100))
    meetings = Meeting.objects.filter(type="ietf", number__in=[str(num) for num in numbers])

    # names already present in the new table, keyed by (meeting, email)
    existing = defaultdict(set)
    for meeting_id, email, first, last in Registration.objects.filter(
        meeting__in=meetings
    ).values_list("meeting_id", "email", "first_name", "last_name"):
        existing[(meeting_id, norm(email))].add((norm(first), norm(last)))

    # Registrations created during this run, keyed by (meeting, email, name), so
    # repeated legacy rows for one attendee add tickets instead of duplicates.
    added = {}
    created = 0
    collision_keys = set()  # (meeting, email) that had duplicate-email records
    for mr in MeetingRegistration.objects.filter(meeting__in=meetings):
        key = (mr.meeting_id, norm(mr.email))
        name = (norm(mr.first_name), norm(mr.last_name))
        if name in existing[key]:
            continue
        collision_keys.add(key)
        reg = added.get(key + name)
        if reg is None:
            reg = Registration.objects.create(
                meeting=mr.meeting,
                first_name=mr.first_name,
                last_name=mr.last_name,
                affiliation=mr.affiliation,
                country_code=mr.country_code,
                person=mr.person,
                email=mr.email,
                attended=mr.attended,
                checkedin=mr.checkedin,
            )
            added[key + name] = reg
            created += 1
            log("fix_missing_registrations created registration: email={!r} name={!r} {!r}".format(
                mr.email, mr.first_name, mr.last_name))
        reg.tickets.create(
            attendance_type_id=mr.reg_type or 'unknown',
            ticket_type_id=mr.ticket_type or 'unknown',
        )

    # Trim the tickets the migration piled onto the surviving record for each
    # duplicate email, leaving a single ticket. The records created above are
    # excluded - only the pre-existing (migrated) records are trimmed.
    created_ids = {reg.pk for reg in added.values()}
    surviving = defaultdict(list)
    for reg in Registration.objects.filter(meeting__in=meetings).exclude(
        pk__in=created_ids
    ):
        surviving[(reg.meeting_id, norm(reg.email))].append(reg)

    removed = 0
    for key in collision_keys:
        for reg in surviving.get(key, []):
            extra = list(reg.tickets.order_by("id")[1:])
            for ticket in extra:
                log("fix_missing_registrations removed ticket {!r} from email={!r} name={!r} {!r}".format(
                    str(ticket), reg.email, reg.first_name, reg.last_name))
                ticket.delete()
                removed += 1

    return created, removed


def fix_mismatched_registrations(meeting=None):
    """Correct meeting.Registration records that disagree with their legacy rows.

    For meetings 100 and later, legacy stats.MeetingRegistration records are
    matched to a meeting.Registration on (meeting, email). The legacy table
    stores one row per (attendee, reg_type, ticket_type), so a (meeting, email)
    often has several legacy rows that were combined into a single Registration.
    affiliation, attended and checkedin are OR-ed across those rows: if any
    legacy row had the flag set (or an affiliation populated), the Registration
    should reflect it. Because the new system is authoritative it may have more
    set than the legacy rows, so this is one-directional - a value present in
    legacy but missing on the Registration is a gap that this corrects in place:
      - affiliation is filled from the legacy value if blank
      - attended is set True if any legacy row was attended
      - checkedin is set True if any legacy row was checked in

    A legacy (meeting, email) with no matching Registration is a cancelled
    registration and is skipped. Names may legitimately differ and are ignored.

    If meeting (a meeting number) is given, only that meeting is checked;
    otherwise all meetings numbered 100+ are checked.

    Returns the number of Registrations corrected.
    """
    # import here to avoid a circular import with ietf.stats.models
    from ietf.stats.models import MeetingRegistration

    def norm(value):
        return (value or "").strip().lower()

    if meeting is not None:
        meeting_ids = list(
            Meeting.objects.filter(number=str(meeting)).values_list("id", flat=True)
        )
    else:
        meeting_ids = [
            m.pk
            for m in Meeting.objects.filter(type="ietf")
            if m.number.isdigit() and int(m.number) >= 100
        ]

    # Aggregate legacy rows keyed on (meeting, email): attended and checkedin are
    # OR-ed (True if any row was); affiliation takes the first non-blank value.
    # Rows with a blank email cannot be matched and are ignored.
    legacy = {}
    for meeting_id, email, affiliation, attended, checkedin in (
        MeetingRegistration.objects.filter(meeting_id__in=meeting_ids).values_list(
            "meeting_id", "email", "affiliation", "attended", "checkedin"
        )
    ):
        key = (meeting_id, norm(email))
        agg = legacy.get(key)
        if agg is None:
            agg = {
                "affiliation": "",
                # raw (un-normalized) value, used when writing a fix back
                "affiliation_raw": "",
                "attended": False,
                "checkedin": False,
            }
            legacy[key] = agg
        agg["attended"] = agg["attended"] or attended
        agg["checkedin"] = agg["checkedin"] or checkedin
        if not agg["affiliation"]:
            agg["affiliation"] = norm(affiliation)
            agg["affiliation_raw"] = (affiliation or "").strip()

    # Build a lookup of new Registrations keyed on (meeting, email). There is at
    # most one Registration per (meeting, email).
    new = {}
    for pk, meeting_id, email, affiliation, attended, checkedin in (
        Registration.objects.filter(meeting_id__in=meeting_ids).values_list(
            "id", "meeting_id", "email", "affiliation", "attended", "checkedin"
        )
    ):
        new[(meeting_id, norm(email))] = {
            "id": pk,
            "affiliation": norm(affiliation),
            "attended": attended,
            "checkedin": checkedin,
        }

    fixed = 0
    for key, agg in sorted(legacy.items()):
        meeting_id, email = key
        rec = new.get(key)
        if rec is None:
            # No matching Registration: a cancelled registration - skip it.
            continue

        # affiliation / attended / checkedin are one-directional gap fills. The
        # write uses the raw (un-normalized) legacy value; the normalized copy is
        # only for the comparison.
        changes = {}
        if agg["affiliation"] and not rec["affiliation"]:
            changes["affiliation"] = agg["affiliation_raw"]
        if agg["attended"] and not rec["attended"]:
            changes["attended"] = True
        if agg["checkedin"] and not rec["checkedin"]:
            changes["checkedin"] = True

        if not changes:
            continue
        Registration.objects.filter(pk=rec["id"]).update(**changes)
        fixed += 1
        log(
            "fix_mismatched_registrations corrected registration: "
            "meeting={} email={!r} {}".format(
                meeting_id,
                email,
                ", ".join("{}={!r}".format(k, v) for k, v in sorted(changes.items())),
            )
        )

    return fixed


def fetch_attendance_from_meetings(meetings):
    return [sync_registration_data(meeting) for meeting in meetings]
