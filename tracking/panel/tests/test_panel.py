import json
import os
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from tracking.panel import config
from tracking.panel.checklist import parse_checklist
from tracking.panel.github import Reading, read_prs
from tracking.panel.links import IN_PROGRESS, MERGED, WAITING, PullRequest, derive, title_ids
from tracking.panel.notes import CONTRADICTED, HIDDEN, OK, STALE, judge, parse_notes, write_notes
from tracking.panel.plan import PlanNotUnderstood, parse_plan
from tracking.panel.state import build

HERE = os.path.dirname(__file__)
TRACKING = os.path.dirname(os.path.dirname(HERE))
NOW = datetime(2026, 12, 16, 16, 30, tzinfo=timezone.utc)


def plan_text(n=10, header="> PROPOSTA"):
    rows = "\n".join(f"| 1 | **T-{i:02d}** task {i} | ok | — | agente | 17/12 |" for i in range(1, n + 1))
    return f"{header}\n\n| Sprint | Tarefa | Entrega | Depende de | Dono | Prazo |\n|---|---|---|---|---|---|\n{rows}\n"


def pr(n, title, branch="x", state="OPEN", merged_at=None, **kw):
    return PullRequest(n, title, branch, state, merged_at, **kw)


class PlanTests(unittest.TestCase):
    def test_reads_real_plan(self):
        with open(os.path.join(TRACKING, "plan.md"), encoding="utf-8") as fh:
            plan = parse_plan(fh.read())
        # the plan grows with the owner's decisions: every task row is read, once
        with open(os.path.join(TRACKING, "plan.md"), encoding="utf-8") as fh:
            rows = sum(1 for line in fh if line.startswith("| ") and "| **" in line)
        self.assertEqual(len(plan.tasks), rows)
        self.assertEqual(len({t.id for t in plan.tasks}), rows)
        self.assertTrue(plan.approved)
        self.assertEqual(plan.sprints(), ["0", "1", "2", "L", "D", "3", "4", "X"])
        agt6 = next(t for t in plan.tasks if t.id == "AGT-06")
        self.assertIn("ATLAS-02", agt6.depends_on)
        self.assertEqual(agt6.due.isoformat(), "2026-12-17")

    def test_id_without_bold_is_ignored_and_small_plan_refused(self):
        text = plan_text(9) + "| 1 | T-99 no bold | ok | — | agente | 17/12 |\n"
        with self.assertRaises(PlanNotUnderstood):
            parse_plan(text)

    def test_approved_flag(self):
        self.assertTrue(parse_plan(plan_text(header="> Approved by the owner on Dec 16")).approved)


class LinkTests(unittest.TestCase):
    def setUp(self):
        self.plan = parse_plan(plan_text())

    def test_title_forms(self):
        self.assertEqual(title_ids("T-01: thing"), ["T-01"])
        self.assertEqual(title_ids("T-01 and T-02: thing"), ["T-01", "T-02"])
        self.assertEqual(title_ids("T-01, T-02, T-03: thing"), ["T-01", "T-02", "T-03"])
        self.assertEqual(title_ids("fix: round totals (T-03)"), ["T-03"])
        self.assertEqual(title_ids("Sprint 0: base (T-01, T-02)"), ["T-01", "T-02"])
        self.assertEqual(title_ids("fix (T-01, ADR 0062)"), [])
        self.assertEqual(title_ids("T-01/T-02: thing"), [])
        self.assertEqual(title_ids("docs: T-01 notes: x"), [])

    def test_states(self):
        prs = [pr(1, "T-01: a"), pr(2, "T-02: b", state="MERGED"),
               pr(3, "x", branch="t/t-03"), pr(4, "x", branch="t/t-04-prep", state="MERGED")]
        states, extras = derive(self.plan, prs, set())
        self.assertEqual(states["T-01"].state, IN_PROGRESS)
        self.assertEqual(states["T-02"].state, MERGED)
        self.assertEqual(states["T-03"].state, IN_PROGRESS)
        self.assertNotEqual(states["T-04"].state, MERGED)
        self.assertEqual(states["T-05"].state, WAITING)
        self.assertEqual(extras, [])

    def test_merged_task_never_goes_back(self):
        prs = [pr(1, "T-01: a", state="MERGED"), pr(2, "T-01: follow-up")]
        states, extras = derive(self.plan, prs, set())
        self.assertEqual(states["T-01"].state, MERGED)
        self.assertEqual([e.prs for e in extras], [[2]])

    def test_done_note_only_without_open_pr(self):
        states, _ = derive(self.plan, [pr(1, "T-01: a")], {"T-01", "T-02"})
        self.assertEqual(states["T-01"].state, IN_PROGRESS)
        self.assertEqual(states["T-02"].state, MERGED)

    def test_extras(self):
        start = datetime(2026, 12, 16, tzinfo=timezone.utc)
        prs = [pr(7, "Etapa 1: skeleton"),
               pr(8, "old", state="MERGED", merged_at=start - timedelta(days=1)),
               pr(9, "gone", state="CLOSED"),
               pr(10, "X-FIX-01: panel fix", state="MERGED", merged_at=start)]
        _, extras = derive(self.plan, prs, set(), start)
        self.assertEqual({e.name: e.state for e in extras}, {"PR#7": IN_PROGRESS, "X-FIX-01": MERGED})


