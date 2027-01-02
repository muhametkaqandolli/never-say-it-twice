"""Small helpers: where the project is, local git, time, and safe file writes."""

import contextlib
import datetime
import hashlib
import itertools
import os
import re

# Everything the plugin keeps inside a project lives under these two folders. In each, private/ holds one person's own
# rules (`nsit add --private`), and git ignores all of it.
STATE_DIR = ".claude/never-say-it-twice"          # index, store, archive, local session state
RULES_DIR = ".claude/rules/never-say-it-twice"    # folder rules, loaded by Claude Code through `paths:`
PRIVATE_STATE, PRIVATE_RULES = STATE_DIR + "/private", RULES_DIR + "/private"


PLACEHOLDER = "[secret removed]"                 # what the secret filter leaves in a secret's place


def session_key(session_id):
    """A 12-character stand-in for a session id, short enough that the secret filter leaves it alone."""
    return hashlib.sha1(str(session_id or "unknown").encode("utf-8")).hexdigest()[:12]


def has_rules(root):
    """Whether any rule was kept here, without reading them: the cheap test a hook makes before anything else."""
    base = os.path.join(root, *STATE_DIR.split("/"))
    if os.path.isfile(os.path.join(base, "index.json")):
        return True
    for folder in ("records", os.path.join("private", "records")):
        try:
            if any(n.endswith(".json") for n in os.listdir(os.path.join(base, folder))):
                return True
        except OSError:
            pass
    return False


def now_iso():
    """The current time in UTC, to the minute: 2026-12-04T10:12Z."""
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def today():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")


