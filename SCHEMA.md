# The blueprint format

A blueprint is one YAML file holding an agent's **job**: what any copy of
the agent would be, and nothing about anyone who runs it. Every file starts
with its **kind** and that kind's **format** version. Keeps read the kinds
and formats they know and refuse everything else by name.

| Kind | Formats keeps read | What it is |
|---|---|---|
| `agent` | `1`, `2`, `3`, `4`, `5` | One agent's job layer |

Other kinds (a bundle of agents, a household recipe, a routine) may come
later, each with its own format numbering.

## Strict by design

- **An unknown field is refused**, at every level. A field added later
  (perhaps carrying something sensitive) never passes through an older keep
  silently: additions bump `format`.
- **A file without `kind` is refused.** Hearth's old proposal format
  (`blueprint_schema: 1`, `items:`) is retired, and such a file is refused
  as "made for Hearth's old blueprint format".
- **A file is at most 64 KB**, one YAML document. Beside it sits nothing
  else, except a format-4 blueprint's `photo.jpg`.
- **A blueprint never grants.** Its `asks` are what the agent will ask for,
  written down ahead of time, each with why. The owner decides, on their
  keep, at review. A declared risk (`risk:`) is an unknown field: the keep
  decides risk, not the file.

## `kind: agent`, `format: 1`

```yaml
kind: agent
format: 1
id: sourcecmd/researcher          # <author namespace>/<slug>, lowercase; sourcecmd/ is Source Cmd's
version: 1.0.0                    # semver, the blueprint's own
display_name: Researcher          # at most 60 characters
summary: Digs into a question across the web and reports back with sources.   # at most 300
tags: [research, writing]         # lowercase words and dashes; at most 12
author: Source Cmd
apps: [loop, hearth]              # which apps list it: loop, hearth, or both
min_keep_version: 0.9.0           # optional

agent:                            # the job layer, field for field
  name: Researcher                # suggested; the owner can change it at review
  persona: |                      # optional; the agent's voice and character (at most 4 KB)
    Curious, precise, a little dry.
  job: Researcher                 # the job title (at most 120)
  instructions: |                 # how it does the job, as Markdown (at most 32 KB)
    You research questions for the person who asks...

personal_hints:                   # questions for "What <name> should know about you"; never answers
  - What you already know about the subject, so it doesn't start from zero.

runs_on:
  harnesses: [claude-code, codex] # preference order; the keep falls back to what it has
  model: capable                  # economical | capable; omit for the keep's default
  prefer_models:                  # optional, exact, per harness, best first
    claude-code: [claude-sonnet-5-5]

skills: []                        # formats 1 to 4 only: none was ever published,
                                  # and format 5 lists catalog modules instead

asks:                             # what it would ask for, each with why
  tools:
    - tool: WebSearch
      why: Finds sources.
    - tool: Bash
      pattern: npm test           # optional: narrows the tool to one command
      why: Runs the tests before it says it's done.
  network:                        # exactly one of: open: web | host: <name> | category: <name>
    - open: web
      why: Follows sources wherever they are.
  own_folder:                     # read, or read and change, files in its own folder
    access: read-write            # read | read-write
    why: Keeps its notes and drafts.
  folders:                        # a folder the owner picks at review: a label, never a path
    - access: read
      label: Your reading notes
      why: Reads what you've already gathered.

needs:                            # plugins it uses, by catalog name; never installed by the blueprint
  plugins:
    - plugin: sourcecmd/home-assistant
      actions: [turn_on]
      why: Turns the lights on when asked.
      optional: true              # works without it
```

Required: `kind`, `format`, `id`, `version`, `display_name`, `summary`,
`author`, `apps`, `agent.name`, `agent.job`, `agent.instructions`, and a
`why` on every ask. Everything else is optional.

YAML reads `key: value` inside a list item as a mapping, so quote a hint or
a `why` that contains `: ` (`- "How patient you are: when you'd want the
money back."`).

### What the asks mean on a keep

- **Tools** become allow rules for that tool (narrowed by `pattern`) if the
  owner ticks them at review.
- **`network: open: web`** is any public website: one bare `Network` rule.
  It never reaches the owner's home network, loopback or cloud metadata
  addresses; the keep refuses those whatever the rules say.
- **`own_folder`** is the file tools inside the agent's own folder, bounded
  by its sandbox wall.
- **`folders`** open a folder picker at review; the file names a label only.
- **Plugins** are a separate install with their own review.
- **`grant`** on a plugin (format 2, D-420; keeps that read only format 1
  skip the blueprint): the level the job asks for on a connection of the
  plugin, `reads` (the default: its read verbs run freely, anything that
  changes asks the owner each time) or `everything` (every verb runs
  without asking; its `why` must say what it changes). The review line
  is never pre-ticked; the owner picks a connection and may lower the
  level, never raise it.
