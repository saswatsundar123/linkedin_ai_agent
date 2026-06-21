"""
CampusKatha Settings -- loads and validates environment configuration.
"""

import os
from dotenv import load_dotenv


class Settings:
    """Central configuration loaded from .env with validation and masking."""

    REQUIRED_KEYS = [
        "GEMINI_API_KEY",
        "IMAGE_GEMINI_API_KEY",
        "LINKEDIN_ORGANIZATION_SLUG",
    ]

    def __init__(self, env_path: str | None = None):
        """Load .env and validate required keys.

        Args:
            env_path: Optional explicit path to a .env file.
                      Defaults to the project root .env.
        """
        if env_path is None:
            # Resolve project root (two levels up from config/settings.py)
            project_root = os.path.dirname(
                os.path.dirname(os.path.abspath(__file__))
            )
            env_path = os.path.join(project_root, ".env")

        load_dotenv(dotenv_path=env_path)

        # --- required credentials ---
        missing = []
        for key in self.REQUIRED_KEYS:
            value = os.getenv(key)
            if not value:
                missing.append(key)
            setattr(self, key.lower(), value)

        if missing:
            raise ValueError(
                f"Missing required environment variable(s): {', '.join(missing)}. "
                "Copy .env.example -> .env and fill in real values."
            )

        # --- optional flags ---
        self.fallback_gemini_api_key = os.getenv("FALLBACK_GEMINI_API_KEY", "")

        # --- LinkedIn API (for future API-based publishing) ---
        self.linkedin_access_token = os.getenv("LINKEDIN_ACCESS_TOKEN", "")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def mask_credential(value: str) -> str:
        """Return a masked version of *value* safe for logging.

        Examples
        --------
        >>> Settings.mask_credential("test@email.com")
        't***t@email.com'
        >>> Settings.mask_credential("supersecretpassword")
        'su***rd'
        >>> Settings.mask_credential("ab")
        '**'
        """
        if not value:
            return "***"

        # Email-style masking
        if "@" in value:
            local, domain = value.rsplit("@", 1)
            if len(local) <= 2:
                masked_local = "**"
            else:
                masked_local = f"{local[0]}***{local[-1]}"
            return f"{masked_local}@{domain}"

        # Generic secret masking
        if len(value) <= 4:
            return "**"
        return f"{value[:2]}***{value[-2:]}"

    def display(self) -> None:
        """Print a config summary with masked secrets."""
        print("=" * 50)
        print("  CampusKatha -- Configuration Summary")
        print("=" * 50)
        print(f"  GEMINI_API_KEY        : {self.mask_credential(self.gemini_api_key)}")
        print(f"  IMAGE_GEMINI_API_KEY  : {self.mask_credential(self.image_gemini_api_key)}")
        print(f"  LINKEDIN_ORG_SLUG     : {self.linkedin_organization_slug}")
        api_status = "<provided>" if self.linkedin_access_token else "<not set>"
        print(f"  LINKEDIN_API_TOKEN    : {api_status}")
        print("=" * 50)
