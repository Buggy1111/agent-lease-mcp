"""Isolated write-mode fix execution and verification for Bridge."""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path

from . import fix_runner
from .hygiene import redact
from .launch_gate import launch_gate
from .models import DeliveryState


def fix_ro_paths() -> tuple[str, ...]:
    """Další cesty jen pro čtení pro zápisové běhy (např. toolchain mimo systém), z AGENT_LEASE_FIX_RO_PATHS."""
    return tuple(p for p in os.environ.get("AGENT_LEASE_FIX_RO_PATHS", "").split(":") if p)


class BridgeFixMixin:
    def _run_fix(self, mid: int, token: str, delivery, prompt: str, scope: dict, tick,
                 report_key: str | None = None) -> bool:
        """C1b: oprava ve vlastním klonu pod bwrap; commit a předání větve dělá důvěryhodný proces."""
        from . import bridge as _bridge

        def hold(reason: str, body: str) -> bool:
            self.store.complete(mid, self.agent, token, DeliveryState.NEEDS_REVIEW,
                                f"Fix #{mid}: {body}", error=f"fix: {reason}")
            return True
        if self.runner is not None:
            return hold("needs a subprocess bridge", "a callable runner cannot run write-mode fixes.")
        if not Path(fix_runner.BWRAP).exists():
            return hold("bubblewrap missing", "bubblewrap is not installed; nothing was started.")
        base_dir = Path(os.environ.get("AGENT_LEASE_FIX_DIR") or Path.home() / ".cache" / "agent-lease-fix")
        workdir = base_dir / f"{mid}-{uuid.uuid4().hex[:8]}"

        def stopped() -> bool:
            if self._cleanup_blocked:
                return hold("process cleanup not confirmed", f"verification stopped; clone kept at {workdir}.")
            fix_runner.cleanup(workdir)
            self.store.heartbeat(self.worker_identity, status=f"bridge: fix #{mid} stopped (lease lost)")
            return True

        def owns_task() -> bool:
            return self.store.holds(mid, self.agent, token)

        def supervise_test(argv: list[str], *, timeout: int) -> subprocess.CompletedProcess:
            try:
                self._run_fence.acquire(mid, cgroup=self.use_cgroup)
            except FileExistsError as exc:
                # cizí plot (souběžný worker / mrtvý pokus): nic jsme nespustili, neblokovat se navždy
                raise subprocess.SubprocessError("command fence unavailable") from exc
            except BaseException:
                self._cleanup_blocked = True   # jiná chyba mohla nechat náš rozepsaný plot
                raise
            try:
                result = _bridge.run_command("", "", timeout=timeout, on_tick=tick,
                                     gate=lambda: launch_gate(self.store.db_path), can_launch=owns_task,
                                     use_cgroup=self.use_cgroup,
                                     on_cgroup_created=self._run_fence.record_cgroup,
                                     wrap=lambda _argv, _tmp: argv)
                if result.cleanup_failed:
                    raise fix_runner.VerificationStopped("test process cleanup not confirmed")
                self._run_fence.release()
            except BaseException:
                self._cleanup_blocked = True
                raise
            if result.aborted:
                raise fix_runner.VerificationStopped("task ownership lost during test")
            if result.returncode is None:
                raise subprocess.SubprocessError(result.output)
            return subprocess.CompletedProcess(argv, result.returncode, result.output.encode(), b"")

        # D2: mimo Autonomní režim nic nepřipravovat (klon, HOME, přihlášení); znovu i pod launch_gate
        if self.store.mode()["mode"] != "autonomous":
            return hold("mode", "not started: write-mode fixes run only in the autonomous mode.")
        try:
            base_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
            clone = fix_runner.prepare(Path(scope["repo"]), scope["base_commit"], workdir)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            fix_runner.cleanup(workdir)
            return hold("clone failed", f"could not prepare an isolated clone: {str(exc)[:300]}")
        allowed = scope["allowed"]
        prompt += (f"\n\n--- WRITE-MODE FIX (isolated clone) ---\nYou work in an isolated copy of the "
                   f"repository at {clone}. Edit only: {', '.join(allowed) or 'any project file'}. "
                   "CI, deploy and git files are off limits. First add a regression test that fails "
                   "without the fix, then fix the bug and run the tests. Do not commit or push; your "
                   "changes are checked and committed after you finish.")
        # Výchozí CLI (read-only příkaz, i s připnutým modelem) → zápisová varianta téhož CLI
        # se stejným modelem; vlastní příkaz operátora zůstává (integrace C3, review #20 Nox).
        command = os.environ.get("AGENT_LEASE_FIX_COMMAND") or (
            _bridge.with_model(self.agent, fix_runner.FIX_COMMANDS.get(self.agent, ""), self.requested_model or "")
            if self.read_only else self.command)
        if not command:
            fix_runner.cleanup(workdir)
            return hold("no command", f"no write-mode command is configured for {self.agent}.")
        real_home = Path.home()
        try:
            run_home = fix_runner.prepare_home(workdir, real_home, fix_runner.cli_files_for(self.agent))
        except OSError as exc:
            fix_runner.cleanup(workdir)
            return hold("home failed", f"could not prepare the run's HOME: {str(exc)[:200]}")
        try:
            self._run_fence.acquire(mid, cgroup=self.use_cgroup)
        except OSError as exc:
            if not isinstance(exc, FileExistsError):
                self._cleanup_blocked = True
            fix_runner.cleanup(workdir)
            return hold("command fence unavailable", "not started: command fence unavailable.")
        fix_blocked_by_mode: list[bool] = []

        def can_launch_fix() -> bool:
            # D2: zápisová oprava (bridge.repair) jen v Autonomním režimu, ověřeno pod launch_gate
            if self.store.mode()["mode"] != "autonomous":
                fix_blocked_by_mode.append(True)
                return False
            return self.store.holds(mid, self.agent, token)

        try:
            result = _bridge.run_command(command, prompt, timeout=self.max_runtime or self.timeout, on_tick=tick,
                                 activity=getattr(tick, "activity", None), extra_env=_bridge.bridge_task_env(mid),
                                 gate=lambda: launch_gate(self.store.db_path),
                                 can_launch=can_launch_fix,
                                 use_cgroup=self.use_cgroup, on_cgroup_created=self._run_fence.record_cgroup,
                                 idle_timeout=self.timeout if self.max_runtime else None,
                                 wrap=lambda argv, tmp: fix_runner.sandbox_argv(
                                     clone, argv, home=real_home, run_home=run_home, extra_rw=(tmp,),
                                     env={**os.environ, **_bridge.bridge_task_env(mid)},
                                     ro_paths=_bridge.fix_ro_paths(), hide_abs=(str(self.store.db_path.parent),)))
        except BaseException:
            self._cleanup_blocked = True
            raise
        # Nic se nespustilo (režim) → kopie přihlášení je stará a nesmí přepsat novější stav.
        if not fix_blocked_by_mode:
            try:  # jen obnovené přihlášení zpět (rotující refresh token), nikdy konfigurace CLI
                fix_runner.sync_credentials(run_home, real_home, fix_runner.CRED_SYNC.get(self.agent, ()))
            except OSError as exc:
                print(f"[agent-lease-bridge] credential sync failed: {exc}", file=sys.stderr)
        try:  # spotřeba zápisového běhu jde do stejné evidence a stropů jako běžné úkoly (C3)
            if result.usage and report_key:
                self.store.record_usage(mid, self.agent, token, result.usage, report_key=report_key)
        except Exception as exc:  # noqa: BLE001
            print(f"[agent-lease-bridge] usage not recorded: {exc}", file=sys.stderr)
        if result.cleanup_failed:
            self._cleanup_blocked = True
            return hold("process cleanup not confirmed", f"stopped, end of process unconfirmed; clone kept at {workdir}.")
        self._run_fence.release()
        if result.aborted and fix_blocked_by_mode:
            fix_runner.cleanup(workdir)
            return hold("mode", "not started: write-mode fixes run only in the autonomous mode.")
        if result.aborted or not owns_task():
            return stopped()
        if not result.ok:
            return hold("run failed", f"the agent run failed; clone kept at {workdir} for review.\n{redact(result.output)[-1500:]}")
        title = delivery.text.strip().splitlines()[0][:72] if delivery.text.strip() else "oprava"
        try:
            res = fix_runner.collect(clone, scope["base_commit"], allowed, f"fix(#{mid}): {title}")
        except (OSError, subprocess.SubprocessError) as exc:
            return hold("collect failed", f"checking the changes failed ({str(exc)[:200]}); clone kept at {workdir}.")
        if not res["ok"]:
            why = "; ".join(f"{r['path']}: {r['reason']}" for r in res["rejected"][:10])
            if res["findings"]:
                why = f"secret scan found {len(res['findings'])} finding(s)"
            return hold("changes rejected", f"changes were NOT committed ({why}); clone kept at {workdir} for review.")
        # C2a: regresní test ověří důvěryhodný proces (na základu FAIL, s opravou PASS i celá sada)
        verdict = {"ok": False, "reason": "no test command for this repository in fix-runner.toml", "tests": []}
        if scope.get("test_command"):
            try:
                verdict = fix_runner.verify_regression(
                    clone, scope["base_commit"], res["commit"], res["files"], scope["test_command"], workdir,
                    timeout=int(os.environ.get("AGENT_LEASE_FIX_TEST_TIMEOUT", "900")),
                    supervisor=supervise_test, can_continue=owns_task,
                    home=real_home, run_home=run_home, ro_paths=_bridge.fix_ro_paths(),
                    hide_abs=(str(self.store.db_path.parent),))
            except fix_runner.VerificationStopped:
                return stopped()
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                verdict = {"ok": False, "reason": f"test run failed: {str(exc)[:200]}", "tests": []}
        if self._cleanup_blocked:
            return stopped()
        branch = f"agent-fix/{mid}-{res['commit'][:8]}"
        try:
            if not owns_task():
                return stopped()
            fix_runner.publish(Path(scope["repo"]), clone, res["commit"], branch,
                               gate=lambda: launch_gate(self.store.db_path), can_publish=owns_task)
        except fix_runner.VerificationStopped:
            return stopped()
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            return hold("publish failed", f"commit {res['commit']} ready in {workdir}, publishing failed: {str(exc)[:200]}")
        if not verdict["ok"]:
            # větev je k dispozici člověku, ale bez ověřeného testu se nic nehlásí jako hotové
            return hold("tests not verified", f"branch {branch} @ {res['commit']} published, but "
                        f"{verdict['reason']}; waiting for the human. Clone kept at {workdir}.")
        fix_runner.cleanup(workdir)
        review_note = ""
        try:  # C2: oprava od agenta jde k review zadavateli; další kola přes připomínky
            rid = self.store.fix_record_result(self.agent, mid, res["commit"])
            if rid:
                review_note = f" Review #{rid} waits for the requester."
        except (PermissionError, ValueError, KeyError) as exc:
            review_note = f" Review not opened: {str(exc)[:200]}"
        body = (f"Fix #{mid} done in an isolated clone.{review_note} Branch {branch} @ {res['commit']} "
                f"({len(res['files'])} file(s): {', '.join(res['files'][:10])}). Nothing merged — "
                f"review and merge is up to the human.\n{redact(result.output)[-2000:]}")
        self.store.complete(mid, self.agent, token, DeliveryState.SUCCEEDED, body)
        return True
