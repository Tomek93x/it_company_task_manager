import pytest
from django.core.exceptions import ValidationError

from catalog.forms import WorkerForm
from catalog.validators import MixedCharactersValidator


@pytest.mark.parametrize(
    ("password", "message"),
    [
        ("lowercase1", "uppercase"),
        ("UPPERCASE1", "lowercase"),
        ("NoDigitsHere", "digit"),
    ],
)
def test_mixed_characters_validator_rejects(password, message):
    with pytest.raises(ValidationError, match=message):
        MixedCharactersValidator().validate(password)


def test_mixed_characters_validator_accepts():
    MixedCharactersValidator().validate("Correct8Horse")


@pytest.mark.django_db
def test_worker_form_hashes_the_password():
    form = WorkerForm(
        data={
            "username": "anna",
            "first_name": "Anna",
            "last_name": "Nowak",
            "email": "anna@example.com",
            "password": "Tr0ub4dor&3x",
        }
    )

    assert form.is_valid(), form.errors
    worker = form.save()
    assert worker.check_password("Tr0ub4dor&3x")
    assert worker.password != "Tr0ub4dor&3x"


@pytest.mark.django_db
@pytest.mark.parametrize("password", ["short1A", "password", "anna.nowak1A", "lowercase12"])
def test_worker_form_rejects_weak_passwords(password):
    form = WorkerForm(
        data={
            "username": "anna.nowak",
            "first_name": "Anna",
            "last_name": "Nowak",
            "email": "anna@example.com",
            "password": password,
        }
    )

    assert not form.is_valid()
    assert "password" in form.errors
