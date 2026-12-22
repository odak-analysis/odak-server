"""Set up the demo store, its aisle, two accounts and an edge token (ODK-71).

The command can be run again at any time: it never creates duplicates, never
deletes anything and keeps the existing edge token and account passwords, so
a second run cannot break an edge or a sign-in that already works. Passwords
come from environment variables or a hidden prompt; the edge token is printed
once and never stored in plain text (only its hash is saved).
"""

import getpass
import os
import sys

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from stores.models import Aisle, Store, StoreMembership

STORE = {"code": "mockstore-s5", "name": "Mock store (Sprint 5 recording)", "time_zone": "Europe/Istanbul"}
AISLE = {"code": "aisle-1", "name": "Table aisle"}
# (username, environment variable with its password, linked to the demo store)
ACCOUNTS = [
    ("demo-manager", "ODAK_DEMO_MEMBER_PASSWORD", True),
    ("demo-outsider", "ODAK_DEMO_OUTSIDER_PASSWORD", False),
]


def can_prompt():
    return sys.stdin.isatty()


class Command(BaseCommand):
    help = "Create or update the demo store mockstore-s5, its aisle, two accounts and an edge token."

    def add_arguments(self, parser):
        parser.add_argument(
            "--new-token",
            action="store_true",
            help="replace the store's edge token; the old token stops working",
        )
        parser.add_argument(
            "--no-input",
            action="store_false",
            dest="interactive",
            help="never prompt; fail if a password environment variable is missing",
        )

    def handle(self, *args, new_token, interactive, **options):
        User = get_user_model()
        # Every password is collected and checked before anything is written.
        passwords = {
            username: self._password(User, username, variable, interactive)
            for username, variable, _ in ACCOUNTS
            if not User.objects.filter(username=username).exists()
        }

        # Nothing is reported before the writes are committed, so a failure
        # never prints a "created" line for something that was rolled back.
        self._messages = []
        with transaction.atomic():
            store = self._store()
            self._aisle(store)
            for username, _, linked in ACCOUNTS:
                self._account(User, store, username, passwords.get(username), linked)
            token = None
            if new_token or not store.has_edge_token:
                token = store.generate_edge_token()

        for message in self._messages:
            self.stdout.write(message)
        if token is None:
            self.stdout.write(
                f"Edge token of {store.code}: kept (the existing token still works). "
                "Run again with --new-token to replace it."
            )
        else:
            self.stdout.write(
                f"Edge token of {store.code} (shown only now, copy it into ODAK_EDGE_TOKEN on the edge):"
            )
            self.stdout.write(token)

    def _password(self, User, username, variable, interactive):
        # An empty variable, as left by .env.example, counts as not set.
        password = os.environ.get(variable) or None
        if password is None:
            if not interactive:
                raise CommandError(f"Set {variable} to create the account {username} (--no-input).")
            if not can_prompt():
                raise CommandError(
                    f"Set {variable} to create the account {username}; "
                    "there is no terminal to ask for the password."
                )
            password = getpass.getpass(f"Password for {username}: ")
            if password != getpass.getpass(f"Password for {username} (again): "):
                raise CommandError(f"The two passwords for {username} do not match.")
        if not password.strip():
            raise CommandError(f"The password for {username} is empty.")
        try:
            validate_password(password, User(username=username))
        except ValidationError as error:
            raise CommandError(f"Password for {username}: {' '.join(error.messages)}") from error
        return password

    def _store(self):
        store, created = Store.objects.get_or_create(
            code=STORE["code"], defaults={"name": STORE["name"], "time_zone": STORE["time_zone"]}
        )
        changed = [field for field in ("name", "time_zone") if getattr(store, field) != STORE[field]]
        for field in changed:
            setattr(store, field, STORE[field])
        if changed:
            store.full_clean()
            store.save(update_fields=changed)
        self._report(f"Store {store.code}", created, changed)
        return store

    def _aisle(self, store):
        aisle, created = Aisle.objects.get_or_create(
            store=store, code=AISLE["code"], defaults={"name": AISLE["name"]}
        )
        changed = ["name"] if aisle.name != AISLE["name"] else []
        if changed:
            aisle.name = AISLE["name"]
            aisle.save(update_fields=changed)
        self._report(f"Aisle {store.code}/{aisle.code}", created, changed)

    def _account(self, User, store, username, password, linked):
        user, created = User.objects.get_or_create(username=username)
        if created:
            user.set_password(password)
            user.save(update_fields=["password"])
            self._say(f"Account {username}: created")
        else:
            self._say(f"Account {username}: exists, password kept")
        if user.is_staff or user.is_superuser:
            self._say(self.style.WARNING(
                f"Warning: {username} is a staff or superuser account; the demo expects a plain account."
            ))
        if not user.is_active or not user.has_usable_password():
            self._say(self.style.WARNING(
                f"Warning: {username} cannot sign in (inactive or without a password). "
                "Fix it in the admin; this command keeps existing accounts as they are."
            ))
        is_member = StoreMembership.objects.filter(user=user, store=store).exists()
        if linked and not is_member:
            StoreMembership.objects.create(user=user, store=store)
            self._say(f"Account {username}: linked to {store.code}")
        elif not linked and is_member:
            # Nothing is deleted; the team removes the link in the admin if it is wrong.
            self._say(self.style.WARNING(
                f"Warning: {username} is linked to {store.code}, so the access check will not show a refusal. "
                "Remove the link in the admin."
            ))

    def _report(self, label, created, changed):
        if created:
            self._say(f"{label}: created")
        elif changed:
            self._say(f"{label}: updated {', '.join(changed)}")
        else:
            self._say(f"{label}: unchanged")

    def _say(self, message):
        # Printed only after the transaction has been committed (see handle).
        self._messages.append(message)