class NoteTests(unittest.TestCase):
    def test_you_needs_where_and_say(self):
        notes, refused = parse_notes(
            "YOU A: do it | WHERE: chat | SAY: 'ok' @2026-12-16T16:00Z\nYOU B: no where\n# comment\n")
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0].where, "chat")
        self.assertEqual(len(refused), 1)

    def test_ttl_and_verdicts(self):
        notes, _ = parse_notes("\n".join([
            "NEXT: soon @2026-12-16T15:45Z",            # 45 min old, ttl 30 min -> stale
            "NEXT: ancient @2026-12-16T13:00Z",         # > 4x ttl -> hidden
            "NEXT: long @2026-12-10T00:00Z ttl=168h",   # within 7 days -> ok
            "NEXT: wait #5 is merged @2026-12-16T16:20Z",
            "NEXT: #6 is green @2026-12-16T16:20Z",
            "NEXT: after #5 is merged, rebase @2026-12-16T16:20Z",
            "NEXT: #7 shipped @2026-12-16T16:20Z",
        ]))
        prs = [pr(5, "a"), pr(6, "b", checks="fail"), pr(7, "c", state="MERGED")]
        verdicts = [j.verdict for j in judge(notes, prs, NOW)]
        self.assertEqual(verdicts, [STALE, HIDDEN, OK, CONTRADICTED, CONTRADICTED, OK, HIDDEN])

    def test_real_notes_file_parses(self):
        with open(os.path.join(TRACKING, "notes.txt"), encoding="utf-8") as fh:
            notes, refused = parse_notes(fh.read())
        self.assertEqual(refused, [])
        # the real file changes as the owner does their part: it must parse, and every YOU note must say WHERE and what to SAY
        self.assertTrue(notes)
        for n in notes:
            if n.tag == "YOU":
                self.assertTrue(n.where and n.say, n.text)

    def test_atomic_write(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "notes.txt")
            write_notes(path, ["NEXT: a", "NEXT: b"])
            with open(path, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), "NEXT: a\nNEXT: b\n")
            self.assertEqual(os.listdir(d), ["notes.txt"])


class GithubTests(unittest.TestCase):
    def test_failure_keeps_last_good_answer_with_its_age(self):
        with tempfile.TemporaryDirectory() as d:
            cache = os.path.join(d, "prs.json")
            answers = {
                "pulls?state=all": [{"number": 1, "title": "T-01: a", "state": "open", "merged_at": None,
                                     "head": {"ref": "x", "sha": "abc"}, "draft": False, "body": ""}],
                "check-runs": {"check_runs": [{"status": "completed", "conclusion": "failure"}]},
                "pulls/1": {"mergeable_state": "dirty"},
            }

            def ok(cmd, **k):
                key = next(k for k in answers if k in cmd[-1])
                return subprocess.CompletedProcess(cmd, 0, json.dumps(answers[key]), "")

            def boom(*a, **k):
                raise subprocess.TimeoutExpired("gh", 8)

            first = read_prs(cache, run=ok, now=NOW)
            self.assertEqual(first.prs[0].checks, "fail")
            self.assertTrue(first.prs[0].conflict)
            later = NOW + timedelta(minutes=11)
            second = read_prs(cache, run=boom, now=later)
            self.assertEqual(second.read_at, NOW)
            self.assertEqual(len(second.prs), 1)
            self.assertTrue(second.stale(later))
            self.assertFalse(first.stale(NOW + timedelta(minutes=9)))

    def test_reads_every_page_so_old_prs_still_close_their_tasks(self):
        def merged(number):
            return {"number": number, "title": f"T-{number:02d}: x", "state": "closed", "merged_at": "2026-12-16T12:00:00Z",
                    "head": {"ref": "b", "sha": "s"}, "draft": False, "body": ""}

        pages = {1: [merged(n) for n in range(150, 50, -1)], 2: [merged(n) for n in range(50, 0, -1)]}
        asked = []

        def run(cmd, **k):
            page = int(cmd[-1].rsplit("page=", 1)[1])
            asked.append(page)
            return subprocess.CompletedProcess(cmd, 0, json.dumps(pages.get(page, [])), "")

        with tempfile.TemporaryDirectory() as d:
            reading = read_prs(os.path.join(d, "prs.json"), run=run, now=NOW)
        self.assertEqual(asked, [1, 2])
        self.assertEqual(len(reading.prs), 150)
        self.assertIn(1, {p.number for p in reading.prs})


class StateTests(unittest.TestCase):
    def test_days_left_and_attention(self):
        plan = parse_plan(plan_text())
        notes, refused = parse_notes("YOU A: do | WHERE: chat | SAY: 'ok' @2026-12-16T16:00Z")
        checklist = parse_checklist("## Atlas\n- [x] one\n- [ ] two\n")
        for day, left in ((16, 7), (22, 1), (23, 0)):
            now = datetime(2026, 12, day, 15, 0, tzinfo=timezone.utc)
            st = build(plan, Reading([], now), judge(notes, [], now), refused, checklist, now)
            self.assertEqual(st.days_left, left)
        self.assertEqual(st.day_label, "DEMO TODAY")
        late = [a for a in st.attention if a.status == "late"]
        self.assertEqual(len(late), 10)  # all due 17/12, none merged
        self.assertEqual(checklist[0].done, 1)

    def test_stale_github_shows_in_attention(self):
        plan = parse_plan(plan_text())
        st = build(plan, Reading([], NOW - timedelta(minutes=15)), [], [], [], NOW)
        self.assertTrue(st.github_stale)
        self.assertEqual(st.attention[-1].status, "status old")

    def test_local_time_is_brt(self):
        st = build(parse_plan(plan_text()), Reading([], NOW), [], [], [], NOW)
        self.assertEqual(st.now_local.strftime("%H:%M"), "13:30")


