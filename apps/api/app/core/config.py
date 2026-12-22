import os
from pathlib import Path
from time import time
from uuid import UUID

from pydantic_settings import BaseSettings, SettingsConfigDict

_UNSAFE_SECRETS = {"replace-me", "changeme", "secret", "insecure", ""}

ENVIRONMENTS_WITH_DEV_AUTH = {"local", "development"}


class Settings(BaseSettings):
    app_name: str = "SeenSnap API"
    environment: str = "local"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/seensnap"
    tmdb_api_key: str = ""
    tmdb_base_url: str = "https://api.themoviedb.org/3"
    gcp_project_id: str = ""
    gcs_bucket_name: str = ""
    firebase_project_id: str = ""
    apple_bundle_id: str = ""
    google_oauth_client_id: str = ""
    google_oauth_ios_client_id: str = ""
    google_oauth_android_client_id: str = ""
    # Temporary compatibility for older beta builds; public launch requires True.
    age_eligibility_enforced: bool = False
    # Existing access is preserved by its grants. New signups default to Free;
    # the approved lifetime cohort is a fixed, one-time migration.
    beta_premium_auto_grant: bool = False
    billing_test_user_ids: str = ""  # UUID allowlist; complimentary grants retained but ignored while testing
    billing_enabled: bool = False
    billing_sandbox_sales_enabled: bool = False
    # A temporary internal session is separate from the App Review tester list.
    billing_sandbox_member_id: UUID | None = None
    billing_sandbox_member_until: int = 0  # fixed Unix deadline, never renewed on startup
    revenuecat_secret_api_key: str = ""
    revenuecat_webhook_token: str = ""
    revenuecat_app_id: str = ""
    premium_product_ids: str = ""  # approved App Store subscription identifiers
    apple_signin_key_id: str = ""
    apple_signin_private_key: str = ""  # Secret Manager; never EXPO_PUBLIC_*
    app_auth_secret: str = "replace-me"
    app_auth_audience: str = "seensnap-mobile"
    uploads_dir: str = "uploads"
    # Explicit opt-in after enabling Cloud Vision for the runtime identity.
    # Empty fails closed for new public profile/team photos; existing photos
    # and unrelated product features remain available.
    moderation_image_provider: str = ""
    moderation_image_project: str = ""
    share_base_url: str = "https://seensnapalpha.netlify.app"
    # Comma-separated list of origins allowed to hit the API from a browser.
    # Empty by default (native app doesn't need CORS). Set on staging/prod to
    # the Netlify preview URL + any custom domains.
    #   e.g. "https://seensnap-alpha.netlify.app,https://alpha.seensnap.com"
    cors_allowed_origins: str = ""
    # Regex fallback for Netlify's per-deploy preview subdomains
    # (deploy-preview-42--seensnap-alpha.netlify.app). Optional.
    cors_allowed_origin_regex: str = ""
    # Oct-18 build brief §4 Concierge. The AI adapter boundary is
    # provider-pluggable; absent configuration MUST yield an honest
    # unavailable state rather than a renamed keyword search.
    # Provider slug is read from env only; never from the request.
    # Supported slugs: "vertex", "anthropic", "openai", "" (disabled).
    # For Vertex (Google Cloud): api_key is unused — auth is Application
    # Default Credentials via the Cloud Run service account. Set
    # concierge_ai_project (defaults to gcp_project_id) and
    # concierge_ai_location (defaults to "us-central1").
    concierge_ai_provider: str = ""
    concierge_ai_api_key: str = ""
    concierge_ai_model: str = ""
    concierge_ai_project: str = ""
    concierge_ai_location: str = "us"
    # Public-title style classification reuses the configured provider. Cached
    # evidence is optional; disable without affecting Swipe availability.
    discovery_style_enrichment: bool = True
    # Optional internal scheduler credential. Empty disables the HTTP trigger.
    internal_job_token: str = ""
    # Optional native launch configuration; empty means web-only beta.
    ios_team_id: str = ""
    android_app_package: str = "com.seensnap.app"
    android_sha256_fingerprint: str = ""
    ios_app_store_url: str = ""
    android_play_store_url: str = ""
    # Operational protection, independent of Premium billing allowances.
    concierge_max_concurrent_per_user: int = 1
    concierge_requests_per_minute: int = 12

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    def parsed_cors_origins(self) -> list[str]:
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]

    def billing_test_users(self) -> set[str]:
        users = {str(UUID(value.strip())) for value in self.billing_test_user_ids.split(",") if value.strip()}
        if (self.billing_sandbox_sales_enabled and not self.billing_enabled
                and self.billing_sandbox_member_id and time() < self.billing_sandbox_member_until):
            users.add(str(self.billing_sandbox_member_id))
        return users

    def premium_products(self) -> set[str]:
        return {value.strip() for value in self.premium_product_ids.split(",") if value.strip()}

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def dev_auth_enabled(self) -> bool:
        return self.environment in ENVIRONMENTS_WITH_DEV_AUTH

    def validate_production_safety(self) -> None:
        """Raise on startup if production environment has unsafe credentials."""
        testers = self.billing_test_users()  # fail on malformed cohort IDs at startup
        sandbox_revision = os.getenv("K_REVISION", "").startswith("seensnap-api-staging-billing-sandbox-")
        if self.billing_enabled and (sandbox_revision or self.billing_sandbox_sales_enabled):
            raise RuntimeError("Public purchases must stay disabled during sandbox testing.")
        member = self.billing_sandbox_member_id
        if member is not None or self.billing_sandbox_member_until:
            if not (sandbox_revision and self.billing_sandbox_sales_enabled and not self.billing_test_user_ids
                    and member is not None and member.int and 0 < self.billing_sandbox_member_until <= time() + 86400):
                raise RuntimeError("Temporary testing requires one member and a bounded sandbox-only deadline.")
        # Expiry disables the override on the next read, not the service on its next cold start.
        if self.billing_sandbox_sales_enabled and not (sandbox_revision and (testers or member)):
            raise RuntimeError("Sandbox offers require a tagged billing sandbox revision and explicit testers.")
        selling = self.billing_enabled or self.billing_sandbox_sales_enabled
        if selling and self.beta_premium_auto_grant:
            raise RuntimeError("Disable BETA_PREMIUM_AUTO_GRANT before enabling purchases.")
        if selling and not all([self.revenuecat_secret_api_key,
            self.revenuecat_webhook_token, self.revenuecat_app_id, self.premium_products()]):
            raise RuntimeError("Billing is enabled but its server verification configuration is incomplete.")
        if self.is_production and self.app_auth_secret in _UNSAFE_SECRETS:
            raise RuntimeError(
                "APP_AUTH_SECRET must be set to a secure value in production. "
                "The current value is a known unsafe placeholder. "
                "Set a random 64-character secret in your environment."
            )

    def uploads_path(self) -> Path:
        configured = Path(self.uploads_dir)
        if configured.is_absolute():
            return configured
        return Path(__file__).resolve().parents[2] / configured

    def private_uploads_path(self) -> Path:
        """Oct-27 PRIV02-03: user-submitted content that must NOT be
        served via the public /uploads or /media static mounts. Bug
        report screenshots live here; the authenticated download
        route reads these bytes."""
        base = self.uploads_path().parent
        return base / "private-uploads"


settings = Settings()
