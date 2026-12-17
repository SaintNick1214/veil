[VEIL](README.md)  /  **Deploy**  /  6.1.0

## Run the encoder and player with Docker Compose

Use Docker with Compose v2 and BuildKit. Start from the pinned [release checkout](CLI.md). Python and npm run inside the build. The encoder has no runtime network. The static Watch container has no owner mounts. The signed store sees only encrypted objects and its read signer.

This test binds **loopback only**. It selects ports 18910 and 18911 so the installed desktop can keep its default ports. Use fresh paths on local storage and run from a non-root account with Docker access.

### Prepare the test

```sh
umask 077
export ODRM_HOME="$(mktemp -d "$HOME/odrm-compose.XXXXXXXX")"
export ODRM_UID="$(id -u)" ODRM_GID="$(id -g)"
export WATCH_PORT=18910 STORE_PORT=18911
export WATCH_ORIGIN="http://127.0.0.1:$WATCH_PORT"
export STORE_ORIGIN="http://127.0.0.1:$STORE_PORT"
export COMPOSE_PROJECT_NAME="odrm-guide-$(date +%s)"
mkdir "$ODRM_HOME/input" "$ODRM_HOME/owner" "$ODRM_HOME/objects" "$ODRM_HOME/signing"
cp static/orbit.mp4 "$ODRM_HOME/input/input.mp4"
docker compose --profile tools build
docker compose run --rm signer
```

The signer creates a new private key. Keep it when restarting the service. Retain `ODRM_HOME` and the same Compose project name for the following commands.

### Encrypt and play

```sh
docker compose run --rm encoder encode /input/input.mp4 \
  --store /objects --key-out /owner/movie.odrk
docker compose run --rm encoder share --key /owner/movie.odrk \
  --signing-key /signing/read.key --watch "$WATCH_ORIGIN" \
  --storage "$STORE_ORIGIN" --out /owner/watch.link
docker compose up -d watch store
docker compose ps
```

Open `http://127.0.0.1:18910/` in a local browser. Paste the contents of `owner/watch.link` from the test directory and choose `owner/movie.odrk`. Play and seek. Keep those files private. Watch operates as UID 101. The encoder and store use the owner UID and GID supplied above.

### Check the full original and stop

The following assumes one object in the new folder. The shell translates its local filename to the container path. The test project stops, leaving the owner files, signer and ciphertext on disk.

```sh
object="$(basename "$ODRM_HOME"/objects/*.odrb)"
docker compose run --rm encoder restore "/objects/$object" \
  --key /owner/movie.odrk --out /owner/checked.mp4
cmp "$ODRM_HOME/input/input.mp4" "$ODRM_HOME/owner/checked.mp4"
docker compose --profile tools down
```

### Other deployment choices

- For a different port, change the port and corresponding origin together before building. Set `WATCH_ORIGIN` and `STORE_ORIGIN` to reachable HTTPS origins behind a trusted gateway for a [second device](HTTPS.md). Rebuild Watch, recreate the store and issue matching links.
- To enable [Mux](Mux.md), set `WATCH_MUX=1` when building Watch. The optional Grid provider image uses `docker build --target providers -t odrm-providers .`. Keep credentials out of images and build arguments.
- Use the separate [queue Compose file](../../compose.queue.yaml) for [import processing](Queue.md). The submitter mounts no owner data. Never run Docker from a notification script.

If a mount fails, check the host folder is available to Docker and the numeric UID can read the signer. For privacy, avoid giving the entire checkout or owner directory to the web container. [Compose reference and installation tests](../deployment.md).

---

[All guides](README.md)  ·  [Homebrew, apt and dnf →](Packages.md)
