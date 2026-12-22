# Pilot key service: release record

Pilot's two enclaves (the connector and the agent, on Tinfoil) keep nothing: each owner's data is stored encrypted
under a data key of their own. This key service keeps a key per owner under one master key, opens that owner's data key with
it, and gives it to one attested enclave at a time. With it goes the account the owner's own device signed for, so an enclave
accepts no one else's instructions. Destroying an owner's key makes every copy of their data unreadable, wherever it is. It runs on Google Cloud
[Confidential Space](https://cloud.google.com/confidential-computing/confidential-space/docs/confidential-space-overview):
a confidential VM (AMD SEV) that runs one container, with no shell and no remote access.

- `releases.jsonl`: every release ever approved or revoked, one per line. Only what stands here gets keys.
- `approvers.json`: the public keys whose signatures count, and how many each line needs.
- `key-service.json`: the running key service: its image digest, address and rules.

## The release file

A new version of an enclave gets no owner's key until **two separate keys** have signed its measurement into
`releases.jsonl`. The public halves are part of the key service's own measured image, so neither write access to this
repository, nor running the service, nor one of the keys alone is enough to add a release. Lines are only ever added: each names the hash of the
line before it, and the key service refuses a file that does not continue the last one it saw. Each line gives the
release's index in Sigstore's public log (`https://search.sigstore.dev/?logIndex=…`), where the build that produced the
measurement is recorded. The owners' apps refuse an enclave whose measurement is not in this file.

A line can also tell the key service to make a new master key (`rotate-kek`) or to delete an old one that nothing is
wrapped under any more (`retire-kek`): the image takes no other instruction from anyone.

A line with `only_owners_with_prefix` is a test release: it gets keys for invented owners of that name only.

```sh
python3 verify.py
```

## What is checked, by whom

- **Cloud KMS checks the key service.** The master key is stored only encrypted by a non-exportable HSM key. Google's
  attestation service signs what the VM booted; the HSM key can be used only by a VM whose attestation names this image
  digest, a production Confidential Space image, and debugging off. The image takes no settings at launch. No password
  or key file exists that would open it another way.
- **The key service checks the enclaves:** the AMD SEV-SNP report, debugging off, firmware no older than the minimum in
  `key-service.json`, the measurement against the release file, and a call back over the enclave's attested connection.
  It limits how many different owners' keys one container can ask for, blocks a container that asks for many at once,
  and records every release in an append-only encrypted trail before it gives the key. It checks that trail itself and
  says `audit: ok` or `audit: alert` at `/healthz`.
- **The enclaves check the key service** before every request: Google's signature over the attestation token, the image
  digest here (it is part of each enclave's own measured configuration), a recent platform image, and that the token
  names the TLS key they are talking to.

## Verifying

The record and the release file (signed by this repository's release workflow, logged publicly by Sigstore):

```sh
gh release download --repo pilot-protocol/pilot-tinfoil-config-keys --pattern 'key-service.json' --pattern 'releases.jsonl'
gh attestation verify key-service.json --repo pilot-protocol/pilot-tinfoil-config-keys
gh attestation verify releases.jsonl --repo pilot-protocol/pilot-tinfoil-config-keys
```

The running service serves its attestation token at `/v1/attestation` (a JWT whose certificate chain ends at Google's
Confidential Space root). Its TLS certificate is self-signed on purpose: the attestation, not a certificate authority,
says whose key it is.

The build is reproducible: the same source and `source_date_epoch` give the same image digest. The code is free
software under the GNU Affero General Public License v3.0; its source is offered to every user of the service.
