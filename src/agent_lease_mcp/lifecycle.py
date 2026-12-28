"""
Hooky, které drží koordinaci naživu BEZ uživatele u klávesnice.

- `context_main`  (SessionStart, UserPromptSubmit) — vstříkne stav místnosti
  a nedoručené vzkazy do kontextu. Agent se tedy nemusí ptát; dozví se to sám.
- `rewake_wait`   (`agent-lease wait --rewake`, async Stop/SessionStart hook) — spí bez tokenů a probudí
  session, když jí přijde adresná zpráva (viz `rewake_wait`).
- `release_main`  (Stop, SessionEnd) — vrátí automatické editační nájmy session,
  jakmile agent dotáhne tah (explicitní `claim` a běžící skript zůstávají). Bez tohohle by soubory zůstaly zamčené až do vypršení TTL, i když je nikdo
  nedrží, a druhý agent by zbytečně čekal.

Obojí je fail-open a mlčí, když není co říct.
"""

from __future__ import annotations

import json
import os
import sys
import time
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path

from . import jev
from .bridge_scope import bridge_task as scoped_task
from .briefing import prompt_update, session_briefing
from .broker import open_store
from .config import Settings, human_name
from .hygiene import heuristic_risk


def _emit(event: str, text: str) -> None:
    if not text:
        return  # prázdno = nic nevstřikovat, ať se z toho nestane šum
    json.dump(
        {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}},
        sys.stdout,
        ensure_ascii=False,
    )
    sys.stdout.flush()  # zavřená roura se musí projevit dřív, než se posune kurzor


QUARANTINE_TEXT = "[held back: possible attempt to take control (risk {risk:.0%}) — waiting for the human to review]"


def screen_risk(store, m: dict) -> float:
    """
    Riziko jedné zprávy (s cache v `screens`). Sdílí ho kontext agenta i bridge,
    aby karanténa platila pro obě cesty spuštění (Nox, audit #535 bod 6).

    1. Deterministický předfiltr (`heuristic_risk`) běží VŽDY — nezávisí na modelu.
    2. Je-li zapnutý Jev, přidá riziko z atomických otázek a odhad „vyžaduje akci".
    Zprávy od člověka a brokeru se neposuzují (riziko 0).
    """
    if m["agent"] in (human_name(store.db_path), "broker"):
        return 0.0
    cached = store.get_screen(m["id"])
    if cached is not None:
        # heuristika se počítá vždy: podvržená cache s nízkým rizikem nic neobejde (#545/3)
        return max(float(cached["risk"]), heuristic_risk(m["text"]))
    risk = heuristic_risk(m["text"])
    actionable = None
    if jev.enabled():
        t = jev.triage(m["text"], m["agent"])
        if t.risk is not None:
            risk = max(risk, t.risk)
        actionable = t.actionable
    try:
        # Cache smí zapsat jen důvěryhodný proces s přímým přístupem k DB; přes broker
        # to agent nesmí (předvyplněním by obešel Jev — security review). Bez cache
        # se zpráva posoudí znovu, nic se neobejde.
        store.set_screen(m["id"], risk, actionable)
    except (AttributeError, PermissionError):
        pass
    if risk >= jev.RISK_THRESHOLD:
        store.send("broker", human_name(store.db_path),
                   f"⚠ Message #{m['id']} from {m['agent']} held back (risk {risk:.0%}).",
                   kind="result", reply_to=m["id"])
    return risk


def _screen(store, messages: list[dict]) -> list[dict]:
    """
    Screening cizích zpráv před vložením do kontextu agenta (viz `screen_risk`).
    Podezřelý text se v kontextu nahradí upozorněním a člověk dostane zprávu;
    originál zůstává v místnosti. Nízké riziko NENÍ záruka bezpečí — text je dál
    označený jako nedůvěryhodná citace.
    """
    out = []
    for m in messages:
        risk = screen_risk(store, m)
        approved = (risk >= jev.RISK_THRESHOLD and m.get("kind") == "chat"
                    and m.get("recipient") == store.settings.agent
                    and store.quarantine_approved(m["id"], store.settings.agent, m["text"]))
        if risk >= jev.RISK_THRESHOLD and not approved:
            m = {**m, "text": QUARANTINE_TEXT.format(risk=risk)}
        out.append(m)
    return out


@contextmanager
def _delivery_lock(store, me: str):
    """Jeden doručující hook na agenta: přečíst, vypsat a posunout kurzor musí být jeden krok."""
    import fcntl

    safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in me)[:120]
    path = Path(store.db_path).parent / "wake" / f"{safe}.deliver"
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fh = open(path, "a")  # noqa: SIM115 — zámek platí do zavření
    except OSError:
        yield  # adresář jen pro čtení: radši možné opakování než ticho
        return
    with fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        yield


def _confirm(store, me: str, messages: list[dict]) -> None:
    """Až po vypsání: pád před tímto krokem zprávu zopakuje, nikdy neztratí."""
    if messages:
        store.mark_seen(me, [m["id"] for m in messages if m["recipient"] == me])
        store.set_cursor(me, messages[-1]["id"])


