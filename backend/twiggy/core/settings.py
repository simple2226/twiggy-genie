"""Settings from the environment, plus the fixed values the domain rules use."""

from typing import Final, NamedTuple

from pydantic_settings import BaseSettings


class CityPoint(NamedTuple):
    latitude: float
    longitude: float


# Median restaurant position per city (specs/01-data.md, section 4).
CITY_POINTS: Final[dict[str, CityPoint]] = {
    "Bengaluru": CityPoint(12.9619, 77.5959),
    "Chennai": CityPoint(13.0630, 80.2668),
    "Delhi": CityPoint(28.6227, 77.2159),
    "Hyderabad": CityPoint(17.3818, 78.4581),
    "Mumbai": CityPoint(19.0527, 72.8712),
    "Pune": CityPoint(18.5121, 73.8696),
}


class Settings(BaseSettings):
    database_url: str
    # Render sets this one itself.
    render_external_hostname: str = ""
    # Comma-separated extra hostnames, for example a custom domain.
    allowed_hosts: str = ""

    @property
    def public_hosts(self) -> list[str]:
        """Every hostname clients may use to reach us, without duplicates."""
        names = [self.render_external_hostname, *self.allowed_hosts.split(",")]
        cleaned = [name.strip().lower() for name in names]
        return list(dict.fromkeys(name for name in cleaned if name))
