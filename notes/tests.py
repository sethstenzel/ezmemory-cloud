from django.test import TestCase

from .render import render_card_text, render_node_text


class RenderTests(TestCase):
    def test_tags_are_linkified(self):
        html = render_card_text("remember this #biology")
        self.assertIn('href="/tags/biology/"', html)

    def test_escaped_apostrophe_is_not_a_tag(self):
        # escape() produces &#x27; — the entity must not be linkified as #x27.
        html = render_card_text("the cell's energy currency")
        self.assertNotIn('class="tag"', html)
        self.assertIn("&#x27;", html)

    def test_node_text_apostrophe_is_not_a_tag(self):
        html = render_node_text("What is the cell's engine? :: mitochondria #bio")
        self.assertNotIn('href="/tags/x27/"', html)
        self.assertIn('href="/tags/bio/"', html)
