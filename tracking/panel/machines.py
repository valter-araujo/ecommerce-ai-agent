"""Read the machines with read-only commands: this Mac (or Linux), the VPS over SSH, Docker, GitHub Actions.

Every reading keeps its time. A failed reading keeps the last good one with its real age;
a source with no setup is reported as "not connected", never as a guessed value.
"""
import json
import os
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

from . import config

SSH_TIMEOUT_S = 10
# One read-only command line on the VPS. It changes nothing there.
VPS_COMMAND = (
    "nproc; echo ---; cat /proc/loadavg; echo ---; "
    "head -1 /proc/stat; sleep 1; head -1 /proc/stat; echo ---; "
    "free -b | awk '/^Mem:/{print $2, $3}'; echo ---; "
    "df -P / | awk 'NR==2{print $5}'; echo ---; "
    "(journalctl -k --since '-1h' 2>/dev/null | grep -ci 'out of memory' || true); echo ---; "
    "(docker ps -a --format '{{.Names}}\t{{.State}}\t{{.Status}}\t{{.Label \"com.myonlineretail.commit\"}}' 2>/dev/null || echo NO_DOCKER); echo ---; "
    "(docker stats --no-stream --format '{{.Name}}\t{{.CPUPerc}}\t{{.MemPerc}}\t{{.MemUsage}}' 2>/dev/null || true)"
)


@dataclass
class Container:
    name: str
    state: str
    status: str
    cpu: float | None = None  # docker stats CPUPerc: percent of ONE core (a 4-core VPS goes up to 400)
    mem: float | None = None  # docker stats MemPerc: percent of the memory limit; with no limit, of the host RAM
    commit: str = ""  # label com.myonlineretail.commit: the short commit the image was built from
    mem_bytes: int | None = None  # docker stats MemUsage, the part before " / "


@dataclass
class Machine:
    name: str
    connected: bool
    why: str = ""  # what is missing when not connected, or the last error
    read_at: str | None = None  # ISO UTC
    cpus: int | None = None
    cpu_pct: float | None = None
    load: float | None = None
    mem_total: int | None = None
    mem_used: int | None = None
    disk_pct: int | None = None
    oom_1h: int | None = None
    containers: list[Container] | None = None
    error: str = ""
    runner: str | None = None  # CI slot on this computer (ci_runner.CiRunner.slot); None = not read


@dataclass
class GithubActions:
    connected: bool
    read_at: str | None = None
    running: int | None = None
    queued: int | None = None
    paid_used: float | None = None  # minutes or US$, as the API gives it
    paid_limit: float | None = None
    paid_unit: str = ""
    paid_cost: float | None = None  # US$ net this month
    paid_why: str = "billing not readable with this gh login"
    error: str = ""
    workflows: int | None = None   # workflow files in this repository; 0 means it uses no Actions minutes
    self_hosted_only: bool | None = None  # every job asks for a self-hosted runner, so no hosted minute is spent


@dataclass
class Machines:
    mac: Machine
    vps: Machine
    github: GithubActions
    vm: Machine | None = None   # the CI VM on the Mac (read_vm); None = not read
    expected_services: list[str] = field(default_factory=list)
    projects: set[str] = field(default_factory=set)
    fixed_names: dict = field(default_factory=dict)


