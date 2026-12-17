[VEIL](README.md)  /  **Deploy**  /  6.1.0

## Inspect the queue and recover a job

**Admin → Jobs** shows active comparison work, inbox count, state totals and up to 50 recent worker rows when it can read the local POSIX worker paths. Refresh runs every five seconds while this view is open. Switch it off to hold a snapshot. Windows can export the configuration and use the owner CLI on the worker host.

### Read the authoritative state

On the worker host set `ODRM_QUEUE_CONFIG` to the exact configuration for this queue. Activate the owner environment. With the [sample queue](Queue.md) it is already set.

```sh
odrm queue status
odrm queue work
odrm queue status
```

`work` processes the inbox and currently due jobs once. Run it only on the intended owner queue with no competing worker. For continuous processing use `odrm queue work --follow --interval 5`. A termination request lets the current drain finish.

| Observation | What to do |
| --- | --- |
| Inbox count grows | Check the worker is running with the same configuration, paths and UID. Check local filesystem permissions. |
| Pending or running | Let the current drain finish. A single worker holds the lock. |
| Retry | Correct the cause. Wait until the Unix time in `due` or retry the job explicitly. |
| Failed | Inspect the fixed error category and restore missing prerequisites. Repeating a notification preserves the failure state. |
| Completed | Use `outputs` and the private index to find the object and key. Verify with a full restore. |
| Admin has no snapshot | Check the worker locally. Admin can skip a changing database or active journal. It never initializes a missing worker for you. |

### Retry one job

The default is five attempts with an initial delay of 30 seconds and exponential backoff. After correcting the problem, use the **full ID** from CLI status for a `retry` or `failed` job. Replace `JOB_ID` below. The first command clears the delay and resets the attempt count. A worker still needs to run.

```sh
odrm queue retry JOB_ID
odrm queue work
odrm queue status
```

A pending file that changes needs a fresh successful completion event. A missing or corrupted committed output requires a verified backup or an independent new archive. Avoid manually editing SQLite. A repeated event with the same path and metadata reuses its job ID. Full hashing and an authenticated read let hard links or byte-identical copies reuse ciphertext. A changed upgrade gets a new key and object. Retain earlier versions deliberately.

### Back up and verify

Export a **new** private index under the owner directory with `odrm queue index --out /srv/odrm/owner/check.odrmindex`. Protect the database, index and `owner/keys/` separately from the ciphertext. Each index item names an object under `store` and a key relative to `owner`. Restore using [the sample check](Queue.md#submit-process-and-verify). Identical inputs under the same owner can share one key. Use independent queues for separate access domains.

### Change storage

The Admin default affects **Setup instructions**. The worker reads its own `store` path at process startup. Jobs carry no independent destination snapshot. Keep the old configuration and mount stable through retries and restarts. Drain the old queue before provisioning a new inbox, owner directory and store. Check that external disks are actually mounted. A missing directory can be created on the underlying filesystem. A blocked path or symlink stops the worker.

Temporary comparison jobs use a different lifecycle. After a Stream reservation, resume or reload the original asset using the original account. See [Cloudflare Stream](Cloudflare-Stream.md) and [Troubleshooting](Troubleshooting.md).

---

[← Homebrew, apt and dnf](Packages.md)  ·  [All guides](README.md)