def git(args, cwd, timeout=5):
    """Run a local git command and return its stripped output, or None when it fails."""
    import subprocess  # here, not at the top: a hook that runs no git doesn't pay for loading it
    try:
        out = subprocess.run(
            ["git"] + list(args), cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=timeout, universal_newlines=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    return out.stdout.strip()


def project_root(explicit=None):
    """The project folder: --project as given, else the top of the git repository around the folder we are in, or that
    folder outside git. A hook is told where the session started ($CLAUDE_PROJECT_DIR), which may be a subfolder, and
    the Bash tool, where `nsit` runs, is not: both go up to the same top, so a rule kept by one is found by the other."""
    if explicit:
        return os.path.abspath(explicit)
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    return _repo_top(os.path.abspath(env if env and os.path.isdir(env) else os.getcwd()))


def _home():
    return os.path.expanduser("~")


def _repo_top(folder):
    """The nearest folder upwards that holds a git repository or worktree, else the folder itself. The path keeps its
    spelling (git would follow links), as the paths of a session's calls are spelled that way too. A home folder kept
    in git is not the project of everything below it."""
    top = folder
    while not (os.path.isfile(os.path.join(top, ".git")) or os.path.isfile(os.path.join(top, ".git", "HEAD"))):
        if os.path.dirname(top) == top:
            return folder
        top = os.path.dirname(top)
    at_home = os.path.normcase(os.path.realpath(top)) == os.path.normcase(os.path.realpath(_home()))
    return folder if at_home else top


def below(root, folder):
    """The folder as a project-relative path ("packages/api"), or "" for the project folder itself and any outside."""
    found = real_rel(root, folder) if folder else None
    return "" if found in (None, ".") else found


def person(root):
    """Who is typing: git user.name, or "the user" when it is unset."""
    return git(["config", "user.name"], root) or "the user"


class Outside(ValueError):
    """A path that is really outside the project: nsit writes nothing there."""


GIT_BASH_DRIVE = re.compile(r"^/([A-Za-z])(?=/|$)")
ADDRESS = re.compile(r"[A-Za-z][\w+.-]+://")  # s3://bucket, and not C://shop, which Windows opens as C:\shop


def native(path):
    """A path as Windows knows it: Git Bash's /c/shop is C:/shop. Elsewhere it stays as it is."""
    return GIT_BASH_DRIVE.sub(r"\1:/", path) if os.name == "nt" else path


def _whole(root, path, base=""):
    """A path in full; a relative one is taken from root. None when Windows would have to ask another machine for it
    (`//host/share`, also what is left of a URL): that is slow and signs in there, and it isn't in the project."""
    full = os.path.join(root, base, native(path))  # `link/..` stays: only realpath knows where that is
    drive = os.path.splitdrive(os.path.abspath(full))[0]
    if os.name == "nt" and drive.startswith("\\\\") and os.path.normcase(drive) not in [
            os.path.normcase(os.path.splitdrive(top)[0]) for top in (os.path.abspath(root), os.path.realpath(root))]:
        return None
    return full


def _under(top, full):
    """full as a path under top ("." for top itself), or None. Letters' case counts only where the system says so."""
    a, b = os.path.normcase(top), os.path.normcase(full)
    if a != b and not b.startswith(a.rstrip(os.sep) + os.sep):
        return None
    return os.path.relpath(full, top).replace(os.sep, "/")


def written_inside(root, path):
    """Whether a path is in the project as it is written. The disk is not asked about it: it may be another machine's."""
    full = os.path.abspath(os.path.join(root, path))
    return any(_under(top, full) for top in (os.path.abspath(root), os.path.realpath(root)))


def project_path(root, path, base=None):
    """The project-relative path someone means ("." for the project itself), or None when it is outside: the one check
    for a path in a tool call. As it is written, and only when that is outside, as where it really is: the session may
    spell the project folder another way (/tmp is /private/tmp on macOS). base: the folder a relative path is from.
    To judge what nsit itself writes, use real_rel."""
    try:
        full = _whole(root, path, base or "")
        found = _under(os.path.abspath(root), os.path.abspath(full)) if full else None
    except (OSError, ValueError):  # a zero byte
        return None
    return real_rel(root, full) if full and not found else found


def project_text(root, path):
    """What a rule's pattern or glob is matched against: the project-relative path, or the value as it came when it is
    outside or no path of this machine (`s3://bucket/x`). `src/` keeps its slash: a pattern may ask for it."""
    found = project_path(root, path) if not ADDRESS.match(path) else None
    if found in (None, "."):
        return path.replace(os.sep, "/")
    return found + "/" if path.endswith(("/", os.sep)) else found


def real_rel(root, path):
    """Where a path really is, after links are followed, relative to the project ("." for the project itself), or
    None when that is outside it. A relative path is taken from the project; the file need not exist."""
    try:
        full = _whole(root, path)
        if full is None:
            return None
        top, real = os.path.realpath(root), os.path.realpath(full)
        if not os.path.exists(real):  # Windows follows a link to a missing file, but not the links in that file's own path
            real = os.path.realpath(real)
        return _under(top, real)
    except (OSError, ValueError):  # a zero byte, or links that go round in a circle
        return None


def through_link(root, relpath):
    """The file a project path really is: CLAUDE.md -> AGENTS.md gives AGENTS.md. Only a link that stays
    inside the project is followed, so a write never lands in a file another project shares."""
    path = os.path.join(root, *relpath.split("/"))
    real = real_rel(root, relpath) if os.path.islink(path) else None
    return real if real and os.path.isfile(path) else relpath


_listings = None  # {folder: its listing} and what once_a_run() keeps, only inside one_walk()


@contextlib.contextmanager
def one_walk():
    """For one hook or command: list each folder of the project once, however often walk() goes through it. Listing
    is slow on Windows, and one session start looks for instruction files eight times. One inside another shares."""
    global _listings
    if _listings is not None:
        yield
        return
    _listings = {}
    try:
        yield
    finally:
        _listings = None


def _listing(path):
    """(folders, files, folders that are links) in a folder, or None when it can't be read."""
    if _listings is not None and path in _listings:
        return _listings[path]
    dirs, names, links = [], [], set()
    try:
        with os.scandir(path) as entries:
            for e in entries:
                try:
                    is_dir = e.is_dir()
                except OSError:
                    is_dir = False
                (dirs if is_dir else names).append(e.name)
                if is_dir and e.is_symlink():  # not a junction on Windows: os.walk goes into those
                    links.add(e.name)
        found = dirs, names, links
    except OSError:
        found = None
    if _listings is not None:
        _listings[path] = found
    return found


def walk(top):
    """os.walk(top), with the listings of one_walk(). The caller may cut the folders it gets, as with os.walk."""
    found = _listing(top)
    if found is None:
        return
    dirs = list(found[0])
    yield top, dirs, found[1]
    for name in dirs:
        if name not in found[2]:
            yield from walk(os.path.join(top, name))


def once_a_run(key, make):
    """make(), worked out once inside one_walk() until a file is written. The key is a tuple, so it is no folder."""
    if _listings is None:
        return make()
    if key not in _listings:
        _listings[key] = make()
    return _listings[key]


def changed(root, relpath):
    """A file was written or removed: list the folders above it again."""
    for key in [k for k in _listings or () if isinstance(k, tuple)]:
        del _listings[key]
    parts = relpath.split("/")[:-1]
    for i in range(len(parts) + 1) if _listings else ():
        _listings.pop(os.path.join(root, *parts[:i]), None)


def read_text(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace", newline="") as f:
            return f.read()
    except FileNotFoundError:
        return ""


class NotUtf8(ValueError):
    """A file in another encoding: written back from what read_text gives, its text would be damaged."""


def is_utf8(path):
    """False for a file that exists and isn't UTF-8 text. A zero byte means UTF-16 or no text at all."""
    try:
        with open(path, "rb") as f:
            raw = f.read()
        raw.decode("utf-8")
        return b"\0" not in raw
    except UnicodeDecodeError:
        return False
    except FileNotFoundError:
        return True


def atomic_write(path, text):
    """Write a file in one swap, keeping its permissions, so a crash never leaves half a file."""
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    try:
        mode = os.stat(path).st_mode & 0o777
    except FileNotFoundError:
        mode = 0o644
    import tempfile  # here, not at the top: a hook that writes nothing doesn't pay for loading it
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".nsit-tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def remove_file(path):
    with contextlib.suppress(FileNotFoundError):
        os.unlink(path)


@contextlib.contextmanager
def locked(root):
    """Hold an exclusive lock on the plugin's state while reading and writing it."""
    state = os.path.join(root, STATE_DIR, ".state")
    os.makedirs(state, exist_ok=True)
    ensure_gitignore(root)
    f = open(os.path.join(state, "lock"), "a+")
    try:
        try:
            import fcntl  # macOS and Linux
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        except ImportError:  # Windows: hooks of parallel tool calls run at once there too
            _lock_windows(f)
        yield
    finally:
        if os.name == "nt":
            _unlock_windows(f)
        f.close()


LOCK_WAIT = 60  # seconds; a hook's own timeout ends it sooner


def _lock_windows(f):
    """Lock the lock file's first byte, waiting while another process holds it."""
    import msvcrt
    import time
    give_up = time.time() + LOCK_WAIT
    while True:
        f.seek(0)
        try:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            return
        except OSError:
            if time.time() > give_up:
                raise OSError("never-say-it-twice: another process has held the state lock for %d seconds" % LOCK_WAIT)
            time.sleep(0.02)


def _unlock_windows(f):
    import msvcrt
    try:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError:  # it was never taken
        pass


def ensure_gitignore(root):
    """Keep local session state out of git: it is per machine and per session."""
    path = os.path.join(root, STATE_DIR, ".gitignore")
    if not os.path.exists(path):
        atomic_write(path, "# Local session state of never-say-it-twice: per machine, never committed.\n.state/\n")


def newline_of(text):
    return "\r\n" if "\r\n" in text else "\n"


def slugify(text, words=6, limit=48):
    parts = re.findall(r"[a-z0-9]+", text.lower())
    slug = "-".join(parts[:words])[:limit].strip("-")
    return slug or "rule"


def _brace_end(text, start):
    """Where the brace that opens at start is closed, or -1."""
    depth = 0
    for i in range(start, len(text)):
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        if not depth:
            return i
    return -1


def split_commas(text):
    """The parts between the commas. A comma inside braces belongs to its glob: `src/*.{ts,tsx}` is one part."""
    parts, start, i = [], 0, 0
    while i < len(text):
        if text[i] == "{":
            i = max(i, _brace_end(text, i))
        elif text[i] == ",":
            parts.append(text[start:i])
            start = i + 1
        i += 1
    return parts + [text[start:]]


def expand_braces(glob):
    """The globs a glob with braces stands for: `*.{ts,tsx}` -> `*.ts` and `*.tsx`. At most 1000, because each
    pair of braces multiplies them and the hooks read them on every call."""
    return list(itertools.islice(_each_choice(glob), 1000))


def _each_choice(glob):
    start = glob.find("{")
    while start >= 0:
        end = _brace_end(glob, start)
        choices = split_commas(glob[start + 1:end]) if end > 0 else []
        if len(choices) > 1:
            for c in choices:
                yield from _each_choice(glob[:start] + c + glob[end + 1:])
            return
        start = glob.find("{", start + 1)
    yield glob


def one_line(text):
    """Collapse whitespace so a value fits on one line."""
    return re.sub(r"\s+", " ", str(text or "")).strip()


def shown(text, most=400):
    """A rule's text where Claude is told to change or retire it: whole, or with a mark that there is more."""
    text = one_line(text)
    return text if len(text) <= most else text[:most].rstrip() + "... (read the rest in the file)"


def clean_text(text):
    """Drop control characters (they break YAML and markdown) and trim."""
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", "", str(text or ""))
    return text.strip()


def sentence(text):
    """End a rule or reason with a full stop when it has no closing punctuation."""
    text = one_line(text)
    core = text.rstrip(")`\"'")  # "(... master..HEAD)" still needs one; "(see the docs.)" has one
    if text and (not core or core[-1] not in ".!?:"):
        text += "."
    return text
