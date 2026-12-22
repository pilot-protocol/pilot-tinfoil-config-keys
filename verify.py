#!/usr/bin/env python3
"""Checks releases.jsonl: every line numbered, linked to the line before it, and signed by enough approvers.

    python3 verify.py                      this folder's file
    python3 verify.py --continues OLD      also: OLD is the beginning of it (nothing was removed or rewritten)

Needs the "cryptography" package. The signed bytes are a fixed label, then the entry exactly as it stands in the line.
"""
import base64, hashlib, json, pathlib, re, sys
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

LABEL = b"pilot-sealed v1 release approval\n"
here = pathlib.Path(__file__).parent
conf = json.loads((here / "approvers.json").read_text())
keys = {}
for k in conf["ed25519_public_keys"]:
    raw = base64.b64decode(k)
    keys[hashlib.sha256(raw).hexdigest()[:16]] = Ed25519PublicKey.from_public_bytes(raw)
need = conf["threshold"]
assert need >= 2 and len(keys) >= need

data = (here / "releases.jsonl").read_bytes()
if "--continues" in sys.argv:
    old = pathlib.Path(sys.argv[sys.argv.index("--continues") + 1]).read_bytes()
    if not data.startswith(old):
        sys.exit("releases.jsonl does not continue the earlier file")

prev, state = "", {}
for n, line in enumerate(data.splitlines(), 1):
    m = re.fullmatch(rb'\{"entry":(\{[^{}]*\}),"sigs":(\[.*\])\}', line)
    if not m:
        sys.exit(f"line {n}: not in the expected form")
    raw, entry = m[1], json.loads(m[1])
    if entry["seq"] != n or entry["prev"] != prev:
        sys.exit(f"line {n}: does not follow the line before it")
    signed = set()
    for s in json.loads(m[2]):
        try:
            keys[s["key"]].verify(base64.b64decode(s["sig"]), LABEL + raw)
            signed.add(s["key"])
        except (KeyError, InvalidSignature):
            pass
    if len(signed) < need:
        sys.exit(f"line {n}: {len(signed)} of {need} approvals")
    prev = hashlib.sha256(raw).hexdigest()
    if entry["action"] == "confirm":
        print(f"line {n}: confirmed on {entry['time'][:10]}")
        continue
    if entry["action"] not in ("allow", "revoke", "rotate-kek", "retire-kek"):
        sys.exit(f"line {n}: an instruction this program does not know")
    if entry.get("assign_key") and not (entry["action"] == "allow" and entry.get("only_owners_with_prefix")):
        sys.exit(f"line {n}: an assignment key outside a test release")
    state[(entry["role"], entry["measurement"])] = entry
    if entry["action"] in ("rotate-kek", "retire-kek"):
        print(f"line {n}: {entry['action']} generation {entry['kek_generation']}")
for (role, m), e in state.items():
    if e["action"] == "allow":
        only = e.get("only_owners_with_prefix")
        print(f"{role:12} {e['release']:12} {m}" + (f"  (only for {only}*)" if only else "")
              + (f"  assignments by {e['assign_key']}" if e.get("assign_key") else ""))
print(f"ok: {len(data.splitlines())} lines, each with at least {need} approvals; head {prev}")
