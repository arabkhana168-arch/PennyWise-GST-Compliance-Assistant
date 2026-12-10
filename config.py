"""Configuration loader for PennyWise using environment variables only."""

import os
from pathlib import Path
import yaml
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

load_dotenv(BASE_DIR / ".env")


def _read_wxo_cli_config() -> dict:
    """Read non-secret active environment URL from the local Orchestrate CLI config, if present."""
    cfg_path = Path.home() / ".config" / "orchestrate" / "config.yaml"
    if not cfg_path.exists():
        return {}
    try:
        with cfg_path.open("r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
        active_env = (data.get("context") or {}).get("active_environment")
        envs = data.get("environments") or {}
        env_cfg = envs.get(active_env, {}) if active_env else {}
        return {
            "active_env": active_env,
            "wxo_url": env_cfg.get("wxo_url"),
            "auth_type": env_cfg.get("auth_type"),
        }
    except Exception:
        return {}


class Settings:
    """Centralized, secret-safe runtime settings."""

    APP_NAME = "PennyWise"
    APP_VERSION = "1.0.0"
    DEMO_BUSINESS = {
        "name": "Maa Tara Precision Works",
        "gstin": "19AABCM1234F1Z5",
        "state": "West Bengal (19)",
        "category": "MSME Manufacturing (Synthetic Demo)",
        "owner_name": "Anirban Chatterjee",
        "owner_email": "compliance@maatara-demo.example",
        "is_demo": True,
    }

    def __init__(self) -> None:
        cli_cfg = _read_wxo_cli_config()
        self.port = int(os.environ.get("PORT", "5000"))
        self.debug = os.environ.get("FLASK_DEBUG", "0") == "1"

        # IBM watsonx Orchestrate
        self.wxo_active_env = cli_cfg.get("active_env") or ""
        self.wxo_url = (os.environ.get("WXO_URL") or cli_cfg.get("wxo_url") or "").strip()
        self.wxo_api_key = os.environ.get("WXO_API_KEY", "").strip()
        self.wxo_bearer_token = os.environ.get("WXO_BEARER_TOKEN", "").strip()
        self.wxo_agent_id = os.environ.get("WXO_AGENT_ID", "").strip()
        self.wxo_agent_name = os.environ.get("WXO_AGENT_NAME", "PennyWise").strip()

        # IBM watsonx.ai / Granite
        self.watsonx_url = os.environ.get("WATSONX_URL", "https://eu-gb.ml.cloud.ibm.com").strip()
        self.watsonx_api_key = os.environ.get("WATSONX_API_KEY", "").strip()
        self.watsonx_project_id = os.environ.get("WATSONX_PROJECT_ID", "").strip()
        self.granite_model_id = os.environ.get("GRANITE_MODEL_ID", "ibm/granite-3-8b-instruct").strip()

        # Optional SMTP (never required for demo)
        self.smtp_host = os.environ.get("SMTP_HOST", "").strip()
        self.smtp_port = int(os.environ.get("SMTP_PORT", "587") or 587)
        self.smtp_user = os.environ.get("SMTP_USER", "").strip()
        self.smtp_password = os.environ.get("SMTP_PASSWORD", "").strip()
        self.smtp_from = os.environ.get("SMTP_FROM", "").strip()

    @property
    def has_wxo_credentials(self) -> bool:
        return bool(self.wxo_url and (self.wxo_api_key or self.wxo_bearer_token))

    @property
    def has_granite_credentials(self) -> bool:
        return bool(self.watsonx_url and self.watsonx_api_key and self.watsonx_project_id)

    @property
    def has_smtp_credentials(self) -> bool:
        return bool(self.smtp_host and self.smtp_user and self.smtp_password)

    def public_status(self) -> dict:
        """Return safe status metadata without exposing any credentials or tokens."""
        return {
            "app_name": self.APP_NAME,
            "version": self.APP_VERSION,
            "wxo": {
                "configured": self.has_wxo_credentials and bool(self.wxo_agent_id or self.wxo_agent_name),
                "has_url": bool(self.wxo_url),
                "has_credentials": bool(self.wxo_api_key or self.wxo_bearer_token),
                "has_agent_id": bool(self.wxo_agent_id),
                "active_cli_env": self.wxo_active_env or None,
                "url_host": self.wxo_url.split("//")[-1].split("/")[0] if self.wxo_url else None,
            },
            "granite": {
                "configured": self.has_granite_credentials,
                "model_id": self.granite_model_id,
                "requires_configuration": not self.has_granite_credentials,
            },
            "smtp": {
                "configured": self.has_smtp_credentials,
                "mode": "live" if self.has_smtp_credentials else "simulated_demo",
            },
        }


settings = Settings()
