from datetime import UTC, datetime

import pytest

from chimera_swope.instruments.swopeweatherstation import SwopeWeatherStation


@pytest.fixture
def weather_station():
    """Create a SwopeWeatherStation instance for testing."""
    station = SwopeWeatherStation()
    return station


@pytest.fixture
def valid_weather_data():
    """Sample valid weather data structure based on real API response."""
    return {
        "results": [
            {
                "ts": "2025-11-18T19:00:23",
                "temperature": 62.2,
                "air_pressure": 22.93,
                "wind_dir_avg": 230.0,
                "wind_dir_max": 242.0,
                "wind_dir_min": 226.0,
                "rain_intensity": 0.0,
                "wind_speed_avg": 13.3,
                "wind_speed_max": 14.3,
                "wind_speed_min": 11.9,
                "relative_humidity": 38.9,
            },
            {
                "ts": "2025-11-18T19:01:29",
                "temperature": 61.7,
                "air_pressure": 22.93,
                "wind_dir_avg": 232.0,
                "wind_dir_max": 264.0,
                "wind_dir_min": 202.0,
                "rain_intensity": 0.0,
                "wind_speed_avg": 8.9,
                "wind_speed_max": 14.2,
                "wind_speed_min": 4.8,
                "relative_humidity": 39.6,
            },
        ]
    }


def test_initialization(weather_station):
    """Test proper initialization of SwopeWeatherStation."""
    assert weather_station["update_interval"] == 10.0
    # Check that Hz is set to update every 5 minutes (300 seconds)
    assert weather_station.get_hz() == 1.0 / 300.0


def test_validate_weather_data_valid(weather_station, valid_weather_data):
    """Test validation with valid weather data."""
    result = weather_station._validate_weather_data(valid_weather_data)
    assert result is True


def test_validate_weather_data_invalid_structure(weather_station):
    """Test validation with invalid data structures."""
    # Test non-dict data
    assert weather_station._validate_weather_data("invalid") is False

    # Test missing 'results' field
    assert weather_station._validate_weather_data({}) is False

    # Test empty results
    assert weather_station._validate_weather_data({"results": []}) is False

    # Test missing required fields
    invalid_data = {
        "results": [{"ts": "2025-11-18T19:00:23"}]  # Missing other required fields
    }
    assert weather_station._validate_weather_data(invalid_data) is False


def test_validate_weather_data_invalid_timestamp(weather_station, valid_weather_data):
    """Test validation with invalid timestamp formats."""
    invalid_data = valid_weather_data.copy()
    invalid_data["results"][-1]["ts"] = "invalid-timestamp"
    assert weather_station._validate_weather_data(invalid_data) is False


def test_temperature_conversion_with_known_value():
    """Test temperature conversion from Fahrenheit to Celsius with a known value."""
    weather_station = SwopeWeatherStation()
    # Directly set status without triggering API call
    weather_station._status = {
        "results": [
            {
                "ts": "2025-11-18T19:01:29",
                "temperature": 61.7,
                "air_pressure": 22.93,
                "wind_dir_avg": 232.0,
                "rain_intensity": 0.0,
                "wind_speed_avg": 8.9,
                "relative_humidity": 39.6,
            }
        ]
    }
    # Force update time to prevent cache expiry
    import time

    weather_station._last_update = time.time()

    temp_c = weather_station.temperature()
    # 61.7°F = 16.5°C (approximately)
    expected_temp = (61.7 - 32) * 5.0 / 9.0
    assert abs(temp_c - expected_temp) < 0.01


