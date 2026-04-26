import pytest

from chimera_swope.util.henrietta.henrietta import Henrietta

pytestmark = pytest.mark.hardware


@pytest.fixture
def henrietta():
    """Fixture to create a Henrietta instance."""
    h = Henrietta()
    h.open()
    yield h
    h.close()


def test_get_wheels(henrietta):
    """Test the get_wheels method."""
    wheels = henrietta.get_wheels()
    assert isinstance(wheels, dict)
    assert "grism" in wheels
    assert "diffuser" in wheels
    assert "filter" in wheels
    assert "moving" in wheels
    assert isinstance(wheels["moving"], bool)


def test_move_wheel(henrietta):
    """Test the move_wheel method."""
    response = henrietta.move_wheel("filter", 2)
    print(response)
    assert isinstance(response, dict)
    assert response["moving"] is False
    # assert response["grism"] == 2
