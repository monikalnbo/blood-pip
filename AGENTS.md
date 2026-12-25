# blood-pip — agent guide

Package manager for Blood ecosystem packages: local index, one-command
install into vendor/, automatic package.blood + workspace.blood wiring.

- Minimum Blood version: 0.0.21 (tested 0.0.21 / 0.0.22, pre-alpha).
- Tool is Python 3 (blood_pip.py), libraries it installs are pure Blood.
- Commands: list / search <text> / info <name> / install <name> --target <app>.
- Index: index.json (override $BLOOD_PIP_INDEX). Packages are big
  module-exported bundles: blood_kit, blood_graphics, blood_net, blood_agent.
- Blood path deps must be workspace members; install creates workspace.blood.
- License APACHENC-1.0 source-available.
