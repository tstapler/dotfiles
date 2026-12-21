---
name: arch-local-repo-package
description: Ship a vendor .deb (or any software with no Arch package) to Manjaro/Arch
  as a real pacman package via Tyler's local [stapler] repo, so pamac/Discover install
  and update it. Use when asked to install a Debian-only app on Manjaro, add a package
  to the local repo, or make something "integrate with my arch machines".
---

# Ship a .deb to Manjaro via the local pacman repo

Pattern proven with `arch-packages/claude-desktop` (Anthropic ships only a .deb + apt repo).
Result: `pacman`, pamac tray and Discover see installs and updates like any repo package.

## Layout (all in ~/dotfiles)

| Piece | Path |
|---|---|
| Package sources | `arch-packages/<name>/PKGBUILD` (+ optional `update-pkgbuild`) |
| Builder (no root) | `stapler-scripts/local-repo-build --all \| <dir>...` |
| Repo | `/var/local/pacman-repo`, repo name `[stapler]` (never `local`: pacman reserves it) |
| Infra deploy | `bootstrap-pyinfra/deploys/local_repo.py` (repo dir, `pacman.conf` include, daily rebuild timer) |
| Per-app deploy | e.g. `deploys/claude_desktop.py` calls `local_repo()` then `install_from_local_repo("<name>")` |

## Steps for a new .deb

1. **Find the source of truth.** Read the vendor docs for the apt repo URL, then fetch
   `<repo>/dists/<suite>/<component>/binary-amd64/Packages`. Version, `Filename:` and
   `SHA256:` come from it; `Depends:`/`Recommends:` become pacman deps.
2. **Inspect before packaging** in a scratch dir (untrusted): `bsdtar -tf x.deb`, then extract
   `data.tar.*`. Check `ldd` on the main binary and read `postinst` (AppArmor, apt-source and
   MIME steps do not apply to pacman, which owns updates).
3. **Map deps** Debian to Arch names and verify each with `pacman -Si <name>`. Hard-require
   what the app needs to work; use `optdepends` for alternatives (keyring, portal backends).
4. **Write the PKGBUILD:**
   - `arch=('x86_64')`, `options=('!strip' '!debug')` for prebuilt binaries,
     `noextract=(<deb>)`, `source_x86_64` + `sha256sums_x86_64`.
   - `package()`: `bsdtar -xOf "$srcdir/<deb>" 'data.tar.*' | bsdtar -xf - -C "$pkgdir"`.
     bsdtar reads .deb directly and, under makepkg's fakeroot, keeps root ownership and
     setuid bits (verified: `chrome-sandbox` stays `-rwsr-xr-x root`).
5. **Auto-track upstream** with an executable `update-pkgbuild` that rewrites `pkgver`,
   `pkgrel=1` and the sha256 from the Packages index (`sort -V`, not file order; vendors
   change version schemes). Print nothing when already current. Add a test using a fixture
   index via an env override (see `bootstrap-pyinfra/test_claude_desktop.py`).
6. **Build:** `stapler-scripts/local-repo-build arch-packages/<name>`. It uses
   `makepkg -f -d` (`-d`: runtime deps aren't needed to repackage a prebuilt binary, and
   makepkg would otherwise refuse), `PKGDEST=<repo>`, then `repo-add -R`. Re-runs skip
   versions already in the repo.
7. **Wire the deploy:** a pyinfra deploy that calls `local_repo()` and
   `install_from_local_repo("<name>")`, then add it to `main.py`. Host-level needs pacman can't
   express (groups, kernel modules) go in the deploy.
8. **Verify:** `pacman -Qpi`/`-Qpl` on the built file; to prove pacman reads the repo without
   root, copy `stapler.db.tar.zst` to `<scratch dbpath>/sync/stapler.db` and run
   `pacman --config <scratch.conf> -Si stapler/<name>`.

## Gotchas

- **Replacing an existing package** (AUR build, unofficial AppImage): same pkgname upgrades in place via
  `pacman -U --needed`. A different pkgname that `Conflicts`/`Provides` yours must be removed first or
  `--noconfirm` answers the conflict prompt "no" and aborts: pass `replaces=(...)` to
  `install_from_local_repo`.
- Second proven example: `arch-packages/google-chrome` (Google's index lists one release per package, so
  the updater parses `<pkgver>-<debrev>`).

- **Never `pacman -Sy <pkg>`** or `-Sy` alone: unsupported partial upgrade; it broke the
  homebrew deploy (openssl 4.x vs 3.x-linked packages). First install uses `pacman -U`;
  later updates come through `pacman -Syu`/pamac.
- **`pyinfra --dry` still runs `shell_capture` mutations.** Queue builds and installs with
  `server.shell` (as `local_repo.py` does); use `shell_ok` only for read-only facts.
- Build tooling needs `base-devel` and `libarchive`; the deploy installs them. `makepkg` runs
  as the user, never root.
- Only x86_64 is packaged; add `source_aarch64` etc. only with verified Arch dep names.
- The `.deb` license is vendor-proprietary: use `license=('LicenseRef-<vendor>')` and keep
  the repo local; never publish the built package.
- Updates surface after pamac/Discover refresh their databases. `local-repo-build` also
  sends a `notify-send` when it publishes a new version.