class FlowAndTodayTests(unittest.TestCase):
    """Now shows each change on the real path Branch → PR → Tests → Merge → Mac → VPS → Atlas; Today lists the day."""

    def setUp(self):
        from tracking.panel.view import now_rows, today_rows
        self.now_rows, self.today_rows = now_rows, today_rows
        self.plan = parse_plan(plan_text())
        self.prs = [
            pr(1, "T-01: open work", created_at=NOW - timedelta(minutes=5)),
            pr(2, "T-02: merged, not on the Mac", state="MERGED", merged_at=NOW - timedelta(hours=3),
               created_at=NOW - timedelta(hours=4), merge_sha="b"),
            pr(3, "merged and on the Mac long ago", state="MERGED", merged_at=NOW - timedelta(hours=3), merge_sha="c"),
            pr(4, "yesterday", state="MERGED", merged_at=NOW - timedelta(days=1), merge_sha="d")]
        notes, _ = parse_notes("DONE T-03: Atlas cluster ready @2026-12-16T15:00Z\nDECIDED X: old @2026-12-15T15:00Z")
        self.st = build(self.plan, Reading(self.prs, NOW), judge(notes, self.prs, NOW), [], [], NOW)
        self.mac = {2: (False, None), 3: (True, NOW - timedelta(hours=2)), 4: (True, None)}

    def test_now_keeps_open_and_not_yet_on_the_mac(self):
        rows = self.now_rows(self.st, self.plan, self.prs, self.mac)
        self.assertEqual([r.pr for r in rows], [2, 1])
        by = {r.pr: r for r in rows}
        self.assertEqual((by[2].status, by[2].step), ("waits for the Mac", "Mac"))
        self.assertEqual((by[1].status, by[1].step), ("ready to merge", "Merge"))
        self.assertEqual([x.state for x in by[2].steps], ["done", "done", "off", "done", "now", "off", "off"])
        self.assertNotIn("review", " ".join(r.status for r in rows))

    def test_unknown_mac_is_not_connected(self):
        rows = self.now_rows(self.st, self.plan, self.prs, {})
        self.assertEqual({r.pr: r.steps[4].state for r in rows}[2], "off")

    def test_today_lists_merges_opened_prs_and_notes_of_the_local_day(self):
        rows = self.today_rows(self.st, self.plan, self.prs)
        self.assertEqual([(r.what, r.pr) for r in rows], [("opened", 1), ("done", None), ("merged", 2), ("merged", 3)])
        self.assertEqual(rows[2].tasks, "T-02")
        self.assertEqual(rows[3].tasks, "outside the plan")


class DockerTests(unittest.TestCase):
    def test_only_services_are_expected_and_only_our_containers_count(self):
        from tracking.panel import machines as mm
        with tempfile.TemporaryDirectory() as d:
            root = os.path.join(d, "ecommerce-ai-agent")
            os.mkdir(root)
            with open(os.path.join(root, "docker-compose.yml"), "w", encoding="utf-8") as fh:
                fh.write("services:\n  api:\n    build: .\n    secrets:\n      - a\n  web:\n    image: x\n"
                         "\nsecrets:\n  openai_api_key:\n    file: ./secrets/k\n")
            services, projects = mm.expected_services(root), mm.compose_projects(root)
        self.assertEqual(services, ["api", "web"])
        self.assertTrue(mm.is_ours("ecommerce-ai-agent-api-1", services, projects))
        self.assertTrue(mm.is_ours("ecommerce-ai-agent_web_1", services, projects))
        self.assertFalse(mm.is_ours("ravis-api-1", services, projects))
        self.assertFalse(mm.is_ours("openai_api_key", services, projects))


class GithubActionsTests(unittest.TestCase):
    def fake(self, billing):
        def run(cmd, **kw):
            path = cmd[2]
            if "settings/billing" in path:
                if billing is None:
                    raise subprocess.CalledProcessError(1, cmd)
                body = billing
            elif "workflows" in path:
                body = {"total_count": 0}
            else:
                body = {"total_count": 0}
            return subprocess.CompletedProcess(cmd, 0, json.dumps(body), "")
        return run

    def test_no_workflows_is_a_measured_answer_when_billing_is_closed(self):
        from tracking.panel import machines as mm, render_html
        g = mm.read_github_actions(self.fake(None))
        self.assertEqual((g.workflows, g.paid_used), (0, None))
        line = render_html._github_line(g)
        self.assertIn("no workflows", line)
        self.assertNotIn("not connected", line)

    def test_usage_report_sums_actions_minutes(self):
        from tracking.panel import machines as mm
        g = mm.read_github_actions(self.fake({"usageItems": [
            {"product": "Actions", "unitType": "minutes", "quantity": 30, "netAmount": 0},
            {"product": "Actions", "unitType": "minutes", "quantity": 12, "netAmount": 0.1},
            {"product": "Packages", "unitType": "GigabyteHours", "quantity": 5, "netAmount": 0}]}))
        self.assertEqual((g.paid_used, round(g.paid_cost, 2)), (42, 0.1))