def test_pressure_conversion_with_known_value():
    """Test pressure conversion from inHg to Pascals with a known value."""
    weather_station = SwopeWeatherStation()
    weather_station._status = {
        "results": [
            {
                "ts": "2025-11-18T19:01:29",
                "temperature": 61.7,
                "air_pressure": 22.93,
                "wind_dir_avg": 232.0,
                "rain_intensity": 0.0,
                "wind_speed_avg": 8.9,
                "relative_humidity": 39.6,
            }
        ]
    }
    import time

    weather_station._last_update = time.time()

    pressure_pa = weather_station.pressure()
    # 22.93 inHg = 77,690.5 Pa (approximately)
    expected_pressure = 22.93 * 3386.389
    assert abs(pressure_pa - expected_pressure) < 1


def test_wind_speed_conversion_with_known_value():
    """Test wind speed conversion from mph to m/s with a known value."""
    weather_station = SwopeWeatherStation()
    weather_station._status = {
        "results": [
            {
                "ts": "2025-11-18T19:01:29",
                "temperature": 61.7,
                "air_pressure": 22.93,
                "wind_dir_avg": 232.0,
                "rain_intensity": 0.0,
                "wind_speed_avg": 8.9,
                "relative_humidity": 39.6,
            }
        ]
    }
    import time

    weather_station._last_update = time.time()

    wind_speed_ms = weather_station.wind_speed()
    # 8.9 mph = 3.98 m/s (approximately)
    expected_speed = 8.9 * 0.44704
    assert abs(wind_speed_ms - expected_speed) < 0.01


def test_dew_point_calculation_with_known_value():
    """Test dew point calculation using Magnus formula with known values."""
    weather_station = SwopeWeatherStation()
    weather_station._status = {
        "results": [
            {
                "ts": "2025-11-18T19:01:29",
                "temperature": 61.7,
                "air_pressure": 22.93,
                "wind_dir_avg": 232.0,
                "rain_intensity": 0.0,
                "wind_speed_avg": 8.9,
                "relative_humidity": 39.6,
            }
        ]
    }
    import time

    weather_station._last_update = time.time()

    dew_point = weather_station.dew_point()

    # Verify it's a reasonable dew point value (should be less than temperature)
    temp_c = weather_station.temperature()
    assert dew_point < temp_c
    assert -50 < dew_point < 50  # Reasonable bounds


def test_is_raining_with_zero_rain():
    """Test is_raining returns False when rain rate is 0."""
    weather_station = SwopeWeatherStation()
    weather_station._status = {
        "results": [
            {
                "ts": "2025-11-18T19:01:29",
                "temperature": 61.7,
                "air_pressure": 22.93,
                "wind_dir_avg": 232.0,
                "rain_intensity": 0.0,
                "wind_speed_avg": 8.9,
                "relative_humidity": 39.6,
            }
        ]
    }
    import time

    weather_station._last_update = time.time()

    assert weather_station.is_raining() is False


def test_is_raining_with_nonzero_rain():
    """Test is_raining returns True when rain rate > 0."""
    weather_station = SwopeWeatherStation()
    weather_station._status = {
        "results": [
            {
                "ts": "2025-11-18T19:01:29",
                "temperature": 61.7,
                "air_pressure": 22.93,
                "wind_dir_avg": 232.0,
                "rain_intensity": 5.2,
                "wind_speed_avg": 8.9,
                "relative_humidity": 39.6,
            }
        ]
    }
    import time

    weather_station._last_update = time.time()

    assert weather_station.is_raining() is True


