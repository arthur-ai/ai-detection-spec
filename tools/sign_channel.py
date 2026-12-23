#!/usr/bin/env python3
"""Sign the catalog channel's index, and check the signature the way a consumer will.

    CHANNEL_SIGNING_KEY=... python3 tools/sign_channel.py site     # writes index.json.sig
    python3 tools/sign_channel.py --verify site                     # checks one already there

tools/build_site.py writes catalog/index.json, which names each published catalog by its
sha256. This writes catalog/index.json.sig beside it: a raw Ed25519 signature, 64 bytes, over
the index's bytes exactly as served. The index is the one file signed, and it is small, so a
consumer checks a signature once and a sha256 per catalog. docs/catalog-channel.md has the
consumer's side.

THE PRIVATE KEY IS A SECRET OF THE catalog-channel ENVIRONMENT, which admits main only, and
.github/workflows/pages.yml gives it to the one job that runs this file. That job runs no
older commit's code; the job that does (the build) holds no secret. The public half is
catalog/channel-public-key.pem, which a release attaches, so a consumer takes the key from a
release it already trusts and never from the site the key is there to check.

A SIGNATURE IS DEPLOYED ONLY AFTER IT VERIFIES AGAINST THE COMMITTED KEY, and after the same
check has refused the index with one byte changed. A secret that is not the committed key's
pair would otherwise publish a signature every consumer refuses, and a verify step that
cannot fail would say nothing. On either, no index.json.sig is left for a deploy to pick up.

openssl, not a Python package: the job that holds the key installs nothing. It needs an
openssl that knows Ed25519, which OpenSSL 3 does and macOS's LibreSSL 3.3 does not;
test/test_sign_channel.py skips by name where it is missing.
"""
import argparse
import os
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
PUBLIC_KEY = ROOT / "catalog" / "channel-public-key.pem"
INDEX = pathlib.PurePosixPath("catalog/index.json")   # under the site's root
KEY_ENV = "CHANNEL_SIGNING_KEY"
OPENSSL_TIMEOUT = 30


class Refuse(Exception):
    """Why no signature was written, or why one does not verify."""


def openssl(*args):
    """(exit, output) of one openssl command. The binary is $OPENSSL where the first one on
    PATH cannot sign Ed25519."""
    try:
        proc = subprocess.run([os.environ.get("OPENSSL") or "openssl", *args],
                              capture_output=True, text=True, timeout=OPENSSL_TIMEOUT)
    except FileNotFoundError as exc:
        raise Refuse("openssl is not installed") from exc
    except subprocess.TimeoutExpired as exc:
        raise Refuse(f"openssl {args[0]} gave no answer in {OPENSSL_TIMEOUT}s") from exc
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def verifies(index, signature, public_key):
    """Does `signature` sign the file `index` under `public_key`?"""
    code, _ = openssl("pkeyutl", "-verify", "-pubin", "-inkey", str(public_key), "-rawin",
                      "-in", str(index), "-sigfile", str(signature))
    return code == 0


def verify(site, public_key=PUBLIC_KEY):
    """Refuse unless the site's index carries a signature that verifies under `public_key`."""
    index = pathlib.Path(site) / INDEX
    signature = index.with_name(index.name + ".sig")
    for path in (index, signature, pathlib.Path(public_key)):
        if not path.is_file():
            raise Refuse(f"{path} is missing")
    if not verifies(index, signature, public_key):
        raise Refuse(f"{signature} does not sign {index} under {public_key}")
    return signature


def sign(site, private_key, public_key=PUBLIC_KEY):
    """Write the site's index.json.sig with `private_key` (PEM text), or Refuse and leave
    none."""
    index = pathlib.Path(site) / INDEX
    signature = index.with_name(index.name + ".sig")
    if not index.is_file():
        raise Refuse(f"{index} is missing. tools/build_site.py writes it whenever main "
                     f"carries the channel's key, so the build before this step did not finish")
    if not pathlib.Path(public_key).is_file():
        raise Refuse(f"{public_key} is missing, so nothing could check the signature")
    if not private_key.strip():
        raise Refuse(f"{KEY_ENV} is empty. It is a secret of the catalog-channel "
                     f"environment, which only a job on main can read")
    try:
        with tempfile.TemporaryDirectory() as tmp:  # 0700, and gone with the block
            key = pathlib.Path(tmp) / "key.pem"
            key.touch(mode=0o600)
            key.write_text(private_key.strip() + "\n")
            code, said = openssl("pkeyutl", "-sign", "-inkey", str(key), "-rawin",
                                 "-in", str(index), "-out", str(signature))
            key.unlink()
            if code:
                # openssl's message, never the key: it names the file and the algorithm.
                raise Refuse(f"openssl could not sign {index}: "
                             f"{said.splitlines()[-1] if said else code}")
            tampered = pathlib.Path(tmp) / "tampered.json"
            data = index.read_bytes()
            tampered.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
            ok, fooled = (verifies(index, signature, public_key),
                          verifies(tampered, signature, public_key))
        if not ok or fooled:
            raise Refuse(f"the signature does not verify against {public_key}: {KEY_ENV} is "
                         f"not that key's private half" if not ok else
                         "the signature also verified an index with a byte changed, so the "
                         "check proves nothing")
    except BaseException:
        # ONE PLACE REMOVES IT, for every way out: an openssl that times out raises from
        # inside the signing call, after it may have written the file, or from the check,
        # after a whole signature exists that nothing verified.
        signature.unlink(missing_ok=True)
        raise
    return signature


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("site", type=pathlib.Path, help="the directory tools/build_site.py wrote")
    ap.add_argument("--verify", action="store_true",
                    help="check the signature already there instead of writing one")
    ap.add_argument("--public-key", type=pathlib.Path, default=PUBLIC_KEY)
    args = ap.parse_args()
    try:
        if args.verify:
            signature = verify(args.site, args.public_key)
            print(f"verified: {signature} under {args.public_key}")
        else:
            signature = sign(args.site, os.environ.get(KEY_ENV, ""), args.public_key)
            print(f"signed: {signature}, verified under {args.public_key}")
    except Refuse as exc:
        print(f"sign_channel: FAIL -- {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
