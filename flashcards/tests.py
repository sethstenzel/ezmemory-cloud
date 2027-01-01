from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from notes.models import Document, Node

from .models import Card
from .sync import sync_node_cards


class CardEditTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("student", password="Str0ngPass!xyz")
        self.client.force_login(self.user)
        self.doc = Document.objects.create(user=self.user, title="Biology")
        self.node = Node.objects.create(document=self.doc, parent=None, position=0, text="What is ATP? :: Energy currency")
        sync_node_cards(self.node)
        self.card = Card.objects.get(node=self.node)

    def test_edit_form_shows_source_text(self):
        response = self.client.get(reverse("card_edit", args=[self.card.pk]))
        self.assertContains(response, "What is ATP? :: Energy currency")

    def test_saving_updates_question_and_answer(self):
        response = self.client.post(
            reverse("card_edit", args=[self.card.pk]),
            {"text": "What is ATP? :: The cell's main energy currency"},
        )
        self.assertEqual(response.status_code, 200)
        self.card.refresh_from_db()
        self.assertEqual(self.card.back, "The cell's main energy currency")
        self.node.refresh_from_db()
        self.assertEqual(self.node.text, "What is ATP? :: The cell's main energy currency")

    def test_edit_preserves_scheduling_state(self):
        self.card.apply_rating(Card.RATING_GOOD)
        self.card.refresh_from_db()
        repetitions_before = self.card.repetitions
        self.client.post(
            reverse("card_edit", args=[self.card.pk]),
            {"text": "What is ATP? :: Adenosine triphosphate"},
        )
        self.card.refresh_from_db()
        self.assertEqual(self.card.repetitions, repetitions_before)

    def test_removing_card_syntax_deletes_card_and_shows_next(self):
        response = self.client.post(
            reverse("card_edit", args=[self.card.pk]),
            {"text": "Just a plain note now"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Card.objects.filter(pk=self.card.pk).exists())

    def test_cannot_edit_another_users_card(self):
        other = User.objects.create_user("other", password="Str0ngPass!xyz")
        self.client.force_login(other)
        response = self.client.get(reverse("card_edit", args=[self.card.pk]))
        self.assertEqual(response.status_code, 404)