def test_live_api_integration():
    """
    Integration test with live API.
    Tests actual data fetching and processing from the real weather API.
    """
    # Test actual API call
    weather_station = SwopeWeatherStation()

    status = weather_station.get_status()

    # Should have received data
    assert status is not None
    assert "results" in status
    assert isinstance(status["results"], list)
    assert len(status["results"]) > 0

    latest = status["results"][-1]

    # Verify expected fields exist
    required_fields = [
        "ts",
        "temperature",
        "air_pressure",
        "wind_speed_avg",
        "wind_dir_avg",
        "relative_humidity",
        "rain_intensity",
    ]
    for field in required_fields:
        assert field in latest

    # Test all methods work with live data
    temp = weather_station.temperature()
    assert isinstance(temp, float)
    # Reasonable temperature range in Celsius
    assert -50 < temp < 50

    pressure = weather_station.pressure()
    assert isinstance(pressure, float)
    assert pressure > 0
    # Reasonable pressure range in Pascals (around 70000-80000 at this altitude)
    assert 50000 < pressure < 100000

    humidity = weather_station.humidity()
    assert isinstance(humidity, float)
    assert 0 <= humidity <= 100

    wind_speed = weather_station.wind_speed()
    assert isinstance(wind_speed, float)
    assert wind_speed >= 0

    wind_dir = weather_station.wind_direction()
    assert isinstance(wind_dir, float)
    assert 0 <= wind_dir < 360

    rain_rate = weather_station.rain_rate()
    assert isinstance(rain_rate, float)
    assert rain_rate >= 0

    last_time = weather_station.get_last_measurement_time()
    assert isinstance(last_time, str)

    # Verify timestamp is parseable and recent (within last hour)
    timestamp = datetime.fromisoformat(last_time)
    now = datetime.now(UTC)
    # Make timestamp timezone-aware if it isn't already
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=UTC)
    time_diff = (now - timestamp).total_seconds()
    assert abs(time_diff) < 3600  # Within 1 hour


# ============================================================================
# Seeing Tests
# ============================================================================


@pytest.fixture
def valid_seeing_data():
    """Sample valid seeing data structure based on real API response."""
    return {
        "results": [
            {
                "ts": "2025-11-18T23:46:16",
                "counts": 1903.8,
                "seeing": 0.593,
                "azimuth": 161.0017,
                "elevation": 61.5411,
            },
            {
                "ts": "2025-11-18T23:47:32",
                "counts": 8480.5,
                "seeing": 2.414,
                "azimuth": 131.7028,
                "elevation": 67.4175,
            },
        ]
    }


def test_validate_seeing_data_valid(weather_station, valid_seeing_data):
    """Test validation with valid seeing data."""
    result = weather_station._validate_seeing_data(valid_seeing_data)
    assert result is True


def test_validate_seeing_data_invalid_structure(weather_station):
    """Test validation with invalid seeing data structures."""
    # Test non-dict data
    assert weather_station._validate_seeing_data("invalid") is False

    # Test missing 'results' field
    assert weather_station._validate_seeing_data({}) is False

    # Test empty results
    assert weather_station._validate_seeing_data({"results": []}) is False

    # Test missing required fields
    invalid_data = {
        "results": [{"ts": "2025-11-18T23:46:16"}]  # Missing other required fields
    }
    assert weather_station._validate_seeing_data(invalid_data) is False


def test_validate_seeing_data_invalid_timestamp(weather_station, valid_seeing_data):
    """Test validation with invalid timestamp formats in seeing data."""
    invalid_data = valid_seeing_data.copy()
    invalid_data["results"][-1]["ts"] = "invalid-timestamp"
    assert weather_station._validate_seeing_data(invalid_data) is False


def test_seeing_with_known_value():
    """Test seeing measurement returns the correct value."""
    weather_station = SwopeWeatherStation()
    weather_station._seeing_status = {
        "results": [
            {
                "ts": "2025-11-18T23:47:32",
                "counts": 8480.5,
                "seeing": 2.414,
                "azimuth": 131.7028,
                "elevation": 67.4175,
            }
        ]
    }
    import time

    weather_station._seeing_last_update = time.time()

    seeing = weather_station.seeing()
    assert abs(seeing - 2.414) < 0.001


def test_flux_with_known_value():
    """Test flux/counts returns the correct value."""
    weather_station = SwopeWeatherStation()
    weather_station._seeing_status = {
        "results": [
            {
                "ts": "2025-11-18T23:47:32",
                "counts": 8480.5,
                "seeing": 2.414,
                "azimuth": 131.7028,
                "elevation": 67.4175,
            }
        ]
    }
    import time

    weather_station._seeing_last_update = time.time()

    flux = weather_station.flux()
    assert abs(flux - 8480.5) < 0.1


