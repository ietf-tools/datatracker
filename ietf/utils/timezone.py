import datetime
import random

from typing import Union
from zoneinfo import available_timezones, ZoneInfo

from django.conf import settings
from django.utils import timezone


# Timezone constants - tempting to make these settings, but changing them will
# require code changes.
#
# Default time zone for deadlines / expiration dates.
DEADLINE_TZINFO = ZoneInfo('America/Los_Angeles')

# Time zone for dates from the RPC. This value is baked into the timestamps on DocEvents
# of type="published_rfc" - see Document.pub_date() and the rfc publication workflow
# for more information about how that works.
RPC_TZINFO = ZoneInfo('America/Los_Angeles')


def _tzinfo(tz: Union[str, datetime.tzinfo, None]):
    """Helper to convert a tz param into a tzinfo

    Accepts a tzinfo or string containing a timezone name. Defaults to UTC if tz is None.
    """
    if tz is None:
        return datetime.UTC
    elif isinstance(tz, datetime.tzinfo):
        return tz
    else:
        return ZoneInfo(tz)


def make_aware(dt, tz):
    """Assign timezone to a naive datetime"""
    tzinfo = _tzinfo(tz)
    return dt.replace(tzinfo=tzinfo)


def datetime_from_date(date, tz=None):
    """Get datetime at midnight on a given date"""
    return make_aware(datetime.datetime(date.year, date.month, date.day), _tzinfo(tz))


def datetime_today(tz=None):
    """Get a timezone-aware datetime representing midnight today

    By default, uses settings.TIME_ZONE
    For use with datetime fields representing a date.
    """
    if tz is None:
        tz = settings.TIME_ZONE
    return timezone.now().astimezone(_tzinfo(tz)).replace(hour=0, minute=0, second=0, microsecond=0)


def date_today(tz=None):
    """Get the date corresponding to the current moment

    By default, uses settings.TIME_ZONE
    Note that Dates are not themselves timezone aware.
    """
    if tz is None:
        tz = settings.TIME_ZONE
    return timezone.now().astimezone(_tzinfo(tz)).date()


def time_now(tz=None):
    """Get the "wall clock" time corresponding to the current moment

    The value returned by this data is a Time with no tzinfo attached. (Time
    objects have only limited timezone support, even if tzinfo is filled in,
    and may not behave correctly when daylight savings time shifts are relevant.)
    """
    return timezone.now().astimezone(_tzinfo(tz)).time()


def timezone_not_near_midnight():
    """Get the name of a random timezone where it's not close to midnight

    Avoids midnight +/- 1 hour. Raises RuntimeError if it is unable to find
    a time zone satisfying this constraint.
    """
    timezone_options = list(
        # drop a couple non-interesting time zones from consideration
        available_timezones().difference(['Factory', 'localtime'])
    )
    tzname = random.choice(timezone_options)
    right_now = timezone.now().astimezone(ZoneInfo(tzname))
    # Avoid the remote possibility of an infinite loop (might come up
    # if there is a problem with the time zone library)
    tries_left = 50
    while right_now.hour < 1 or right_now.hour >= 23:
        tzname = random.choice(timezone_options)
        right_now = right_now.astimezone(ZoneInfo(tzname))
        tries_left -= 1
        if tries_left <= 0:
            raise RuntimeError('Unable to find a time zone not near midnight')
    return tzname


# Timezones available for meetings. Selected from the timezone database to cover
# existing meetings, plus national capitals, cities with a metro population over about
# 3 million, plus a few to ensure complete coverage of hour offsets around the world.
#
# fmt: off
MEETING_TIMEZONES = (
    "Africa/Abidjan", "Africa/Accra", "Africa/Addis_Ababa", "Africa/Algiers",
    "Africa/Cairo", "Africa/Casablanca", "Africa/Dakar", "Africa/Dar_es_Salaam",
    "Africa/Douala", "Africa/Johannesburg", "Africa/Kampala", "Africa/Khartoum",
    "Africa/Kinshasa", "Africa/Lagos", "Africa/Luanda", "Africa/Nairobi",
    "America/Anchorage", "America/Argentina/Buenos_Aires", "America/Bahia",
    "America/Bogota", "America/Caracas", "America/Chicago", "America/Denver",
    "America/Detroit", "America/Edmonton", "America/Fortaleza", "America/Guatemala",
    "America/Guayaquil", "America/Halifax", "America/Havana", "America/La_Paz",
    "America/Lima", "America/Los_Angeles", "America/Mexico_City", "America/Monterrey",
    "America/Montevideo", "America/New_York", "America/Noronha", "America/Nuuk",
    "America/Panama", "America/Phoenix", "America/Port-au-Prince",
    "America/Puerto_Rico", "America/Recife", "America/Santiago",
    "America/Santo_Domingo", "America/Sao_Paulo", "America/St_Johns", "America/Toronto",
    "America/Vancouver", "America/Winnipeg", "Asia/Almaty", "Asia/Amman",
    "Asia/Baghdad", "Asia/Bangkok", "Asia/Beirut", "Asia/Colombo", "Asia/Dhaka",
    "Asia/Dubai", "Asia/Ho_Chi_Minh", "Asia/Hong_Kong", "Asia/Irkutsk", "Asia/Jakarta",
    "Asia/Jerusalem", "Asia/Kabul", "Asia/Kamchatka", "Asia/Karachi", "Asia/Kathmandu",
    "Asia/Kolkata", "Asia/Krasnoyarsk", "Asia/Kuala_Lumpur", "Asia/Magadan",
    "Asia/Manila", "Asia/Novosibirsk", "Asia/Omsk", "Asia/Pyongyang", "Asia/Riyadh",
    "Asia/Seoul", "Asia/Shanghai", "Asia/Singapore", "Asia/Taipei", "Asia/Tehran",
    "Asia/Tokyo", "Asia/Vladivostok", "Asia/Yakutsk", "Asia/Yangon",
    "Asia/Yekaterinburg", "Atlantic/Azores", "Atlantic/Cape_Verde",
    "Atlantic/Reykjavik", "Australia/Adelaide", "Australia/Brisbane",
    "Australia/Darwin", "Australia/Melbourne", "Australia/Perth", "Australia/Sydney",
    "Europe/Amsterdam", "Europe/Athens", "Europe/Berlin", "Europe/Brussels",
    "Europe/Bucharest", "Europe/Budapest", "Europe/Copenhagen", "Europe/Dublin",
    "Europe/Helsinki", "Europe/Istanbul", "Europe/Kyiv", "Europe/Lisbon",
    "Europe/London", "Europe/Madrid", "Europe/Moscow", "Europe/Oslo", "Europe/Paris",
    "Europe/Prague", "Europe/Rome", "Europe/Stockholm", "Europe/Vienna",
    "Europe/Warsaw", "Europe/Zurich", "Pacific/Auckland", "Pacific/Fiji",
    "Pacific/Honolulu", "Pacific/Kiritimati", "Pacific/Niue", "Pacific/Pago_Pago",
    "UTC",
)
# fmt: on
