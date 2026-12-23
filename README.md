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
- **Wake Schedule**: See when your machine is next scheduled to switch on automatically
- **Firmware Version**: Check the installed firmware version from the device page

## Supported Machines

This integration uses the [sagecoffee](https://github.com/simonjgreen/sagecoffee) library and supports WiFi-connected Sage/Breville machines. At time of publication this is only:

- Sage/breville Oracle Dual Boiler (BES995)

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

For each coffee machine, the integration creates:

### Switch

| Entity | Description                               |
| ------ | ----------------------------------------- |
| Power  | Turn the machine on (wake) or off (sleep) |

### Text

| Entity | Description                               |
| ------ | ----------------------------------------- |
| Name   | Set appliance name                        |

### Select

| Entity | Description                               |
| ------ | ----------------------------------------- |
| Theme  | Set theme (dark/light)                    |

### Light

| Entity     | Description                                      |
| ---------- | ------------------------------------------------ |
| Work Light | Cup warmer illumination — on/off with brightness |

### Number

| Entity             | Description                       |
| ------------------ | --------------------------------- |
| Display Brightness | Set display brightness percentage |
| Volume             | Set volume level percentage       |

### Connection diagnostics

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
| Theme                    | Display theme (dark/light)                     |
| Display Brightness       | Display brightness percentage                  |
| Grind Size               | Current grinder setting                        |
| Volume                   | Volume level percentage                        |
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

### Add or update a wake schedule
```yaml
action: sagecoffee.set_wake_schedule
data:
  serial: YOUR_SERIAL_NUMBER
  hours: 7
  minutes: 30
  days:
    - mon
    - tue
    - wed
    - thu
    - fri
```

This action preserves schedules created in the app. A matching time and set of days updates the existing entry. A different time or set of days adds a schedule, so disable the old entry first if you want to move it.

The `days` field is optional. If omitted, the schedule runs every day. The `enabled` field (default `true`) can be set to `false` to create a disabled schedule.

### Disable wake schedules

Pass the original time and days to disable just that schedule. Omitting the days
matches a daily schedule. If nothing matches, the machine receives no change.

```yaml
action: sagecoffee.disable_wake_schedule
data:
  serial: YOUR_SERIAL_NUMBER
  hours: 7
  minutes: 30
  days: [mon, tue, wed, thu, fri]
```

Passing **only the serial** still disables every schedule on that machine.

```yaml
action: sagecoffee.disable_wake_schedule
data:
  serial: YOUR_SERIAL_NUMBER
```

Both actions require a complete schedule list from the machine. If that list
is missing or invalid, the action fails without overwriting any schedules.

## Automations

Here are some example automations you can create:

### Wake up machine before your morning alarm

```yaml
automation:
  - alias: "Morning Coffee Warmup"
    trigger:
      - platform: time
        at: "06:30:00"
    condition:
      - condition: time
        weekday:
          - mon
          - tue
          - wed
          - thu
          - fri
    action:
      - service: switch.turn_on
        target:
          entity_id: switch.oracle_dual_boiler_power
```

### Notification when machine is ready

```yaml
automation:
  - alias: "Coffee Machine Ready"
    trigger:
      - platform: state
        entity_id: sensor.oracle_dual_boiler_state
        to: "ready"
    action:
      - service: notify.mobile_app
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

## License

This project is licensed under the MIT License.

## Disclaimer

This is an unofficial integration. It is not affiliated with, endorsed by, or supported by Breville or Sage. Use at your own risk.