def test_airmass_calculation():
    """Test airmass calculation from elevation."""
    weather_station = SwopeWeatherStation()
    weather_station._seeing_status = {
        "results": [
            {
                "ts": "2025-11-18T23:47:32",
                "counts": 8480.5,
                "seeing": 2.414,
                "azimuth": 131.7028,
                "elevation": 67.4175,
            }
        ]
    }
    import time

    weather_station._seeing_last_update = time.time()

    airmass = weather_station.airmass()

    # Airmass should be positive
    assert airmass > 0

    # At elevation ~67 degrees, airmass should be close to 1.08
    # sec(90-67) = sec(23) ≈ 1.086
    import math

    expected_airmass = 1.0 / math.cos(math.radians(90.0 - 67.4175))
    assert abs(airmass - expected_airmass) < 0.01


def test_seeing_at_zenith_calculation():
    """Test seeing at zenith calculation using airmass correction."""
    weather_station = SwopeWeatherStation()
    weather_station._seeing_status = {
        "results": [
            {
                "ts": "2025-11-18T23:47:32",
                "counts": 8480.5,
                "seeing": 2.414,
                "azimuth": 131.7028,
                "elevation": 67.4175,
            }
        ]
    }
    import time

    weather_station._seeing_last_update = time.time()

    seeing_zenith = weather_station.seeing_at_zenith()

    # Seeing at zenith should be positive
    assert seeing_zenith > 0

    # Seeing at zenith should be better (lower) than measured seeing
    # since it's corrected from lower elevation
    measured_seeing = weather_station.seeing()
    assert seeing_zenith < measured_seeing

    # Verify the calculation manually
    import math

    elevation = 67.4175
    zenith_angle_rad = math.radians(90.0 - elevation)
    airmass = 1.0 / math.cos(zenith_angle_rad)
    expected_seeing_zenith = 2.414 * (airmass ** (-3.0 / 5.0))
    assert abs(seeing_zenith - expected_seeing_zenith) < 0.01


def test_seeing_at_high_elevation():
    """Test seeing at zenith when observation is near zenith (elevation ~90)."""
    weather_station = SwopeWeatherStation()
    weather_station._seeing_status = {
        "results": [
            {
                "ts": "2025-11-18T23:47:32",
                "counts": 5000.0,
                "seeing": 1.5,
                "azimuth": 180.0,
                "elevation": 89.0,  # Very close to zenith
            }
        ]
    }
    import time

    weather_station._seeing_last_update = time.time()

    seeing = weather_station.seeing()
    seeing_zenith = weather_station.seeing_at_zenith()

    # At near-zenith elevations, seeing and seeing_at_zenith should be very close
    assert abs(seeing - seeing_zenith) < 0.1


def test_seeing_with_no_data():
    """Test seeing methods return 0.0 when no data is available."""
    weather_station = SwopeWeatherStation()
    # Don't set any seeing status

    assert weather_station.seeing() == 0.0
    assert weather_station.seeing_at_zenith() == 0.0
    assert weather_station.flux() == 0.0
    assert weather_station.airmass() == 0.0


