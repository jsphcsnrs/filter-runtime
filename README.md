# Filter Runtime (Home Assistant)

HACS-compatible custom integration that tracks **furnace filter blower runtime** from an existing Home Assistant `climate` entity (ecobee via the built-in **HomeKit Device** integration). It replaces the Windows tray app in the legacy runtime monitor.

See [issue #1](https://github.com/jsphcsnrs/filter-runtime/issues/1) for the product spec.

## What it does

- Counts hours while the fan is actively blowing (`hvac_action` = heating, cooling, fan, etc.).
- Adds a **post-heat overrun** (default 1.5 minutes) after blower runs that included heating.
- Persists totals in Home Assistant **storage** (survives restarts; included in backups).
- Alerts at 90% of threshold, at threshold, and daily while over threshold (Discord webhook and/or HA `notify.*`) using consistent titles and messages (see [Alert text](#alert-text)).
- Provides entities for dashboard, filter reset, threshold tuning, and one-time **SQLite import** from the tray app.

### How runtime is derived from `hvac_action`

The integration does **not** pair with ecobee itself. It watches `climate.<your_ecobee>` state changes and reads the `hvac_action` attribute:

| `hvac_action` | Counts as blower runtime? | Heating overrun? |
|---------------|---------------------------|------------------|
| `heating` | Yes | Yes (if any point in the run) |
| `cooling` | Yes | No |
| `fan` | Yes | No |
| `drying` / `defrosting` | Yes (if reported) | No |
| `idle` / `off` | No | — |
| missing / `unknown` | No | — |

If HomeKit later exposes a dedicated fan-state sensor, a future option could prefer that over `hvac_action` (see `hvac_map.py`).

## Install on Home Assistant OS

### Option A — HACS custom repository

1. In HACS → **Integrations** → **⋮** → **Custom repositories**, add  
   `https://github.com/jsphcsnrs/filter-runtime` as type **Integration**.
2. Search **Filter Runtime**, install, restart Home Assistant. (Icons ship in `custom_components/filter_runtime/brand/` for HA 2026.3+.)
3. **Settings → Devices & services → Add integration → Filter Runtime**.
4. Pick your climate entity (ecobee once paired via HomeKit Device).
5. **Configure** (options): Discord webhook (optional), `notify.mobile_app_*` (optional), heads-up % and reminder hours.

### Option B — Manual copy

1. Copy the folder `custom_components/filter_runtime` into `/config/custom_components/` on the HA host (Samba, SSH, or Studio Code Server). Include the `brand/` subfolder when present (integration icon on **Home Assistant 2026.3+**).
2. Restart Home Assistant.
3. Add the integration as in step 3 above.

### Try it before touching the real ecobee

Use a **template climate** or **Generic Thermostat** for a dry run:

```yaml
# configuration.yaml snippet — template climate for testing
template:
  - climate:
      - name: Fake Ecobee Test
        unique_id: fake_ecobee_test
        modes:
          - "off"
          - "heat"
        min_temp: 10
        max_temp: 30
        current_temperature: 20
        # Manually set hvac_action via Developer Tools → States when testing
```

In **Developer Tools → States**, set `climate.fake_ecobee_test` attributes, e.g. `hvac_action: heating`, then `idle`, and watch **Runtime since filter installed** increase.

When satisfied, remove the test entry, pair the real ecobee to HA (HomeKit Device), and add Filter Runtime again with the real `climate.*` entity.

### Test notifications

1. **Settings → Devices & services → Filter Runtime → Configure** — enable Discord and/or Home Assistant notify; save webhook and `notify.mobile_app_*` as needed.
2. Press **Send test alert** (button on the Filter Runtime device) or call **`filter_runtime.send_test_alert`** under Developer Tools → Services. You should get **TEST: Furnace Filter at …%** from current runtime, same body format as the real heads-up alert plus a test disclaimer, on every channel you enabled.
3. Delivery failures are written to the **log** and as a **persistent notification** in Home Assistant.
4. For quick heads-up / threshold tests without changing production limits, use **Unlogged hours on this filter** (whole hours) and/or a low **Runtime threshold** (minimum **1** h, whole hours only). Threshold alerts are re-checked every 30 seconds during an open run, not only on climate state changes.
5. Set the threshold back to `400` when done testing.

### Alert text

All live alerts (Discord, HA notify, and delivery-failure persistent notifications for real alerts) share these templates. **Last changed on** uses filter **installed at** in your Home Assistant local time as **MM-DD-YYYY**. Blower hours use one decimal place.

**Heads-up** (first time runtime reaches **Heads-up at percent of threshold**, default 90%; controlled by switch **Heads-up alert**):

- **Title:** `Furnace Filter at {remaining}%` where `{remaining}` = max(0, 100 − round(actual ÷ threshold × 100)) at send time (whole numbers; title and body percents sum to 100).
- **Message:** `Filter has been in use for {hours} blower hours ({percent}% of threshold). Last changed on {date}.`  
  `{percent}` is the same whole-number **used** percent as in the title math.

**Overdue** (at threshold, and on each repeat reminder while still over threshold):

- **Title:** Change Furnace Filter
- **Message:** `Filter has been in use for {hours} blower hours. Last changed on {date}.`  
  When runtime is at least **1.0 h** past the threshold, the message includes `({overage} hours past threshold)` before the period (one decimal for `{overage}`).

**Test alert** (button / `filter_runtime.send_test_alert`):

- **Title:** `TEST: Furnace Filter at {remaining}%` (same remaining rule as heads-up)
- **Message:** Same as heads-up using current runtime, plus a line marking it as a test (not a real alert).

### Switchover from the tray app (later)

1. **Stop** the tray app on the PC that runs it (or run its unpair command so ecobee is free).
2. Pair ecobee to Home Assistant (**HomeKit Device**).
3. Copy `filter_runtime.db` from the PC to the HA host (e.g. `/config/filter_runtime.db`).
4. Call service **`filter_runtime.import_from_database`** with `path: /config/filter_runtime.db` (Developer Tools → Services). Response includes filter install time, imported blower runs, and any unlogged hours.
5. Confirm sensors, then retire the tray app.

### Controls (what each entity does)

| Control | Purpose |
|--------|---------|
| **Filter installed at** (datetime) | **Source of truth** for the current filter. Runtime = blower runs in the log **ending on or after** this instant, plus any live blower run, plus **Unlogged hours on this filter**. Moving the time **earlier** resets unlogged hours to 0 (you are correcting the start point; the log now covers that period). Moving it **later** keeps unlogged hours. Alerts reset when install time changes. |
| **Filter installed at** (sensor) | Same timestamp as the datetime entity; Home Assistant shows it in your **local** time zone. |
| **Set filter installed to now** (button) | New filter: sets install time to the current moment and **clears unlogged runtime** to 0. Shortcut for the picker. |
| **Runtime since filter installed** (sensor) | Logged blower hours since install + open run + unlogged hours. Drives percent and alerts. |
| **Unlogged hours on this filter** (number) | Manual offset for the **current filter only** (e.g. you know this cartridge already has 100 h). Steps of **1 hour** (0–2000 h). Not carried over when you press **Set filter installed to now**. Cleared when you move install time **earlier** via the picker. |
| **Blower history complete** (sensor) | `on` if stored blower runs go back to (or before) the install time; `off` if you moved install earlier than the oldest logged run — totals still count logged + unlogged, but history may be incomplete (also noted in logs/alerts). |
| **Runtime threshold** / **Post-heat overrun** | Alert limit (default **400** h, **1–2000**, whole hours only) and heating tail (default 1.5 min). Fractional values are rejected when set via the entity. |
| **Heads-up alert** (switch) | Enables pre-threshold heads-up notifications (default on). Overdue alerts are unchanged when off. |
| **Heads-up at percent of threshold** (number) | When to send the heads-up (50–99%, step 1, default 90). Stored in HA storage (not options). Raising the value re-arms the heads-up if runtime is now below the new trigger. |
| **Send test alert** | Test Discord / notify without changing runtime. |

**Previous date picker behavior (v0.1):** The old **date** entity only updated a `last_change_date` label in storage. It did **not** recompute blower hours from history, so changing the date appeared to do nothing to the runtime total. That is replaced by the datetime entity and run log above.

Blower runs are kept in HA storage for **at least 2 years** (older intervals are trimmed on each new run).

### Filter installed at (datetime) on dashboards

Home Assistant’s built-in **datetime** more-info dialog lays out the **date** and **time** pickers **side by side**. Integrations cannot change that layout (no theme or config hook for datetime entities).

**What works today**

- Put **Filter installed at** on its own row so the card is full width (see `example_dashboard.yaml`: a **vertical-stack** with a single-entity **entities** card for the datetime).
- Use **Set filter installed to now** for new filters; use **Settings → Devices → Filter Runtime** or **Developer Tools → States** to set an exact time if the more-info dialog feels cramped on a phone.
- The read-only **Filter installed at** **sensor** shows the same instant without opening the picker.

**Not included (unless requested later)**

- A custom Lovelace card or separate **date** + **time** entities would be a second editing path and could drift from the single stored instant. The integration keeps one **datetime** entity as the source of truth.

### Example dashboard

Copy entity IDs from your device page; adjust names in  
[`custom_components/filter_runtime/example_dashboard.yaml`](custom_components/filter_runtime/example_dashboard.yaml).

## Development

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements_test.txt
pytest
```

CI runs `pytest`, `hassfest`, and HACS validation.

## Assumptions to verify (HomeKit / ecobee)

- HomeKit Device exposes `hvac_action` on your ecobee `climate` entity (check Developer Tools while the fan runs).
- `heating` appears while the furnace runs (for post-heat overrun).
- Fan-only circulation appears as `hvac_action: fan` (not `idle`) — if not, runtime may be under-counted until a dedicated fan sensor is wired in.

## License

[MIT](LICENSE)