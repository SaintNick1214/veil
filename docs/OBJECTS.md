# Private S3-compatible storage and R2

[Home](../README.md) · [First video](QUICKSTART.md) · [Host Watch](HOSTING.md)

Use the loopback server to try VEIL without a cloud account. The optional S3 command sends an already encrypted ODRB object to a dedicated private bucket. A successful verification reads back the entire encrypted object, which can incur transfer fees. Review the provider's limits and pricing first.

## Prepare the player

1. Start with the [first video](QUICKSTART.md) and a verified restore. Choose a short, authorized test recording.
2. Install the optional dependencies from the source root with `python -m pip install '.[s3]'` or from the downloaded wheel with `python -m pip install './odrm_local-6.1.0-py3-none-any.whl[s3]'`.
3. Use a dedicated private bucket and temporary bucket-scoped credentials. Never give a provider the movie key, signer or a complete viewing link. Keep local secrets outside every served or tracked folder.
4. Build [Watch for a separate origin](HOSTING.md#separate-player-and-storage). Set `--storage-origin` to the precise HTTPS S3 endpoint used for reads, without a path. Use a path-style endpoint. Configure bucket CORS for the exact Watch origin, GET and HEAD, Range, and exposed Content-Range, Content-Length and Accept-Ranges.
5. Replace `OBJECT_ID` in the examples with the random ID returned by encode. Replace `https://watch.example.org` with your player origin.

## Generic S3

Use a dedicated bucket with only the canonical owner in its ACL and no resource policy. VEIL requires GetBucketAcl and GetBucketPolicy for this path. Allow GetObject for reads and PutObject for new objects. For multipart uploads grant the corresponding multipart operations, including abort for incomplete uploads. No account-wide listing or object deletion permission is needed. Other identity grants, public endpoints and bucket configuration still need an administrator's own review.

Provide a private JSON file with string keys `endpoint`, `bucket`, `access_id`, `access_secret` and, if required, `region` and `session_token`. Restrict permissions to the owner, for example mode 0600 on POSIX. The default region is us-east-1. Use the credentials for the specific bucket. Supply no keys on the command line.

```sh
veil-media s3 objects/OBJECT_ID.odrb --settings private/bucket.json --upload --key private/movie.odrk --watch https://watch.example.org --out private/cloud.link
```

## Cloudflare R2

R2 does not implement the generic S3 bucket policy and ACL operations. Use the R2-specific route only after checking that the bucket's public development URL is disabled, there are no public custom domains, and no worker, proxy or other route exposes the bucket. The confirmation flag records your assertion for this invocation. It does not change or query the account's public settings.

Use the account's standard R2 endpoint `https://ACCOUNT_ID.r2.cloudflarestorage.com` with the real account ID substituted when building Watch. Through a trusted secret manager bind `CF_ACCOUNT_ID`, `R2_BUCKET`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and an optional `R2_SESSION_TOKEN`. Use R2 S3 credentials scoped to the bucket. A Stream API token does not grant S3 signing capability.

```sh
veil-media s3 objects/OBJECT_ID.odrb --r2-env --confirm-private-r2 --upload --key private/movie.odrk --watch https://watch.example.org --out private/r2.link
```

## Verify and renew

The command authenticates the local records before upload, checks anonymous denial, checks a signed 206 response and the required CORS headers, then compares the complete returned ciphertext hash. Only after those checks does it save a recipient link. Open it on a clean recipient device, provide the viewing key and test a seek.

If a request times out or a verification step fails, the object may already exist. Inspect that object before retrying. Use `--existing` in place of `--upload` and select a fresh link path to verify or sign again without writing another object. The default lifetime is one hour and a provider can expire access sooner. The optional `--network-env` setting trusts the environment's proxy and certificate settings for readback. Use it only with infrastructure authorized to see the signed read request.
