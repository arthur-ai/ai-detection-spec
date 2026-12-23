# The catalog channel

A release attaches `catalog.json`, and a tool that vendors a release gets a newer catalog only
when it takes the next one. The catalog channel is for a tool that wants the newest catalog
between releases. It publishes, for each version of the spec, the newest catalog on `main`
whose every current identifier a CI run has proved
([SPEC.md §7.2](../SPEC.md#72-proof)), and it signs what it publishes.

A catalog from the channel is the same document a release attaches, exported from a later
commit. Your matcher, your schema and your collector stay the ones you took from a release.

## What is published

| | |
|---|---|
| `https://ai-detection-spec.arthur.ai/<major.minor>/catalog.json` | The newest proved catalog in that format, beside the schema it validates against |
| `https://ai-detection-spec.arthur.ai/catalog/index.json` | The index: each format's SHA-256, the format `main` is written to now, and a sequence number |
| `https://ai-detection-spec.arthur.ai/catalog/index.json.sig` | An Ed25519 signature over the index's bytes, 64 bytes, unencoded |
| `channel-public-key.pem`, on every [release](https://github.com/arthur-ai/ai-detection-spec/releases) | The key the signature verifies under |

There is one channel for each `major.minor`, because a consumer must reject a format it does
not read ([SPEC.md §10](../SPEC.md#10-versioning)). A matcher built for 0.6 keeps receiving
0.6 catalogs after the spec moves on.

The index looks like this:

```json
{
  "version": 1,
  "current": "0.6",
  "sequence": "971",
  "formats": {
    "0.6": {
      "sha256": "ec8b287afa5a19412873064b6b0dcdff8981924d28bf65e868356e1ecd1398be"
    }
  }
}
```

- `version` is the index's own layout. Refuse a number you do not read.
- `current` is the format `main` is written to. A format that is not `current` has stopped
  moving: its catalog is the last one that format will get.
- `sequence` is how many commits `main` had when the index was built. It only grows.
- `formats` names the catalog each format's URL serves, by SHA-256.

A catalog carries its own `source.commit` and `source.sequence`, the commit it was exported
from and that commit's place in history. The catalog a release attaches carries them too, so
two catalogs can be put in order without the repository.

## Pulling a catalog

Take `channel-public-key.pem` from the release you took your matcher from. Never take the key
from the site: the key is there to check the site.

1. Fetch the index and its signature. Verify the signature over the index's bytes exactly as
   fetched, before parsing them.
2. Refuse the index if its `version` is not 1, or if its `sequence` is lower than the last
   index you accepted.
3. Look up the format your matcher reads in `formats`. If `current` names another format,
   record that your format has stopped moving, which is different from having nothing new.
4. Fetch that format's `catalog.json` and compare its SHA-256 with the index's. The site is
   served through a cache, so shortly after a deploy the two files may come from different
   deploys. Treat a mismatch as a failed pull and try again later.
5. Validate the catalog against the schema you hold and check its `format`, as for any
   catalog ([SPEC.md §4](../SPEC.md#4-catalog)).
6. Use it only if its `source.sequence` is higher than that of the catalog you hold, whether
   that one came with your release or from an earlier pull. A catalog with no
   `source.sequence` was released before the channel existed, and is older than any that
   has one.

**When any step fails, keep the catalog you have and record which step failed.** A failed
pull is never a catalog with no agents. A tool that reports findings should also be able to
report which catalog produced them and why it is not a newer one.

## What the channel cannot deliver

A pulled catalog re-matches the evidence you already collect. It delivers a new agent, or a
new identifier for a known one, on a route your collector already feeds. It cannot deliver:

- **A new route.** The catalog can name it, but your collector sends no rows for it until you
  take the release that adds its query.
- **A new match mode or a new format.** Those need a new matcher. Your format's channel then
  stops moving, and `current` says so.
- **Matching done on the endpoint.** In the osquery binding, the rendered files and the
  projects walk carry identifiers of their own
  ([osquery/README.md](../osquery/README.md#what-a-release-attaches)), and they change only
  when you redeploy them.

## The key

The private key is held only by this repository's release automation, and nobody keeps a
copy. If it is ever replaced, a release will carry the new `channel-public-key.pem`, and its
notes will say so. A consumer holding the old key refuses the index from then on and stays on
the catalog it has until it takes that release.

Not built: a catalog for a format `main` has left is never updated, and the index carries one
signature, so two keys cannot overlap during a replacement.
