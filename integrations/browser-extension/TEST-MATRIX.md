# Browser verification matrix

## Browser extension 0.6.0

[Start with eight seconds of Orbit](../../docs/Panel-Grid.md) · [Encrypt and recover](LOCAL-TOOLS.md) · [Permissions and privacy](PRIVACY.md)

The scope is the unsigned desktop extension and a separate, optional
source package for Panel Grid and [Transcode Grid](../../docs/Transcode-Grid.md). Use the ordinary Grid exports for older Grid
readers. Use Panel Grid only on an origin that delivers the original
AV1 MP4 intact. Site permission, vault access and record authentication
apply to every path.

### Local original-file playback

On an Apple M4, Chrome for Testing 159.0.8154.112 and Firefox 162.0.2
ran headless in temporary macOS profiles. The toolbar encrypted a
45,231,556-byte, 1920×1080 H.264/AAC Fast Start movie owned by the
tester. Its object was 45,237,644 bytes. The optional silent AV1 carrier
was 51,118,534 bytes (1.130×), 1920×1080 at 60 fps for 54.059 s (1.000×
runtime to the millisecond). The local site served those samples at
native resolution through a single visible Media Source player. A
separate recipient used the password-protected access file.

The target for this fixture at 8 Mb/s was an authenticated record within
1.5 s and advancing picture and decoded sound within 3 s, with no waits
during ordinary playback. The preferred time for picture and sound was
under 2 s. Each row is one complete run. Times are seconds from Play
with an unlocked vault for a cold run, or from starting the unlock after
five seconds of prebuffering for a warm run. The host added an 80 ms
initial request delay. The link column reports the configured cap and
the measured MP4 transfer rate in Mb/s, including that delay. The test
clicked the Play video prompt immediately when Chrome requested it.
Time spent waiting for a person to click will increase startup time.

| Browser and start | Link cap / actual | First verified record | Moving picture | Sound | Minimum buffer | Waits | Dropped carrier / restored frames |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Chrome cold | 8 / 7.986 | 0.809 | 1.901 | 1.820 | 0.523 | 0 | 3 / 0 |
| Firefox cold | 8 / 7.985 | 0.828 | 1.888 | 1.762 | 0.511 | 0 | 0 / 0 |
| Chrome warm | 8 / 7.985 | 0.773 | 1.788 | 1.705 | 0.444 | 0 | 0 / 0 |
| Firefox warm | 8 / 7.987 | 0.787 | 1.793 | 1.715 | 0.518 | 0 | 0 / 0 |
| Chrome cold | 10 / 9.843 | 0.808 | 1.859 | 1.782 | 0.531 | 0 | 1 / 0 |
| Firefox cold | 10 / 9.980 | 0.826 | 1.825 | 1.738 | 0.511 | 0 | 0 / 0 |

- Both digests matched through the ending in every row. The recovered
  picture was 1920×1080. Frame callbacks had to advance. A running Web
  Audio analyser measured nonzero PCM on the unmuted private player in
  every second of the movie, including the final fraction. Output to the
  speakers was suppressed. This check measures decoded signal. It leaves
  physical speaker latency unmeasured.
- First observed playable lead was 0.968–0.999 s. The minimum is the
  shortest sampled playable time ahead of the moving playhead. It
  excludes the final second. On cold 8 Mb/s starts, verification of the full object
  completed at 52.17–52.31 s. Individual records were checked before
  use throughout playback. For both cold 8 Mb/s runs, the server had
  written 1,638,400 carrier bytes at first decoded sound and 1,769,472
  bytes at first motion. The 95th-percentile difference between video timestamps
  and the media clock was 16–30 ms across these six runs.
- In separate 10 Mb/s runs, the site sought back to 2 s after the
  restored movie reached 8 s. Playback waited 1.59 s in Chrome and
  1.68 s in Firefox to rebuild the buffer. From issuing the request to
  seeing picture and sound again took at most 1.77 s in either browser.
  Both runs then finished with zero additional waits, zero restored
  drops and both hashes verified. Seeking into missing data is outside
  this check.
- Allow margin above the 7.56 Mb/s average for this carrier. The lowest
  successful cap in this release check was 8 Mb/s. This is specific to
  the file, machine and serving method. A related earlier prototype
  stalled on four 7.5 Mb/s trials. An earlier candidate build in
  Firefox dropped two restored frames at 10 Mb/s. The connection and
  decoder requirements vary with the file and hardware.

### Installation, security and older readers

| Check | Observed result |
| --- | --- |
| Install and upgrade | Both temporary profiles upgraded from the archived 0.5.7 packages without losing a generated key. A restart began locked. A wrong password was refused and a fresh vault password revealed the exact key. Lock hid it. A signed store update remains untested. |
| Standard Grid | Both 20 fps and 8 fps carriers kept the default two repair frames per 24 data frames. The public tracks were silent. The encrypted object restored the original AAC bytes. Silent inputs stayed silent. An unchanged 0.5.7 reader with the viewing key, Watch and the CLI were checked separately. |
| Decoded sound | With a fresh synthetic AAC input, both browsers played 440 Hz, 880 Hz and 660 Hz in order through the ending. A Web Audio analyser checked the private player's output in at least ten 100 ms time slots per note before the silent gain stage. The separate Linux virtual output check remains for CI. |
| Play prompt | The installed Chrome build displayed **Play video** on blocked autoplay. After the click, Orbit played to the end with decoded audio and matching encrypted and original digests. |
| New transport | Both profiles rejected a 720p resize of the 1080p Panel Grid carrier without placing playback or claiming a verified movie ID. Both refused a wrong key or locked vault. Re-locking a playing session removed the private player. |
| Imports | In Chrome a real invitation click waited for unlock, showed the expected sites and accepted cancellation. Lock invalidated the open review. Malformed links failed and no issuer requests or enrollments occurred. The Chrome native selection menu and approved TLS enrollment remain for Linux CI. Firefox exercised a real link, the Add to VEIL selection menu, malformed data, lock, explicit approval, cancelled and duplicate imports, origin changes, revocation and a denied new session. The test used a disposable HTTPS issuer. |
| Hardware decode | Chrome for Testing on the M4 used Metal and VideoToolbox. The ten-second standard 1080p20 stress clip reached the end with 200 carrier frames and zero drops. This result applies to the H.264 carrier. It does not verify hardware AV1 playback. |
| Desktop interoperability | The archived 6.2.0 Mac arm64 launcher and current desktop source passed Admin → Open Watch, signed playback, seeking, restart and exact recovery. Source upgrade and rollback with 6.2.0 preserved ODRB, WebVTT, ODR4 and ODR5, the signer and encrypted profiles. No new desktop binaries are included. |
| Packaging | Both unsigned archives rebuilt byte for byte from the reviewer source ZIP on macOS. Mozilla Add-ons Linter 10.18.0 reported no errors, warnings or notices. |