def test_get_metadata_includes_seeing():
    """Test that get_metadata includes seeing data and SEEDATE."""
    weather_station = SwopeWeatherStation()

    # Set both weather and seeing status
    import time

    weather_station._status = {
        "results": [
            {
                "ts": "2025-11-18T19:01:29",
                "temperature": 61.7,
                "air_pressure": 22.93,
                "wind_dir_avg": 232.0,
                "rain_intensity": 0.0,
                "wind_speed_avg": 8.9,
                "relative_humidity": 39.6,
            }
        ]
    }
    weather_station._last_update = time.time()

    weather_station._seeing_status = {
        "results": [
            {
                "ts": "2025-11-18T23:47:32",
                "counts": 8480.5,
                "seeing": 2.414,
                "azimuth": 131.7028,
                "elevation": 67.4175,
            }
        ]
    }
    weather_station._seeing_last_update = time.time()

    # Mock request object
    class MockRequest:
        pass

    metadata = weather_station.get_metadata(MockRequest())

    # Convert to dict for easier checking
    md_dict = {item[0]: item[1] for item in metadata}

    # Check that seeing metadata is present
    assert "SEEING" in md_dict
    assert "SEEINGZ" in md_dict
    assert "SEEFLUX" in md_dict
    assert "SEEAIRM" in md_dict
    assert "SEEDATE" in md_dict

    # Check values
    assert abs(md_dict["SEEING"] - 2.414) < 0.01
    assert md_dict["SEEFLUX"] == round(8480.5, 2)
    assert md_dict["SEEDATE"] == "2025-11-18T23:47:32"


def test_live_seeing_api_integration():
    """
    Integration test with live seeing API.
    Tests actual data fetching and processing from the real seeing API.
    Note: This test may pass with no data if seeing measurements aren't available.
    """
    weather_station = SwopeWeatherStation()

    status = weather_station.get_seeing_status()

    # Should have received a response (might be empty dict if no data or validation failed)
    assert status is not None

    # If there is valid data with results, verify it
    if status and "results" in status and status["results"]:
        assert isinstance(status["results"], list)

        latest = status["results"][-1]

        # Verify expected fields exist
        required_fields = ["ts", "seeing", "counts", "azimuth", "elevation"]
        for field in required_fields:
            assert field in latest

        # Test all seeing methods work with live data
        seeing = weather_station.seeing()
        assert isinstance(seeing, float)
        assert seeing >= 0
        # Reasonable seeing range (0-10 arcsec)
        if seeing > 0:
            assert seeing < 10

        seeing_zenith = weather_station.seeing_at_zenith()
        assert isinstance(seeing_zenith, float)
        assert seeing_zenith >= 0

        flux = weather_station.flux()
        assert isinstance(flux, float)
        assert flux >= 0

        airmass = weather_station.airmass()
        assert isinstance(airmass, float)
        # Airmass should be between 1.0 (zenith) and ~3.0 (low elevation)
        if airmass > 0:
            assert 1.0 <= airmass <= 5.0

        # Verify timestamp is parseable
        timestamp = datetime.fromisoformat(latest["ts"])
        # Should be within the last 30 minutes (since that's our query window)
        now = datetime.now(UTC)
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=UTC)
        time_diff = (now - timestamp).total_seconds()
        assert abs(time_diff) < 1800  # Within 30 minutes


def test_control_method():
    """Test that the control method updates both weather and seeing data."""
    weather_station = SwopeWeatherStation()

    # Set some initial cached data with old timestamps
    import time

    old_weather_time = time.time() - 1000  # 1000 seconds ago
    old_seeing_time = time.time() - 1000  # 1000 seconds ago

    weather_station._status = {"results": [{"ts": "2020-01-01T00:00:00"}]}
    weather_station._last_update = old_weather_time
    weather_station._seeing_status = {"results": [{"ts": "2020-01-01T00:00:00"}]}
    weather_station._seeing_last_update = old_seeing_time

    # Call control method - it will force fresh fetches by setting timestamps to None
    # then calling get_status() which will fetch new data
    result = weather_station.control()

    # Control should return True to keep running
    assert result is True

    # After control runs, the weather data should be updated (timestamps should be more recent)
    # The control method sets them to None, then get_status() sets them to current time
    assert weather_station._last_update is not None
    assert weather_station._last_update > old_weather_time

    # Seeing data might not be updated if API returns no data
    # In that case, _seeing_last_update stays None (from being reset)
    # or it gets updated if there was data available
    # Either way is acceptable - we just verify control() executed successfully
