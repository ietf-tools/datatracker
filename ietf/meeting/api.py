# Copyright The IETF Trust 2026, All Rights Reserved
from django.core.exceptions import ObjectDoesNotExist
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import IntegerField
from django.db.models.functions import Cast
from django.http import Http404
from django.template.loader import render_to_string
from django.utils import timezone
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import generics, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from ietf.meeting.models import Attended, Meeting, Session, MeetechoSessionRecording
from ietf.meeting.serializers import (
    PersonAttendedMeetingsSerializer,
    SessionAttendeesSerializer,
    SessionBluesheetSerializer,
    SessionChatlogSerializer,
    SessionPollsSerializer,
    SessionRecordingNameSerializer,
    SessionUpdatedSerializer,
    SessionVideoUrlSerializer, SessionRecordingUrlsSerializer,
)
from ietf.meeting.utils import (
    SaveMaterialsError,
    generate_bluesheet,
    save_bluesheet,
    save_session_json_doc,
    save_session_video_url,
)
from ietf.person.models import Person, PersonUUID
from ietf.person.utils import get_person_uuid_object


def attended_registrations(person: Person):
    meetings_with_data = (
        Meeting.objects.filter(type="ietf")
        .annotate(number_as_int=Cast("number", output_field=IntegerField()))
        .exclude(number_as_int__lt=110)
        .values_list("pk")
    )
    has_attended_record = (
        person.attended_set.filter(
            session__meeting_id__in=meetings_with_data,
            session__meeting__type="ietf",
        )
        .values_list("session__meeting__id", flat=True)
        .distinct()
    )
    return sorted(
        [
            reg
            for reg in (
                person.registration_set.onsite_or_remote()
                .with_plenary_ticket_details()
                .filter(meeting_id__in=meetings_with_data)
                .select_related("meeting")
            )
            if (reg.attended or reg.checkedin or reg.meeting_id in has_attended_record)
        ],
        key=lambda reg: reg.meeting.date,
    )


class MeetingsAttendedByEmail(generics.RetrieveAPIView):
    """List meetings attended by a person identified by email address

    Requires API key authentication
    """

    queryset = Person.objects.all()
    lookup_field = "email__address"
    lookup_url_kwarg = "email"
    serializer_class = PersonAttendedMeetingsSerializer
    api_key_endpoint = "ietf.api.meeting.registration.attended"

    def get_object(self):
        person = super().get_object()
        assert isinstance(person, Person)
        person.attended_registrations = attended_registrations(person)
        return person


@extend_schema(tags=["meeting"])
@extend_schema_view(
    get=extend_schema(
        operation_id="meeting_registration_attended_by_uuid",
        summary="List the IETF meetings a person attended",
        description=(
            "Lists the person's attended IETF meeting registrations from IETF 110 "
            "onwards, which is where these records took their modern form.\n\n"
            "Accepts any UUID the datatracker has issued for the person, so a UUID that "
            "stopped being primary because of a merge still resolves. A 404 means no "
            "person has this UUID."
        ),
        responses={200: PersonAttendedMeetingsSerializer},
    )
)
class MeetingsAttendedByUuid(generics.RetrieveAPIView):
    """List meetings attended by a person identified by Person UUID

    The UUID-keyed counterpart of MeetingsAttendedByEmail. An email address identifies a
    person only until they stop using it; a UUID the datatracker issued always resolves.
    """

    queryset = Person.objects.all()
    serializer_class = PersonAttendedMeetingsSerializer
    api_key_endpoint = "ietf.api.meeting.registration.attended_by_uuid"

    def get_object(self):
        person_uuid = get_person_uuid_object(self.kwargs["uuid"])
        if person_uuid is None:
            raise Http404("No such person identifier")
        person = person_uuid.person
        person.attended_registrations = attended_registrations(person)
        return person