class DeployTests(unittest.TestCase):
    def test_fixed_container_names_and_vps_commit(self):
        from tracking.panel import machines as mm
        from tracking.panel.__main__ import vps_commit
        fixed = {"api": "retail-copilot-api", "proxy": "retail-copilot-caddy"}
        self.assertEqual(mm.service_of("retail-copilot-caddy", ["api", "proxy"], {"retail-copilot"}, fixed), "proxy")
        self.assertIsNone(mm.service_of("ravis-api", ["api", "proxy"], {"retail-copilot"}, fixed))
        out = "\n".join(["4", "---", "0.1 0 0 1/1 1", "---", "cpu 1 0 1 8 0 0 0 0 0 0", "cpu 2 0 2 9 0 0 0 0 0 0", "---",
                         "100 50", "---", "10%", "---", "0", "---",
                         "retail-copilot-api\trunning\tUp 5 minutes (healthy)\t411fdb5\nother\trunning\tUp\t", "---", ""])
        vps = mm.parse_vps(out)
        self.assertEqual([c.commit for c in vps.containers], ["411fdb5", ""])
        self.assertEqual(vps_commit(vps), "411fdb5")

    def test_vps_step_follows_the_deployed_commit(self):
        from tracking.panel.view import flow
        merged = pr(5, "T-01: x", state="MERGED", merged_at=NOW, merge_sha="a")
        self.assertEqual(flow(merged, True, None, True, "411fdb5")[5].state, "done")
        self.assertEqual(flow(merged, True, None, False, "411fdb5")[5].state, "now")
        self.assertEqual(flow(merged, True, None, None, "")[5].state, "off")
        self.assertEqual(flow(pr(6, "open"), None, None, None, "411fdb5")[5].state, "wait")


class ReadyTests(unittest.TestCase):
    def test_ready_when_every_dependency_is_merged(self):
        from tracking.panel.view import ready_tasks
        text = plan_text().replace("| 1 | **T-03** task 3 | ok | — |", "| 1 | **T-03** task 3 | ok | T-01, T-02 |")
        plan = parse_plan(text)
        prs = [pr(1, "T-01: done", state="MERGED", merged_at=NOW)]
        st = build(plan, Reading(prs, NOW), [], [], [], NOW)
        ready, blocked = ready_tasks(st, plan)
        self.assertEqual([t.id for t, _ in ready], ["T-02"] + [f"T-{i:02d}" for i in range(4, 11)])
        self.assertEqual([(t.id, m) for t, m in blocked], [("T-03", ["T-02"])])


class WatchTests(unittest.TestCase):
    def test_code_signature_changes_when_a_panel_file_changes(self):
        from tracking.panel.__main__ import code_signature
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "a.py")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("x = 1\n")
            before = code_signature(d)
            with open(os.path.join(d, "notes.txt"), "w", encoding="utf-8") as fh:
                fh.write("not code")
            self.assertEqual(code_signature(d), before)  # only .py files count
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("x = 22\n")
            self.assertNotEqual(code_signature(d), before)


class MachineTests(unittest.TestCase):
    SAMPLE = "\n".join([
        "4", "---", "0.52 0.40 0.30 1/200 999", "---",
        "cpu  100 0 100 800 0 0 0 0 0 0", "cpu  110 0 110 870 10 0 0 0 0 0", "---",
        "16000000000 2000000000", "---", "33%", "---", "0", "---",
        "app-api-1\trunning\tUp 2 hours", "---", "app-api-1\t1.50%\t12.00%\t152.3MiB / 15.62GiB"])

    def test_parse_vps(self):
        from tracking.panel.machines import parse_vps
        m = parse_vps(self.SAMPLE)
        self.assertEqual((m.cpus, m.load, m.disk_pct, m.oom_1h), (4, 0.52, 33, 0))
        self.assertEqual(m.cpu_pct, 20.0)  # 20 busy of 100 jiffies (10 idle + 10 iowait excluded)
        self.assertEqual(m.mem_used, 2000000000)
        self.assertEqual((m.containers[0].name, m.containers[0].cpu, m.containers[0].mem), ("app-api-1", 1.5, 12.0))
        self.assertEqual(round(m.containers[0].mem_bytes / 1024 ** 2, 1), 152.3)

    def test_container_cells_show_mib_and_one_decimal(self):
        from tracking.panel import render_html
        from tracking.panel.machines import parse_vps
        m = parse_vps(self.SAMPLE)
        c = m.containers[0]
        self.assertIn("1.5%", render_html._container_cpu(c.cpu))
        cell = render_html._container_mem(c, m)
        self.assertIn("152 MiB · 12.0%", cell)
        self.assertIn("of 14.9 GiB", cell)  # 16e9 bytes of RAM

    def test_vps_not_configured_is_not_connected(self):
        from tracking.panel.machines import read_vps
        m = read_vps(None)
        self.assertFalse(m.connected)
        self.assertIn("not connected", m.why)

    def test_ssh_failure_keeps_last_good_reading(self):
        from tracking.panel.machines import keep_last_good, parse_vps, read_vps, to_json

        def fail(cmd, **k):
            raise subprocess.CalledProcessError(255, cmd, "", "ssh: connect to host x port 22: Operation timed out")

        good = to_json(parse_vps(self.SAMPLE))
        m = keep_last_good(read_vps("root@x", run=fail), good)
        self.assertEqual(m.read_at, good["read_at"])
        self.assertIn("timed out", m.error)

    def test_vps_command_is_read_only(self):
        from tracking.panel.machines import VPS_COMMAND
        for word in ("rm ", "kill", "restart", "docker run", "docker stop", ">", "apt", "systemctl"):
            self.assertNotIn(word, VPS_COMMAND.replace("2>/dev/null", ""))