Use a normal HTML page with visible playback controls. On this Mac the
standalone MP4 document played the public carrier to the end without
placing the private player in either browser. The linked Orbit guide
serves a minimal local HTML page. Both browsers restored the 1280×720
Orbit movie and its audio through the ending from the intact 1080p
carrier. The compact 640×360 reviewer example used ordinary Grid.

### Fixed-quality YouTube check with Transcode Grid

The packaged 0.6.0 candidate played an existing owner-authorized
synthetic 54-second 1920 × 1080 H.264/AAC chart. Its 20,545,910 bytes
correspond to 3.04 Mb/s. The 60 fps upload measured 29,451,948 bytes
(1.43×) and 57 seconds (1.056×). It used the compact two-lane schedule.
The local Panel Grid figures above describe a different movie.

The recipient used a saved offline key and normal watch-page controls
in new profiles on the same Mac. Cold runs started with an unlocked
vault and a new navigation. Warm runs waited another eight seconds
before unlocking. The first four runs had about 20 seconds of public
video buffered before Play. For the last two runs, we limited Chrome's
network before navigation and applied 40 ms latency. Both reported an
empty buffer at Play. Navigation includes the manual quality selection.
Motion requires advancing presentation timestamps. Sound is nonzero
decoded PCM with the private element unmuted, sampled before silent test
output. Times are in seconds.

| 1080p60 selected | Navigation to motion | Play to first record | Play to motion | Play to sound | Minimum lead |
| --- | ---: | ---: | ---: | ---: | ---: |
| Chrome cold | 7.045 | 0.678 | 1.156 | 1.073 | 0.320 |
| Firefox cold | 6.913 | 0.707 | 1.063 | 0.982 | 0.373 |
| Chrome warm | 15.734 | 0.672 | 1.151 | 1.068 | 0.369 |
| Firefox warm | 16.053 | 0.682 | 1.021 | 0.947 | 0.373 |
| Chrome cold at 6 Mb/s | 16.342 | 1.185 | 1.650 | 1.542 | 0.379 |
| Chrome cold at 5 Mb/s | 18.526 | 1.509 | 1.975 | 1.883 | 0.358 |

All six runs verified all 20,551,486 encrypted bytes and the matching
source digest through the ordinary extension. Each finished with
signal in every second, no mid-play waits and zero dropped public or
private frames. The minimum playable lead excludes the final second.
From starting the warm unlock, motion and sound took 1.293 and 1.210
seconds in Chrome, 1.148 and 1.074 seconds in Firefox. The lowest
successful cap in this check was 5 Mb/s in Chrome. It was one trial.
Use additional headroom for the rest of the page and network variation.

An earlier set of four runs on the same chart also reached the ending
without a private drop or mid-play wait. One Firefox run dropped two
public frames. The last Firefox warm repeat above followed an interrupted
attempt with no final result.

In separate plain-browser controls, the site reported AV1 at 1080p60.
Both played the full public file. Chrome counted 29,473,134 compressed
video bytes over 57.141 seconds, about 4.13 Mb/s excluding other network
traffic. Firefox did not expose this count.

At fixed 720p both browsers showed a rendition warning and verified
zero bytes. Auto delivered 480p to Chrome and 720p to Firefox and
neither recovered the movie. For this fixture only the tested 1080p60
rendition qualified. The service can select a different encoding for a
different visit. This synthetic observation alone cannot qualify an
owner's movie, a longer upload, a lower rendition, 4K or Auto.

### Rewind on the same YouTube chart

The stock seek bar moved the carrier from about 13 seconds to about
3.5 seconds while the private player had media buffered to 15.34
seconds. Chrome resumed motion and sound 1.739 and 1.690 seconds
after the click. Firefox resumed in 1.834 and 1.757 seconds. Each
reported one wait for the seek, 1.582 and 1.677 seconds respectively,
then completed with both matching hashes and zero reported drops.
A separate keyboard attempt did not move the host clock and supplied
no seek result. A jump into missing carrier data is outside this check.

### Unlisted 1080p60 promo on a normal YouTube watch page

The silent, 18,892,933-byte master ran 57.067 seconds. It contained
the owner's 54.059-second, 13,167,581-byte H.264/AAC encode. Both are
1920 × 1080. The file used the four-group stagger in `hd60`. The ratio
was 1.435× the encoded size and 1.056× the movie duration. The source
rate was 1.949 Mb/s. Its video was re-encoded separately before
encryption. All 2,330 AAC packets and their timestamps matched the
unchanged 45,231,556-byte original. Verification protects the selected
encode. It cannot recover video detail discarded during preparation.

After selecting **1080p60** and restarting at zero, both extensions
reached the end, matched the movie and encrypted-object digests, and
measured decoded sound through the last fraction of a second. Both
received 13,169,749 encrypted bytes. The stock player supplied the
media, and the unlocked vault supplied the previously saved key.
Neither a separate server nor a YouTube login was used by the test
viewers. Browser versions and clock definitions match the chart above.

| Run | First record / motion / PCM after Play | Page to motion / PCM | Initial public buffer | Minimum private lead | Public / restored drops |
| --- | ---: | ---: | ---: | ---: | ---: |
| Chrome cold | 1.218 / 1.775 / 1.693 | 7.725 / 7.643 | 14.667 | 0.375 | 2 / 0 |
| Firefox cold | 1.218 / 1.615 / 1.578 | 9.684 / 9.647 | 20.001 | 0.378 | 0 / 0 |
| Chrome buffered | 1.222 / 1.734 / 1.651 | 16.449 / 16.366 | 20.001 | 0.279 | 0 / 0 |
| Firefox buffered, frame loss | 1.235 / 1.641 / 1.613 | 18.931 / 18.903 | 20.001 | 0.335 | 52 / 11 |
| Firefox buffered, repeat | 1.230 / 1.655 / 1.606 | 15.746 / 15.697 | 20.001 | 0.378 | 0 / 0 |
| Firefox buffered, second repeat | 1.194 / 1.610 / 1.539 | 16.453 / 16.382 | 20.001 | 0.380 | 0 / 0 |
| Chrome 5 Mb/s | 1.537 / 2.108 / 2.010 | 18.654 / 18.556 | 0 | 0.364 | 0 / 0 |
| Chrome 3.5 Mb/s | 1.848 / 2.598 / 2.517 | 24.632 / 24.551 | 0 | 0.305 | 2 / 0 |

