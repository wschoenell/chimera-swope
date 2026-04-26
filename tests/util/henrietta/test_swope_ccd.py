import pytest

from chimera_swope.util.henrietta.swope_ccd import SwopeCCD

pytestmark = pytest.mark.hardware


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
    assert swope_ccd.move_filter("B(LC3013)")  # Move to a valid filter position first
    wheels = swope_ccd.get_wheels()
    assert isinstance(wheels, dict)
    assert "filter" in wheels
    assert "moving" in wheels
    assert isinstance(wheels["moving"], bool)


def test_move_wheel(swope_ccd):
    """Test the move_wheel method."""
    response = swope_ccd.move_wheel("filter", "u")
    assert isinstance(response, dict)
    assert response["moving"] is False
    assert response["filter"] == "u"


def test_move_filter_wheel(swope_ccd):
    """Test the move_filter method."""
    response = swope_ccd.move_filter("g")
    print("response:", response)
    assert isinstance(response, dict)
    assert response["moving"] is False
    assert response["filter"] == "g"


def test_set_exposure_type(swope_ccd):
    """Test the set_exposure_type method."""
    assert swope_ccd.set_exposure_type("BIAS")
    assert swope_ccd.set_exposure_type("bias")
    assert swope_ccd.set_exposure_type("DARK")
    assert swope_ccd.set_exposure_type("FLAT")
    assert swope_ccd.set_exposure_type("OBJECT")