class MachinesLikeReferenceTests(unittest.TestCase):
    def test_ci_runner_is_on_only_when_vm_loop_and_variable_are_on(self):
        from tracking.panel import ci_runner

        def mac(vm_list, tmux_ok, variable, runners=(), runs=()):
            def run(cmd, **k):
                if cmd[0] == "limactl":
                    return subprocess.CompletedProcess(cmd, 0, vm_list, "")
                if cmd[0] == "tmux":
                    return subprocess.CompletedProcess(cmd, 0 if tmux_ok else 1, "", "")
                if cmd[-1].endswith("variables/CI_RUNNER"):
                    return (subprocess.CompletedProcess(cmd, 0, json.dumps({"value": variable}), "") if variable
                            else subprocess.CompletedProcess(cmd, 1, "", "gh: Not Found (HTTP 404)"))
                if "runners" in cmd[-1]:
                    return subprocess.CompletedProcess(cmd, 0, json.dumps({"runners": list(runners)}), "")
                return subprocess.CompletedProcess(cmd, 0, json.dumps({"workflow_runs": list(runs)}), "")
            return ci_runner.read(run=run, which=lambda name: "/usr/bin/" + name)

        busy = [{"busy": True, "labels": [{"name": "self-hosted"}, {"name": "retail-ci"}]}]
        run = [{"run_number": 7, "head_branch": "main", "status": "completed", "conclusion": "success",
                "updated_at": "2026-12-17T16:20:00Z", "html_url": "https://github.com/x/actions/runs/1"}]
        on = mac("retail-ci\tRunning\nravis-ci\tRunning\n", True, "retail-ci", busy, run)
        self.assertEqual((on.state, on.slot), ("on", "busy"))
        self.assertEqual(on.last_run["number"], 7)
        off = mac("retail-ci\tStopped\n", False, "")
        self.assertEqual((off.state, off.slot, off.variable), ("off", "stopped", ""))
        partly = mac("retail-ci\tRunning\n", False, "retail-ci")
        self.assertEqual((partly.state, partly.slot), ("partly on", "stopped"))
        self.assertEqual(mac("ravis-ci\tRunning\n", False, "").slot, "not installed")
        self.assertIsNone(ci_runner.read(run=None, which=lambda name: None, offline=True).vm)

    def test_ci_line_reminds_to_turn_off_until_it_is_off(self):
        from tracking.panel import render_html
        from tracking.panel.ci_runner import CiRunner

        def ci_line(ci, now):
            return "".join(render_html._ci_runner_parts(ci, now))
        on = CiRunner(read_at=NOW.isoformat(), vm="Running", loop=True, variable="retail-ci", busy=False)
        line = ci_line(on, NOW)
        self.assertIn("turn off by Dec 18 08:00", line)
        self.assertIn("gh variable delete CI_RUNNER", line)
        off = CiRunner(read_at=NOW.isoformat(), vm="Stopped", loop=False, variable="", busy=False)
        self.assertNotIn("turn off by", ci_line(off, NOW))
        late = ci_line(on, datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc))
        self.assertIn("LATE", late)

    def test_self_hosted_only_reads_every_runs_on(self):
        from tracking.panel.machines import self_hosted_only
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(self_hosted_only(d))
            os.makedirs(os.path.join(d, ".github", "workflows"))
            with open(os.path.join(d, ".github", "workflows", "ci.yml"), "w") as fh:
                fh.write("jobs:\n  a:\n    runs-on: [self-hosted, x]\n")
            self.assertTrue(self_hosted_only(d))
            with open(os.path.join(d, ".github", "workflows", "b.yml"), "w") as fh:
                fh.write("jobs:\n  b:\n    runs-on: ubuntu-latest\n")
            self.assertFalse(self_hosted_only(d))

    def test_machine_line_has_slot_and_24h_charts(self):
        from tracking.panel import render_html
        from tracking.panel.machines import Machine
        gib = render_html.GIB
        m = Machine("Mac", True, read_at=NOW.isoformat(), cpus=10, cpu_pct=3, load=1.0, mem_total=16 * gib, mem_used=9 * gib,
                    runner="not installed")
        rows = [{"at": (NOW - timedelta(hours=k)).isoformat(), "mac_cpu": 10 * k, "mac_mem": (8 + k / 10) * gib} for k in (6, 3, 0)]
        line = render_html._machine_line(m, rows, NOW - timedelta(hours=24), "mac")
        self.assertIn("runner not installed", line)
        self.assertEqual(line.count('<figure class="chart">'), 2)
        self.assertIn("now 0% · lowest 0%", line)
        self.assertIn("now 8.0 GiB", line)  # free = 16 - the last reading (8)
        vps = Machine("VPS", True, read_at=NOW.isoformat(), cpus=4, cpu_pct=1, load=0, mem_total=16 * gib, mem_used=gib)
        self.assertIn("no CI runner (by design)", render_html._machine_line(vps, [], NOW, "vps", runner="none"))
        self.assertIn("no history yet", render_html._machine_line(vps, [], NOW, "vps", runner="none"))


