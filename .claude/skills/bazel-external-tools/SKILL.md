---
name: bazel-external-tools
description: Use when a Bazel build, test or CI job depends on a program from the host (apt-get/brew install, exec.LookPath, t.Skip "not installed", use_default_shell_env) such as ffmpeg, tesseract, jq or shellcheck; when Bazel builds are slow because third-party tools compile from source; when choosing how to ship a tool for linux and macOS on x86_64 and arm64 (universal packages included); or when adding, updating or consuming a tool in tstapler/bazel-toolbox.
---

# External programs in Bazel

Shared tools live in the public repo `tstapler/bazel-toolbox` (local clone:
`~/code/github.com/tstapler/bazel-toolbox`). Add a tool there once; do not pin it
separately in each repo.

## Rules the owner has set

- Every tool works on **all four platforms**: linux and macOS, x86_64 and arm64. arm64
  is not optional. `tests/platform_coverage_test.sh` enforces that pins exist; only CI on
  all four runners shows that they work.
- **Find a published multi-platform binary first.** Compiling is the last resort, and
  nothing third-party should compile again on every machine.

## Where to get a tool: take the first that works

1. **A maintained ruleset already covers it** (`rules_playwright`, `rules_nodejs`,
   language toolchains).
2. **The publisher ships static binaries or a universal package**: add it to
   `multitool.lock.json` (`rules_multitool`).
3. **conda-forge has it** (anything with shared libraries or data files): add it to
   `conda/`. Check coverage:
   `curl -s https://api.anaconda.org/package/conda-forge/<name> | jq '.latest_version as $v | $v, ([.files[]|select(.version==$v).attrs.subdir]|unique)'`
   (`noarch` covers every platform).
4. **Build once, publish, pin** (below).
5. **Build from source in the consumer** (BCR module or `rules_foreign_cc`, as
   stapler-squad does for tmux): only with a remote cache, and say what it costs.

### Alternatives considered for rung 3

| Project | Why it is not the default |
|---|---|
| Google distroless / `rules_distroless` | Debian packages for Linux images; no macOS |
| `rules_apko` (Wolfi/Alpine) | Linux images only |
| `rules_nixpkgs` | Covers Linux and macOS with a binary cache, but needs Nix on every machine |
| Bazel Central Registry modules | Compile from source; some build only a library (`librsvg` has no `rsvg-convert`) |

## Publisher binaries (`multitool.lock.json`)

