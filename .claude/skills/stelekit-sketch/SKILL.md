---
name: stelekit-sketch
description: Read, render (PNG/SVG/PDF), analyze, create and edit SteleKit sketches (floor plans, elevations, diagrams) with the `stelekit sketch` CLI, including tracing one from a photo. Use when the user mentions a SteleKit sketch or drawing, a page embeds `assets/stelekit-sketch/...`, or they want a photo or hand drawing turned into a sketch.
---

# SteleKit sketches

`stelekit sketch` runs headlessly from the installed desktop app. You cannot open the app, so **render and look** is how you check your work.

## Setup

```bash
brew list --versions stelekit      # installed version, without launching anything
timeout 30 stelekit sketch help
```

`help` must print `Usage: stelekit sketch <command>`. A release older than the one that added the subcommand opens the GUI instead: `brew upgrade stelekit`. From a SteleKit checkout, `scripts/sketch-cli <command>` is the same tool (JDK 21).

## Instructions come from the binary

Read these instead of relying on memory; they match the installed version:

| Command | Prints |
|---|---|
| `stelekit sketch skill` | full workflow: photo tracing, editing, provenance review, checklist. **Read before creating or changing a sketch.** |
| `stelekit sketch format` | file format, spec and edit operations |
| `stelekit sketch schema` | sheet JSON Schema |
| `stelekit sketch grid-script` | `grid.py`, a pixel grid overlay for photos |

## Core loop

1. Find the sheet: the page has `![sketch](../assets/stelekit-sketch/<slug>/preview.svg)`; the sheet is `<graph>/assets/stelekit-sketch/<slug>/sheets/*.v2.json`.
2. Copy it to a scratch folder. `describe` it and `render --out look.png`, then open the PNG.
3. Change it with `edit --dry-run`, then `edit --in-place`. Use a spec plus `build` only for new sketches: rebuilding discards what the owner drew.
4. Render again and compare. `validate` does not catch layout mistakes such as furniture in a door swing.
5. `place` it back with the same `--slug`, then check `git status` in the graph.

Tell the user what you estimated. Agent edits show an "AI" badge in the app until they accept them.