class BrandTests(unittest.TestCase):
    def test_logo_and_favicon_come_from_brand_folder(self):
        from tracking.panel import render_html
        logo = render_html._logo()
        self.assertEqual(logo.count("<svg"), 2)
        self.assertNotIn("<script", logo)
        self.assertIn('rel="icon"', render_html._favicon())


class UsageAndAgentsTests(unittest.TestCase):
    TEXT = ("Current session: 48% used · resets Dec 16 at 6pm (America/Sao_Paulo)\n"
            "Current week (all models): 72% used · resets Dec 22 at 12am (America/Sao_Paulo)\n"
            "Current week (Fable): 47% used · resets Dec 21 at 11:59pm (America/Sao_Paulo)\n")

    def test_parse_usage_answer(self):
        from tracking.panel.usage import parse
        r = parse(self.TEXT, NOW.timestamp())
        self.assertEqual((r["five"], r["week"], r["fable"]), (48, 72, 47))
        self.assertIn("five_resets", r)
        with self.assertRaises(ValueError):
            parse("something else", NOW.timestamp())

    def test_read_usage_file_and_staleness(self):
        from tracking.panel.sources import read_usage
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "u.json")
            self.assertFalse(read_usage(path, NOW).connected)
            with open(path, "w") as fh:
                json.dump({"ts": int((NOW - timedelta(hours=2)).timestamp()), "five": 38,
                           "five_resets": "2026-12-16T19:00:00Z", "week": 44, "week_resets": "2026-12-22T03:00:00Z",
                           "fable": 28}, fh)
            u = read_usage(path, NOW)
            self.assertTrue(u.connected and u.stale)
            self.assertEqual([i["label"] for i in u.items], ["5 h", "Week", "Fable"])
            self.assertAlmostEqual(u.items[0]["passed"], 50.0)  # 2.5 h of 5 h left

    def test_agents_count_only_who_works_now(self):
        from tracking.panel import render_html
        from tracking.panel.sources import read_agents
        answers = {
            "branches": [{"name": "claude/a", "commit": {"sha": "w1"}}, {"name": "claude/b", "commit": {"sha": "w2"}},
                         {"name": "claude/c", "commit": {"sha": "w3"}}, {"name": "claude/d", "commit": {"sha": "w4"}},
                         {"name": "main", "commit": {"sha": "w5"}}, {"name": "t/e-01", "commit": {"sha": "w6"}},
                         {"name": "claude/f", "commit": {"sha": "w7"}}],
            "pulls?state=open": [{"number": 9, "title": "Price each region (STORE-05)", "head": {"ref": "claude/b", "sha": "w2"}},
                                 {"number": 10, "title": "E", "head": {"ref": "t/e-01", "sha": "w6"}}],  # a task branch counts too
            "pulls?state=closed": [{"number": 8, "merged_at": "2026-12-16T16:20:00Z", "head": {"ref": "claude/c", "sha": "w3"}}],
            "actions/runs": {"workflow_runs": [{"head_branch": "claude/a", "status": "in_progress", "conclusion": None},
                                               {"head_branch": "claude/a", "status": "completed", "conclusion": "failure"}]},
            "commits/w1": {"commit": {"committer": {"date": "2026-12-16T16:25:00Z"}, "message": "Add the cart\n\nbody"}},  # 5 min ago: working
            "commits/w2": {"commit": {"committer": {"date": "2026-12-16T10:00:00Z"}}},  # open PR: a wait
            "commits/w3": {"commit": {"committer": {"date": "2026-12-16T16:20:00Z"}}},  # merged: out
            "commits/w6": {"commit": {"committer": {"date": "2026-12-16T11:00:00Z"}}},
            "commits/w4": {"commit": {"committer": {"date": "2026-12-16T12:00:00Z"}}},  # old: free slot, not listed
            "commits/w7": {"commit": {"committer": {"date": "2026-12-16T15:30:00Z"}, "message": "Draft the deck"}},  # 1 h: recent
        }

        def run(cmd, **k):
            key = next(k for k in answers if k in cmd[-1])
            return subprocess.CompletedProcess(cmd, 0, json.dumps(answers[key]), "")

        a = read_agents(NOW, run=run)
        self.assertEqual({x["name"]: x["state"] for x in a.items},
                         {"a": "working", "b": "PR open", "t/e-01": "PR open", "f": "recent"})
        doing = {x["name"]: (x["doing"], x["ci"]) for x in a.items}
        self.assertEqual(doing["a"], ("Add the cart", "running"))  # last commit, newest run of the branch
        self.assertEqual(doing["b"][0], "Price each region (STORE-05)")  # an open PR says it with its title
        line = render_html._agents_line(a, 1)
        self.assertIn("1/10 working", line)
        self.assertIn("open PRs 2", line)
        self.assertIn("waiting on you", line)
        self.assertEqual(line.count("<i "), 10)
        self.assertNotIn("idle", line)
        self.assertIn("Add the cart", line)
        self.assertIn("Draft the deck", line)
        # starts shut, and its button tells what a click does (Show while shut, Hide while open)
        self.assertIn('<details class="more" id="agents-details"><summary>Show details', line)
        self.assertIn("'Hide ' : 'Show '", render_html.JS)

    def test_mac_sessions_are_only_this_folders(self):
        from tracking.panel.sources import read_local_sessions
        listing = [{"cwd": "/Users/v/Developer/ecommerce-ai-agent", "name": "Keep folder updated", "status": "busy"},
                   {"cwd": "/Users/v/Developer/ravis", "name": "Other project", "status": "idle"}]
        run = lambda cmd, **k: subprocess.CompletedProcess(cmd, 0, json.dumps(listing), "")
        got = read_local_sessions("/Users/v/Developer/ecommerce-ai-agent", NOW, run=run)
        self.assertEqual([(x["name"], x["state"]) for x in got.items], [("Keep folder updated", "busy")])

        def missing(*a, **k):
            raise FileNotFoundError("claude")
        self.assertFalse(read_local_sessions("/x", NOW, run=missing).connected)


