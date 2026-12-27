# Credits

Thanks to [b0dea and the contributors to their fork](https://github.com/b0dea/sageha/blob/a8970e7/CREDITS.md) for sharing their findings and code. This integration keeps the existing Sage Coffee domain, account stream and entity IDs.

- [Remote power-on](https://github.com/b0dea/sageha/blob/a8970e7/custom_components/sagecoffee/switch.py) and [machine settings](https://github.com/b0dea/sageha/blob/a8970e7/custom_components/sagecoffee/select.py) informed the command checks in [sagecoffee](https://github.com/simonjgreen/sagecoffee) and two optional selects here.
- [claesmathias](https://github.com/claesmathias) contributed [warm-up Live Activities](https://github.com/b0dea/sageha/blob/a8970e7/custom_components/sagecoffee/live_activity.py). Our implementation uses opt-in Companion targets, opaque tags and the same measurements as the optional sensors.
- [SageHA #66](https://github.com/simonjgreen/sageha/pull/66) by claesmathias and [#62](https://github.com/simonjgreen/sageha/pull/62) by ITSpecialist111 provided research on schedules, faults and water alerts. This release retains the existing alerts and adds diagnostic labels and single-entry schedule removal.

The [MIT license and notices](custom_components/sagecoffee/LICENSE) accompany the release archive.
