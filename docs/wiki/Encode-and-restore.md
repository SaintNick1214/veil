[VEIL](README.md)  /  **Start here**  /  6.1.0

## Prove an exact round trip

This offline example uses the repository’s synthetic Orbit movie, a short subtitle and a new private folder. It needs the [Command line](CLI.md) and a local filesystem that supports hard links. Run from the release checkout in the activated environment. Use a fresh directory for each trial and stop if a step fails.

### Encrypt

```sh
umask 077
demo="$(mktemp -d "$HOME/odrm-demo.XXXXXXXX")"
mkdir "$demo/objects" "$demo/private"
printf 'WEBVTT\n\n00:00:00.900 --> 00:00:06.800\nAn encrypted caption\n' > "$demo/track.vtt"
odrm encode static/orbit.mp4 --store "$demo/objects" \
  --key-out "$demo/private/movie.odrk" --captions "$demo/track.vtt"
```

The command reports the random object ID, encrypted size, original size and record count. The object directory now contains one `.odrb` file. **The `.odrk` file contains the raw viewing key.** Keep it private and back it up separately. Never upload the private directory.

### Verify the original and the caption

These commands rely on the new directory containing exactly one object. For a populated store, specify the exact filename using the ID from encode. Source files stay intact.

```sh
odrm restore "$demo"/objects/*.odrb --key "$demo/private/movie.odrk" \
  --out "$demo/private/checked.mp4"
odrm restore "$demo"/objects/*.odrb --key "$demo/private/movie.odrk" \
  --track vtt --out "$demo/private/checked.vtt"
cmp static/orbit.mp4 "$demo/private/checked.mp4"
cmp "$demo/track.vtt" "$demo/private/checked.vtt"
```

Each restore should report `verified` as true. Both `cmp` commands should exit successfully with no differences. Restore checks authentication and the SHA-256 of the full selected track. The restored files are plaintext. Keep them off a served path.

### Add an optional playback copy

Watch relies on the recipient’s native media decoder. To retain a hard-to-play original and add a broadly compatible copy, first create a front-indexed H.264/AAC MP4. This example uses FFmpeg and maps only the first picture and optional first audio stream to the additional copy.

```sh
ffmpeg -nostdin -n -i static/orbit.mp4 -map 0:v:0 -map '0:a:0?' \
  -c:v libx264 -pix_fmt yuv420p -c:a aac -movflags +faststart "$demo/private/browser.mp4"
mkdir "$demo/with-copy"
odrm encode static/orbit.mp4 --playback "$demo/private/browser.mp4" \
  --store "$demo/with-copy" --key-out "$demo/private/second.odrk"
odrm restore "$demo"/with-copy/*.odrb --key "$demo/private/second.odrk" \
  --track play --out "$demo/private/checked-play.mp4"
cmp "$demo/private/browser.mp4" "$demo/private/checked-play.mp4"
```

The extra copy adds its own size and record tags. Watch selects it for playback. The default restore still selects the original. A separate UTF-8 WebVTT track is optional and has a 4 MiB browser budget.

If authentication fails, check that the ID, key and complete object belong together. Use new output filenames. Keep this terminal open to [play the first object locally](Local-storage.md#standalone-demo).

---

[← Command line](CLI.md)  ·  [All guides](README.md)
