# Copyright The IETF Trust 2026, All Rights Reserved
"""Profile page API: the signed-in user reads and edits their own profile."""

from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_control
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ietf.api.permissions import HasPerson
from ietf.api.profile_data import (
    build_profile_response,
    build_profile_details,
    build_profile_emails,
    build_profile_roles,
)
from ietf.api.serializers_profile import (
    AsciiSuggestionQuerySerializer,
    AsciiSuggestionSerializer,
    EmailsChangeSerializer,
    EmailsResponseSerializer,
    NewEmailsChangeSerializer,
    NewEmailsResponseSerializer,
    ProfileDetailsChangeSerializer,
    ProfileDetailsSerializer,
    ProfileResponseSerializer,
    RolesChangeSerializer,
    RolesResponseSerializer,
)
from ietf.ietfauth.profile_services import (
    get_profile_emails,
    reconstruct_ascii,
    request_email_confirmations,
    set_emails_state,
    set_role_email,
)


@method_decorator(cache_control(private=True, no_store=True), name="dispatch")
class ProfileAPIView(APIView):
    """Base for the profile endpoints. Each acts on the signed-in user's own person.

    CSRF is enforced for writes, and responses are never stored by shared caches.
    """

    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated, HasPerson]


@extend_schema(
    responses=ProfileResponseSerializer,
    description="Everything the profile page shows. Never shared between users.",
)
class ProfileView(ProfileAPIView):
    def get(self, request):
        return Response(ProfileResponseSerializer(build_profile_response(request.user)).data)


@extend_schema(
    request=ProfileDetailsChangeSerializer,
    responses=ProfileDetailsSerializer,
    description="Change the personal details. Only the fields sent change.",
)
class ProfileDetailsView(ProfileAPIView):
    def patch(self, request):
        person = request.user.person
        serializer = ProfileDetailsChangeSerializer(
            person, data=request.data, partial=True, context={"person": person}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(ProfileDetailsSerializer(build_profile_details(person)).data)


@extend_schema(
    parameters=[AsciiSuggestionQuerySerializer],
    responses=AsciiSuggestionSerializer,
    description="The Latin-only form of a name, for the ASCII name field.",
)
class AsciiSuggestionView(ProfileAPIView):
    def get(self, request):
        query_serializer = AsciiSuggestionQuerySerializer(data=request.query_params)
        query_serializer.is_valid(raise_exception=True)
        name = query_serializer.validated_data["name"]
        suggestion = reconstruct_ascii(name)
        return Response(
            AsciiSuggestionSerializer({"ascii": suggestion, "differs_from_name": suggestion != name}).data
        )


@extend_schema(
    request=EmailsChangeSerializer,
    responses=EmailsResponseSerializer,
    description=(
        "Set which addresses are active and which is primary. A primary address is always "
        "active, and exactly one address is primary."
    ),
)
class ProfileEmailsView(ProfileAPIView):
    def put(self, request):
        person = request.user.person
        serializer = EmailsChangeSerializer(data=request.data, context={"person": person})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        set_emails_state(person, get_profile_emails(person), data["primary_email_address"], data["active_email_addresses"])
        return Response(EmailsResponseSerializer({"emails": build_profile_emails(person)}).data)


@extend_schema(
    request=NewEmailsChangeSerializer,
    responses={status.HTTP_202_ACCEPTED: NewEmailsResponseSerializer},
    description=(
        "Ask for confirmation of new addresses. A confirmation is sent to each address, or an "
        "alert when the address already exists, and the response does not say which."
    ),
)
class NewEmailsView(ProfileAPIView):
    def post(self, request):
        person = request.user.person
        serializer = NewEmailsChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        requested = request_email_confirmations(person, serializer.validated_data["addresses"])
        return Response(
            NewEmailsResponseSerializer({"requested": requested}).data,
            status=status.HTTP_202_ACCEPTED,
        )


@extend_schema(
    request=RolesChangeSerializer,
    responses=RolesResponseSerializer,
    description="Set the email of each listed role. Roles that are not listed are unchanged.",
)
class ProfileRolesView(ProfileAPIView):
    def put(self, request):
        person = request.user.person
        serializer = RolesChangeSerializer(data=request.data, context={"person": person})
        serializer.is_valid(raise_exception=True)
        for role, email in serializer.resolved_role_emails:
            set_role_email(role, email)
        return Response(RolesResponseSerializer({"roles": build_profile_roles(person)}).data)
