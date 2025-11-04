import pytest

from henrietta.swope_ccd import SwopeCCD


@pytest.fixture
def swope_ccd():
    """Fixture to create a SwopeCCD instance."""
    ccd = SwopeCCD()
    ccd.open()
    yield ccd
    ccd.close()


@pytest.mark.xfail(reason="SwopeCCD may be in a valid state for this test.")
def test_get_wheels_invalid(swope_ccd):
    """Test the get_wheels method when on invalid configuration."""
    with pytest.raises(RuntimeError):
        swope_ccd.get_wheels()


def test_get_wheels(swope_ccd):
    """Test the get_wheels method."""
    assert swope_ccd.move_filter("Filter15")  # Move to a valid filter position first
    wheels = swope_ccd.get_wheels()
    assert isinstance(wheels, dict)
    assert "filter" in wheels
    assert "moving" in wheels
    assert isinstance(wheels["moving"], bool)


def test_move_wheel(swope_ccd):
    """Test the move_wheel method."""
    response = swope_ccd.move_wheel("filter", "Filter11")
    assert isinstance(response, dict)
    assert response["moving"] is False
    assert response["filter"] == "Filter11"


def test_move_filter_wheel(swope_ccd):
    """Test the move_filter method."""
    response = swope_ccd.move_filter("Filter12")
    print("response:", response)
    assert isinstance(response, dict)
    assert response["moving"] is False
    assert response["filter"] == "Filter12"
