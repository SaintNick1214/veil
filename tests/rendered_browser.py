"""Synthetic video, caption and local HLS fixtures used by sharing_frames."""

import json
import subprocess

from rendered_local import digest


def probe(path):
    fields = "format=duration:stream=codec_name,width,height,avg_frame_rate"
    return json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                fields,
                "-of",
                "json",
                path,
            ]
        )
    )


def host_hls(work, carrier, player, files, cdn_files, cdn, *, ordinary=False):
    """Remux synthetic media for an independent hls.js host."""
    expected = "f7e2119b620b9e46b765e9fb85c4ef8a6295b07cf29b87907425103d76518a7f"
    if not player or digest(player) != expected:
        raise ValueError(
            "Use the pinned hls.js 1.7.5 dist/hls.light.min.js for this test page."
        )
    folder = work / "segmented"
    folder.mkdir()
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-i",
            carrier,
            "-map",
            "0:v:0",
            # Only the unrelated test card has a clear audio track.
            *(["-map", "0:a:0"] if ordinary else []),
            "-c",
            "copy",
            "-f",
            "hls",
            "-hls_playlist_type",
            "vod",
            "-hls_time",
            "2",
            "-hls_flags",
            "independent_segments",
            "-hls_segment_type",
            "fmp4",
            "-hls_fmp4_init_filename",
            "init.mp4",
            "-hls_segment_filename",
            "piece%04d.m4s",
            "test.m3u8",
        ],
        cwd=folder,
        check=True,
    )
    playlist = (folder / "test.m3u8").read_text()
    assert "#EXT-X-ENDLIST" in playlist and "#EXT-X-KEY" not in playlist
    assert '#EXT-X-MAP:URI="init.mp4"' in playlist
    parts = [p for p in playlist.splitlines() if p and not p.startswith("#")]
    assert len(parts) >= 3 and parts == [f"piece{i:04d}.m4s" for i in range(len(parts))]
    files["/host-player.js"] = player
    for filename in ("test.m3u8", "init.mp4", *parts):
        cdn_files["/" + filename] = folder / filename
    source = f"""<script src="/host-player.js"></script><script>
      const h=new Hls({{enableWorker:false,maxBufferLength:9,maxMaxBufferLength:15}});
      h.loadSource("{cdn}/test.m3u8");
      h.attachMedia(document.querySelector('video'));
    </script>"""
    return source, {
        "player": "hls.js light 1.7.5",
        "librarySha256": expected,
        "segments": len(parts),
        "format": "fMP4 VOD",
        "playlistSha256": digest(folder / "test.m3u8"),
        "remuxOnly": True,
    }


def ordinary_files(work):
    """Independent test card, 660 Hz tone and subtitles for unmodified playback."""
    movie = work / "ordinary-stock.mp4"
    subs = work / "ordinary.en.forced.vtt"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=1920x1080:rate=15:duration=20",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=660:sample_rate=48000:duration=20",
            "-c:v",
            "libx264",
            "-threads",
            "3",
            "-preset",
            "ultrafast",
            "-crf",
            "23",
            "-pix_fmt",
            "yuv420p",
            "-g",
            "15",
            "-c:a",
            "aac",
            "-b:a",
            "64k",
            "-movflags",
            "+faststart",
            "-shortest",
            movie,
        ],
        check=True,
    )
    subs.write_text(
        "WEBVTT\n\n00:00:00.100 --> 00:00:09.800\nRiver crossing\n\n00:00:10.000 --> 00:00:19.900\nOver the ridge\n"
    )
    return movie, subs


def sustained_signal(work):
    """A 68 second, 60-group dual-layer example. One fast-start original."""
    from odrm.format import HEADER, TAG
    from owner_media import CHUNK, ENVELOPE, LARGE_GROUP

    path = work / "sustained.mp4"
    src = (
        "color=0x153347:size=1280x720:rate=10:duration=68,"
        "drawbox=x=0:y=180:w=1280:h=90:color=0x40ac9a:t=fill,"
        "drawbox=x=0:y=270:w=1280:h=90:color=0xe5ae5b:t=fill[base];"
        "color=white:size=48x72:rate=10:duration=68[mark];"
        "[base][mark]overlay=x='8*round(154*t/68)':y=456:shortest=1"
    )
    kbps = 44
    for _ in range(8):
        rate = f"{kbps}k"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-y",
                "-f",
                "lavfi",
                "-i",
                src,
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:sample_rate=24000:duration=68",
                "-c:v",
                "libx264",
                "-threads",
                "3",
                "-preset",
                "veryfast",
                "-pix_fmt",
                "yuv420p",
                "-g",
                "20",
                "-b:v",
                rate,
                "-minrate",
                rate,
                "-maxrate",
                rate,
                "-bufsize",
                str(kbps * 2) + "k",
                "-x264-params",
                "nal-hrd=cbr:force-cfr=1",
                "-c:a",
                "aac",
                "-b:a",
                "28k",
                "-movflags",
                "+faststart",
                "-shortest",
                path,
            ],
            check=True,
        )
        size = path.stat().st_size
        n = size + ENVELOPE.size + HEADER + TAG * ((size + CHUNK - 1) // CHUNK)
        print("Sustained signal", size, "bytes", kbps, "kbps video", flush=True)
        if 59 * LARGE_GROUP < n <= 60 * LARGE_GROUP:
            return path
        delta = round((59.5 * LARGE_GROUP - n) / 8400)
        kbps += delta or (1 if n <= 59 * LARGE_GROUP else -1)
        if not 30 <= kbps <= 58:
            break
    raise RuntimeError("Could not align 68 seconds with the host clock.")
