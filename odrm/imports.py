"""Fast, local hook entry. Only stat the completed item and write a small event."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from pathlib import Path

from .files import Invalid, regular, save_private

SERVICES = ("sonarr", "radarr", "nzbget", "sabnzbd")
DOWNLOADERS = ("nzbget", "sabnzbd")
MEDIA = {
    ".mp4",
    ".mov",
    ".m4v",
    ".mkv",
    ".webm",
    ".avi",
    ".ts",
    ".mts",
    ".m2ts",
    ".mpg",
    ".mpeg",
    ".flv",
    ".wmv",
    ".ogv",
}
MAX_MESSAGE = 1024 * 1024


def absolute(value):
    if (
        not isinstance(value, str)
        or "\0" in value
        or not value.startswith("/")
        or value.startswith("//")
    ):
        raise Invalid("Use an absolute POSIX path.")
    path = Path(value)
    if path == Path("/") or ".." in path.parts:
        raise Invalid("Unsafe root or event path.")
    return path


def config(file):
    if not file or regular(file).st_size > 65536:
        raise Invalid("Set ODRM_QUEUE_CONFIG to a local queue config.")
    return config_value(json.loads(file.read_bytes()))


def config_value(cfg):
    """Validate a parsed queue document without touching any configured directory."""
    if not isinstance(cfg, dict) or set(cfg) - {
        "owner",
        "store",
        "inbox",
        "sources",
        "attempts",
        "delay",
    }:
        raise Invalid("Invalid queue configuration.")
    cfg.setdefault("attempts", 5)
    cfg.setdefault("delay", 30)
    if any(type(cfg[k]) is not int or cfg[k] < 1 for k in ("attempts", "delay")):
        raise Invalid("Use positive attempt and delay values.")
    sources = cfg.get("sources")
    if (
        not isinstance(sources, dict)
        or not sources
        or set(sources) - set(SERVICES) - {"manual"}
    ):
        raise Invalid("Configure explicit event sources.")
    outputs = []
    for name in ("owner", "inbox", "store"):
        path = absolute(cfg.get(name))
        if any(
            path.is_relative_to(other) or other.is_relative_to(path)
            for other in outputs
        ):
            raise Invalid("Separate inbox, private owner state and encrypted objects.")
        cfg[name] = path
        outputs.append(path)
    for name, options in sources.items():
        if not isinstance(options, dict):
            raise Invalid("Expected a source object.")
        root = absolute(options.get("root"))
        if any(root.is_relative_to(p) or p.is_relative_to(root) for p in outputs):
            raise Invalid(
                "Keep queue data and encrypted copies outside every input root."
            )
        options["root"] = root
        allowed = {"root"}
        if name != "manual":
            scope = "categories" if name in DOWNLOADERS else "tags"
            labels = options.get(scope)
            if (
                not isinstance(labels, list)
                or not labels
                or not all(isinstance(label, str) and label.strip() for label in labels)
            ):
                raise Invalid("Set an explicit tag or category allowlist.")
            allowed.add(scope)
            if name in DOWNLOADERS:
                allowed.add("standalone")
                if options.get("standalone") is not True:
                    raise Invalid("Downloader hooks require standalone mode.")
        if set(options) - allowed:
            raise Invalid("Unknown source option.")
    return cfg


def validate(cfg, event):
    if (
        not isinstance(event, dict)
        or set(event) != {"v", "source", "label", "path", "stamp", "files"}
        or event["v"] != 1
    ):
        raise Invalid("Invalid queue event.")
    name = event["source"]
    if not isinstance(name, str) or name not in cfg["sources"]:
        raise Invalid("Inactive source.")
    opts = cfg["sources"][name]
    labels = opts.get("tags", opts.get("categories", [""]))
    if event["label"] not in labels:
        raise Invalid("Outside the configured scope.")
    root = opts["root"]
    path = absolute(event["path"])
    if root == path or not path.is_relative_to(root):
        raise Invalid("Expected a distinct job below the configured input root.")
    files = event["files"]
    if files is not None:
        if name != "sabnzbd" or not isinstance(files, list):
            raise Invalid("Unexpected file list.")
        for f in files:
            if (
                not isinstance(f, str)
                or not f
                or "\0" in f
                or "\\" in f
                or Path(f).is_absolute()
                or ".." in Path(f).parts
                or not Path(f).parts
            ):
                raise Invalid("SABnzbd file must be relative to this job.")
    return root, path


def stamp(st):
    return [st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns]


def safe_stat(root, path, folder):
    # Do not walk through an intermediate symlink even at submission.
    if root.resolve() != root or path.resolve() != path:
        raise Invalid("Use physical paths without symlinks.")
    st = path.lstat()
    if (
        folder
        and not stat.S_ISDIR(st.st_mode)
        or not folder
        and (not stat.S_ISREG(st.st_mode) or st.st_size == 0)
    ):
        raise Invalid("Choose an existing completed file or job directory.")
    return stamp(st)


def hook_input(name, options, *, environ=None):
    # Event names vary in case between platforms and .NET StringDictionary.
    env = {
        key.lower(): value
        for key, value in (os.environ if environ is None else environ).items()
        if key.lower().startswith(("sonarr_", "radarr_", "nzbpp_", "sab_"))
    }
    if name in ("sonarr", "radarr"):
        if env.get(name + "_eventtype", "").lower() != "download":
            return None
        tags = env.get(
            name + ("_series_tags" if name == "sonarr" else "_movie_tags"), ""
        ).split("|")
        label = next((tag for tag in options["tags"] if tag in tags), None)
        if label is None:
            return None
        key = "sonarr_episodefile_path" if name == "sonarr" else "radarr_moviefile_path"
        return label, env.get(key), None
    if name == "nzbget":
        if env.get("nzbpp_totalstatus") != "SUCCESS" or env.get(
            "nzbpp_scriptstatus", "NONE"
        ) not in ("NONE", "SUCCESS"):
            return None
        label = env.get("nzbpp_category")
        path = env.get("nzbpp_finaldir") or env.get("nzbpp_directory")
        files = None
    else:
        if (
            env.get("sab_pp_status") != "0"
            or env.get("sab_status", "").lower() == "failed"
        ):
            return None
        label = env.get("sab_cat")
        path = env.get("sab_complete_dir")
        files = env.get("sab_files")
    if label not in options["categories"]:
        return None
    if files is not None:
        files = json.loads(files)
        if not isinstance(files, list):
            raise Invalid("Expected the SABnzbd file list.")
    return label, path, files


def submit(cfg, args):
    source = args.source
    options = cfg["sources"].get(source)
    if source == "manual":
        details = ("", str(args.path), None)
    else:
        details = hook_input(source, options) if options else None
    if not details:
        return {"skipped": True}
    label, file, files = details
    event = {
        "v": 1,
        "source": source,
        "path": file,
        "label": label,
        "files": files,
        "stamp": None,
    }
    root, path = validate(cfg, event)
    directory = source in DOWNLOADERS
    if not directory and path.suffix.lower() not in MEDIA:
        return {"skipped": True}
    event["stamp"] = safe_stat(root, path, directory)
    payload = json.dumps(event, sort_keys=True, separators=(",", ":")).encode()
    if len(payload) > MAX_MESSAGE:
        raise Invalid("Event exceeds the inbox record size.")
    ident = hashlib.sha256(payload).hexdigest()
    if args.dry_run:
        return {"dryRun": True, "source": source, "job": ident}
    inbox = cfg["inbox"]
    if inbox.resolve() != inbox:
        raise Invalid("Inbox must be a physical directory.")
    output = inbox / (ident + ".odrmjob")
    try:
        save_private(output, payload)
    except (FileExistsError, Invalid):
        try:
            if (
                regular(output).st_size != len(payload)
                or output.read_bytes() != payload
            ):
                raise Invalid("Unexpected inbox collision.") from None
        except FileNotFoundError:
            # A concurrent worker consumed the identical event after the atomic collision.
            pass
    return {"queued": True, "job": ident}