All times and buffer amounts are in seconds. From the start of unlock,
motion and PCM took 1.891 / 1.808 seconds in Chrome and 1.791 / 1.742
in the first clean Firefox repeat. The second Firefox repeat took
1.741 / 1.670 seconds from unlock. The completed runs in the table
reported no mid-play buffer waits. Firefox reported a wait at the
terminal timestamp. Both hashes verified 44.744–45.775 seconds after
Play across these eight visits. Measured overall audio energy offsets
from the reference were 0–24 ms. Physical speaker delay is unknown.

One additional Firefox attempt hit the test's 25-second
navigation timeout before any media observation. The Firefox run
with 11 dropped movie frames had a 584 ms presentation callback gap
after full verification. The two clean repeats are separate measurements.

With the page limited before navigation and 40 ms latency, Chrome
finished at both 5 and 3.5 Mb/s. Motion and sound took more than two
seconds in both cases. These runs started with no playable public range
at zero. The 3.5 Mb/s case also coincided with high CPU load.
Neither a lower limit nor the same caps in Firefox were tested.

Both plain watch-page controls reported AV1 at 1920 × 1080 and 60 fps
and reached the public ending. Chrome counted 19,145,801 compressed
video bytes over 57.241 seconds, or 2.676 Mb/s. Other requests add
traffic. The browser's compressed video count alone cannot establish
a minimum connection speed.

Auto served Chrome 480p followed by 720p. Firefox received 720p.
Neither recovered any movie bytes. Chrome reported no Grid at the
ending. Firefox showed a rendition warning.
At fixed 720p, both toolbars showed an unsupported-rendition
warning during playback, with zero authenticated bytes. The warning
can disappear if the video no longer contains a recognizable marker.

#### Recovering after a lower quality selection

With 720p selected for at least eight seconds, both toolbars warned
and neither browser mounted the private player. In the same tab the
viewer paused, selected 1080p60, returned to zero and pressed Play.
Chrome recovered moving picture and PCM in 1.816 / 1.721 seconds.
Both digests matched at the end, with no waits or drops.

One Firefox attempt started restoring the movie, then the private
player closed and VEIL requested a restart. The last measured
private time was 16.141 seconds. The browser dropped 55 public
frames in about 2.4 seconds despite buffering through 55.733 seconds.
The machine was under heavy load. A browser can skip frames the
reader needs even with enough network bandwidth. This run did not
verify the movie.

On a repeat under lighter load, Firefox verified the full promo.
Motion and sound started in 1.654 / 1.558 seconds. Firefox dropped
three public frames and no restored frames. After opening the
Quality menu, it took 3.466 seconds in Chrome and 3.499 in Firefox
to select HD, restart at zero and press Play.
Neither success required a reload or a second key.

#### Rewinding the promo

The YouTube seek bar moved the public player from about 13.6 to
3.5 seconds. The private buffer extended to 15.302 seconds, about
11.8 seconds past the target. Motion and sound returned in
1.755 / 1.708 seconds in Chrome and 1.806 / 1.762 seconds in Firefox.
Each had one wait to rebuild the buffer, 1.589 and 1.668 seconds
respectively. Both verified to the ending. Chrome reported no dropped
frames. Firefox dropped nine public frames and one private frame.

The Firefox repeat resumed motion and sound in 1.791 / 1.760 seconds
after one 1.678-second wait. It verified both hashes but dropped one
public and one restored frame. Neither Firefox promo seek met a
zero-drop target. Both used previously received data.

### Earlier synthetic uploads on the packaged reader

Replay used a fresh profile and the normal watch page for each
selection. The 1080p30 master used the compact `hd` profile. The
2160p30 master used the striped `uhd` profile. Both movies ran 54 seconds,
with matching carrier dimensions and a 57-second carrier. The HD
master measured 10,981,339 bytes (1.441× its 1.129 Mb/s source).
The UHD master measured 17,624,821 bytes (2.293× its 1.139 Mb/s
source). These low-rate motion charts test the receiver and indicate
which renditions survived these service transcodes.

Times are seconds from Play after selecting the stated quality.
Buffer columns give the public range at Play and minimum private
playable lead. Drop counts list the public video first.

| Browser and selection | Input → served → restored | First record / motion / PCM | Public / minimum private | Result |
| --- | --- | ---: | ---: | --- |
| Chrome, 1080p | 1080p → 1920 × 1080 → 1080p | 1.419 / 1.808 / 1.725 | 20.001 / 0.229 | Both digests, 0 waits, 0 / 0 drops |
| Firefox, 1080p | 1080p → 1920 × 1080 → 1080p | 1.407 / 1.667 / 1.552 | 20.001 / 0.213 | Both digests, 0 waits, 0 / 0 drops |
| Chrome, 2160p | 2160p → 3840 × 2160 → 2160p | 0.955 / 1.422 / 1.357 | 12.200 / 0.235 | Both digests, 0 waits, 0 / 0 drops |
| Firefox, 2160p | 2160p → 3840 × 2160 → 2160p | 0.963 / 1.283 / 1.224 | 12.200 / 0.171 | Both digests, 0 waits, 0 / 0 drops |
| Chrome, 1440p | 2160p → 2560 × 1440 → 2160p | — / 1.316 / 1.250 | 20.001 / 0.000 | Stopped, 1 wait, 0 / 0 drops |
| Firefox, 1440p | 2160p → 2560 × 1440 → 2160p | 1.005 / 1.281 / 1.192 | 20.001 / 0.160 | Both digests, 0 waits, 0 / 1 drops |
| Chrome repeat, 1440p | 2160p → 2560 × 1440 → 2160p | — / 1.638 / 1.559 | 20.001 / 0.000 | Stopped, 2 waits, 2 / 1 drops |
| Chrome, 1080p | 2160p → 1920 × 1080 → — | — / — / — | 20.001 / — | No private playback |
| Firefox, 1080p | 2160p → 1920 × 1080 → — | — / — / — | 20.001 / — | No private playback |

