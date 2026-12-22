import pytest

from common.converters import UUIDLikeConverter
from common.renderers import CsvRenderer

USUAL_FORM = "12345678-90ab-cdef-1234-567890abcdef"


def test_text_comes_back_unchanged():
    assert CsvRenderer().render("hello") == "hello"


def test_none_returns_empty_string():
    assert CsvRenderer().render(None) == ""


def test_dict_comes_back_as_json():
    assert CsvRenderer().render({"error": "bad date"}) == '{"error": "bad date"}'


@pytest.mark.parametrize(
    "value",
    [
        USUAL_FORM,
        "12345678-90AB-CDEF-1234-567890ABCDEF",
        "1234567890abcdef1234567890abcdef",
        "{12345678-90ab-cdef-1234-567890abcdef}",
        "urn:uuid:12345678-90ab-cdef-1234-567890abcdef",
    ],
)
def test_every_id_form_gives_the_usual_form(value):
    assert UUIDLikeConverter().to_python(value) == USUAL_FORM


@pytest.mark.parametrize("value", ["undefined", "", USUAL_FORM[:-1]])
def test_unusable_id_raises_value_error(value):
    with pytest.raises(ValueError):
        UUIDLikeConverter().to_python(value)
