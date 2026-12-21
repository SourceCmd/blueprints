# Source Cmd blueprints

The Source Cmd catalog of **blueprints**: ready-made agents you can create
on your own keep. A blueprint is an agent's job (its name, persona, what it
does and how, what it runs on, and what it would ask you for and why) as one
small YAML file. Nothing in it is about you: what you tell an agent, what it
learns and where it runs stay on your keep.

Keeps fetch this catalog from **https://keepcmd.com/blueprints/**, check its
signature against the keys compiled into Keep Cmd, and let you browse it on
your own keep, so nobody learns which blueprints you looked at.

## The catalog

| Blueprint | Job | What it is |
|---|---|---|
| `sourcecmd/dolly-o` | Macro Long Short Advisor | An AI persona inspired by Ray Dalio's public thinking |
| `sourcecmd/crug-man` | Economic Sophist | An AI persona inspired by Paul Krugman's public writing; the panel's heel |
| `sourcecmd/ludwig` | Economist | An AI persona inspired by Ludwig von Mises |
| `sourcecmd/petey-j` | Macro Trader | An AI persona inspired by Paul Tudor Jones's public talks on trading |
| `sourcecmd/warn-buffet` | Value Investor | An AI persona inspired by Warren Buffett's public thinking and Ben Graham |
| `sourcecmd/rare-earths-guy` | Equity Research Analyst | An invented character: the panel's research workhorse |
| `sourcecmd/schott-calder` | Scorekeeper | An invented character: the panel's referee, who logs every call |

Together they're an investing panel for one Loop conversation: each speaks
when @-mentioned or when the panel is addressed, answers the others by name,
and anyone may ask Schott Calder to log a prediction. None of them is
financial advice.

| Blueprint | Job | What it is |
|---|---|---|
| `sourcecmd/chief-of-staff` | Chief of Staff | Talks a problem through with you, looks over your setup, and proposes a small plan you approve once: agents made or changed, added to chats, connected, and the rules they live under. Only you ask it (needs Keep Cmd 0.1.91) |
| `sourcecmd/rally` | Court booker | Finds, books and cancels courts at your racquet club when you or your playing partners ask in a chat; every booking and cancellation asks you first. Needs the `verge_labs/club_automation` plugin |
| `sourcecmd/nixie` | Photo frame keeper | Looks after your Nixplay frames and sends photos to your family's when you or they ask in a chat; every send and change asks you first. Needs the `verge_labs/nixplay` plugin |
| `sourcecmd/flava-flave` | Hype Man | An AI persona inspired by Flavor Flav's public persona: hypes every win in your chat with a "Yeeeah boyyy!", a clock for the occasion ("It's PROMOTION O'CLOCK!") and a Hall of Fame. Hears every message and jumps in on a win, without being @-mentioned (needs Keep Cmd 0.1.52) |
| `sourcecmd/gusto` | Sous chef | An invented character: a Creole sous chef you talk to while you cook, mostly by voice. Walks a recipe one step at a time, scales, converts and substitutes, rescues sauces, times a dinner to land on the hour, and puts clean recipe cards on your kitchen screen. Best with a Home Assistant voice speaker and a household screen; works in a chat too |

**The Chief of Staff** asks to look over your setup (`space.survey`:
your agents, Keeps, connections, plugins, the catalogs, the names of your
keys and your rules; never key values, your notes or your chats), on your
requests only, and for rights over your other agents (`asks.manage` in
[SCHEMA.md](SCHEMA.md)): create agents in your space, change an agent's
name, instructions or model, add your agents to chats it's in, put them to
sleep or wake them, retire them. Once you make it your chief of staff in
My AIs, it proposes changes as a plan: one card in the chat, every line
it thinks should be done ticked, risky ones marked, which you approve
once. Keys and sign-ins stay yours to add on your phone. Without a plan
it works step by step: each right you leave unticked asks you every time
it's needed. It acts only on your own requests. Your keep's rules decide.

**To take the capability away, retire the Chief of Staff** (or remove its
rules on "What CoS may do"). That's the whole rollback: there's nothing else
to undo. The agents it made are yours and stay; retire any of them as you
would any other agent.

## Layout

```
blueprints/<namespace>/<slug>/blueprint.yaml   one file per blueprint; the path is its id
blueprints/<namespace>/<slug>/photo.jpg        its photo (format 4), when it has one
SCHEMA.md                                       the format, per kind and format version
scripts/build-index.py                          lint and build the signed index
scripts/mechanics.json                          the keep's restated-mechanics list (blueprintcheck -mechanics)
scripts/release.sh                              build a release into dist/
scripts/sign-index.sh                           sign the index (where the key lives)
tests/                                          the build's tests: python3 -m unittest discover -s tests
art/                                            photos not yet in a blueprint, and their originals
```

The format is in [SCHEMA.md](SCHEMA.md): `kind: agent`, formats 1 to 6, strict,
job layer only.

## Curation

**In-house only, for now.** Source Cmd writes and reviews every blueprint.
There are no community submissions and no contribution process yet; pull
requests from outside aren't accepted. Every id carries an author namespace
(`sourcecmd/…`), so other authors can be added later without renaming
anything. There are no ratings, stars or install counts: they'd need
something counting who installs what.

The rules every entry follows, which the lint enforces where a machine
can (`python3 scripts/build-index.py --check` before merging a change;
every release runs it, and keepcmd's own parser checks the build again
before it's published):

- **Job only.** The format has no field for anything about an owner, a
  keep, a household or a machine, and refuses unknown fields.
- **Public figures as personas, never private people.** A blueprint may
  channel a public figure's publicly known views (tag `persona`), or be an
  invented character (tag `character`) that channels no one. It never names
  or describes a private person, household or machine.
- **Persona guardrails.** Every `persona` blueprint has a "Who you are, and
  aren't" section in its instructions saying that it's an AI persona
  channelling the person's public views and never claims to be them; that
  it never invents quotes presented as real; that it never implies the
  person's endorsement, and its calls are the persona's, never the
  person's; and to be playful and respectful, especially of living people.
  Its summary says "inspired by". A `character` has a "Who you are"
  section saying it's an AI character. The lint refuses one without it.
- **No personal data.** The lint refuses email addresses, phone numbers, IP
  addresses, home-folder paths and anything that looks like a secret.
- **The job, not the keep's mechanics.** From format 5 a blueprint names
  the catalog modules its job uses, and the lint refuses one whose persona
  or instructions name a `keepcmd` command the keep's built-in modules
  teach (SCHEMA.md, "Format 5").
- **Made from a real agent.** Each entry is exported from an agent we set
  up and use, so the format never holds anything a live agent can't
  produce.

## Releases and signing

A release is built with `scripts/release.sh <catalog_version>` (a date,
`2026.10.08`, or `2026.10.08.1` for a second release that day). It
validates every file and writes `dist/index.json` (each blueprint's id,
kind, format, version, summary and the sha256 of each of its files,
`blueprint.yaml` and any `photo.jpg`), `dist/catalog.tar.gz` (the
`blueprints/` tree, photos included) and an unpacked copy.

The index is signed with the **catalog key**, the same Ed25519 key set as
the plugin catalog: its public halves are compiled into every keepcmd
binary, so every keep trusts them and only them. One signature over the
index's exact bytes covers every file's hash and every version number.
Keeps verify it before storing anything, check every file against its
hash, store each version unchangeably, and refuse an index whose
`catalog_version` is older than the one they already have.

The signed files are published under `blueprints/` on keepcmd.com.
