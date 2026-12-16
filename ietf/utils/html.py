# Copyright The IETF Trust 2010-2020, All Rights Reserved
# -*- coding: utf-8 -*-
# Taken from http://code.google.com/p/soclone/source/browse/trunk/soclone/utils/html.py
"""Utilities for working with HTML."""


import re

import bleach
import html2text

import debug                            # pyflakes:ignore

from django import forms
from django.utils.functional import keep_lazy

from ietf.utils.mime import get_mime_type


# Allow the protocols/tags/attributes we specifically want, plus anything that bleach declares
# to be safe. As of 2025-01-27, the explicit lists for protocols and tags are a strict superset
# of bleach's defaults.
acceptable_protocols = bleach.sanitizer.ALLOWED_PROTOCOLS.union(
    {"http", "https", "mailto", "ftp", "xmpp"}
)
acceptable_tags = bleach.sanitizer.ALLOWED_TAGS.union(
    {
        # fmt: off
        "a", "abbr", "acronym", "address", "b", "big",
        "blockquote", "body", "br", "caption", "center", "cite", "code", "col",
        "colgroup", "dd", "del", "dfn", "dir", "div", "dl", "dt", "em", "font",
        "h1", "h2", "h3", "h4", "h5", "h6", "head", "hr", "html", "i", "ins", "kbd",
        "li", "ol", "p", "pre", "q", "s", "samp", "small", "span", "strike", "style",
        "strong", "sub", "sup", "table", "title", "tbody", "td", "tfoot", "th", "thead",
        "tr", "tt", "u", "ul", "var"
        # fmt: on
    }
)
acceptable_attributes = bleach.sanitizer.ALLOWED_ATTRIBUTES | {
    "*": ["id"],
    "ol": ["start"],
}


# Instantiate sanitizer classes
_bleach_cleaner = bleach.sanitizer.Cleaner(
    tags=acceptable_tags,
    attributes=acceptable_attributes,
    protocols=acceptable_protocols,
    strip=True,
)


_liberal_bleach_cleaner = bleach.sanitizer.Cleaner(
    tags=acceptable_tags.union({"img", "figure", "figcaption"}),
    attributes=acceptable_attributes | {"img": ["src", "alt"]},
    protocols=acceptable_protocols,
    strip=True,
)


# ----------------------------------------------------------------------
# Cleaning of HTML that xml2rfc generates from a draft or RFC
#
# The bleach cleaners above keep a fixed list of tags and attributes. They are
# not used for this HTML because they would remove its SVG artwork and the
# class attributes its styling depends on.

# Schemes a link or source target may have. A target with no scheme (a relative
# reference or a fragment) is always accepted. xml2rfc makes a tel: link from
# an author's phone number.
generated_html_protocols = acceptable_protocols | {"tel"}

# Attributes that hold a URL, in addition to any whose name ends in "href"
_generated_html_url_attributes = {
    "action", "background", "cite", "codebase", "data", "formaction", "longdesc",
    "manifest", "ping", "poster", "src", "srcset",
}

_generated_html_removed_tags = {
    "base", "embed", "form", "iframe", "link", "meta", "object", "script",
}

# SVG elements that can change an attribute of another element
_generated_html_animation_tags = {"animate", "animatetransform", "set"}

_url_scheme_re = re.compile(r"^([a-z][a-z0-9+.\-]*):")
_event_handler_attribute_re = re.compile(r"^on[a-z]+$")
_embedded_image_re = re.compile(r"^data:image/(png|jpeg|gif)[;,]")
_leading_c0_or_space = "".join(chr(c) for c in range(0, 33))


def _normalized_url(value: str):
    """Return value as a browser reads a URL: no tab or newline, no leading space, lower case"""
    return re.sub(r"[\t\n\r]", "", value).lstrip(_leading_c0_or_space).lower()


def url_scheme(value: str):
    """Return the scheme a browser would see in value, or None if it has none"""
    match = _url_scheme_re.match(_normalized_url(value))
    return match.group(1) if match else None