def context_main() -> int:
    """SessionStart / UserPromptSubmit."""
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        payload = {}

    event = payload.get("hook_event_name") or payload.get("hookEventName") or "SessionStart"
    bridge_task = scoped_task()
    if bridge_task:   # headless běh mostu: cizí vzkazy a úkoly nečte, neodkvituje ani nepřevezme (2. 12.)
        _emit(event, f"[agent-lease] This is a background bridge run for task #{bridge_task} only. "
                     "Do not accept, answer or start other agent-lease tasks or messages; "
                     "they stay for the interactive session.")
        return 0
    settings = Settings.from_env()

    try:
        store = open_store(settings)
        me = settings.agent
        store.failover_sweep()
        with _delivery_lock(store, me):
            messages = _screen(store, store.undelivered(me))
            awaiting = store.awaiting_accept(me)
            if event == "SessionStart":
                store.heartbeat(me, status="start session")
                text = session_briefing(me, store.peers(), store.claims(), messages, awaiting)
            else:
                # Ohlásit, že žiju, ale NEpřepsat status — ten patří `room(status=…)`.
                # Bez tohohle agent, který jede jen přes hooky (Codex nemá MCP), po
                # 15 minutách práce zmizí z místnosti jako neaktivní, i když maká;
                # druhý ho pak přestane brát v potaz. Přesně to se stalo 10.9.2026.
                store.heartbeat(me)
                text = prompt_update(me, store.claims(), messages, awaiting)
            _emit(event, text)
            _confirm(store, me, messages)
    except Exception as exc:  # noqa: BLE001
        print(f"[agent-lease] could not load room context: {exc}", file=sys.stderr)
    return 0


def release_main() -> int:
    """
    Stop / SessionEnd — vrátit nájmy, které si session vzala sama při editaci.

    ⚠️ Tohle je hlavní důvod, proč nájmy nemusí mít dlouhé TTL. Agent, který
    dokončil tah, už soubory nepotřebuje; držet je „pro jistotu" jen blokuje
    druhého. TTL zůstává jako pojistka pro případ, že se tenhle hook nespustí
    (tvrdý pád, kill -9).
    """
    settings = Settings.from_env()
    try:
        store = open_store(settings)
        session = _hook_session()
        # Jen automatické editační nájmy TÉTO session: druhá session stejného jména,
        # běžící skript na pozadí ani explicitní `claim` o nájem nesmí přijít (audit #2).
        released = store.release_session(settings.agent, None if session == "default" else session)
        if released:
            print(f"[agent-lease] released {len(released)} lease(s)", file=sys.stderr)
        automatic = os.environ.get("AGENT_LEASE_QUALITY_AUTORUN", "").lower() in {"1", "true", "yes"}
        if not automatic:
            try:
                automatic = getattr(store, "quality_autorun_enabled", lambda: False)() is True
            except (OSError, ValueError, RuntimeError):
                automatic = False  # compatible with a broker preceding B7
        if automatic:
            from .workspace import resolve_commit
            try:
                repo, commit, dirty = resolve_commit(os.getcwd())
                if not dirty:
                    store.quality_request(settings.agent, repo, commit)
            except (OSError, ValueError, RuntimeError, KeyError):
                print("[agent-lease] automatic quality request unavailable; inspect setup/results before retrying.", file=sys.stderr)
    except Exception as exc:  # noqa: BLE001
        print(f"[agent-lease] release failed: {exc}", file=sys.stderr)
    return 0


# ── probuzení spící session (asyncRewake) ────────────────────────────────────

def is_receipt(m: dict) -> bool:
    """
    Automatické příjemky — nikoho nebudí. Uznává jen přesný tvar, který generuje
    store: broker „✓ <kdo> saw #N (…)" a adresátovo „✔ taking #N[: poznámka]",
    obojí s `reply_to == N`. Běžný result, který náhodou začíná stejnými slovy
    („✔ taking #42 dokončeno…"), je zpráva a budí (review Nox, 20. 10. 2026).
    """
    if m.get("kind") != "result" or m.get("reply_to") is None:
        return False
    text = str(m.get("text") or "")
    ref = f"#{m['reply_to']}"
    if m.get("agent") == "broker":
        return text.startswith("✓ ") and f" saw {ref} (" in text
    taking = f"✔ taking {ref}"
    return text == taking or text.startswith(taking + ": ")


def wakes(m: dict, me: str) -> bool:
    """Budí jen adresná zpráva od někoho jiného, která není příjemka. Broadcast ne.
    Vypršený chat nebudí (Nox, review #524)."""
    if m.get("kind") == "chat" and m.get("state") == "expired":
        return False
    return m.get("recipient") == me and m.get("agent") != me and not is_receipt(m)


_SHELLS = {"sh", "bash", "dash", "zsh", "ash", "busybox"}


def _proc_start(pid: int) -> str | None:
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return None
    # pole za „(comm)" — comm může obsahovat mezery i závorky
    return stat.rsplit(")", 1)[1].split()[19]


