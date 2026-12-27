# Sage Coffee Home Assistant Integration

<!-- ha-marketplace:exclude-start -->
[![Open Sage Coffee in Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=simonjgreen&repository=sageha&category=integration)
<!-- ha-marketplace:exclude-end -->
[![Tests](https://github.com/simonjgreen/sageha/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/simonjgreen/sageha/actions/workflows/tests.yml)
[![Validate](https://github.com/simonjgreen/sageha/actions/workflows/validate.yaml/badge.svg?branch=main)](https://github.com/simonjgreen/sageha/actions/workflows/validate.yaml)

Home Assistant custom integration for Sage/Breville connected coffee machines.

## Features

- **Power Control**: Turn your coffee machine on (wake) and off (sleep)
- **Real-time State Monitoring**: See if your machine is ready, warming up, or asleep
- **Temperature Sensors**: Monitor brew and steam boiler temperatures
- **Configuration Sensors**: View theme, brightness, grind size, and more
- **Water fault alerts**: Trigger an automation when the cloud first reports low water or an empty or missing tank
- **Wake schedules**: [Add, update or disable schedules](#wake-schedule-actions) and see when the machine will wake next
- **Firmware Version**: Check the installed firmware version from the device page

## Testing 1.6.0rc2

This preview targets the Oracle Dual Boiler. Back up Home Assistant first and record your machine settings and schedules separately. Upgrade the existing Sage Coffee entry in place. Keep only one integration using the `sagecoffee` domain. Installing a fork over this integration can replace its files.

For Marketplace previews, open the Sage Coffee repository device under **Settings → Devices & services → Marketplace**, enable its **Pre-release** entity and switch it on. Check the version offered before updating. To go back, restore your backup and turn off previews. Home Assistant backups cannot undo changes saved to the appliance.

Existing entities and schedule actions keep their IDs. The four new entities are disabled by default. **Check automations that use Power** as a refused wake can now stop later steps. See [wake failures](#wake-failures).

## Supported Machines

This integration uses the [sagecoffee](https://github.com/simonjgreen/sagecoffee) library and supports WiFi-connected Sage/Breville machines. At time of publication this is only:

- Sage/Breville Oracle Dual Boiler (BES995)

### Oracle Jet (BES985)

The Oracle Jet is currently **unsupported**.

Recent firmware updates have enabled pairing with the Sage/Breville app. Community testing has confirmed that the cloud API exposes limited information, including grind size, connectivity and firmware versions. However, remote power control remains unavailable, and the machine does not reliably report brewing activity or readiness.

For now, I'm holding off on adding support until Sage/Breville expose functionality that would make the integration useful to Oracle Jet owners.

If a future firmware or app update changes this, please open a new issue with your findings. I'd be happy to revisit support.

**Background reading**

- [#23 – Initial Oracle Jet support discussion](https://github.com/simonjgreen/sageha/issues/23)
- [#43 – Breville Oracle Jet discovery](https://github.com/simonjgreen/sageha/issues/43)
- [#63 – Community testing and firmware findings](https://github.com/simonjgreen/sageha/issues/63)
- [#65 – Proposed read-only Oracle Jet support](https://github.com/simonjgreen/sageha/pull/65)
- [sagecoffee #28 – Detailed API capabilities and testing](https://github.com/simonjgreen/sagecoffee/issues/28)

<!-- ha-marketplace:exclude-start -->
## Installation

### Home Assistant Marketplace (2026.11 and later)

Sage Coffee is in the default [Marketplace catalog](https://www.home-assistant.io/integrations/marketplace/). Existing HACS installations migrate automatically.

1. Sign in as an administrator and open **Settings** → **Marketplace**.
2. Search for **Sage Coffee**, select **Install** and confirm.
3. Follow the setup prompts. Restart Home Assistant if prompted.

### HACS (before Home Assistant 2026.11)

Open **HACS**, search for **Sage Coffee**, select **Download** and restart Home Assistant.

### Manual Installation

1. Download the `custom_components/sagecoffee` folder from this repository
2. Copy it to your Home Assistant `config/custom_components/` directory
3. Restart Home Assistant
<!-- ha-marketplace:exclude-end -->

## Configuration

1. Go to **Settings** → **Devices & Services**
2. Click **Add Integration**
3. Search for "Sage Coffee"
4. Choose your authentication method:
   - **Email and Password**: Enter your Sage/Breville account credentials
   - **Refresh Token**: If you already have a refresh token from the sagectl CLI tool
   - **Machine Type**: Select Sage (Europe) or Breville (Rest of the world)

### Getting a Refresh Token (Advanced)

If you prefer not to enter your password in Home Assistant, you can use the sagectl CLI tool to obtain a refresh token:

```bash
pip install sagecoffee
sagectl bootstrap --username your.email@example.com
```

Then paste the refresh token from `~/.config/sagecoffee/config.toml` into Home Assistant.

## Entities

### Controls

| Entity | Type | What it controls |
| --- | --- | --- |
| Power | Switch | Wake the machine or put it to sleep |
| Work Light | Light | Turn the cup warmer light on or off and adjust its brightness |
| Display Brightness | Number | Set the display brightness from 0 to 100% in steps of 10 |
| Volume | Number | Set the volume from 0 to 100% in steps of 10 |
| Color Theme | Select | Choose `dark` or `light` |
| Appliance Name | Text | Rename the appliance using up to 20 characters |

Display Brightness, Volume and Color Theme are unavailable while the machine is asleep.
See [Actions](#actions) for automation examples.

### Wake failures

If the appliance explicitly reports that remote power-on is disabled, Power explains why it cannot turn on. An unavailable or invalid status can also prevent a wake. Check the machine and its Remote Wake sensor before trying again. A valid report without that flag still permits wake. Sleep remains available independently of this check.

A failed action normally stops the rest of a Home Assistant sequence. Keep steps that require a hot machine behind a check for the reported ready state. Put unrelated actions in a separate automation, or use `continue_on_error: true` on the wake step only when it is safe for the sequence to continue. Avoid automatic retries.

### Optional entities

Open the machine's device page and expand the disabled entities. Select each entity you want, open its settings and enable it.

| Entity | What to expect |
| --- | --- |
| Warm-up progress | Brew boiler progress from the first temperature sample to its target. Only a ready report shows 100%. Progress can be unknown when samples are missing. |
| Last warm-up | Duration in seconds of the last complete sleep → warming → ready cycle observed by Home Assistant. Interrupted cycles do not replace it. |
| Auto-off after (minutes) | Choose 5, 10, 15 or 20 minutes. |
| Machine display unit | Choose Celsius or Fahrenheit on the machine. Home Assistant's temperature preferences stay the same. |

Both selects need an awake machine and a supported reported value. Wait for confirmation before making another change. The original Auto-off Time and Temperature Unit sensors remain available. This preview has no time-to-ready estimate.

### Warm-up on your phone

In **Settings → Devices & services → Sage Coffee**, open the account's options, enable **Show Live Activities or Live Updates** and select the Companion app devices. This is off by default. The selection applies to all Oracle Dual Boilers on that account, even with the new sensors disabled.

Home Assistant sends progress through the selected mobile app notification actions. Each machine has its own activity. It can show coffee status on a locked phone. Ready stays visible for two minutes by default. Choose 0–15 minutes, with zero for immediate dismissal. Sleep, disabling the feature or a prolonged disconnect also requests dismissal. Delivery depends on the phone and connection. Existing notification automations run separately.

Use Home Assistant Core 2026.7 or later and a compatible [Companion app](https://companion.home-assistant.io/docs/notifications/live-activities/) on iOS 17.2+ or Android 16+. Away from home, the app needs a working remote connection. Phone delivery still needs field testing.

### Connection diagnostics

Use **Download diagnostics** from the integration entry menu to check connection status, model, firmware, power state, remote wake and numeric faults with known labels. The integration omits credentials, serial numbers, names, schedules and raw machine reports. Review the entire download before sharing any part of it.


**Cloud connected** shows whether Home Assistant is connected to the account's
Sage/Breville stream. It changes as soon as a disconnect is detected. Machines
on the same account share this connection, so it cannot tell you whether an
individual machine has Wi-Fi.

**Last report** shows when Home Assistant received the latest state report
for that machine. It starts as unknown after setup and stays unchanged while
the machine is quiet. A sleeping machine can go a long time between reports.

Home Assistant keeps the last readings during brief interruptions. After
60 seconds continuously disconnected, live readings and controls become
unavailable. Each machine recovers when its next report arrives. Both
diagnostics and the last water fault event remain visible during the outage.

### Water fault alerts

Use the **Water fault** event entity for refill notifications. It fires a
`water_fault` event when the cloud changes from a clear report to a water
fault. The first conclusive report after setup establishes a baseline. Repeated
faults, missing data and switching between water codes do not trigger another
event. A valid clear report allows the next fault to trigger one.

The **Water fault reported** diagnostic binary sensor shows the cloud's
latest indication. It turns on for `31102` (low water) or `29120` (empty or
missing tank). It turns off when a valid error list contains neither code.
Missing or malformed data makes it unavailable unless a water code is present.

- `error_codes` lists all valid numeric codes in the report, including unknown
  ones. The event retains the codes from the triggering report.
- `reported_at` on the diagnostic sensor shows when Home Assistant first saw
  the current fault since setup, in UTC. It clears with the fault.

**The cloud may keep reporting a fault after a refill.** While that happens,
the diagnostic stays on and another tank removal may go undetected. The
integration never resets the indication on a timer or cycles the machine.

### Sensors

| Entity                   | Description                                    |
| ------------------------ | ---------------------------------------------- |
| State                    | Current machine state (ready, warming, asleep) |
| Brew Temperature         | Current brew boiler temperature                |
| Brew Target Temperature  | Target brew boiler temperature                 |
| Steam Temperature        | Current steam boiler temperature               |
| Steam Target Temperature | Target steam boiler temperature                |
| Grind Size               | Current grinder setting                        |
| Auto-off Time            | Idle time before auto-sleep (minutes)          |
| Next Wake Time           | Next scheduled automatic wake time             |
| Wake Schedule            | Raw wake schedule summary                      |
| Temperature Unit         | Configured temperature unit                    |
| Timezone                 | Configured machine timezone                    |
| Remote Wake              | Whether remote wake is enabled                 |
| Last Paired              | Last cloud pairing timestamp                   |
| State Report Version     | Latest WebSocket state report version          |
| Firmware Version         | Installed firmware version (diagnostic)        |
| MCU Firmware Version     | Installed MCU firmware version (diagnostic)    |
| OTA Service Version      | Installed OTA service version (diagnostic)     |
| SOM Image Version        | Installed SOM image version (diagnostic)       |
| Errors Count             | Number of appliance errors reported            |

## Actions

You can call these actions (services) from scripts and automations or try one
in [Settings → Tools → Actions](https://my.home-assistant.io/redirect/tools_actions/).
Select YAML mode to paste an example. Replace the example entity IDs or
`YOUR_SERIAL_NUMBER` with the values for your machine.

### Entity actions

Use `target.entity_id` to select the control on the machine you want to change.
Find its entity ID under **Settings → Devices & services → Sage Coffee**.

| Target | Home Assistant action | Data |
| --- | --- | --- |
| Power | `switch.turn_on`, `switch.turn_off`, `switch.toggle` | No data required. Turn on to wake, turn off to sleep. |
| Work Light | `light.turn_on`, `light.turn_off`, `light.toggle` | For `light.turn_on`, optionally set `brightness_pct` from 1 to 100. The machine uses 10% steps. |
| Display Brightness or Volume | `number.set_value` | `value` from 0 to 100 in steps of 10 |
| Color Theme | `select.select_option` | `option` set to `dark` or `light` |
| Color Theme | `select.select_first`, `select.select_last`, `select.select_next`, `select.select_previous` | No data required. Next and previous also accept `cycle` to control wrapping. |
| Appliance Name | `text.set_value` | `value` containing the new name, up to 20 characters |

This turns the work light on at 60% brightness.

```yaml
action: light.turn_on
target:
  entity_id: light.oracle_dual_boiler_work_light
data:
  brightness_pct: 60
```

To set the volume, use the machine's Volume number entity.

```yaml
action: number.set_value
target:
  entity_id: number.oracle_dual_boiler_volume
data:
  value: 30
```

### Wake schedule actions

All three schedule actions use the machine's serial number in
`data.serial`. You can find it in the device information on the machine's
Home Assistant device page.

**When the machine is asleep, a schedule change can be queued until it wakes.**
In testing on an Oracle Dual Boiler, Home Assistant accepted a change while the
machine was asleep. The machine continued to report its old schedules until it
woke up. If you need immediate confirmation, make the change while the machine
is awake. Check **Wake Schedule** for the entries and **Next Wake Time** for
the next enabled wake time before retrying or making another edit.

The cloud writes the entire list at once. Avoid editing schedules in the app
and Home Assistant at the same time. If the integration cannot read a complete,
valid schedule list, the action fails without writing a replacement.

| Field | `sagecoffee.set_wake_schedule` | `sagecoffee.disable_wake_schedule` |
| --- | --- | --- |
| `serial` | Required | Required |
| `hours`, `minutes` | Both required. Use 0–23 and 0–59 in the machine's local time. | Supply both to match a time. Omit both and `days` to disable all schedules. |
| `days` | Optional list of `mon`, `tue`, `wed`, `thu`, `fri`, `sat`, `sun`. Defaults to every day. | Supply the full set of days with the time. A time alone matches a daily schedule. |
| `enabled` | Optional. Defaults to `true`. Use `false` to disable a matching entry or create a disabled one. | Omit this field. |

#### Add or update a wake schedule

This example sets a 07:30 weekday wake time. A matching time and set of
days updates the existing entry, including one created in the app. A different
time or set of days adds an entry. To move a wake time, disable the old entry
first, then set the new one.

```yaml
action: sagecoffee.set_wake_schedule
data:
  serial: "YOUR_SERIAL_NUMBER"
  hours: 7
  minutes: 30
  days: [mon, tue, wed, thu, fri]
  enabled: true
```

#### Disable one wake schedule

This disables only the weekday entry above. Other entries keep their current
settings. If nothing matches, the action leaves the list unchanged.

```yaml
action: sagecoffee.disable_wake_schedule
data:
  serial: "YOUR_SERIAL_NUMBER"
  hours: 7
  minutes: 30
  days: [mon, tue, wed, thu, fri]
```

#### Disable all wake schedules

Passing **only the serial number** disables every schedule on that machine.
The entries remain in the list so you can re-enable them individually with
`sagecoffee.set_wake_schedule`.

```yaml
action: sagecoffee.disable_wake_schedule
data:
  serial: "YOUR_SERIAL_NUMBER"
```

#### Remove one wake schedule

Use `sagecoffee.remove_wake_schedule` while the machine is awake. Provide the exact time and complete set of days. Omit days only for an every-day entry. For example, to remove the weekday entry above, use

```yaml
action: sagecoffee.remove_wake_schedule
data:
  serial: "YOUR_SERIAL_NUMBER"
  hours: 7
  minutes: 30
  days: [mon, tue, wed, thu, fri]
```

The action requires one unambiguous match and at least one other schedule. Disable the final entry if you need to stop it waking the machine. There is no remove-all action. Avoid concurrent edits.

Allow up to 90 seconds for confirmation after the request. If the first connection has no conclusive report after 15 seconds, the integration checks a fresh connection without repeating the removal. If confirmation times out, check the app and Wake Schedule before doing anything else. A change may already have reached the machine.

## Automations

These examples use Home Assistant's `configuration.yaml` format. Replace the
entity IDs and the example mobile notification action with your own.

### Wake the machine on weekday mornings

```yaml
automation:
  - alias: "Morning Coffee Warmup"
    triggers:
      - trigger: time
        at: "06:30:00"
    conditions:
      - condition: time
        weekday:
          - mon
          - tue
          - wed
          - thu
          - fri
    actions:
      - action: switch.turn_on
        target:
          entity_id: switch.oracle_dual_boiler_power
```

### Notification when machine is ready

```yaml
automation:
  - alias: "Coffee Machine Ready"
    triggers:
      - trigger: state
        entity_id: sensor.oracle_dual_boiler_state
        to: "ready"
    actions:
      - action: notify.mobile_app_your_phone
        data:
          message: "Coffee machine is ready!"
```

## Troubleshooting

### Authentication Issues

- Ensure your Sage/Breville account credentials are correct
- Try using the sagectl CLI tool to verify your credentials work
- Check that your machine is connected to WiFi and visible in the Sage/Breville app

### Device appears in app but not in integration

If you can see your machine in the official Sage/Breville mobile app but it's not appearing in Home Assistant:

- Check that you're using a **regular email and password account** for authentication
- Google account sign-in does not bind your identities between the app and the integration
- If you only have a Google account, consider creating a password-protected account through the Sage/Breville account settings and use that for Home Assistant

### Connection Issues

- The integration uses WebSocket for real-time updates; ensure your Home Assistant instance can reach `iot-api-ws.breville.com`
- Check Home Assistant logs for detailed error messages

### Machine Not Found

- Ensure your machine is paired with your Sage/Breville account
- Try re-pairing the machine using the official Sage/Breville app

## Removal

1. Go to **Settings** → **Devices & Services**
2. Find "Sage Coffee" and click on it
3. Click the three dots menu and select **Delete**
4. Confirm the uninstall prompt, or open **Settings** → **Marketplace** → **Sage Coffee** → **⋮** → **Uninstall**. On older versions using HACS, select **Sage Coffee** → **⋮** → **Remove** in HACS.
5. Restart Home Assistant if prompted

## Contributing

Contributions are welcome! Please open an issue or pull request on the [GitHub repository](https://github.com/simonjgreen/sageha).

Thanks to [b0dea, claesmathias and the other contributors](CREDITS.md) for their research and implementations.

## License

This project is licensed under the MIT License.

## Disclaimer

This is an unofficial integration. It is not affiliated with, endorsed by, or supported by Breville or Sage. Use at your own risk.
