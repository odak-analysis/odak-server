from io import StringIO

import pytest
from django.contrib.auth import authenticate, get_user_model
from django.core.management import CommandError, call_command

from stores.management.commands import setup_demo
from stores.models import Aisle, Store, StoreMembership

pytestmark = pytest.mark.django_db

MEMBER_PASSWORD = "mock-store-member-pass"
OUTSIDER_PASSWORD = "mock-store-outsider-pass"


@pytest.fixture
def passwords(monkeypatch):
    monkeypatch.setenv("ODAK_DEMO_MEMBER_PASSWORD", MEMBER_PASSWORD)
    monkeypatch.setenv("ODAK_DEMO_OUTSIDER_PASSWORD", OUTSIDER_PASSWORD)


@pytest.fixture
def no_passwords(monkeypatch):
    monkeypatch.delenv("ODAK_DEMO_MEMBER_PASSWORD", raising=False)
    monkeypatch.delenv("ODAK_DEMO_OUTSIDER_PASSWORD", raising=False)


def run(*args):
    out = StringIO()
    call_command("setup_demo", *args, stdout=out)
    return out.getvalue()


def printed_token(output):
    """The line after the announcement is the token; None when it was kept."""
    lines = output.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("Edge token of") and "shown only now" in line:
            return lines[i + 1]
    return None


def demo_store():
    return Store.objects.get(code="mockstore-s5")


def test_first_run_creates_the_demo_setup(passwords):
    output = run()

    store = demo_store()
    assert store.time_zone == "Europe/Istanbul"
    assert store.name == "Mock store (Sprint 5 recording)"
    assert list(store.aisles.values_list("code", "name")) == [("aisle-1", "Table aisle")]
    manager = authenticate(username="demo-manager", password=MEMBER_PASSWORD)
    outsider = authenticate(username="demo-outsider", password=OUTSIDER_PASSWORD)
    assert manager is not None and outsider is not None
    assert not (manager.is_staff or manager.is_superuser or outsider.is_staff or outsider.is_superuser)
    assert StoreMembership.objects.filter(user=manager, store=store).exists()
    assert not StoreMembership.objects.filter(user=outsider).exists()
    assert store.check_edge_token(printed_token(output))


def test_output_contains_no_password(passwords):
    output = run()
    assert MEMBER_PASSWORD not in output
    assert OUTSIDER_PASSWORD not in output


def test_second_run_creates_no_duplicates_and_keeps_token_and_passwords(passwords, monkeypatch):
    token = printed_token(run())
    monkeypatch.setenv("ODAK_DEMO_MEMBER_PASSWORD", "a-different-password-1")

    output = run()

    assert Store.objects.filter(code="mockstore-s5").count() == 1
    assert Aisle.objects.filter(store=demo_store()).count() == 1
    assert get_user_model().objects.filter(username__startswith="demo-").count() == 2
    assert StoreMembership.objects.count() == 1
    assert printed_token(output) is None
    assert "kept" in output
    assert token not in output
    assert demo_store().check_edge_token(token)
    assert authenticate(username="demo-manager", password=MEMBER_PASSWORD) is not None


def test_new_token_replaces_the_old_one(passwords):
    old = printed_token(run())

    new = printed_token(run("--new-token"))

    assert new and new != old
    assert demo_store().check_edge_token(new)
    assert not demo_store().check_edge_token(old)


def test_store_without_token_gets_one(passwords):
    Store.objects.create(code="mockstore-s5", name="Mock store (Sprint 5 recording)")

    token = printed_token(run())

    assert demo_store().check_edge_token(token)


def test_existing_store_and_aisle_values_are_corrected(passwords):
    store = Store.objects.create(code="mockstore-s5", name="Old name", time_zone="Europe/London")
    Aisle.objects.create(store=store, code="aisle-1", name="Old aisle")

    output = run()

    store.refresh_from_db()
    assert (store.name, store.time_zone) == ("Mock store (Sprint 5 recording)", "Europe/Istanbul")
    assert store.aisles.get().name == "Table aisle"
    assert "Store mockstore-s5: updated name, time_zone" in output


def test_missing_password_without_input_writes_nothing(no_passwords):
    with pytest.raises(CommandError, match="ODAK_DEMO_MEMBER_PASSWORD"):
        run("--no-input")

    assert not Store.objects.exists()
    assert not get_user_model().objects.exists()