if __name__ == "__main__":
    unittest.main()


class CiSlotsLikeReferenceTests(unittest.TestCase):
    """The CI slot of the Mac VM drawn like the reference panel: work, step N of M, bar, minutes, pace, queue."""
    WORKFLOW = "jobs:\n  backend:\n    name: backend (lint)\n    timeout-minutes: 25\n  frontend:\n    name: frontend (tsc)\n    timeout-minutes: 10\n"

    @staticmethod
    def job(start, ends, total, name="backend (lint)", runner="retail-ci-20261218T151733Z", status="in_progress"):
        t0 = datetime(2026, 12, 18, 15, 0, tzinfo=timezone.utc)
        iso = lambda s: (t0 + timedelta(seconds=s)).isoformat().replace("+00:00", "Z")
        steps = [{"name": f"step {i + 1}", "status": "completed", "started_at": iso(start if i == 0 else ends[i - 1]),
                  "completed_at": iso(e)} for i, e in enumerate(ends)]
        if len(ends) < total:
            steps.append({"name": f"step {len(ends) + 1}", "status": "in_progress", "started_at": iso(ends[-1] if ends else start)})
        steps += [{"name": f"step {i + 1}", "status": "queued"} for i in range(len(steps), total)]
        return {"name": name, "status": status, "conclusion": "success" if status == "completed" else None,
                "runner_name": runner, "started_at": iso(start), "created_at": iso(start), "steps": steps}

    def test_job_limits_come_from_the_workflow(self):
        from tracking.panel.ci_slots import job_limits
        self.assertEqual(job_limits(self.WORKFLOW), {"backend (lint)": 25, "frontend (tsc)": 10})

    def test_busy_slot_has_step_n_of_m_from_github_and_minutes_against_the_limit(self):
        from tracking.panel import ci_slots
        now = datetime(2026, 12, 18, 15, 3, tzinfo=timezone.utc)
        run = {"run_number": 144, "head_branch": "t/avise-me", "display_title": "Avise-me", "status": "in_progress",
               "pull_requests": [{"number": 144}]}
        reading = ci_slots.build([(run, [self.job(0, [1, 2, 11, 12], 11)])], ci_slots.job_limits(self.WORKFLOW), {}, "busy", now)
        slot = reading.slot
        self.assertEqual((slot.state, slot.pull_request, slot.steps_done, slot.steps, slot.step), ("running", 144, 4, 11, "step 5"))
        self.assertEqual((slot.minutes, slot.limit_minutes, slot.situation), (3, 25, "no change"))
        self.assertIsNone(slot.pace)  # no green runs yet: the dial says learning

    def test_pace_follows_the_reference_rule(self):
        from tracking.panel import ci_slots
        green = [self.job(0, [1, 2, 60, 61, 200], 5, status="completed") for _ in range(3)]
        usual = ci_slots.usual_times(green)["backend (lint)"]
        self.assertEqual(usual, {3: 60, 4: 61, 5: 200})   # marks under 20 s are noise
        self.assertAlmostEqual(ci_slots.pace_of(400, 4, 122, usual), 0.5)   # past the usual time of the next step
        self.assertAlmostEqual(ci_slots.pace_of(100, 4, 61, usual), 1.0)    # reached here in the usual time
        self.assertIsNone(ci_slots.pace_of(10, 0, None, {}))

    def test_stuck_needs_no_step_for_2_min_and_80_percent_of_the_limit(self):
        from tracking.panel import ci_slots
        now = datetime(2026, 12, 18, 15, 21, tzinfo=timezone.utc)
        reading = ci_slots.build([({"run_number": 1, "head_branch": "main"}, [self.job(0, [1, 2, 60], 11)])],
                                 ci_slots.job_limits(self.WORKFLOW), {}, "busy", now)
        self.assertEqual((reading.slot.state, reading.slot.situation), ("near its time limit", "stuck"))

    def test_stopped_slot_says_the_measured_cause_and_the_queue_waits(self):
        from tracking.panel import ci_slots, slots_html
        from tracking.panel.ci_runner import CiRunner
        now = datetime(2026, 12, 18, 15, 55, tzinfo=timezone.utc)
        queued = {"name": "backend (lint)", "status": "queued", "created_at": "2026-12-18T15:18:20Z", "steps": []}
        runs = [({"run_number": 141, "head_branch": "x", "status": "queued", "created_at": "2026-12-18T15:18:20Z"}, [queued]),
                ({"run_number": 145, "head_branch": "main", "status": "pending", "created_at": "2026-12-18T15:50:40Z"}, [])]
        reading = ci_slots.build(runs, {}, {}, "stopped", now)
        self.assertEqual(reading.slot.state, "stopped")
        self.assertEqual([w.run for w in reading.queue], [141, 145])
        ci = CiRunner(vm="Stopped", loop=False, variable="retail-ci")
        html = slots_html.slots_block(reading, ci, lambda at: "12:55:00")
        self.assertIn("stopped · loop off (tmux retail-ci)", html)
        self.assertIn("2 runs waiting for s1 · 1 job · oldest 36\u00a0min", html)
        self.assertIn('class="dial"', html)
        self.assertEqual(slots_html.slot_cell(reading), ("off", "stopped · 1 queued"))

    def test_busy_row_draws_one_segment_per_step_and_the_pace_dial(self):
        from tracking.panel import ci_slots, slots_html
        slot = ci_slots.Slot(state="running", pull_request=144, title="Avise-me", job="backend (lint)", step="step 5",
                             steps_done=4, step_names=tuple(f"step {i}" for i in range(1, 12)), minutes=2, limit_minutes=25,
                             situation="advancing", pace=1.04)
        html = slots_html.slots_block(ci_slots.SlotReading(read_at=NOW, slot=slot), None, lambda at: "13:04:10")
        self.assertEqual(html.count("<i class="), 11)
        self.assertIn("step 5 of 11", html)
        self.assertIn("2/25 min", html)
        self.assertIn(">104%<", html)
        self.assertIn("#144 · Avise-me · <span title=\"backend (lint)\">backend</span>", html)