@extend_schema(tags=["meeting"])
class SessionDataViewSet(viewsets.GenericViewSet):
    """Endpoints that push data about one session

    The session is addressed by its pk. Only person references use UUIDs.

    These endpoints authenticate an application by token, so there is no requesting
    person; document events are authored by the (System) Person.
    """

    queryset = Session.objects.all()

    # One token per action, so any single capability can be withdrawn on its own.
    # A property rather than a class attribute because the action is only known per
    # request; self.action is set before permissions are checked.
    @property
    def api_key_endpoint(self):
        return f"ietf.api.meeting.session.{self.action}"

    serializer_classes = {  # noqa: RUF012
        "video_url": SessionVideoUrlSerializer,
        "recording_name": SessionRecordingNameSerializer,
        "recording_urls": SessionRecordingUrlsSerializer,
        "bluesheet": SessionBluesheetSerializer,
        "attendees": SessionAttendeesSerializer,
        "chatlog": SessionChatlogSerializer,
        "polls": SessionPollsSerializer,
    }

    def get_serializer_class(self):
        return self.serializer_classes[self.action]

    def validated(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data

    def handle_exception(self, exc):
        # A helper that could not store what was pushed is a bad request, not a 500
        if isinstance(exc, SaveMaterialsError):
            exc = serializers.ValidationError({"detail": str(exc)})
        return super().handle_exception(exc)

    def applied(self, session):
        return Response(
            SessionUpdatedSerializer({"session_id": session.pk}).data,
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        operation_id="meeting_session_set_video_url",
        summary="Set a session's video recording URL",
        description=(
            "Points the session's video recording at the given URL, updating the newest "
            "existing video recording document or creating one."
        ),
        request=SessionVideoUrlSerializer,
        responses={200: SessionUpdatedSerializer},
    )
    @action(detail=True, methods=["post"], url_path="video-url")
    def video_url(self, request, pk=None):
        session = self.get_object()
        data = self.validated(request)
        save_session_video_url(
            session, data["url"], Person.objects.get(name="(System)")
        )
        return self.applied(session)

    @extend_schema(
        operation_id="meeting_session_set_recording_name",
        summary="Set the name of a session's recording",
        description="Sets the name the recording is served under by the player.",
        request=SessionRecordingNameSerializer,
        responses={200: SessionUpdatedSerializer},
    )
    @action(detail=True, methods=["post"], url_path="recording-name")
    def recording_name(self, request, pk=None):
        session = self.get_object()
        data = self.validated(request)
        MeetechoSessionRecording.objects.update_or_create(
            session=session,
            defaults={"streaming_name": data["name"]},
        )
        return self.applied(session)

    @extend_schema(
        operation_id="meeting_session_set_recording_urls",
        summary="Set the URLs associated with a session's recording",
        description=(
            "Sets the audio/video URLs used by the player. An omitted parameter is "
            "left unchanged. a blank value clears the stored URL."
        ),
        request=SessionRecordingUrlsSerializer,
        responses={200: SessionUpdatedSerializer},
    )
    @action(detail=True, methods=["post"], url_path="recording-urls")
    def recording_urls(self, request, pk=None):
        session = self.get_object()
        try:
            recording = session.meetecho_recording
        except ObjectDoesNotExist:
            raise serializers.ValidationError(
                "Must set recording name before setting URLs"
            )
        data = self.validated(request)
        for field in ("audio_url", "video_url"):
            if field in data:
                setattr(recording, field, data[field])
        recording.save()
        return self.applied(session)

    @extend_schema(
        operation_id="meeting_session_upload_bluesheet",
        summary="Upload a session's bluesheet",
        description=(
            "Renders the entries into a new revision of the session's bluesheet "
            "document. Entries are free text: they are what the uploader observed, and "
            "are not resolved to datatracker persons."
        ),
        request=SessionBluesheetSerializer,
        responses={200: SessionUpdatedSerializer},
    )
    @action(detail=True, methods=["post"])
    def bluesheet(self, request, pk=None):
        session = self.get_object()
        data = self.validated(request)
        text = render_to_string(
            "meeting/bluesheet.txt",
            {"data": data["bluesheet"], "session": session},
        )
        save_bluesheet(
            request,
            session,
            ContentFile(text.encode("utf-8"), name="bluesheet.txt"),
            Person.objects.get(name="(System)"),
        )
        return self.applied(session)

    @extend_schema(
        operation_id="meeting_session_add_attendees",
        summary="Record attendees for a session",
        description=(
            "Records an Attended row per attendee. An attendee already recorded for the "
            "session keeps their existing join time.\n\n"
            "Each attendee is identified by any UUID the datatracker has issued them, so "
            "a UUID superseded by a merge still resolves. If any UUID fails to resolve "
            "the whole request is rejected and nothing is recorded.\n\n"
            "join_time must carry an explicit UTC offset.\n\n"
            "For an interim meeting this also regenerates the session's bluesheet."
        ),
        request=SessionAttendeesSerializer,
        responses={200: SessionUpdatedSerializer},
    )
    @action(detail=True, methods=["post"])
    def attendees(self, request, pk=None):
        session = self.get_object()
        attendees = self.validated(request)["attendees"]

        person_by_uuid = {
            row.uuid: row.person
            for row in PersonUUID.objects.filter(
                uuid__in=[a["person_uuid"] for a in attendees]
            ).select_related("person")
        }
        unresolved = sorted(
            {
                str(a["person_uuid"])
                for a in attendees
                if a["person_uuid"] not in person_by_uuid
            }
        )
        if unresolved:
            # All-or-nothing: a partial success leaves the caller unable to tell which
            # rows landed. TODO: investigate reporting per-attendee outcomes, as the
            # ietf.person.api_uuid batch endpoints do.
            raise serializers.ValidationError({"person_uuid": unresolved})

        # One transaction so a bluesheet failure does not leave the Attended rows
        # behind. Anything the bluesheet step wrote to disk is not rolled back.
        with transaction.atomic():
            # ignore_conflicts because attendees are pushed repeatedly as a session runs
            Attended.objects.bulk_create(
                [
                    Attended(
                        session=session,
                        person=person_by_uuid[a["person_uuid"]],
                        time=a["join_time"],
                    )
                    for a in attendees
                ],
                ignore_conflicts=True,
            )

            if session.meeting.type_id == "interim":
                generate_bluesheet(
                    request, session, Person.objects.get(name="(System)")
                )
            return self.applied(session)

    @extend_schema(
        operation_id="meeting_session_upload_chatlog",
        summary="Upload a session's chat log",
        description=(
            "Stores the entries as a new revision of the session's chatlog document. "
            "Entries are stored as sent; `author` is a display name, not a person "
            "reference."
        ),
        request=SessionChatlogSerializer,
        responses={200: SessionUpdatedSerializer},
    )
    @action(detail=True, methods=["post"])
    def chatlog(self, request, pk=None):
        session = self.get_object()
        data = self.validated(request)
        save_session_json_doc(
            session, "chatlog", data["chatlog"], Person.objects.get(name="(System)")
        )
        return self.applied(session)

    @extend_schema(
        operation_id="meeting_session_upload_polls",
        summary="Upload a session's polls",
        description=(
            "Stores the polls as a new revision of the session's polls document. Polls "
            "carry aggregate counts, not per-person responses."
        ),
        request=SessionPollsSerializer,
        responses={200: SessionUpdatedSerializer},
    )
    @action(detail=True, methods=["post"])
    def polls(self, request, pk=None):
        session = self.get_object()
        data = self.validated(request)
        save_session_json_doc(
            session, "polls", data["polls"], Person.objects.get(name="(System)")
        )
        return self.applied(session)
