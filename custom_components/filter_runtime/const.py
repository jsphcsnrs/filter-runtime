"""Constants for the Filter Runtime integration."""

DOMAIN = "filter_runtime"

CONF_CLIMATE_ENTITY = "climate_entity"
CONF_DISCORD_WEBHOOK = "discord_webhook_url"
CONF_NOTIFY_SERVICE = "notify_service"
CONF_DISCORD_ENABLED = "discord_enabled"
CONF_HA_NOTIFY_ENABLED = "ha_notify_enabled"
CONF_HEADS_UP_PERCENT = "heads_up_percent"
CONF_REMINDER_HOURS = "reminder_hours"

DEFAULT_THRESHOLD_HOURS = 400.0
DEFAULT_POST_HEAT_OVERRUN_MINUTES = 1.5
DEFAULT_HEADS_UP_PERCENT = 90.0
DEFAULT_HEADS_UP_ENABLED = True
HEADS_UP_PERCENT_MIN = 50
HEADS_UP_PERCENT_MAX = 99
DEFAULT_REMINDER_HOURS = 24.0

STORAGE_VERSION = 2
STORAGE_KEY = "filter_runtime_period"
RUN_LOG_RETENTION_DAYS = 730

DEFAULT_UNLOGGED_MAX_HOURS = 2000.0

ATTR_PATH = "path"

SERVICE_IMPORT_DATABASE = "import_from_database"
SERVICE_SEND_TEST_ALERT = "send_test_alert"

# Re-evaluate heads-up/threshold while an open blower run is accumulating.
ALERT_CHECK_INTERVAL_SECONDS = 30

# hvac_action values where the blower is actively running (see README).
HVAC_ACTIONS_BLOWING = frozenset({"heating", "cooling", "fan", "drying", "defrosting"})
HVAC_ACTION_HEATING = "heating"

USER_AGENT = (
    "ha-filter-runtime/0.2.1 (+https://github.com/jsphcsnrs/filter-runtime)"
)