def is_acceptable_generated_html_url(value: str):
    """Is value a relative reference, a fragment, or a URL with an accepted scheme?"""
    scheme = url_scheme(value)
    return scheme is None or scheme in generated_html_protocols


def _local_name(name):
    return name.rsplit("}", 1)[-1].rsplit(":", 1)[-1].lower()


def _remove_element_keeping_tail(element):
    """Remove element from its tree, keeping the text that follows it"""
    parent = element.getparent()
    if parent is None:
        return
    if element.tail:
        previous = element.getprevious()
        if previous is not None:
            previous.tail = (previous.tail or "") + element.tail
        else:
            parent.text = (parent.text or "") + element.tail
    parent.remove(element)


def _remove_tag_keeping_content(element):
    """Remove element's own tag, moving its text and children up to its parent"""
    parent = element.getparent()
    if parent is None:
        return
    index = parent.index(element)
    previous = element.getprevious()
    if element.text:
        if previous is not None:
            previous.tail = (previous.tail or "") + element.text
        else:
            parent.text = (parent.text or "") + element.text
    children = list(element)
    for offset, child in enumerate(children):
        parent.insert(index + offset, child)
    if element.tail:
        if children:
            children[-1].tail = (children[-1].tail or "") + element.tail
        elif previous is not None:
            previous.tail = (previous.tail or "") + element.tail
        else:
            parent.text = (parent.text or "") + element.tail
    parent.remove(element)


def clean_generated_html_tree(root):
    """Clean an lxml tree of HTML that xml2rfc generated, in place

    Removes elements that load or run other content, every event handler
    attribute, and every link or source target whose scheme is not accepted.
    An element that loses its target keeps its content. An embedded PNG, JPEG
    or GIF image is kept on an image element.
    """
    for element in list(root.iter()):
        if not isinstance(element.tag, str):
            continue  # a comment or processing instruction
        tag = _local_name(element.tag)
        if tag == "embed":
            # The parser puts what follows an embed tag inside it
            _remove_tag_keeping_content(element)
            continue
        if tag in _generated_html_removed_tags:
            _remove_element_keeping_tail(element)
            continue
        if tag in _generated_html_animation_tags and any(
            _local_name(name) == "attributename" and _local_name(value).endswith("href")
            for name, value in element.attrib.items()
        ):
            _remove_element_keeping_tail(element)
            continue
        for name, value in list(element.attrib.items()):
            attribute = _local_name(name)
            if _event_handler_attribute_re.match(name.lower()):
                del element.attrib[name]
            elif attribute.endswith("href") or attribute in _generated_html_url_attributes:
                if is_acceptable_generated_html_url(value):
                    continue
                if (
                    tag in ("img", "image")
                    and attribute in ("href", "src")
                    and _embedded_image_re.match(_normalized_url(value))
                ):
                    continue
                del element.attrib[name]


def clean_html(text: str):
    """Clean the HTML in a string"""
    return _bleach_cleaner.clean(text)


def liberal_clean_html(text: str):
    """More permissively clean the HTML in a string"""
    return _liberal_bleach_cleaner.clean(text)


@keep_lazy(str)
def remove_tags(html, tags):
    """Returns the given HTML sanitized, and with the given tags removed."""
    allowed = acceptable_tags - set(t.lower() for t in tags)
    return bleach.clean(html, tags=allowed, strip=True)


# ----------------------------------------------------------------------
# Text field cleaning

def clean_text_field(text):
    mime_type, encoding = get_mime_type(text.encode('utf8'))
    if   mime_type == 'text/html': #  or re.search(r'<\w+>', text):
        text = html2text.html2text(text)
    elif mime_type in ['text/plain', 'application/x-empty', ]:
        pass
    else:
        raise forms.ValidationError("Unexpected text field mime type: %s" % mime_type)
    return text


def unescape(text):
    """
    Returns the given text with ampersands, quotes and angle brackets decoded
    for use in URLs.

    This function undoes what django.utils.html.escape() does
    """
    return text.replace('&amp;', '&').replace('&#39;', "'").replace('&quot;', '"').replace('&gt;', '>').replace('&lt;', '<' )


