# Art

Photos for blueprints, kept here until their blueprint moves to format 4
(SCHEMA.md, "Format 4") and names one. `scripts/release.sh` packs only
`blueprints/`, so nothing here is published, and `build-index.py` refuses a
`photo.jpg` beside a `blueprint.yaml` that doesn't name it.

Per blueprint, `art/<namespace>/<slug>/`:

- `photo.jpg`: ready to ship. 512×512 baseline JPEG, under 256 KB, no
  metadata. At format 4 it moves to `blueprints/<namespace>/<slug>/photo.jpg`.
- `original.jpg`: the source image, for a re-crop.

Original art only: no real person's likeness, no well-known character.
