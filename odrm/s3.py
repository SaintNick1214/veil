"""Optional S3-compatible path. The object store sees ciphertext and its own grants."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from .format import (
    HEADER,
    MANIFEST,
    PREFIX,
    TAG,
    Invalid,
    block,
    layout,
    read_key,
    regular,
)
from .http import origin


def settings(path):
    if regular(path).st_size > 65536:
        raise Invalid("Expected a small provider settings file.")
    config = json.loads(path.read_bytes())
    if not isinstance(config, dict):
        raise Invalid("Expected a settings object.")
    if "format" in config:
        from .profiles import unlock

        return unlock(config)
    if os.name == "posix" and path.stat().st_mode & 0o077:
        raise Invalid("Use a private settings file with mode 0600.")
    return config


def check_envelope(file, key):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    ident, secret = read_key(key)
    with file.open("rb") as src:
        prefix = src.read(PREFIX.size)
        if prefix != PREFIX.pack(b"ODRB", 2, bytes.fromhex(ident)):
            raise Invalid("Select the ODRB object matching the viewing key.")
        cipher = AESGCM(secret)
        metadata = json.loads(
            block(cipher, prefix, 0, src.read(MANIFEST + TAG), decrypt=True)
        )
        size, _ = layout(metadata)
        if regular(file).st_size != size:
            raise Invalid("Object size mismatch.")
        # Authenticate all tracks before starting an upload. Verify again by
        # hashing the returned ciphertext independently of its multipart ETag.
        src.seek(0)
        digest = hashlib.sha256(src.read(HEADER))
        seq = 1
        for track in metadata["tracks"]:
            sha = hashlib.sha256()
            for start in range(0, track["size"], metadata["chunk"]):
                length = min(metadata["chunk"], track["size"] - start)
                data = src.read(length + TAG)
                digest.update(data)
                sha.update(block(cipher, prefix, seq, data, decrypt=True))
                seq += 1
            if sha.hexdigest() != track["sha256"]:
                raise Invalid("Track digest mismatch.")
    return ident, size, digest.digest()


def r2_settings():
    """Use an explicit Cloudflare endpoint and a separate S3 credential pair."""
    account = os.environ.pop("CF_ACCOUNT_ID", "").strip()
    bucket = os.environ.pop("R2_BUCKET", "").strip()
    access = os.environ.pop("R2_ACCESS_KEY_ID", "").strip()
    secret = os.environ.pop("R2_SECRET_ACCESS_KEY", "").strip()
    session = os.environ.pop("R2_SESSION_TOKEN", "").strip()
    if not re.fullmatch("[0-9a-f]{32}", account):
        raise Invalid("Set CF_ACCOUNT_ID to the R2 account ID.")
    if not re.fullmatch("[a-z0-9][a-z0-9-]{1,61}[a-z0-9]", bucket):
        raise Invalid("Set R2_BUCKET to the dedicated private Standard bucket.")
    if not access or not secret:
        raise Invalid("Bind R2_ACCESS_KEY_ID and R2_SECRET_ACCESS_KEY for this bucket.")
    return {
        "endpoint": f"https://{account}.r2.cloudflarestorage.com",
        "region": "auto",
        "bucket": bucket,
        "access_id": access,
        "access_secret": secret,
        "session_token": session or None,
    }


def client(config):
    try:
        import boto3
        from botocore.config import Config
    except ImportError:
        raise Invalid("Install odrm-local[s3] for this command.") from None
    endpoint = origin(config["endpoint"])
    bucket = config["bucket"]
    if not re.fullmatch("[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", bucket) or ".." in bucket:
        raise Invalid("Invalid bucket name.")
    if not (config.get("access_id") and config.get("access_secret")):
        raise Invalid("Supply scoped object storage credentials in the settings file.")
    for name in ("botocore", "boto3", "s3transfer", "urllib3", "httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.CRITICAL)
    # Use only the explicitly configured client, endpoint and credentials.
    sdk = boto3.client(
        "s3",
        endpoint_url=endpoint,
        region_name=config.get("region", "us-east-1"),
        aws_access_key_id=config["access_id"],
        aws_secret_access_key=config["access_secret"],
        aws_session_token=config.get("session_token"),
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            retries={"total_max_attempts": 1},
            connect_timeout=12,
            read_timeout=90,
        ),
    )
    return sdk, bucket, endpoint


def private_bucket(sdk, bucket):
    from botocore.exceptions import ClientError

    # Conservative baseline. Private buckets with custom grants need an audit
    # before adding support. Use a dedicated bucket without a resource policy.
    try:
        sdk.get_bucket_policy(Bucket=bucket)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "NoSuchBucketPolicy":
            raise Invalid(
                "Could not verify the bucket policy. No upload started."
            ) from None
    else:
        raise Invalid("Use a dedicated private bucket without a resource policy.")
    acl = sdk.get_bucket_acl(Bucket=bucket)
    owner = acl["Owner"]["ID"]
    if (
        not owner
        or not acl.get("Grants")
        or any(
            g["Grantee"].get("Type") != "CanonicalUser"
            or g["Grantee"].get("ID") != owner
            for g in acl["Grants"]
        )
    ):
        raise Invalid("The bucket must grant access only to its owner.")


SINGLE_PUT_LIMIT = 5 * 1024**3


def put_once(sdk, target, path, size):
    common = {
        **target,
        "ContentType": "application/octet-stream",
        "CacheControl": "private, no-store",
    }
    with path.open("rb") as f:
        if size < SINGLE_PUT_LIMIT:
            sdk.put_object(**common, Body=f, ContentLength=size, IfNoneMatch="*")
            return
        part_size = max(16 * 1024**2, (size + 9999) // 10000)
        if part_size > 5 * 1024**3:
            raise Invalid("This object exceeds the multipart provider limit.")
        upload = sdk.create_multipart_upload(**common)["UploadId"]
        parts = []
        from botocore.exceptions import ClientError

        completing = False
        try:
            while data := f.read(part_size):
                part = len(parts) + 1
                result = sdk.upload_part(
                    **target, UploadId=upload, PartNumber=part, Body=data
                )
                parts.append({"PartNumber": part, "ETag": result["ETag"]})
            completing = True
            sdk.complete_multipart_upload(
                **target,
                UploadId=upload,
                MultipartUpload={"Parts": parts},
                IfNoneMatch="*",
            )
        except ClientError as exc:
            # An explicit conditional failure cannot have committed this
            # transaction. Keep ambiguous completions untouched for inspection.
            if exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode") in (
                409,
                412,
            ):
                completing = False
            raise
        finally:
            if not completing:
                # Only the unfinished multipart transaction created here.
                try:
                    sdk.abort_multipart_upload(**target, UploadId=upload)
                except ClientError as exc:
                    if exc.response.get("Error", {}).get("Code") != "NoSuchUpload":
                        raise


def anonymous_denied(response, *, r2=False):
    """R2 uses an explicit missing-authorization XML error on unsigned GETs."""
    if response.status_code in (401, 403):
        return True
    if (
        not r2
        or response.status_code != 400
        or not re.fullmatch(
            r"https://[0-9a-f]{32}\.r2\.cloudflarestorage\.com/"
            r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]/[0-9a-f]{32}\.odrb",
            str(response.url),
        )
        or response.headers.get("content-type", "").split(";")[0].strip().lower()
        != "application/xml"
        or response.headers.get("content-encoding", "identity") != "identity"
    ):
        return False
    # Never interpret an arbitrary 400, HTML proxy page or range error as denial.
    body = bytearray()
    for chunk in response.iter_bytes(chunk_size=512):
        if len(body) + len(chunk) > 512:
            return False
        body.extend(chunk)
    return bool(
        re.fullmatch(
            rb'(?:<\?xml version="1\.0" encoding="UTF-8"\?>\s*)?'
            rb"<Error><Code>InvalidArgument</Code>"
            rb"<Message>Authorization</Message></Error>",
            body.strip(),
        )
    )


def verify(url, watch, size, expected, *, network_env=False, r2=False):
    import httpx

    parsed = urlsplit(url)
    bare = parsed._replace(query="").geturl()
    headers = {"Range": "bytes=0-1", "Origin": watch, "Accept-Encoding": "identity"}
    with httpx.Client(
        trust_env=network_env, timeout=60, follow_redirects=False
    ) as http:
        with http.stream("GET", bare, headers=headers) as anon:
            if not anonymous_denied(anon, r2=r2):
                raise Invalid(
                    "Anonymous denial unconfirmed. Check bucket privacy before sharing."
                )
        with http.stream("GET", url, headers=headers) as reply:
            exposed = {
                s.strip().lower()
                for s in reply.headers.get("Access-Control-Expose-Headers", "").split(
                    ","
                )
            }
            if (
                reply.status_code != 206
                or reply.headers.get("Content-Range") != f"bytes 0-1/{size}"
                or reply.headers.get("Content-Length") != "2"
                or reply.read() != b"OD"
            ):
                raise Invalid("Store did not return the requested signed range.")
            permitted = {watch} if r2 else {watch, "*"}
            visible = {"content-range"} if r2 else {"content-range", "*"}
            if reply.headers.get(
                "Access-Control-Allow-Origin"
            ) not in permitted or not exposed.intersection(visible):
                raise Invalid("Set Watch CORS and expose Content-Range before sharing.")
        with http.stream("GET", url, headers={"Accept-Encoding": "identity"}) as reply:
            if reply.status_code != 200 or reply.headers.get("Content-Length") != str(
                size
            ):
                raise Invalid("Unexpected ciphertext length.")
            digest = hashlib.sha256()
            for data in reply.iter_raw():
                digest.update(data)
            if digest.digest() != expected:
                raise Invalid("Remote ciphertext differs from the original.")


def publish(a):
    from .__main__ import write_share

    watch = origin(a.watch)
    if not 1 <= a.ttl <= 604800:
        raise Invalid("SigV4 read grants last 1–604800 seconds.")
    if a.out.exists():
        raise Invalid("Choose a new private link file.")
    if a.r2_env != a.confirm_private_r2:
        raise Invalid(
            "R2 needs --r2-env and --confirm-private-r2 after checking both domain settings."
        )
    config = r2_settings() if a.r2_env else settings(a.settings)
    ident, size, digest = check_envelope(a.object, a.key)
    sdk = None
    try:
        sdk, bucket, base = client(config)
        target = {"Bucket": bucket, "Key": ident + ".odrb"}
        # R2 does not implement GetBucketPolicy or GetBucketAcl. Only its
        # fixed account endpoint can use the separate domain confirmation.
        if not a.r2_env:
            private_bucket(sdk, bucket)
        if a.upload:
            put_once(sdk, target, a.object, size)

        def sign():
            url = sdk.generate_presigned_url(
                "get_object", Params=target, ExpiresIn=a.ttl
            )
            if not url.startswith(base + "/" + bucket + "/" + target["Key"] + "?"):
                raise Invalid("Unexpected signed object origin.")
            return url

        verify(sign(), watch, size, digest, network_env=a.network_env, r2=a.r2_env)
        link = write_share(watch, sign(), a.key, a.out, a.include_key)
        return {**link, "verified": True, "bytes": size, "uploaded": a.upload}
    except Invalid:
        raise
    except Exception:  # noqa: BLE001 - provider exceptions may expose signed grants
        raise Invalid(
            "Object store request failed. Check the same object before retrying. "
            "Use --existing for a completed upload."
        ) from None
    finally:
        if sdk is not None:
            sdk.close()


def register(cmd):
    p = cmd.add_parser(
        "s3", help="verify a private S3-compatible object and issue a signed link"
    )
    p.add_argument("object", type=Path)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--settings", type=Path, help="private S3 endpoint, bucket and credentials"
    )
    mode.add_argument(
        "--r2-env",
        action="store_true",
        help="Use CF_ACCOUNT_ID, R2_BUCKET and scoped R2 S3 credentials.",
    )
    p.add_argument(
        "--confirm-private-r2",
        action="store_true",
        help="Confirm r2.dev is disabled and no custom domain or public route serves this bucket.",
    )
    p.add_argument(
        "--network-env",
        action="store_true",
        help="Use a trusted proxy and CA environment for verification requests.",
    )
    p.add_argument("--key", type=Path, required=True)
    p.add_argument("--watch", required=True)
    p.add_argument("--ttl", type=int, default=3600)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--include-key", action="store_true")
    intent = p.add_mutually_exclusive_group(required=True)
    intent.add_argument(
        "--upload",
        action="store_true",
        help="create one new object, which may incur charges",
    )
    intent.add_argument(
        "--existing", action="store_true", help="verify and re-sign the same object"
    )
    p.set_defaults(run=publish)