Both native selections verified in both browsers with sound
throughout and no reported drops or mid-play waits. Chrome and
Firefox verified 7,622,190 encrypted HD bytes and 7,690,025 UHD bytes.
Motion from page navigation took 7.997 / 8.081 seconds for the HD
chart and 7.816 / 8.476 seconds for the UHD chart. The UHD input
had 3840 × 2160 pixels. The short, low-bitrate fixture cannot establish
support for sustained high-rate 4K films.

In the first Firefox 2160p run, the meter joined after the private
clock had already advanced. Both hashes matched, and there was
decoded audio in all 54 seconds. The meter missed the playing event,
so it could not establish advancing picture or stall time. That
observation remains separate from the repeat with earlier polling.

In Chrome a 1440p visit restored real motion and sound, then
stalled at 37.867 seconds. VEIL asked for a restart and cleared the
completion proof. The last toolbar check showed 60 of 80 groups.
The public player had already buffered through the end and reported
no dropped frames. Its compressed buffer and frame counter cannot
prove recovery of the optical data.

A second Chrome attempt at 1440p ended with a restart request at
2.027 seconds of restored media. The progress counter had reset by
the last check in both Chrome visits, so a first-record time is
unavailable. Firefox verified the full 4K files from the 1440p
stream but dropped one private frame. Use the native rendition for
this test. A successful transcode of a different upload cannot
predict these results.

At 1080p delivery of this UHD upload both toolbars warned and
neither reader offered a private picture. Both public videos
reached the end without a reported drop. The warning was transient
in Chrome. The striped 0.6.0 profile does not accept a 1080p
rendition of a UHD carrier.

In separate Chrome controls without the extension, the native UHD
stream delivered 62,981,193 compressed VP9 video bytes over 57.141
seconds (8.818 Mb/s). The 1440p stream delivered 30,434,520 VP9
bytes (4.261 Mb/s). The controls reported six and eight public
frame drops respectively. The 1080p30 HD chart delivered 11,156,877
AV1 video bytes (1.562 Mb/s), with six reported drops.
These rates describe compressed video only. They omit the rest of
the page and do not specify a minimum connection speed.

### Long-form watch-page limit

A separate 31-minute, 0.289 Mb/s synthetic movie had a 1,865-second
unlisted 1080p30 carrier. The current plain controls used fresh
browser profiles with no VEIL installed. Both selected 1080p.
YouTube reported AV1 and buffered to 60.001 seconds, then showed
“Something went wrong.” The last advancing public times were
43.897 seconds in Chrome and 42.428 seconds in Firefox.

Fresh profiles with the extension also received 1080p at normal
speed. Chrome restored motion and PCM in 2.090 / 2.011 seconds after
Play. Firefox took 1.885 / 1.794 seconds. From navigation the times
were 8.180 / 8.101 and 9.571 / 9.480 seconds. The same public error
followed at 43.374 and 42.547 seconds of carrier playback. The last
observed movie positions were 41.742 and 40.896 seconds. The last
complete meter samples contained sound at 40.048 and 38.005 seconds.
The toolbar cleared on interruption, leaving no first-record time or
final proof. Neither partial start qualifies as success.

These controls show that the site stopped without the extension.
They do not identify the cause. No hosted visit proved the full
31 minutes. The complete local runs used the intact master.

### Separate local checks on the packaged candidate

These measurements used the installed developer packages on the same
Mac. A local server delivered the original carrier samples with an
80 ms initial delay. Each cold start began with an unlocked vault
and no public video buffered. Times are seconds after Play. Sound is
measured at the unmuted decoder before silent test output.

| Movie and profile | Browser and cap | Authenticated record | Motion | Sound | Minimum playable lead | Dropped public / restored |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Unchanged 1080p, Panel Grid | Chrome, 8 Mb/s | 0.793 | 1.804 | 1.738 | 0.486 | 1 / 0 |
| Unchanged 1080p, Panel Grid | Firefox, 8 Mb/s | 0.810 | 1.800 | 1.709 | 0.475 | 0 / 0 |
| Separate 1080p encode, Transcode Grid | Chrome, 6 Mb/s | 1.337 | 1.843 | 1.777 | 0.375 | 1 / 0 |
| Separate 1080p encode, Transcode Grid | Firefox, 6 Mb/s | 1.327 | 1.763 | 1.679 | 0.337 | 0 / 0 |
| Synthetic 31 minutes, wide | Chrome, 8 Mb/s | 2.062 | 2.543 | 2.477 | 0.567 | 0 / 0 |
| Synthetic 31 minutes, wide | Firefox, 8 Mb/s | 2.079 | 2.318 | 2.279 | 0.549 | 136 / 67 |
| Synthetic 31 minutes, wide, repeat | Firefox, 8 Mb/s | 2.065 | 2.347 | 2.317 | 0.589 | 0 / 0 |

All rows verified the matching encrypted and clear files, reached the
ending and had decoded audio in every full second. No mid-play waiting
events were reported. Drop counts come from the browser and cannot
guarantee that every frame reached a physical display. The earlier
Panel Grid figures are from a separate export of the same unchanged
45,231,556-byte input. This run used a 51,118,721-byte carrier.

The separate 13,167,581-byte encode retained all 2,330 AAC packets
and their timestamps. Its video was re-encoded at the original
dimensions. The authenticated file is that derivative. Its staggered
1080p60 carrier used 18,892,933 bytes and ran for 57.067 seconds.
These are local results. The successful hosted chart used a different
file and a different arrangement of repair rows.

The long synthetic input was 67,294,995 bytes (0.289 Mb/s), 1920 ×
1080 at 24 fps. Its 182,777,928-byte wide carrier ran 1,865 seconds,
five seconds longer than the movie. Chrome transferred an average
0.815 Mb/s and the first Firefox run averaged 0.838 Mb/s, including
browser pacing and overlapping reads. Neither figure establishes a
minimum connection speed. The first Firefox run coincided with high
system load. The longest video callback gap was 886 ms. All three runs of
the long movie missed the preferred two-second startup goal. The Firefox
repeat averaged about 0.837 Mb/s. Its longest video callback gap was
215 ms. Each Firefox run logged a one-millisecond wait only at the
movie endpoint. These observations do not identify a single cause
for the drops.
This test cannot qualify long or high-bitrate uploads on YouTube.

### Earlier standard Grid on YouTube

