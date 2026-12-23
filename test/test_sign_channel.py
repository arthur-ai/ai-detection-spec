#!/usr/bin/env python3
"""tools/sign_channel.py: the signature on the catalog channel's index.

Every key here is made by this test and thrown away with its directory, apart from the
committed public key, which is only read.

What is held here:
  * a signature is 64 bytes and verifies under its key's public half;
  * it does not verify under another key, over an index with a byte changed, or when it is
    not 64 bytes;
  * signing with a key that is not the public key's pair fails and leaves no signature
    behind, as does signing with no key, no index or no public key, and an openssl that
    stops answering part way through;
  * the committed public key is an Ed25519 key, in the PEM a consumer loads.

Needs an openssl that knows Ed25519. Without one this SKIPs by name; test/lint.sh passes
--require-openssl on Linux, where every supported distribution ships OpenSSL 3.
"""
import os
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import sign_channel  # noqa: E402

failures = []


def check(label, condition, detail=""):
    print(f"  {'ok  ' if condition else 'FAIL'}  {label}{'' if condition else '  ' + str(detail)}")
    if not condition:
        failures.append(label)


def refusal(fn, *args):
    """What fn(*args) refuses with, or '' when it does not."""
    try:
        fn(*args)
    except sign_channel.Refuse as exc:
        return str(exc)
    return ""


def keypair(tmp, name):
    """(private key's PEM text, public key's path) for a new key, or None where this openssl
    has no Ed25519."""
    private, public = tmp / f"{name}.pem", tmp / f"{name}.pub.pem"
    code, _ = sign_channel.openssl("genpkey", "-algorithm", "ed25519", "-out", str(private))
    if code:
        return None
    sign_channel.openssl("pkey", "-in", str(private), "-pubout", "-out", str(public))
    return private.read_text(), public


def main():
    require = "--require-openssl" in sys.argv[1:]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        try:
            pair = keypair(tmp, "ours")
            version = sign_channel.openssl("version")[1]
        except sign_channel.Refuse as exc:
            pair, version = None, str(exc)
        if pair is None:
            print(f"  SKIP  the channel's signature: this openssl has no Ed25519 ({version})")
            if require:
                print("\nsign_channel: FAIL (--require-openssl)")
                return 1
            return 0  # the SKIP line alone, which is how tools/gates.sh tells a skip from a pass
        private, public = pair
        other_private, other_public = keypair(tmp, "theirs")

        site = tmp / "site"
        index = site / sign_channel.INDEX
        signature = index.with_name(index.name + ".sig")
        index.parent.mkdir(parents=True)
        index.write_text('{\n  "version": 1,\n  "formats": {}\n}\n')

        print("signing")
        check("a signature is written and reported", sign_channel.sign(site, private, public)
              == signature and signature.is_file())
        check("it is 64 bytes, a raw Ed25519 signature",
              signature.stat().st_size == 64, signature.stat().st_size)
        check("it verifies under its key's public half",
              refusal(sign_channel.verify, site, public) == "",
              refusal(sign_channel.verify, site, public))
        good = signature.read_bytes()

        print("\nwhat does not verify")
        check("another key's public half", "does not sign" in
              refusal(sign_channel.verify, site, other_public))
        original = index.read_bytes()
        index.write_bytes(original.replace(b'"version": 1', b'"version": 2'))
        check("an index with a byte changed", "does not sign" in
              refusal(sign_channel.verify, site, public))
        index.write_bytes(original)
        signature.write_bytes(good[:-1])
        check("a signature that is not 64 bytes", "does not sign" in
              refusal(sign_channel.verify, site, public))
        signature.write_bytes(good[:-1] + bytes([good[-1] ^ 1]))
        check("a signature with a byte changed", "does not sign" in
              refusal(sign_channel.verify, site, public))
        signature.unlink()
        check("an index with no signature", "is missing" in
              refusal(sign_channel.verify, site, public))

        print("\nwhat is never signed")
        check("an index, with a key that is not the public key's pair",
              "is not that key's private half" in
              refusal(sign_channel.sign, site, other_private, public) and not signature.exists(),
              refusal(sign_channel.sign, site, other_private, public))
        check("an index, with no key", "CHANNEL_SIGNING_KEY is empty" in
              refusal(sign_channel.sign, site, " \n", public) and not signature.exists())
        check("an index, with something that is not a key", "openssl could not sign" in
              refusal(sign_channel.sign, site, "not a key", public) and not signature.exists(),
              refusal(sign_channel.sign, site, "not a key", public))
        check("an index, with no public key to check the result",
              "is missing" in refusal(sign_channel.sign, site, private, tmp / "absent.pem")
              and not signature.exists())
        check("a site with no index", "index.json is missing" in
              refusal(sign_channel.sign, tmp / "empty", private, public))

        print("\nan openssl that stops answering")
        real = sign_channel.openssl

        def hangs_on(call):
            """openssl, whose `call`th pkeyutl run does its work and then times out."""
            seen = []

            def openssl(*args):
                result = real(*args)
                seen.append(args)
                if args[0] == "pkeyutl" and len(seen) == call:
                    raise sign_channel.Refuse("openssl pkeyutl gave no answer in 30s")
                return result
            return openssl

        for call, label in ((1, "while signing, after the file was written"),
                            (2, "while checking the signature it wrote")):
            sign_channel.openssl = hangs_on(call)
            try:
                said = refusal(sign_channel.sign, site, private, public)
            finally:
                sign_channel.openssl = real
            check(f"{label}: refused, and no signature is left",
                  "gave no answer" in said and not signature.exists(),
                  f"{said!r}, signature left: {signature.exists()}")

        print("\nthe command")
        env = {**os.environ, sign_channel.KEY_ENV: private}
        tool = [sys.executable, str(ROOT / "tools" / "sign_channel.py")]
        proc = subprocess.run([*tool, str(site), "--public-key", str(public)],
                              capture_output=True, text=True, env=env)
        check("it signs from the environment's key and exits 0",
              proc.returncode == 0 and signature.is_file(), proc.stdout + proc.stderr)
        check("it prints nothing of the key", private.splitlines()[1] not in
              proc.stdout + proc.stderr)
        proc = subprocess.run([*tool, "--verify", str(site), "--public-key", str(other_public)],
                              capture_output=True, text=True)
        check("--verify exits 1 under another key, and says so",
              proc.returncode == 1 and "FAIL" in proc.stdout, proc.stdout + proc.stderr)

        print("\nthe committed key")
        code, said = sign_channel.openssl("pkey", "-pubin", "-in", str(sign_channel.PUBLIC_KEY),
                                          "-noout", "-text")
        check("it is an Ed25519 public key, in PEM", code == 0 and "ED25519" in said.upper(),
              said[:200])

    print(f"\nsign_channel: {'PASS' if not failures else f'FAIL ({len(failures)})'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
