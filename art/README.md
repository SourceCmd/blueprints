# Art

Photos for blueprints, kept here until blueprint format 4 (source-cmd#1543)
lets a blueprint carry one. `scripts/release.sh` packs only `blueprints/`,
so nothing here is published, and `build-index.py` refuses any file beside a
`blueprint.yaml` until then.

Per blueprint, `art/<namespace>/<slug>/`:

- `photo.jpg`: ready to ship. 512×512 baseline JPEG, under 256 KB, no
  metadata. At format 4 it moves to `blueprints/<namespace>/<slug>/photo.jpg`.
- `original.jpg`: the source image, for a re-crop.

Original art only: no real person's likeness, no well-known character.