class MacVmLineTests(unittest.TestCase):
    """The CI VM gets its own line, like «Mac VM» in the reference panel."""

    def test_read_vm_reads_a_running_vm_through_limactl_and_never_starts_one(self):
        from tracking.panel import machines as mm
        calls = []

        def run(cmd, **k):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, MachineTests.SAMPLE, "")
        vm = mm.read_vm("retail-ci", "Running", run)
        self.assertEqual((vm.name, vm.cpus, vm.load), ("Mac VM", 4, 0.52))
        self.assertEqual(calls[0][:6], ["limactl", "shell", "--workdir", "/", "retail-ci", "--"])
        stopped = mm.read_vm("retail-ci", "Stopped", run)
        self.assertEqual((stopped.connected, stopped.why), (False, "Lima: stopped (limactl list)"))
        self.assertEqual(len(calls), 1)  # a stopped VM is not touched

    def test_a_stopped_vm_still_shows_its_slot_and_queue(self):
        from tracking.panel import ci_slots, render_html
        from tracking.panel.ci_runner import CiRunner
        from tracking.panel.machines import Machine
        vm = Machine("Mac VM", False, why="VM retail-ci stopped (limactl list)", runner="stopped")
        reading = ci_slots.SlotReading(read_at=NOW, slot=ci_slots.Slot(state="stopped"),
                                       queue=[ci_slots.Waiting(141, "main", None, ("backend",), NOW - timedelta(minutes=5))])
        line = render_html._machine_line(vm, [], NOW, "vm", slots=reading, ci=CiRunner(vm="Stopped", loop=False, variable="retail-ci"))
        self.assertIn("stopped · 1 queued", line)
        self.assertIn("1 run waiting for s1", line)
        mac = Machine("Mac", True, read_at=NOW.isoformat(), cpus=10, cpu_pct=3, load=1.0, runner="in vm")
        self.assertIn("CI runs in the Mac VM", render_html._machine_line(mac, [], NOW, "mac"))


class SlotNameTests(unittest.TestCase):
    def test_slot_is_named_like_the_reference_sprint_pr_title_short_job(self):
        from tracking.panel import ci_slots, render_html
        plan = parse_plan(open(os.path.join(HERE, "..", "..", "plan.md"), encoding="utf-8").read())
        task = plan.tasks[0]
        slot = ci_slots.Slot(state="running", pull_request=7, title=f"Thing ({task.id})", job="backend (lint, unit)")
        prs = [PullRequest(7, f"Thing ({task.id})", "t/x", "OPEN")]
        named = render_html._with_sprint(ci_slots.SlotReading(read_at=NOW, slot=slot), plan, prs, NOW.date()).slot
        self.assertEqual(named.sprint, f"S{task.sprint}")
        self.assertEqual(named.short_job, "backend")
        main = ci_slots.Slot(state="running", branch="main", job="frontend (tsc)")
        self.assertEqual(render_html._with_sprint(ci_slots.SlotReading(read_at=NOW, slot=main), plan, [], NOW.date()).slot.sprint,
                         "S" + plan.current_sprint(NOW.date()).key)


class WholePanelRunTests(unittest.TestCase):
    """The real entry point, end to end and offline: catches wiring that the unit tests of each part do not
    (18/12: a new Machines field shifted positional arguments and every run failed)."""

    def test_once_offline_renders_the_whole_page(self):
        from unittest import mock

        from tracking.panel import __main__ as panel
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "panel.html")
            with mock.patch.object(panel, "OUT", out), mock.patch.object(panel, "CACHE_DIR", d), \
                    mock.patch.object(panel, "_refresh_usage_in_background", lambda: None):
                board = panel.once(offline=True)
            with open(out, encoding="utf-8") as fh:
                page = fh.read()
        self.assertIn("Machines", page)
        self.assertIn("Mac VM", page)
        self.assertTrue(board)