- Take URL and sha256 from the publisher: the release asset `digest`
  (`gh api repos/<o>/<r>/releases/latest`) or its `.sha256` file. Hash a download
  yourself only when neither exists; if there is a signature instead (libwebp's `.asc`),
  verify it first.
- **Check the glibc floor of linux binaries.** Upstream `resvg` 0.50.0 needed
  GLIBC_2.43: it passed on a rolling-release workstation and failed on Ubuntu 24.04.
  `objdump -T <bin> | grep -o 'GLIBC_[0-9.]*' | sort -uV | tail -1`. Too new: use rung 3.
- **Pin only URLs that stay up.** No `latest` URLs; some projects prune dated builds.
- Add the name to `TOOLS` in `tools/BUILD.bazel` and a case to `tests/BUILD.bazel`.
- Bulk update: `bazel run //tools:multitool -- --lockfile $PWD/multitool.lock.json update`.
  It hashes whatever it downloads without comparing the publisher's digest, and keeps the
  old entry on a per-platform error. Read its output, check the new hashes against the
  release digests, and update `cwebp` (not on GitHub) by hand.

### Universal packages

One macOS artifact can serve both CPUs (hugo ships only `*_darwin-universal.pkg`).

- Pin it **twice**, `"cpu": "arm64"` and `"cpu": "x86_64"`, with the same URL and sha256.
- `.pkg` files use `"kind": "pkg"` with `"file": "Payload/<binary>"`. Extraction needs
  `pkgutil`, so only a macOS runner can prove it works. On linux the fetch skips silently.
- A universal archive (not a `.pkg`) is an ordinary `archive` entry listed twice.
- Prefer a universal package over compiling, and run CI on both mac CPUs (`macos-15`,
  `macos-15-intel`) since one passing says nothing about the other.
- `tstapler/gha-actions/setup-bazel` has no macOS x86_64 build before
  [gha-actions#5](https://github.com/tstapler/gha-actions/pull/5). Until a SHA containing it is
  pinned, install bazelisk by checksum on `macos-15-intel`, as the toolbox's `ci.yml` does.

## conda-forge (`conda/`)

Binaries for all four platforms, with every dependency locked by sha256. The toolbox's
own `conda/extension.bzl` only downloads and unpacks them. A normal conda install also
rewrites the build machine's paths inside the files; this does not, so each such path has
to be covered in the launcher.

1. Add a feature and an environment to `conda/pixi.toml` (one environment per tool, so a
   consumer downloads only that tool's dependencies).
2. Add the executables to `conda/tools.json`. `env` points at packaged data, relative to
   the environment (`TESSDATA_PREFIX`, `TERMINFO_DIRS`, `SSL_CERT_FILE`); `fontconfig` or
   `font_files` restrict text rendering to packaged fonts (add `fonts-conda-forge`).
3. Run `conda/update.sh` (uses the pinned pixi) and commit `pixi.lock` and
   `conda.lock.json`.
4. Add the name to `CONDA_TOOLS` in `tools/tools.bzl` and write a test that does real work.

What the unrewritten paths break, and the cover for each:

| Symptom | Cover |
|---|---|
| macOS `dyld: Library not loaded: .../_h_env_placehold...` | launcher sets `DYLD_FALLBACK_LIBRARY_PATH` |
| TLS `certificate verify failed` | `SSL_CERT_FILE` (`tesseract`'s libcurl ignores it: URL input unsupported) |
| Blank or boxed text, yet exit 0, when the host lacks fonts | packaged fonts only; test by OCR |
| Data or terminfo not found | `env` entry, made absolute |

Writing a launcher for such a tool:

- resvg skips symlinked files when scanning a font directory, so pass each font file, and
  add default flags only where the caller gave none (it rejects a repeated flag).
- Do not source `runfiles.bash` into the tool's environment: it exports `RUNFILES_DIR`,
  and a second tool started from the first then looks in the wrong tree.
- Test from a genrule too. Tests have an absolute `RUNFILES_DIR` and hide relative-path bugs.
- Packaged `SSL_CERT_FILE` also reaches child processes; a corporate CA needs
  `TOOLBOX_SSL_CERT_FILE`.
Limits: glibc 2.28 or macOS 13 minimum (`system-requirements` in `pixi.toml`). Pick licence
variants explicitly (`ffmpeg` with `build = "gpl*"` for libx264).

## Build once, publish, pin

For a tool, or one library inside a conda environment, that no binary source gets right.
Replace the smallest piece: rebuilding `libvpx` alone (13 s) fixed `ffmpeg` without building
`ffmpeg`. Working example: `libvpx/build.sh`, `.github/workflows/libvpx.yml`,
`conda/overlay.lock.json` in the toolbox.

- Build in a digest-pinned `manylinux_2_28` container from checksum-verified source, and fail
  the build unless the result has what you built it for (SIMD, glibc floor).
- Copy the replaced package's **compiler and linker flags**, not only its configure flags. The
  first `libvpx` build silently dropped the stack protector and full RELRO.
- A tag publishes the release (`<tool>-<version>-<revision>`). Never overwrite an asset; bump
  the revision. Pin the sha256 of the asset CI published.
- An overlay pin names the package it replaces, and the build fails when the lock moves off it.
- Publishing makes the owner the redistributor: include every licence and notice (including
  vendored code such as x86inc) and, for GPL or LGPL code, the matching source.

## Caching: do not rebuild the universe

| Layer | Saves | How |
|---|---|---|
| Prebuilt pins (rungs 1-4) | compiling third-party code at all | the ladder above |
| Repository cache | re-downloading archives | on by default locally; `setup-bazel` caches it in CI |
| Disk cache | re-running actions across checkouts | `--disk_cache`; `setup-bazel` `disk-cache: 'true'` |
| Remote cache | rebuilding across machines and CI jobs | `tstapler/bazel-cache-proxy`, passed as `setup-bazel`'s `remote-cache` |

In CI use `tstapler/gha-actions/setup-bazel` (pin by SHA), one `cache-key` per runner,
and `cache-save` only on the main branch.

`remote-cache` only passes the URL to Bazel. The proxy needs its own steps: export the
Actions runtime credentials, start `serve`, wait for `/healthz`, and flush afterwards
(`docs/how-to/use-in-github-actions.md` in `bazel-cache-proxy`). Untrusted pull requests
must not write to it: set `BAZEL_CACHE_PROXY_UPLOAD=false` and `remote-upload: 'false'`. Before blaming a slow build on cache misses,
check what actually compiled: `bazel aquery` or the profile (`bazel-perf` skill).

## Consume from a repo

A workflow made of shell scripts needs no Bazel dependency: use the
`tstapler/bazel-toolbox/setup-tools@<full sha>` action with `tools: jq tesseract`, which puts
wrappers on `PATH`. It ignores the caller's bazelrc and caches only hash-checked downloads
(`--repo_contents_cache=`; the extracted-repository cache is not verified). In a Bazel repo:

```starlark
bazel_dep(name = "bazel_toolbox", version = "0.1.0")
git_override(
    module_name = "bazel_toolbox",
    remote = "https://github.com/tstapler/bazel-toolbox.git",
    commit = "<full sha>",
)
```

Refer to `@bazel_toolbox//tools:<name>`. Only the tools you build get downloaded.

- Build action: list it in `tools`, call it with `$(execpath ...)`.
- Test: put it in `data`, pass `env = {"JQ_BIN": "$(rlocationpath @bazel_toolbox//tools:jq)"}`
  and resolve it with the runfiles library. Keep a `LookPath` fallback only for non-Bazel
  runs, and make the Bazel run fail, not skip, when the tool is missing.

## Pitfalls

- **A passing build can still be much slower.** conda-forge's x86 `libvpx` has no SIMD
  (0 AVX instructions in 1.13.1 to 1.17.0), so VP9 encoding took about 4x longer than with
  Ubuntu's `ffmpeg`; the toolbox overlays its own build. Before replacing a host codec or math
  library, time the real job, and check `objdump -d <lib> | grep -c %ymm`.
- **Check TLS defaults before taking a "portable" build.** `jellyfin-ffmpeg` is fast on all
  four platforms but does not verify certificates by default, so it was rejected.
- `rules_multitool` registers only its default hub. A named hub needs
  `register_toolchains("@<hub>//toolchains:all")`, or every target fails with
  `No matching toolchains found`. Keep the `multitool` repo `bazel mod tidy` adds.
- A tool missing a platform breaks `bazel test //...` there even if its test is marked
  incompatible, because the public alias still gets analyzed.
- `sh_test` `args` are shell-split: quote an expected string containing spaces.
- Some `.conda` packages are metapackages with an empty payload, which Bazel refuses to
  extract; the extension checks `info/paths.json` first.
- A `--version` test proves the download runs, not that it does the job. Add an
  end-to-end test for tools with codecs, plugins or data (`tests/media_test.sh`).
- A local pass proves one platform. Do not call a pin done before CI passes on all four.
- Executing a freshly downloaded binary by hand may be refused by the agent sandbox.
  Report it; do not move the same execution into a repository rule.

## Migrating a host dependency

Find them: `grep -rnE 'apt-get install|brew install' .github/` and
`grep -rn 'LookPath\|not installed' --include='*_test.go' .`. Move one tool per PR:
add the dependency, switch the callers, delete the CI install line, and confirm the
test ran instead of skipping.