def test_missing_password_without_terminal_does_not_prompt(no_passwords, monkeypatch):
    monkeypatch.setattr(setup_demo, "can_prompt", lambda: False)
    monkeypatch.setattr(setup_demo.getpass, "getpass", pytest.fail)

    with pytest.raises(CommandError, match="no terminal to ask"):
        run()


def test_passwords_are_prompted_when_not_set(no_passwords, monkeypatch):
    answers = iter([MEMBER_PASSWORD, MEMBER_PASSWORD, OUTSIDER_PASSWORD, OUTSIDER_PASSWORD])
    monkeypatch.setattr(setup_demo, "can_prompt", lambda: True)
    monkeypatch.setattr(setup_demo.getpass, "getpass", lambda prompt: next(answers))

    run()

    assert authenticate(username="demo-manager", password=MEMBER_PASSWORD) is not None
    assert authenticate(username="demo-outsider", password=OUTSIDER_PASSWORD) is not None


def test_mismatched_prompted_passwords_write_nothing(no_passwords, monkeypatch):
    answers = iter([MEMBER_PASSWORD, "something-else"])
    monkeypatch.setattr(setup_demo, "can_prompt", lambda: True)
    monkeypatch.setattr(setup_demo.getpass, "getpass", lambda prompt: next(answers))

    with pytest.raises(CommandError, match="do not match"):
        run()

    assert not Store.objects.exists()


def test_empty_variable_counts_as_not_set(passwords, monkeypatch):
    # .env.example leaves the variables empty.
    monkeypatch.setenv("ODAK_DEMO_OUTSIDER_PASSWORD", "")
    answers = iter([OUTSIDER_PASSWORD, OUTSIDER_PASSWORD])
    monkeypatch.setattr(setup_demo, "can_prompt", lambda: True)
    monkeypatch.setattr(setup_demo.getpass, "getpass", lambda prompt: next(answers))

    run()

    assert authenticate(username="demo-outsider", password=OUTSIDER_PASSWORD) is not None


@pytest.mark.parametrize("weak", ["   ", " " * 10, "12345678", "short", "demo-outsider1"])
def test_empty_or_weak_password_writes_nothing(passwords, monkeypatch, weak):
    monkeypatch.setenv("ODAK_DEMO_OUTSIDER_PASSWORD", weak)

    with pytest.raises(CommandError, match="demo-outsider"):
        run()

    assert not Store.objects.exists()
    assert not get_user_model().objects.exists()


def test_late_failure_writes_nothing_and_reports_nothing(passwords, monkeypatch):
    def fail(store):
        raise RuntimeError("disk full")

    monkeypatch.setattr(Store, "generate_edge_token", fail)
    out = StringIO()

    with pytest.raises(RuntimeError):
        call_command("setup_demo", stdout=out)

    assert not Store.objects.exists()
    assert not get_user_model().objects.exists()
    assert out.getvalue() == ""


def test_existing_account_needs_no_password(passwords, monkeypatch):
    run()
    monkeypatch.delenv("ODAK_DEMO_MEMBER_PASSWORD")
    monkeypatch.delenv("ODAK_DEMO_OUTSIDER_PASSWORD")

    assert "password kept" in run("--no-input")


def test_existing_manager_is_linked(passwords):
    get_user_model().objects.create_user("demo-manager", password=MEMBER_PASSWORD)

    run()

    assert StoreMembership.objects.filter(user__username="demo-manager", store=demo_store()).exists()


def test_linked_outsider_is_warned_about_but_not_unlinked(passwords):
    store = Store.objects.create(code="mockstore-s5", name="Mock store (Sprint 5 recording)")
    outsider = get_user_model().objects.create_user("demo-outsider", password=OUTSIDER_PASSWORD)
    StoreMembership.objects.create(user=outsider, store=store)

    output = run()

    assert "Warning: demo-outsider is linked to mockstore-s5" in output
    assert StoreMembership.objects.filter(user=outsider, store=store).exists()


def test_inactive_account_is_warned_about(passwords):
    get_user_model().objects.create_user("demo-manager", password=MEMBER_PASSWORD, is_active=False)

    assert "Warning: demo-manager cannot sign in" in run()


def test_account_without_password_is_warned_about(passwords):
    get_user_model().objects.create_user("demo-outsider")

    assert "Warning: demo-outsider cannot sign in" in run()


def test_working_accounts_get_no_sign_in_warning(passwords):
    run()

    assert "cannot sign in" not in run()


def test_staff_account_is_warned_about(passwords):
    get_user_model().objects.create_user("demo-manager", password=MEMBER_PASSWORD, is_staff=True)

    assert "Warning: demo-manager is a staff or superuser account" in run()