- **`manage`** (added to format 1 on 2026-10-09; older keeps skip a
  blueprint that has it): rights over the owner's other agents, by action:
  `agent.create`, `agent.update` (name, persona, job and model),
  `agent.add_to_chat` (add the owner's agents to a Loop conversation the
  agent is in), `agent.sleep`, `agent.wake`, `agent.retire`. Each `{action,
  why}`; each action once. Never pre-ticked; ticked, it becomes the keep's
  rule for that action on every agent of the owner's space (and lets the
  matching `keepcmd` command through, so the keep's own check decides).
  Without a tick, each such step asks the owner.

  **`space.survey`** (D-575, D-576; Keep Cmd 0.1.91 reads it, and older
  keeps refuse it, so set `min_keep_version`) is the chief of staff's
  read of the owner's setup: agents, Keeps, connections, plugins, the
  catalogs, the names of keys and sign-ins, and rules, never key values,
  owner's notes or chats. Unlike the others it's ticked at review, and
  ticked it's a line on the agent made from the blueprint (not on the
  chief of staff role), on the owner's requests only. Unticked, each
  survey asks.

  ```yaml
  asks:
    manage:
      - action: agent.create
        why: Makes the agents people ask it for.
  ```

### Format 3: how it takes part in chats

Format 3 (D-469) adds two optional fields under `agent:`. Keeps that read
only formats 1 and 2 skip the blueprint.

```yaml
agent:
  name: Flava Flave
  hears: everything      # mentions (the default) | everything
  shows_working: false   # true (the default) | false
```

- **`hears: everything`**: a message nobody addressed to the agent may
  still wake it, so it can join in on its own. The keep hands it the
  overheard lines only after a short lull, at most once every few minutes
  per chat, only for a person's message (never an agent's), and never when
  an agent spoke last. The agent may stay silent, and its instructions
  should say when to.
- **`shows_working: false`**: its chats never see "… is working" while it
  works. Turns the keep hands it without anyone asking never show it
  anyway.

Neither is an ask: they grant nothing. The review shows them as plain
lines, and the owner can change both later (the agent's settings, or
`keepcmd hub agent set <agent> --hears … --shows-working …`). Loopy, the
keep's helper, always answers only when mentioned.

The catalog's agents are reasonably permissive for now: the review
pre-ticks reads-only tools, the open web and the agent's own folder. A
folder the owner must pick, plugins and anything the keep considers
sensitive (a shell, a write outside its folder) stay unticked.

### Format 4: a photo, a voice, and a household's screens and speakers

Format 4 (D-473) adds a photo, the voice a household talks to it with, and
two household needs. Every addition is optional. Keeps that read only
formats 1 to 3 skip the blueprint, and each field below is refused, as an
unknown field, in a blueprint of an older format.

```yaml
kind: agent
format: 4
photo: photo.jpg                  # the file beside blueprint.yaml; nothing else

voice:                            # household only; Loop ignores it
  wake_word: Hey Gusto            # a suggestion, shown at setup; at most 40 characters
  fallback_wake_word: Hey Jarvis  # one of Home Assistant's built-in wake words

needs:
  displays:
    why: Shows recipe cards and technique videos while you cook.
  voice:
    why: Built to be talked to hands-free in the kitchen.
  plugins: [...]                  # as before
```

- **`photo`** is always `photo.jpg`, at
  `blueprints/<namespace>/<slug>/photo.jpg`. It must be a **baseline**
  (not progressive) JPEG, **exactly 512×512**, **at most 256 KB**, 8-bit,
  grey or colour, with **no metadata**: no EXIF, XMP, ICC profile, IPTC,
  comment, JFIF thumbnail or any other APPn segment (a bare JFIF header is
  fine), and nothing after the image's end. `exiftool -all=` or
  ImageMagick's `-strip -interlace none` gives one. The index lists its
  sha256 beside the YAML's, so the signature covers it, and the release's
  `catalog.tar.gz` carries it. A `photo.jpg` without `photo:` in the file,
  or `photo:` without the file, is refused. The keep sets it as the
  agent's default photo; the owner may change it.
- **Review rule for photos (the reviewer checks; no lint can):** original
  art only. **No real person's likeness**, a `persona` blueprint's
  included, and **no well-known character** (from film, TV, games, books,
  comics or brands).
- **`voice.wake_word`** is the wake word the job suggests, at most 40
  characters on one line. The keep never sets it: it lives in Home
  Assistant, where a custom one means training an openWakeWord model. It
  appears on the review as a hint.
