# blood-pip

English | [简体中文](README.zh-CN.md)

A pip-shaped package manager for [Blood](https://github.com/anomalyco/blood)
ecosystem packages (**minimum Blood version: 0.0.21**; tested 0.0.21 / 0.0.22, pre-alpha).

## Blood version compatibility

Like Minecraft mods, each Blood version gets its own adapted release.
Pick the package build that matches your Blood toolchain:

| Blood version | Package release | Status |
|---|---|---|
| 0.0.21 | [v0.1.0-blood0.0.21](https://github.com/monikalnbo/blood-pip/releases/tag/v0.1.0-blood0.0.21) | ✅ tested ([CI](https://github.com/monikalnbo/blood-pip/actions)) |
| 0.0.22 | [v0.1.0-blood0.0.22](https://github.com/monikalnbo/blood-pip/releases/tag/v0.1.0-blood0.0.22) | ✅ tested ([CI](https://github.com/monikalnbo/blood-pip/actions)) |


Blood has no central registry: `blood pkg add github:owner/repo@tag`
fetches from Git. blood-pip fills the local/vendored workflow gap —
a local index, one-command install into `vendor/`, and automatic
wiring into `package.blood` + `workspace.blood` (Blood path
dependencies must be workspace members; blood-pip sets that up).

The tool itself is Python (build tooling that runs independently of
the Blood toolchain, like a bootstrapper). The libraries it installs
are pure Blood.

## Usage

```sh
python3 blood_pip.py list
python3 blood_pip.py search render
python3 blood_pip.py info blood_kit
python3 blood_pip.py install blood_kit --target my-app
python3 blood_pip.py install blood_graphics --target my-app
cd my-app && blood run
```

Verified session (example app using blood-kit math + blood-graphics render):

```text
$ blood-pip install blood_kit --target example-app
installed blood_kit 0.1.0 -> .../example-app/vendor/blood-kit (wired into package.blood, created workspace.blood)
$ blood-pip install blood_graphics --target example-app
installed blood_graphics 0.1.0 -> .../example-app/vendor/blood-graphics (wired into package.blood)
$ cd example-app && blood run
sqrt(2)=1.414213562373095 sin(pi/2)=1.0000000000000002 cross_z=1.0
wrote demo.ppm (320x240)
```

## Index

`index.json` next to the script (override with `$BLOOD_PIP_INDEX`)
lists packages: name, version, description, local path, GitHub repo,
license. Point it at your own folder of packages to run a private
index. When a package has a GitHub repo, the native
`blood pkg add github:owner/repo@tag` also works.

### Early launch incentive

As an early launch incentive for early contributors: **three merged
PRs = $0.50**. Submit three PRs across the five Blood ecosystem
packages (blood-kit, blood-graphics, blood-net, blood-agent,
blood-pip); only PRs that pass CI and are merged count, trivial or
spam PRs do not. Rewards are paid out together by the maintainer,
lnbo, on the project's first anniversary. To claim yours, email
3874471438@qq.com and confirm the payout channel privately — please
do not post payment details in PRs or issues.

## Limitations & compatibility

- Local index only: no remote registry protocol, no version solving,
  no lockfile beyond what Blood itself writes. Install replaces any
  existing `vendor/<folder>` copy.
- Targets must already be a Blood package (`blood new` first).
- Blood is pre-alpha; the `workspace.blood` wiring is verified on 0.0.21 and 0.0.22 (CI matrix); it follows the
  path-dependency rules and may need updates per release.

## Roadmap

- Remote index over HTTPS, version selection, `uninstall`, `freeze`

## License

APACHENC-1.0 (Apache License 2.0 + NO CLAUDE exclusion) — **source-available**,
not OSI open source. See [LICENSE](LICENSE).

## Contributing

Pull requests are reviewed before merge. A PR must pass CI, explain
what changed and why, and keep `index.json` in sync with the packages.
AI assistance is welcome — disclose it in the PR description.
