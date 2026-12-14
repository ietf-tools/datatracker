# Copyright The IETF Trust 2026, All Rights Reserved
# -*- coding: utf-8 -*-

from lxml import etree

import debug  # pyflakes:ignore

from ietf.utils.html import (
    clean_generated_html_tree,
    is_acceptable_generated_html_url,
    url_scheme,
)
from ietf.utils.test_utils import TestCase


class GeneratedHtmlCleaningTests(TestCase):
    def clean(self, fragment):
        body = etree.HTML(f"<html><body>{fragment}</body></html>").xpath("//body")[0]
        clean_generated_html_tree(body)
        html = etree.tostring(body, encoding=str, method="html")
        return html[len("<body>"):-len("</body>")]

    def test_url_scheme(self):
        for value, scheme in (
            ("https://example.com/", "https"),
            ("HTTP://example.com/", "http"),
            ("mailto:someone@example.com", "mailto"),
            ("tel:+1-555-0100", "tel"),
            (" \t\nurn:ietf:rfc:1", "urn"),
            ("u\nr\tn:ietf:rfc:1", "urn"),
            ("\x01Other:thing", "other"),
            ("#section-1", None),
            ("section-1.html", None),
            ("/doc/draft-example/", None),
            ("//example.com/path", None),
            ("path/with:colon", None),
            ("", None),
        ):
            with self.subTest(value=value):
                self.assertEqual(url_scheme(value), scheme)

    def test_is_acceptable_url(self):
        for value in (
            "https://example.com/",
            "http://example.com/",
            "mailto:someone@example.com",
            "ftp://example.com/file",
            "xmpp:room@example.com",
            "tel:+1-555-0100",
            "#section-1",
            "rfc9999.html",
            "",
        ):
            with self.subTest(value=value):
                self.assertTrue(is_acceptable_generated_html_url(value))
        for value in (
            "urn:ietf:rfc:1",
            "sip:someone@example.com",
            "data:text/html,x",
            "data:image/png;base64,AAAA",
            "other:thing",
            " Other:thing",
            "httpss://example.com/",
        ):
            with self.subTest(value=value):
                self.assertFalse(is_acceptable_generated_html_url(value))

    def test_link_targets(self):
        self.assertEqual(
            self.clean('<p><a href="https://example.com/" class="eref">text</a> after</p>'),
            '<p><a href="https://example.com/" class="eref">text</a> after</p>',
        )
        self.assertEqual(
            self.clean('<p><a href="#section-1" class="xref">Section 1</a></p>'),
            '<p><a href="#section-1" class="xref">Section 1</a></p>',
        )
        self.assertEqual(
            self.clean('<a href="tel:+1-555-0100" class="tel">+1-555-0100</a>'),
            '<a href="tel:+1-555-0100" class="tel">+1-555-0100</a>',
        )
        # the link text stays when the target is removed
        for target in ("urn:ietf:rfc:1", " Other:thing", "o\nther:thing", "data:text/html,x"):
            with self.subTest(target=target):
                self.assertEqual(
                    self.clean(f'<p><a href="{target}" class="eref">text</a> after</p>'),
                    '<p><a class="eref">text</a> after</p>',
                )
        self.assertEqual(
            self.clean('<svg><a xlink:href="other:thing"><text>label</text></a></svg>'),
            "<svg><a><text>label</text></a></svg>",
        )
        self.assertEqual(
            self.clean('<svg><a xlink:href="https://example.com/"><text>label</text></a></svg>'),
            '<svg><a xlink:href="https://example.com/"><text>label</text></a></svg>',
        )
        self.assertEqual(self.clean('<img src="other:thing" alt="x">'), '<img alt="x">')

    def test_embedded_images(self):
        for media_type in ("png", "jpeg", "gif"):
            with self.subTest(media_type=media_type):
                svg = f'<svg><image xlink:href="data:image/{media_type};base64,AAAA"></image></svg>'
                self.assertEqual(self.clean(svg), svg)
                img = f'<img src="data:image/{media_type};base64,AAAA">'
                self.assertEqual(self.clean(img), img)
        # other embedded content, and an embedded image as a link target, are removed
        self.assertEqual(
            self.clean('<svg><image xlink:href="data:image/svg+xml;base64,AAAA"></image></svg>'),
            "<svg><image></image></svg>",
        )
        self.assertEqual(
            self.clean('<a href="data:image/png;base64,AAAA">text</a>'), "<a>text</a>"
        )

    def test_event_handler_attributes(self):
        self.assertEqual(
            self.clean('<a href="#" onclick="scroll(0,0)" class="toplink">top</a>'),
            '<a href="#" class="toplink">top</a>',
        )
        self.assertEqual(
            self.clean('<p ONMOUSEOVER="x()" id="p1">text</p>'), '<p id="p1">text</p>'
        )
        # an attribute that only starts with the same two letters is kept
        self.assertEqual(
            self.clean('<svg><path only_selected="false"></path></svg>'),
            '<svg><path only_selected="false"></path></svg>',
        )

    def test_removed_elements(self):
        for element in (
            "<script>var x;</script>",
            '<iframe src="https://example.com/"></iframe>',
            '<object data="https://example.com/"></object>',
            '<embed src="https://example.com/">',
            '<form action="https://example.com/"><input name="a"></form>',
            '<base href="https://example.com/">',
            '<meta http-equiv="refresh" content="0">',
            '<link rel="stylesheet" href="https://example.com/x.css">',
        ):
            with self.subTest(element=element):
                self.assertEqual(
                    self.clean(f"<div>before {element} after<p>kept</p></div>"),
                    "<div>before  after<p>kept</p></div>",
                )
        self.assertEqual(
            self.clean(
                '<svg><a xlink:href="#x"><set attributeName="xlink:href" to="other:thing"></set>'
                '<animate attributeName="href" to="other:thing"></animate>'
                '<animate attributeName="opacity" to="1"></animate></a></svg>'
            ),
            '<svg><a xlink:href="#x"><animate attributename="opacity" to="1"></animate></a></svg>',
        )