A nominal resolution cannot guarantee survival of the optical data.
A provider can change the samples without changing the frame size.
The local 1080p results above apply to the original samples only.
The following watch-page checks concern a different, earlier standard
Grid upload from the same owner.

The upload's public runtime was 607.121 s. The encrypted movie was
54.059 s. The site's custom controls need these clocks to agree within
0.25 s. Rejection in this situation preserves the existing placement
check. A normal HTML page with native video controls can instead play
the intact standard carrier with its independent controls.

| Ordinary YouTube watch page | Chrome | Firefox |
| --- | --- | --- |
| 1080p requested, unlocked before Play | 1920×1080, incompatible duration | 1920×1080, incompatible duration |
| 1080p requested, unlock after 8 s of buffering | 1920×1080, incompatible duration | 1920×1080, incompatible duration |
| Auto, first 14 s | 426×240, no Grid ID | 426×240, no Grid ID |
| 720p requested | 426×240 delivered, Auto checked again | 426×240 delivered, no match |
| Plain browser at 1080p without VEIL | Host error after 43.866 s of carrier time | Host error after 45.458 s of carrier time |

720p delivery could not be verified. Firefox served 240p on two
attempts and the final menu interaction failed. No tested
watch-page setting completed verification or produced private
picture and sound from that standard Grid file. There is no supported lowest
YouTube rendition for this upload. Both controls had buffered to 60 s
when the service stopped. The clock mismatch is independent of that
later service error.

In the preceding diagnostic build Chrome checked the first record at
2.56 s. At 31 s it had 2,325,872 of 45,237,644 encrypted bytes and only
2.02 seconds of playable movie, below the normal three-second start
threshold. The controls rejected the incompatible clock near 41.6 s
in both browsers. This build explains an overlong custom-player carrier
when the authenticated index becomes available. Full verification still
proceeds independently on supported playback.

Panel Grid requires the original AV1 samples and was tested on an
intact local host. The successful 4K chart used Transcode Grid at
native resolution. Long-form hosted movies, adaptive quality and
arbitrary transcodes remain outside the verified scope.

## Browser extension 0.5.7