def local_settings(tracking_dir: str) -> dict:
    """tracking/.panel-local.json (not in Git): {"vps_ssh": "root@1.2.3.4"}."""
    try:
        with open(os.path.join(tracking_dir, ".panel-local.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _cpu_from_stat(a: str, b: str) -> float | None:
    try:
        x = [int(v) for v in a.split()[1:]]
        y = [int(v) for v in b.split()[1:]]
    except ValueError:
        return None
    idle = (y[3] + y[4]) - (x[3] + x[4])
    total = sum(y) - sum(x)
    return round(100 * (1 - idle / total), 1) if total > 0 else None


def parse_vps(out: str) -> Machine:
    parts = [p.strip() for p in out.split("---")]
    m = Machine("VPS Hostinger", True, read_at=_now_iso())
    m.cpus = int(parts[0]) if parts[0].isdigit() else None
    m.load = float(parts[1].split()[0]) if parts[1] else None
    stat = parts[2].splitlines()
    if len(stat) == 2:
        m.cpu_pct = _cpu_from_stat(stat[0], stat[1])
    mem = parts[3].split()
    if len(mem) == 2:
        m.mem_total, m.mem_used = int(mem[0]), int(mem[1])
    m.disk_pct = int(parts[4].rstrip("%")) if parts[4].rstrip("%").isdigit() else None
    m.oom_1h = int(parts[5]) if parts[5].isdigit() else None
    if parts[6] == "NO_DOCKER":
        m.containers = None
    else:
        stats = {}
        for line in (parts[7] if len(parts) > 7 else "").splitlines():
            f = line.split("\t")
            if len(f) >= 3:
                stats[f[0]] = (_pct(f[1]), _pct(f[2]), _bytes(f[3].split("/")[0]) if len(f) > 3 else None)
        m.containers = []
        for line in parts[6].splitlines():
            f = line.split("\t")
            if len(f) in (3, 4):
                cpu, mem_pct, mem_bytes = stats.get(f[0], (None, None, None))
                m.containers.append(Container(f[0], f[1], f[2], cpu, mem_pct, f[3].strip() if len(f) == 4 else "", mem_bytes))
    return m


UNITS = {"B": 1, "KiB": 1024, "MiB": 1024 ** 2, "GiB": 1024 ** 3, "TiB": 1024 ** 4, "kB": 1000, "MB": 1000 ** 2, "GB": 1000 ** 3}


def _bytes(s: str) -> int | None:
    """'152.3MiB' -> bytes, as docker stats writes MemUsage."""
    match = re.fullmatch(r"([\d.]+)\s*([A-Za-z]+)", s.strip())
    if not match or match.group(2) not in UNITS:
        return None
    return round(float(match.group(1)) * UNITS[match.group(2)])


def _pct(s: str) -> float | None:
    try:
        return float(s.strip().rstrip("%"))
    except ValueError:
        return None


def read_vps(target: str | None, run=subprocess.run) -> Machine:
    if not target:
        return Machine("VPS Hostinger", False,
                       why='not connected: create tracking/.panel-local.json with {"vps_ssh": "root@<IP>"}')
    cmd = ["ssh", "-o", "BatchMode=yes", "-o", f"ConnectTimeout={SSH_TIMEOUT_S // 2}", target, VPS_COMMAND]
    try:
        out = run(cmd, capture_output=True, text=True, timeout=SSH_TIMEOUT_S, check=True)
        return parse_vps(out.stdout)
    except subprocess.CalledProcessError as exc:
        err = (exc.stderr or "").strip().splitlines()
        return Machine("VPS Hostinger", True, error=(err[-1] if err else f"ssh exit {exc.returncode}")[:120])
    except (subprocess.SubprocessError, OSError, ValueError, IndexError) as exc:
        return Machine("VPS Hostinger", True, error=type(exc).__name__)


VM_NAME_SHOWN = "Mac VM"
VM_TIMEOUT_S = 10


def read_vm(vm: str, vm_status: str | None, run=subprocess.run) -> Machine:
    """The CI VM on the Mac (Lima), read with the same read-only command line as the VPS, through `limactl shell`.
    Only a Running VM is read: a stopped one is told by its Lima status, never started here."""
    if vm_status is None:
        return Machine(VM_NAME_SHOWN, False, why="limactl not read on this computer")
    if vm_status != "Running":
        return Machine(VM_NAME_SHOWN, False, why=f"VM {vm} {(vm_status or 'not found').lower()} (limactl list)")
    try:
        out = run(["limactl", "shell", "--workdir", "/", vm, "--", "sh", "-c", VPS_COMMAND],
                  capture_output=True, text=True, timeout=VM_TIMEOUT_S, check=True, stdin=subprocess.DEVNULL)
        m = parse_vps(out.stdout)
        m.name = VM_NAME_SHOWN
        return m
    except subprocess.CalledProcessError as exc:
        err = (exc.stderr or "").strip().splitlines()
        return Machine(VM_NAME_SHOWN, True, error=(err[-1] if err else f"limactl exit {exc.returncode}")[:120])
    except (subprocess.SubprocessError, OSError, ValueError, IndexError) as exc:
        return Machine(VM_NAME_SHOWN, True, error=type(exc).__name__)


def _mac_memory(run) -> tuple[int | None, int | None]:
    if os.path.exists("/proc/meminfo"):
        info = {}
        with open("/proc/meminfo", encoding="utf-8") as fh:
            for line in fh:
                k, v = line.split(":", 1)
                info[k] = int(v.split()[0]) * 1024
        total = info.get("MemTotal")
        return total, (total - info.get("MemAvailable", 0)) if total else None
    try:
        total = int(run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=3).stdout)
        vm = run(["vm_stat"], capture_output=True, text=True, timeout=3).stdout
        page = int(re.search(r"page size of (\d+)", vm).group(1))
        pages = {k.strip(): int(v.strip().rstrip(".")) for k, v in
                 (line.split(":", 1) for line in vm.splitlines()[1:] if ":" in line)}
        free = (pages.get("Pages free", 0) + pages.get("Pages inactive", 0) + pages.get("Pages speculative", 0)) * page
        return total, total - free
    except (subprocess.SubprocessError, OSError, ValueError, AttributeError):
        return None, None


def read_local(run=subprocess.run) -> Machine:
    name = "Mac" if os.uname().sysname == "Darwin" else "This computer"
    m = Machine(name, True, read_at=_now_iso())
    try:
        m.cpus = os.cpu_count()
        m.load = round(os.getloadavg()[0], 2)
        ps = run(["ps", "-A", "-o", "%cpu="], capture_output=True, text=True, timeout=3).stdout
        total = sum(float(x) for x in ps.split() if re.fullmatch(r"[\d.]+", x))
        m.cpu_pct = round(min(100.0, total / (m.cpus or 1)), 1)
        m.mem_total, m.mem_used = _mac_memory(run)
        du = shutil.disk_usage("/")
        m.disk_pct = round(100 * du.used / du.total)
        if shutil.which("docker"):
            out = run(["docker", "ps", "-a", "--format",
                       '{{.Names}}\t{{.State}}\t{{.Status}}\t{{.Label "com.myonlineretail.commit"}}'],
                      capture_output=True, text=True, timeout=5)
            if out.returncode == 0:
                m.containers = [Container(*f[:3], commit=f[3].strip() if len(f) > 3 else "")
                                for f in (line.split("\t") for line in out.stdout.splitlines()) if len(f) >= 3]
    except (subprocess.SubprocessError, OSError, ValueError) as exc:
        m.error = type(exc).__name__
    return m


def read_github_actions(run=subprocess.run) -> GithubActions:
    def gh(path: str):
        out = run(["gh", "api", path], capture_output=True, text=True,
                  timeout=config.GITHUB_TIMEOUT_S, check=True)
        return json.loads(out.stdout)

    g = GithubActions(True, read_at=_now_iso())
    try:
        g.running = gh(f"repos/{config.REPO}/actions/runs?status=in_progress&per_page=1")["total_count"]
        g.queued = gh(f"repos/{config.REPO}/actions/runs?status=queued&per_page=1")["total_count"]
    except (subprocess.SubprocessError, OSError, ValueError, KeyError) as exc:
        return GithubActions(True, error=type(exc).__name__)
    try:
        g.workflows = gh(f"repos/{config.REPO}/actions/workflows?per_page=1")["total_count"]
    except (subprocess.SubprocessError, OSError, ValueError, KeyError):
        pass
    owner = config.REPO.split("/")[0]
    now = datetime.now(timezone.utc)
    try:  # enhanced billing platform: usage report of the personal account, this month
        items = gh(f"users/{owner}/settings/billing/usage?year={now.year}&month={now.month}").get("usageItems", [])
        actions = [i for i in items if str(i.get("product", "")).lower() == "actions"]
        g.paid_used = sum(float(i.get("quantity") or 0) for i in actions if i.get("unitType") == "minutes")
        g.paid_cost = sum(float(i.get("netAmount") or 0) for i in actions)
        g.paid_unit, g.paid_why = "min", ""
    except (subprocess.SubprocessError, OSError, ValueError, KeyError, TypeError):
        g.paid_why = ("account billing not readable with this gh login "
                      "(the usage report needs the account's billing permission)")
    return g


def self_hosted_only(repo_root: str) -> bool | None:
    """True when every `runs-on:` of .github/workflows names self-hosted; None when there is no workflow file."""
    wf = os.path.join(repo_root, ".github", "workflows")
    try:
        texts = [open(os.path.join(wf, f), encoding="utf-8").read() for f in sorted(os.listdir(wf)) if f.endswith((".yml", ".yaml"))]
    except OSError:
        return None
    runs = [line for t in texts for line in t.splitlines() if line.strip().startswith("runs-on:")]
    return all("self-hosted" in line for line in runs) if runs else None


COMPOSE_FILES = ("docker-compose.yml", "docker-compose.vps.yml")


def _compose_texts(repo_root: str) -> list[str]:
    out = []
    for name in COMPOSE_FILES:
        try:
            with open(os.path.join(repo_root, name), encoding="utf-8") as fh:
                out.append(fh.read())
        except OSError:
            pass
    return out


def _services_block(text: str) -> str:
    # only the keys under the top-level `services:`; `secrets:`, `volumes:` and the rest are not containers
    m = re.search(r"^services:\s*\n(.*?)(?=^\S|\Z)", text, re.MULTILINE | re.DOTALL)
    return m.group(1) if m else ""


def expected_services(repo_root: str) -> list[str]:
    """Service names in docker-compose.yml and docker-compose.vps.yml: the containers the demo expects."""
    names: list[str] = []
    for text in _compose_texts(repo_root):
        for s in re.findall(r"^  ([A-Za-z0-9_.-]+):\s*$", _services_block(text), re.MULTILINE):
            if s not in names:
                names.append(s)
    return names


def container_names(repo_root: str) -> dict[str, str]:
    """Fixed `container_name:` of each service, when the compose files set one."""
    out = {}
    for text in _compose_texts(repo_root):
        for svc, body in re.findall(r"^  ([A-Za-z0-9_.-]+):\s*\n((?:^(?:    .*|\s*)\n)*)", _services_block(text), re.MULTILINE):
            m = re.search(r"^    container_name:\s*['\"]?([A-Za-z0-9_.-]+)", body, re.MULTILINE)
            if m:
                out[svc] = m.group(1)
    return out


def compose_projects(repo_root: str) -> set[str]:
    """Names Docker Compose gives this project's containers: the top-level `name:`, else the folder name."""
    names = {os.path.basename(os.path.abspath(repo_root)).lower(), "ecommerce-ai-agent"}
    for text in _compose_texts(repo_root):
        m = re.search(r"^name:\s*['\"]?([A-Za-z0-9_.-]+)", text, re.MULTILINE)
        if m:
            names.add(m.group(1).lower())
    return names


def service_of(container: str, services: list[str], projects: set[str], fixed: dict[str, str] | None = None) -> str | None:
    """Which of this project's services a container is: its fixed container_name, or `<project>-<service>-<n>`."""
    for svc, name in (fixed or {}).items():
        if container == name:
            return svc
    m = re.fullmatch(r"(.+)[-_]([A-Za-z0-9_.-]+?)[-_]\d+", container.lower())
    if m and m.group(1) in projects and m.group(2) in services:
        return m.group(2)
    return None


def is_ours(container: str, services: list[str], projects: set[str], fixed: dict[str, str] | None = None) -> bool:
    return service_of(container, services, projects, fixed) is not None


def keep_last_good(new: Machine, cache: dict | None) -> Machine:
    """A failed read keeps the last good reading, with its own time, and the error."""
    if new.error and cache and cache.get("read_at"):
        old = Machine(**{**cache, "containers": [Container(**c) for c in cache["containers"]]
                         if cache.get("containers") is not None else None})
        old.error = new.error
        return old
    return new


def to_json(m: Machine) -> dict:
    return asdict(m)
