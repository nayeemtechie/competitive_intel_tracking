# Private artifacts

Anyone signed in to GitHub can download the workflow artifacts of a public repository. The weekly digest, benchmark output and discovery state are therefore encrypted before upload.

## Set up once

1. Create a random passphrase of 20 or more characters in your password manager.
2. In GitHub: Settings, Secrets and variables, Actions, New repository secret. Name it `ARTIFACT_PASSPHRASE` and paste the passphrase.

Without the secret, the weekly run stops before it makes any paid call. Never commit the passphrase or paste it into a chat. If you lose it, existing artifacts cannot be recovered; set a new one and the next run starts with a fresh discovery state.

## Open a digest

```sh
python -m intel.private_bundle open weekly-digest.zip
```

It asks for the passphrase and opens the files in `private_data/weekly-digest/`, which Git ignores. The command needs `openssl`, which ships with macOS, Linux and Git for Windows.

## What was removed

The five replay workflows read specific December 2026 artifacts that were deleted. Their tests and saved fixtures remain in the repository. Workflow logs are still public, so do not print drafts in them.