[Unsigned packages](https://github.com/SaintNick1214/veil/releases/tag/browser-extension-v0.5.7) · [Local video and import tests](LOCAL-TOOLS.md#repeat-the-checks) · [Permissions and privacy](PRIVACY.md)

The release checks use fresh profiles and synthetic media. The browser tests start at the installed toolbar action, open the file picker, download the files through the extension and use a separate recipient profile.

| Check | Observations |
| --- | --- |
| Chrome for Testing 159.0.8154.112 and Firefox 162.0.1 on macOS | Input and password errors, progress, cancellation, encrypted vault storage, wrong password denial, fresh confirmation, exact key reveal, 15-second timeout, close, lock and restart passed. An imported key cannot be revealed. Both browsers opened the packaged privacy notice offline. |
| Offline recovery | A separate implementation unwrapped the password file and restored the original byte for byte. Wrong passwords, damaged headers, tags and records were refused. Both Grid rates, the 0.5.6.2 reader, the ordinary Watch form and the CLI were checked. No video password is required by older readers with the original viewing key. |
| Larger 20 fps sample | A 10-second 640 × 360 H.264 source spanning seven Grid groups produced a 1920 × 1080 carrier. On an Apple M4, headless Chrome reported Metal compositing, enabled video decode and VideoToolboxVideoDecoder for the carrier. At normal speed 0 of 200 frames dropped in 0.5.7 and 0 of 200 in 0.5.6.2. The encrypted and original SHA-256 digests matched in each reader. |
| Performance limits | CPU-only Linux Chrome emulation dropped frames on the same 20 fps scenario during development. The 8 fps copy passed at normal speed in that environment. Firefox also passed both rates. Lower frame rates can lengthen the carrier. Playback depends on the machine and the delivered rendition. |
| Invitation and selection | Real link activation, browser selection menu, review while locked, cancel, invalid entries, duplicate handling, stale consent, approved origin, denied enrollment, revoke and restart were exercised with temporary HTTPS issuers. The optional HTTPS page was served only in a test fixture. An external application launch is outside these checks. |
| Plex Web | Chrome played one 13.6-second synthetic item from an isolated, unclaimed Plex Media Server 1.43.6. A fresh profile without access showed the carrier. With a key, playback needed one extra Play. Both hashes, sound, the original URL and dimensions and two timeline seeks passed. The stock page stalled before playback in Firefox, including clean profiles without VEIL. |
| Firefox and a direct grant | One approved grant restored a native MP4, HLS and two separate stock Jellyfin Web 12.4.0 libraries. Sound, captions and both seeks passed. The playing session continued after revocation. All four new sessions were denied. |

The hosted Plex and YouTube results below belong to earlier releases. These checks do not qualify signed store updates, all codecs, the maximum file and duration limits, arbitrary hosting services, transcodes or native application links.

## Toolbar development revision 0.5.6.2

The [toolbar checks](../../docs/standard-extension.md#toolbar-checks) in Chrome for Testing 149 and Firefox 162 rejected matching seven-character passwords without writing a vault. An eight-character password worked for creation, unlock and restart. The background vault also checks the minimum independently of the popup.

The same browsers retained a 0.5.6 vault and its paused setting. Separate upgrades from 0.5.6.1 preserved a saved key and a 30-minute timer. The first eight characters of a longer password failed to unlock the old vault. The full original password succeeded. An unconfigured 0.5.6.1 profile accepted eight characters after the update, including when Chrome reused the same unpacked path.

## Toolbar development revision 0.5.6.1

Use the [toolbar checks](../../docs/standard-extension.md#toolbar-checks) with a clean profile and a copy of the 0.5.6 packages. The tests open real action panels. The configuration document is used only when preparing an older profile. All media in the checks below is synthetic.

| Scenario | Observed result |
| --- | --- |
| Chrome for Testing 149 and Firefox 162 | Created a vault, checked password mismatch and wrong-password recovery, saved multiple viewing keys from raw text and Watch links, previewed grant scope, filtered and searched, cancelled replacement, forgot an entry, locked and unlocked. Browser restart retained encrypted entries and preferences. An existing 0.5.6 vault and its paused setting survived the upgrade. |
| Idle and keyboard | One minute of inactivity locked each browser. Tab reached both password fields, Enter opened Add access and returning to the vault restored focus. Automated axe-core 4.14.1 checks found no violations across setup, unlock, empty and populated vaults, add, key review, details and settings. A manual screen reader session remains to be checked. |
| Independent key playback | Both browsers restored the matching carrier in place with sound, captions and seeks. Ordinary media, unsupported frames, wrong keys and unreadable cross-origin frames stayed native. |
| Firefox running update | Updated from both 0.5.5 and 0.5.6 with access withheld. Declined Firefox’s real website prompt and reopened the toolbar. **Website access needed** remained visible with the original key intact. Approval on an explicit retry and reload restored playback without another import. Removing permission stopped restoration. |
| Firefox direct grant | An enrollment created in 0.5.6 worked after the update without another invitation. Tested fresh enrollment, restart, MP4 and HLS playback, issuer outage, revocation, device removal and a separate independent key. A 68-second run checked picture, sound, captions and seeking on both deliveries. |
| Separate-key Watch | Chrome and Firefox saved a signed link and key for a matching publisher, refused to reuse that key on a different port and renewed the original link with the key field empty. The publisher supplied a fresh public video ID response for each preview. |
| Stock Jellyfin Web 12.4.0 | Firefox used one 0.5.6 grant to restore both local libraries on the new build. Two independent signed-storage deployments also passed with fresh enrollments and with both grants carried forward from 0.4.0. New opens failed after revocation. |
| Linux grant tests | Chrome for Testing 159 and Firefox 162 restored MP4 and HLS in place. Each profile enrolled once. The direct frame tests recorded zero signed storage reads and zero credential leaks. |

For the prompt use the [running update test](../../docs/standard-extension.md#all-websites-test). For the grant upgrade use the [direct frame test](../../docs/standard-extension.md#direct-frame-matrix) with `--previous-packages build/previous-056`. Historical site and server results below describe their named builds.

## Standard extension 0.5.6

[Release packages](https://github.com/SaintNick1214/veil/releases/tag/browser-extension-v0.5.6) · [Installation](../../docs/wiki/Browser-extension.md#download-and-install) · [What has been checked](#what-has-been-checked)

Starting with 0.5.4, VEIL requests website access at installation. Run the [all-websites check](../../docs/standard-extension.md#all-websites-test) with the same unmodified package on both loopback hostnames. Confirm a single offline key works on both without a site prompt, including after restart and unlock. Check that pause and Forget restore the native experience.

Run the [direct-frame matrix](../../docs/standard-extension.md#direct-frame-matrix) with disposable HTTPS origins and synthetic, unprotected motion, tone and WebVTT. Keep the same browser packages across owners. Use the separate [profile upgrade and paired tests](../../docs/standard-extension.md#reproduce) to exercise existing devices and fallback.

| Scenario | Required observation |
| --- | --- |
| Single invitation | Native HTML video, a local HLS player and two stock Jellyfin Direct Play libraries use one grant in each recipient profile. No marker, item publication or signed media read is required for direct playback. |
| Placement | Compare the normal carrier with the restored view at the same URL and rectangle. Sample the final composite, motion, decoded audio and captions. Seek in both directions. |
| Isolation | The page cannot read the extension document, shadow root or clear track. Its messages, network requests and DOM contain no grant, key or clear media. |
| Timing | Measure preparation, first composited picture, full encrypted payload recovery and verification separately. Compare the sustained picture with completion of HLS delivery and the actual silent carrier. |
| Scope | No unapproved origin or unrelated item triggers issuance. A denied direct grant cannot trigger a paired retry. Without a usable grant, the native video stays playable. |
| Lifecycle | Check a locked and restarted profile, issuer outage and restart, live revocation, new-session denial and device removal without changing the installation permission. |

### 0.5.6 development checks

See [current playback results](#what-has-been-checked) for confirmation on YouTube and Plex Web. The following tests document specific environments and failures.

| Test | Observed result |
| --- | --- |
| Running Firefox 162 update | Updates from 0.5.2 and 0.5.3 retained earlier permissions. The vault offered one all-websites request. Declining preserved native playback. After approval and reload the saved key worked. Removing access closed the restored view. Approving again preserved Pause. The same check passed from 0.5.5 with access withheld. |
| Chrome for Testing 149 on bundled Plex Web | On an isolated, unclaimed Plex Media Server 1.43.6 test instance, two fresh profiles used the same synthetic upload, identical URL and 1360 × 797 rectangle. The nonrecipient saw the native carrier. The recipient needed one extra Play, then restored the 1280 × 720 movie with unmuted audio. The original and encrypted hashes matched. Forward and backward clicks on the Plex seek bar kept both clocks within 0.03 s. This used an offline viewing key and visible frames, with no item pairing, issuer or separate media store. |
| Firefox 162, merged standard build | A single invitation survived restart and restored a direct MP4, HLS and two independent stock Jellyfin Web 12.4.0 items with sound, captions and both seeks. All four new sessions were denied after revocation. An independent key also passed the unlinked MP4 test after device removal, with no issuer or signed media reads. |
| Headless Firefox 162 on the isolated Plex server | The stock page stayed on its splash screen before playback, including without the extension. A separate 0.5.5 check in Firefox succeeded on a signed-in test library. |

### 0.5.5 development checks

| Test | Observed result |
| --- | --- |
| Chrome for Testing 149 and Firefox 162, two independent profiles | Both browsers restored the same synthetic upload when the player and the separate media origin opted into CORS. The encrypted and restored digests matched. Forward and reverse seeks, decoded audio and resizing worked. Chrome needed a second Play in one custom-player run. Without CORS or without the key, the native carrier remained. |
| Firefox 162, saved access after an update | Offline keys from 0.5.2, 0.5.3 and 0.5.4 worked after restart and unlock on another permitted host. Two library grants saved under 0.4.0 also survived the upgrade without another invitation. |
| Firefox 162, one grant on four HTTPS origins | Native MP4, HLS and two stock Jellyfin Web 12.4.0 instances restored an unmarked Admin export at the original URL and video rectangle. Sound, captions and seeking worked without an extra Play. The issuer denied all four new sessions after revocation. No signed storage reads occurred in this test. |
| Firefox 162, two independent owner-paired libraries | With the initial header deliberately skipped, a clean profile saw the replay notice without contacting an issuer. Authorized playback used the exact library association. The six-minute file supported a seek past 32 MiB and a backward seek with audio and captions. Two subsequent attempts per revoked device retained the carrier and made no new media reads. |

The same synthetic carrier also played in Chrome and Firefox on both local Plex Web and hosted app.plex.tv on the same computer. The first local Firefox attempt stayed encrypted until the missing website permission was granted. These checks used a viewing key. They do not establish outside-network routing, a revocable Plex grant, every transcoded rendition or signed installations.

### 0.5.4 development checks

| Environment | Result |
| --- | --- |
| Chrome for Testing 149 and Firefox 162, fresh desktop profiles | A key saved once restored the same synthetic Grid movie on two loopback hostnames. The protected view matched the original 640 × 360 rectangle and both file digests. Caption, seek, restart, unlock and custom-control checks passed. Ordinary, unreadable cross-origin, missing-key, incorrect-key, paused, locked and forgotten cases retained native playback. |
| Firefox 162, one revocable invitation | A fresh recipient enrolled once and restarted. Native MP4, HLS and two isolated stock Jellyfin Web 12.4.0 libraries restored the same raw Admin carrier at the original URL and rectangle. Audio, captions, seeking and the ordinary-media controls passed. No extra Play gesture was needed in this run. New opens after revocation retained native playback. |
| Firefox 162, paired libraries | Independent HTTPS issuers authorized only their own registered items on two stock servers. Revocation denied new playback for each owner. |

These were unpacked or temporary installations. Repeat hosted playback on each target site and browser version. The 0.5.2 owner test below covers one YouTube upload.

## What has been checked

| Path | Evidence | Scope |
| --- | --- | --- |
| [YouTube watch page](../../docs/wiki/YouTube.md) | In-place playback confirmed on 0.5.6. Earlier 0.5.2 checks on one authorized upload covered sound and seeking in desktop Firefox and Chrome. | Test other renditions and the full online grant lifecycle on YouTube separately. |
| [Plex Web](README.md#plex-web-playback) | Playback confirmed on 0.5.6. The local Chrome check measured placement, hashes, audio and seeking. Local and hosted Plex Web also worked with a saved key in Chrome and Firefox on 0.5.5. | External-network routing, other renditions, native apps and online Plex grants need separate checks. |
| Other website players | The 0.5.6 packages worked across two loopback hostnames with one saved key in Chrome for Testing 159 and Firefox 162. The same checks passed with custom controls and a separate video origin that permitted reading. | The restored movie and encrypted object matched the expected digests. Missing or wrong keys, denied frame access, paused detection, a locked vault and forgotten keys left native playback intact. |
| Local HTTPS native video and HLS (0.5.2 baseline) | Firefox 162.0.1 on macOS, Firefox 162.0.2 and Chrome for Testing 159 on Linux. The synthetic picture replaced the carrier in the original 800 × 450 area at the same URL. Checks passed for forward and backward seeks, decoded tone, caption cues, restart, issuer outage, revocation and permission removal. | The 14.4-second Grid fixture uses synthetic media. The audio check measures decoded samples. It does not qualify Chrome on YouTube. |
| Sustained local playback (0.5.2 baseline) | Firefox 162.0.1 played a 68-second synthetic MP4 to the end with 680 frames, no dropped frames and no stalls. The same recording also passed the HLS checks for picture, tone, captions and seeking. | One local run with `--web-only --sustained`. Timings and continuity depend on the rendition and device. |
| Independent viewing key (0.5.2 baseline) | The Firefox fixture imported an ODRK2 file without a storage link. After revocation and device removal, the matching key opened the carrier in place without an issuer or store request. Locking left the carrier visible on the next open. | A disclosed key remains usable. New grant requests still require authorization. |
| Installation and upgrade | The 0.5.6 unpacked Chrome package and temporary Firefox XPI restored synthetic media after restart and unlock. On a live Firefox upgrade from 0.5.2, approval and reload restored playback with the saved key. | Developer installation only. An unsigned XPI must be loaded again after restarting Firefox. |
| Packages | [Package checks](../../tests/standard_packages.py) compare repeat builds, unpacked files, permissions, script order and browser metadata. [Node smoke checks](smoke.py) cover the vault, credential parsing, public declarations and authenticated test media. | Developer builds. No signed install or public store update. |

## Playback checks for a new rendition

Use an authorized, unprotected synthetic upload and disposable profiles. The same watch URL should show an ordinary carrier without access and the authenticated picture in the same video area with matching access. Verify audio after a short seek, then check lock, restart, permission withdrawal and normal navigation. Use a fresh grant-only profile for revocation checks. Never attach invitations, keys, signed URLs, private watch links or raw browser logs to a report.

On sites with browser access the reader uses the browser’s ordinary canvas access to a visible video. A protected or unreadable source must remain untouched. Stop on denial. Never fetch hidden media sources or change host access controls. A local remux or conversion cannot establish that a hosted rendition survives.

## Distribution and migration

Check normal installation, signing, update identity, permission prompts and privacy disclosures in each intended distribution. Repeat stock Jellyfin Web checks with the normally installable replacement before considering changes to either existing Jellyfin integration. Keep historical downloads and existing handoffs available.

<details>
<summary>Historical observations from retired builds</summary>

These earlier reports describe different packages and permission models. Use the checks above for current behavior and the [standard setup](README.md) for installation.

### Regression matrix

Chrome for Testing 149.0.7827.22 loaded unpacked. Firefox 162.0.1 loaded the unsigned XPI temporarily, including after restart. Both ran headless with default media settings for the in-place checks. These are desktop development results.

| Surface | Chrome | Firefox | Classification and remaining evidence |
| --- | --- | --- | --- |
| Local Admin preview, unmarked native video | Pass | Pass | Generic. Same watch URL and MP4 in two clean recipient profiles per browser. Carrier 1920 × 1080. Authenticated original 640 × 360 in the same 800 × 450 box. One-action enrollment, unmuted start, decoded audio after seek and denied next open after revocation. |
| Approved page and separate permitted media origin | Pass | Pass | Generic. Two different loopback ports in a dedicated test build, timing opt-in and a 480 × 270 rectangle. A production CDN and public HTTPS remain untested. |
| Missing cross-origin timing permission | Untouched | Untouched | Unsupported. No issuer or private read after navigation. No fallback probing. |
| Ordinary MP4 without VEIL metadata | Plays | Plays | Generic negative. Original controls and advancing playback, no new private access. |
| Saved key, same host | Pass | Pass | Generic. A separate captioned synthetic ODRB fixture exercises wrong key, encrypted-only vault, lock teardown, browser restart, unlock, automatic in-place playback, active WebVTT cue and Forget. Admin's MP4 picker has no external caption input. |
| Stock Jellyfin Web 12.4.0, same-origin Direct Play | Pass with catalog | Pass with catalog | Adapter. Two clean recipient profiles per browser, same temporary Jellyfin login, same item, URL and rectangle. No title edits, DOM markers, server hooks or modified client. Without access the carrier played with zero private reads. With a grant, restored media followed the stock clock. Lock restored the carrier. Revocation blocked the next unlock with zero additional reads. |
| Stock Web after restart | Pass | Pass with temporary reinstallation | A separate 18-second fixture, manual key stored with the extension UI. A fresh browser process in the same profile remained locked with no private reads until unlock. Returning to the same stock tab restored playback with audio and the second cue after seek. No issuer challenge. Leaving the source in the background during manual setup timed out in a Chrome trial. |
| Stock ordinary playback | Pass | Pass | Unrelated approved catalog and enrolled device. Original movie advanced without a grant challenge or private read. |
| Unmapped stock items, transcodes and HLS | Unsupported | Unsupported | No supported identification and placement path established. A bare uploaded carrier alone is insufficient. |
| Plex Web | Prior sign-in page | Prior splash timeout on 161.0.1 | Unsupported and unverified. No authorized test library session or supported media and placement path was available. No credentials borrowed. |

The generic two-profile comparisons use the Admin encryption path. A separate UI run picks a synthetic 1280 × 720 MP4, creates and downloads the encrypted MP4 locally, verifies byte-for-byte recovery of the ODRB object before and after a local 1080p transcode, issues an invite, and compares the two profiles. Current playback can continue after revocation. The issuer denies a subsequent open. No third-party hosted transcode or carrier recovery is inferred from this.

### Independent library pairing in 0.3.4

The same local package for each browser was selected before either Jellyfin server existed. Each server had its own temporary database, account, library, public item ID and loopback origin. The owner paired two publications of the same silent Grid carrier with one video asset. Each recipient accepted its own single-use direct invite once using the same installed package as its corresponding nonrecipient. The fixture used a 35-second presentation with an independent caption file and a 640 × 360 H.264/AAC original.

| Check | Chrome for Testing 149.0.7827.22 | Firefox 162.0.1 |
| --- | --- | --- |
| Nonrecipient on both stock URLs | Advancing native carrier, no private reads | Advancing native carrier, no private reads |
| One enrollment in a fresh profile | Both origins approved together | Both origins approved together |
| Same URL and viewport | 1360 × 797 in both profiles | 1366 × 683 in both profiles |
| Start after normal stock Play | Library 1 started with sound. Library 2 needed in-place Play. | Both started with sound |
| Seek and isolation | Decoded audio and active second cue after 10-second seek. Page could not read frame. | Same |
| Restart while locked | Carrier with no private reads | Same after reloading temporary XPI |
| Unlock and revisit | Both publications available, no new invite | Same |
| Remove first pairing | First denied, second playable | Same |
| Revoke direct grant | Remaining paired open denied, zero private reads | Same |
| Forget device | Local mapping and last paired site removed | Same |
| Generic native HLS, independent fixture | Loopback HLS played in both profiles. In-place Play required for private video. | No native source selected on this desktop browser |
| Generic HTTPS, independent fixture | No macOS Chrome trust changes or TLS test | HTTPS publisher and separate timing-permitted HTTPS origin passed with a disposable Firefox CA |

The original stock Play button was clicked. The transport check used the stock HTML media clock. Where Chrome refused autoplay, the extension paused the silent host clock and exposed the real Play control of the existing frame in that same video rectangle. Only the control's hit area entered the browser top layer. The test clicked it normally. No window, second playback area, script-generated click, autoplay override or mute workaround was used. Browser policy may vary across sites. Play is an interaction with the movie and does not add a setup step.

The two profiles share the disposable server's synthetic login for each library. The test isolates VEIL entitlement, without testing access to another person's library account. Before enrollment a nonrecipient has no catalog for unmarked stock videos. After enrollment the extension can identify only approved stock items. A forged timing header, other host, wrong port, duration mismatch, stream suffix or DRM source cannot authorize a paired open. The issuer independently rejects a changed item or a removed binding even with a matching video ID.

The generic HLS case used an owner-generated playlist, standard native video selection and a publisher-declared identity. The extension did not fetch, inspect or decode host segments. It played authenticated MP4 from the separate VEIL store. This is neither arbitrary HLS recovery nor evidence for hosted YouTube. No real CDN, public TLS service or third-party library was contacted.

Both browsers also completed a separate six-minute, roughly 50.7 MB real-time synthetic MP4 run through the ended event. Audio was measured at regular intervals and old buffered samples were evicted. This endurance run used the previously verified in-place streaming implementation before the issuer pairing changes. The 0.3.4 stock checks exercised the one-grant flow on the shorter fixture. No six-minute stock, real-world WAN, normal signed install or public distribution claim follows.

### Stock Web and streaming evidence in 0.3.3

The local stock test packaged a synthetic captioned original with the project encoder. It used a silent, retimed Grid carrier whose encoded packet hash was unchanged. The adapter recognizes an owner-bound public Direct Play item ID and duration, then follows standard HTML media events in the existing player rectangle. Only the public origin, item ID, duration and VEIL asset ID go into the private catalog. No stream query or login data goes to the issuer. The authorized source is the paired encrypted store. Correct catalog publication is a trust assumption. Never reassign an existing mapping. See [current owner setup and limits](README.md#owner-setup-for-stock-jellyfin-web).

Both browsers used the stock Play button. The automation then exercised pause, resume and seek on the actual HTML media element. It did not click every control in Jellyfin's on-screen display. Chrome's rectangle was 1360 × 797 and Firefox's was 1366 × 683. The six-minute original had 43,046,676 bytes. Before seeking Chrome had read 1,311,578 private bytes and Firefox 1,967,018. A seek to 321 seconds reached encrypted offset 39,195,864 in eight requests. Both decoded audio and the late cue, sought back to the first cue, played through 26 seconds and evicted earlier media. This run sampled the long track. The separate 85-second continuous test exercised the entire generic playback path through the ended event. On another open, a deliberate one-byte change to a later synthetic encrypted record stopped the private session and returned playable carrier controls in both browsers.

</details>