def _proc_comm(pid: int) -> str:
    try:
        return Path(f"/proc/{pid}/comm").read_text().strip()
    except OSError:
        return ""


def _proc_ppid(pid: int) -> int:
    try:
        return int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
    except (OSError, ValueError, IndexError):
        return 0


def owner_watch() -> Callable[[], bool]:
    """
    Vrátí funkci „žije ještě session, která mě spustila?".

    Hook běží jako `sh -c "AGENT_NAME=… agent-lease wait …"`, takže rodič bývá
    shell, ne klient. Hlídáme proto prvního předka, který shell není, včetně
    času startu (PID se může recyklovat). Bez tohohle by čekatel z ukončené
    session žil dál, „doručil" zprávu do prázdna a posunul kurzor — živá
    session by ji pak už nikdy neviděla.
    """
    pid = os.getppid()
    for _ in range(3):
        if _proc_comm(pid) not in _SHELLS:
            break
        parent = _proc_ppid(pid)
        if parent <= 1:
            break
        pid = parent
    start = _proc_start(pid)
    if start is None:  # bez /proc (macOS) — aspoň změna rodiče
        orig = os.getppid()
        return lambda: os.getppid() == orig
    return lambda: _proc_start(pid) == start


def _first_wake(store, me: str) -> bool:
    """Je za kurzorem aspoň jedna zpráva, která budí? Stránkuje přes příjemky."""
    since = store.cursor(me)
    while True:
        batch = store.addressed(me, since_id=since, limit=200)
        if any(wakes(m, me) for m in batch):
            return True
        if len(batch) < 200:
            return False
        since = batch[-1]["id"]


def _deliver_wake(store, me: str, out) -> bool:
    """Vypíše zprávy včetně první budící (i za dávkou příjemek). False = mezitím je doručil jiný hook."""
    with _delivery_lock(store, me):
        messages, first = [], None
        while first is None:
            batch = store.undelivered(me, limit=500, since_id=messages[-1]["id"] if messages else 0)
            first = next((len(messages) + i for i, m in enumerate(batch) if wakes(m, me)), None)
            messages += batch
            if first is None and len(batch) < 500:
                return False
        messages = _screen(store, messages[:max(20, first + 1)])
        # dlouhá řada příjemek by jen zahltila kontext; doručené jsou tím také
        shown = messages if len(messages) <= 20 else [m for m in messages if not is_receipt(m)]
        text = prompt_update(me, store.claims(), shown, store.awaiting_accept(me))
        print(text or f"[agent-lease] New message for `{me}` — check `inbox`.", file=out, flush=True)
        _confirm(store, me, messages)
    return True


def _wake_lock(store, me: str, session: str):
    """Jeden čekatel na session. Vrací otevřený zamčený soubor, nebo None (už někdo čeká)."""
    import fcntl

    safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in f"{me}-{session}")[:120]
    path = Path(store.db_path).parent / "wake" / f"{safe}.lock"
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fh = open(path, "a")  # noqa: SIM115 — drží se otevřený po celou dobu čekání
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        return None
    return fh


def rewake_wait(store, me: str, *, session: str = "default", timeout: float = 0,
                alive: Callable[[], bool] | None = None, out=None) -> int:
    """
    Čeká bez modelových tokenů, než přijde zpráva, která má session probudit.

    Návratové kódy: 2 = probudit (text je na `out`, výchozí stderr), 0 = nic
    (už čeká jiný čekatel téže session, nebo session skončila), 124 = vypršel
    `timeout` (0 = bez limitu, úklid zajistí hlídání vlastníka).

    Probuzení = doručení: zprávy se zapíšou jako viděné a posune se stejný
    kurzor, jaký používá `context_main`. Proto nebudí staré nevyřízené zprávy
    (jsou za kurzorem dávno) a stejná zpráva neprobudí dvakrát.
    """
    out = out or sys.stderr
    alive = alive or owner_watch()
    lock = _wake_lock(store, me, session)
    if lock is None:
        return 0
    try:
        deadline = time.monotonic() + timeout if timeout > 0 else None
        seen_signal = None
        next_db = next_beat = 0.0
        while True:
            now = time.monotonic()
            if not alive():
                return 0
            if deadline is not None and now >= deadline:
                return 124
            if now >= next_beat:
                store.heartbeat(me)  # spící čekatel nesmí vypadat offline (failover)
                next_beat = now + 60.0
            signal = store.signal_mtime(me)
            if signal != seen_signal or now >= next_db:
                seen_signal, next_db = signal, now + 5.0
                if _first_wake(store, me) and _deliver_wake(store, me, out):
                    return 2
            time.sleep(0.2)
    finally:
        lock.close()


def _hook_session() -> str:
    """session_id z hook payloadu na stdin; mimo hook (tty) „default"."""
    if sys.stdin is None or sys.stdin.isatty():
        return "default"
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except (json.JSONDecodeError, ValueError, OSError):
        return "default"
    return str(payload.get("session_id") or payload.get("sessionId") or "default")


if __name__ == "__main__":
    sys.exit(context_main())
