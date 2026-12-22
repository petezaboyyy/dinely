import json
import logging
import os
import re
from pydantic import ValidationError, validator
from pydantic_settings import BaseSettings, EnvSettingsSource, SettingsConfigDict
from typing import List, Optional, Any, Callable, Union
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO)

# Values that have shipped in this repository or in .env.example. They are public,
# so treating any of them as a live secret would sign every session with a key an
# attacker already has. Rejected outright rather than warned about.
PLACEHOLDER_SECRETS = {
    "my_jwt_secret",
    "df0331cefc6c2b9a5d0208a726a5d1c0fd37324feba25506",
    "your_production_secret_key_here",
    "your_production_jwt_secret_key_here",
}

# Not enforced, only warned about: the deployed values cannot be read back from
# the hosting provider, so a hard floor risks failing a boot on a key that works.
RECOMMENDED_SECRET_LENGTH = 32

# A CORS origin is scheme://host[:port] and nothing else. No path, no trailing slash.
ORIGIN_PATTERN = re.compile(r"^https?://[^/\s]+$")


def _validate_secret(value: str, env_name: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise ValueError(f"{env_name} must be set to a non-empty value")
    if cleaned in PLACEHOLDER_SECRETS:
        raise ValueError(
            f"{env_name} is still a placeholder value that is published in this "
            f"repository. Generate a fresh random value, for example with "
            f"`python -c \"import secrets; print(secrets.token_urlsafe(48))\"`."
        )
    if len(cleaned) < RECOMMENDED_SECRET_LENGTH:
        logging.warning(
            "%s is shorter than the recommended %d characters",
            env_name, RECOMMENDED_SECRET_LENGTH,
        )
    return cleaned


class CustomEnvSettingsSource(EnvSettingsSource):
    def __init__(self, settings_cls, env_nested_delimiter: str | None = None, env_prefix: str = ""):
        super().__init__(settings_cls,
                         env_nested_delimiter=env_nested_delimiter, env_prefix=env_prefix)

    def __call__(self) -> dict[str, Any]:
        # Use os.environ directly or a method to get env vars, since _env_vars isn’t available
        env_vars = os.environ
        out = {}
        for field_name, field in self.settings_cls.model_fields.items():
            env_key = f"{self.env_prefix}{field_name.upper()}"
            env_val = env_vars.get(env_key)
            if env_val is not None:
                # Pass raw string without parsing
                out[field_name] = env_val
        return out


class Settings(BaseSettings):
    # Off unless the environment turns it on. This is passed to the FastAPI
    # constructor, and a truthy value puts Starlette's ServerErrorMiddleware
    # into debug mode, which answers any unhandled exception with a full HTML
    # traceback carrying source lines and file paths.
    debug: bool = False
    # Required: no fallback. This key alone signs and verifies every staff and
    # customer session, and store_id is read straight off the token, so a known
    # default would let anyone mint an admin token for any tenant.
    jwt_secret_key: str
    jwt_token_location: List[str] = ["cookies"]
    jwt_access_cookie_name: str = "jwt"
    jwt_cookie_secure: bool = True
    jwt_cookie_samesite: str = "Lax"
    jwt_cookie_csrf_protect: bool = False
    # Not required, deliberately. No code path reads this today, so demanding it
    # would fail a boot over dead configuration. The committed literal default is
    # gone because it was a published secret; if this is ever wired up to
    # something, move it to _validate_secret and make it required like the above.
    secret_key: Optional[str] = None
    json_as_ascii: bool = False
    supabase_project_url: Optional[str] = None
    supabase_api_key: Optional[str] = None
    supabase_service_role_key: Optional[str] = None
    # Required: no fallback. See assemble_allowed_origins for why "*" is refused.
    allowed_origins: Union[List[str], str]
    google_client_id: Optional[str] = None
    google_client_secret: Optional[str] = None
    google_discovery_url: Optional[str] = None
    google_oauth_redirect_uri: Optional[str] = None
    line_app_id: Optional[str] = None
    line_app_secret: Optional[str] = None
    line_oauth_redirect_uri: Optional[str] = None
    frontend_login_success_uri: str = "/login-success"  # Default
    frontend_login_failure_uri: str = "/login-failure"  # Default

    @validator("allowed_origins", pre=True, always=True)
    def assemble_allowed_origins(cls, v):
        """Parse ALLOWED_ORIGINS into an explicit list, failing closed.

        Every branch that previously fell back to ["*"] now raises. The API is
        mounted with allow_credentials=True, and Starlette does not refuse that
        combination: it reflects the request Origin back and still sends
        Access-Control-Allow-Credentials: true. A wildcard would therefore let
        any site read authenticated responses using the visitor's own cookies,
        so an unset or unparseable value must stop the app, not open it up.
        """
        if v is None:
            raise ValueError(
                "ALLOWED_ORIGINS must be set. Provide a comma-separated list or a "
                "JSON array of the exact origins allowed to call this API."
            )

        if isinstance(v, list):
            origins = [str(i).strip() for i in v if str(i).strip()]
        elif isinstance(v, str):
            raw = v.strip()
            if not raw:
                raise ValueError("ALLOWED_ORIGINS must not be empty")
            if raw.startswith("["):
                try:
                    parsed = json.loads(raw)
                except json.JSONDecodeError as e:
                    raise ValueError(f"ALLOWED_ORIGINS is not valid JSON: {e}") from e
                if not isinstance(parsed, list):
                    raise ValueError("ALLOWED_ORIGINS JSON must be a list of origins")
                origins = [str(i).strip() for i in parsed if str(i).strip()]
            else:
                origins = [i.strip() for i in raw.split(",") if i.strip()]
        else:
            raise ValueError(f"ALLOWED_ORIGINS has unexpected type {type(v).__name__}")

        if not origins:
            raise ValueError("ALLOWED_ORIGINS must list at least one origin")
        if "*" in origins:
            raise ValueError(
                "ALLOWED_ORIGINS must not contain '*'. This API is served with "
                "allow_credentials=True, so a wildcard is reflected back as the "
                "caller's own origin and lets any site read authenticated "
                "responses. List each allowed origin explicitly."
            )

        # Starlette compares these strings against the Origin header verbatim, so a
        # typo like "dinely.example" or a trailing path never matches and silently
        # blocks every browser call. Reject the typo instead of shipping it.
        malformed = [o for o in origins if not ORIGIN_PATTERN.match(o)]
        if malformed:
            raise ValueError(
                "ALLOWED_ORIGINS entries must be bare origins of the form "
                "scheme://host[:port], with no trailing slash or path. "
                f"Invalid: {', '.join(malformed)}"
            )

        logging.info(f"Allowed origins: {origins}")
        return origins

    @validator("jwt_secret_key")
    def validate_jwt_secret_key(cls, v):
        return _validate_secret(v, "JWT_SECRET_KEY")

    @validator("secret_key")
    def warn_on_placeholder_secret_key(cls, v):
        # Warn only. Nothing reads this value, so a hard failure would be an
        # outage with no security benefit.
        if v and v.strip() in PLACEHOLDER_SECRETS:
            logging.warning("SECRET_KEY is set to a placeholder published in this repository")
        return v

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls,
        init_settings: Callable[[], dict[str, Any]],
        env_settings: Callable[[], dict[str, Any]],
        dotenv_settings: Callable[[], dict[str, Any]],
        file_secret_settings: Callable[[], dict[str, Any]],
    ):
        return (init_settings, CustomEnvSettingsSource(settings_cls), dotenv_settings, file_secret_settings)


try:
    settings = Settings()
    logging.info(f"Settings loaded successfully")
    logging.info(f"Final allowed_origins: {settings.allowed_origins}")
except ValidationError as e:
    # Never log or re-raise the pydantic error itself. When a required field is
    # missing it reports input_value as a truncated repr of the whole settings
    # dict, which carries fragments of the real JWT_SECRET_KEY and SECRET_KEY
    # into the log. Report only which field failed and why, and drop the
    # original from the chain so the traceback cannot reprint it either.
    problems = "; ".join(
        f"{'.'.join(str(part) for part in err['loc'])}: {err['msg']}"
        for err in e.errors(include_input=False, include_url=False)
    )
    logging.error("Invalid configuration: %s", problems)
    raise RuntimeError(
        f"Invalid configuration: {problems}. "
        "ALLOWED_ORIGINS and JWT_SECRET_KEY are required and have no fallback; "
        "see .env.example."
    ) from None
except Exception as e:
    logging.error(f"Error loading settings: {e}")
    raise