- **`voice.fallback_wake_word`** is what works until then, and must be one
  of Home Assistant's built-in wake words, spelled exactly: `Okay Nabu`,
  `Hey Jarvis`, `Hey Mycroft` or `Alexa`. Those four ship with both the
  openWakeWord add-on and on-device microWakeWord (Voice PE), so the hint
  holds on either kind of speaker. openWakeWord's `Hey Rhasspy` isn't on
  the list: microWakeWord doesn't have it.
- **`needs.displays`** and **`needs.voice`** each hold only a `why`, a
  short line (at most 300 bytes), and are review lines for a household:
  whether it has a screen, and whether Home Assistant is connected. They
  never block a create. `needs.voice` also adds "Reachable by voice" for
  the owner, pre-ticked; unticked, the agent isn't published for voice.

### Format 5: catalog modules, and no restated mechanics

Format 5 (D-474 phase 5) lists the **catalog modules** the job uses, in
place of `skills`, which it took over. Keeps that read only formats 1 to 4
skip the blueprint. Every format-4 field is read as before.

```yaml
kind: agent
format: 5
min_keep_version: 0.1.58

modules:                          # at most 32, each module once
  - module: sourcecmd/step_by_step  # <namespace>/<slug>, from the plugin catalog
    version: 1.0.0                  # semver; the agent is pinned to it
  - module: sourcecmd/timeline
    version: 1.0.0
```

- **A catalog module** is a reusable way of doing a kind of job (walking
  someone through steps, keeping a list, booking on the owner's behalf),
  published in the signed plugin catalog (`SourceCmd/keepcmd-plugins`,
  `modules/`). Its essentials go into the agent's startup instructions
  under "Ways of working", and it ranks with the job. It grants nothing,
  so it's no ask: the review lists it, and the keep pins the agent to the
  version named. A module the keep doesn't have is left out at create
  ("not on this Keep yet; skipped"). The owner can add or remove modules
  on any agent later.
- **`skills:` is refused at format 5**, by name: `field "skills" isn't
  read from format 5: catalog modules are listed under modules`.
  `modules:` in an older format is an unknown field.
- **No restated mechanics.** How to use what the keep provides (screens,
  speakers, chats, files, connections, approvals) is taught by the keep's
  own **built-in modules**, which ship with Keep Cmd and change with it.
  A job says what it does with them, never how the keep works: "put the
  recipe card on the kitchen screen", not the command that does it. From
  format 5, the lint refuses a `persona` or `instructions` that names a
  `keepcmd` command a built-in module teaches:

  | Command | Taught by |
  |---|---|
  | `keepcmd display publish`, `clear`, `scroll`, `query`, `list` | `output.screens` |
  | `keepcmd voice handoff` | `channel.voice` |
  | `keepcmd presence assert` | `channel.voice.shared` |
  | `keepcmd resource invoke` | `resource.connections` |
  | `keepcmd acquire` | `core.permissions` |
  | `keepcmd survey`, `keepcmd plan propose`, `status`, `withdraw` | `role.chief_of_staff` |

  The list is the keep's (`blueprintcheck -mechanics` prints it), checked
  in as `scripts/mechanics.json`; regenerate it when the keep's list
  changes. Commands no built-in module teaches yet (`keepcmd hh agent …`,
  `keepcmd chat add-agent`) are still the job's to explain.

### Format 6: the agent's bio

Format 6 (D-506) adds `agent.bio`: a short "who is this" that the people
in the agent's chats see when they tap it. Keeps that read only formats
1 to 5 skip the blueprint (Keep Cmd 0.1.66 reads format 6). Every format-5
field is read as before; `bio` in an older format is an unknown field.

```yaml
kind: agent
format: 6
min_keep_version: 0.1.66

agent:
  name: Rally
  persona: |
    ...
  bio: >-
    Books courts at its owner's racquet club. Ask it for squash at 6
    tomorrow and it finds an open court and books it.
  job: Court booker
```

- **Written for the others in the chat,** not for the agent: its persona
  and what it's for, in a sentence or two. Never its instructions, and
  nothing of its harness, model or what it can reach.
- **Plain text, one paragraph,** at most 280 characters as the keep
  keeps it: controls and direction-flipping characters dropped, every
  run of whitespace (line breaks included) one space. Optional.
- **The keep sets it at create.** An agent made earlier keeps its own bio
  (none, or what its owner wrote) until its owner changes it.

### What a blueprint never contains

There is no field for any of these, so they can't be written:

- **Where and how it runs:** a space, host, folder path, who may talk to it,
  rules, connections, plugin configuration, secrets, schedules, any keep id.
- **Anything personal:** the owner's notes, the agent's memory, its files,
  transcripts, history, attachments.
- **Code:** no scripts, binaries or hooks. Catalog modules and plugins are
  named by catalog slug.
