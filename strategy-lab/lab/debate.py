"""The debate desk. Claude personas with distinct skills argue about each idea before any backtest is spent on it,
and after outcomes arrive they reflect on what they got wrong. A Coach turns that into short heuristics that are
fed back into every persona's prompt, so the desk's judgment evolves along with its strategies.

Every proposal is validated into a genome from the fixed strategy families, so an LLM can steer the search but
cannot run arbitrary code or bypass the Backtester, Critic, Risk Officer and forward test.
"""
import json
import math
from concurrent.futures import ThreadPoolExecutor
import os
import time

from .core import FAMS, FNAME, SPEC
from .llm import LimitReached, LoginNeeded, extract_json

AGENT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "agents")

SKILLS = {
    "quant": "You are the Quant Researcher. You generate testable hypotheses grounded in market mechanics: trend persistence, mean reversion, volatility regimes, breakouts. You defend ideas with reasoning, concede when criticism is right, and avoid parameters that look data-mined. Prefer round, defensible parameters and diversity across symbols and families.",
    "trader": "You are the Trader. You think about execution: turnover and costs, whipsaw in ranging markets, gap risk, and whether an idea only works in one regime. You challenge anything hard to trade in practice and say what you would change to make it tradable.",
    "skeptic": "You are the Skeptic. Assume every idea is overfit until shown otherwise. Cite multiple-testing, regime dependence, tiny samples and parameter fragility. Be specific and constructive: name the exact weakness and the test that would expose it. Vague negativity is useless.",
    "riskmgr": "You are the Risk Manager. You care about drawdown, correlation with strategies already promoted, concentration in one symbol, and tail risk. You push for stops that fit the strategy's own volatility.",
    "chair": "You are the Portfolio Manager chairing the desk. You weigh the debate fairly, approve only ideas that survived their critics, reject duplicates of the graveyard, and set a short research agenda for the next cycle from what is and is not working.",
    "coach": "You are the Coach. You read outcomes and the agents' own reflections and distill them into short, concrete, reusable heuristics (one sentence each) that each agent should follow next time. No platitudes.",
}
TITLES = {"quant": "Quant Researcher", "trader": "Trader", "skeptic": "Skeptic", "riskmgr": "Risk Manager", "chair": "Portfolio Manager", "coach": "Coach"}
MAX_PLAYBOOK = 10


def skill(agent):
    try:
        with open(os.path.join(AGENT_DIR, agent + ".md")) as f:
            t = f.read().strip()
            if t:
                return t
    except FileNotFoundError:
        pass
    return SKILLS[agent]


def system_prompt(lab, agent):
    pb = lab.S.setdefault("playbooks", {}).get(agent, [])
    extra = ("\n\nYour playbook, lessons this desk has learned from real outcomes (follow them):\n" + "\n".join("- " + x for x in pb)) if pb else ""
    return skill(agent) + extra + "\n\nAlways answer with valid JSON only, no prose outside the JSON."


def evidence(lab):
    S = lab.S
    fam = "\n".join(f"  {f}: tried {x['tried']}, passed training {x['is_pass']}, survived critic {x['crit']}, promoted {x['prom']}, retired {x['ret']}" for f, x in S["fam"].items())
    src = "\n".join(f"  {k}: tried {v['tried']}, promoted {v['prom']}, retired {v['ret']}" for k, v in S.get("src", {}).items()) or "  (none)"
    reasons = "; ".join(f"{k}: {v}" for k, v in sorted(S["reasons"].items(), key=lambda kv: -kv[1])[:5]) or "(none)"
    prom = "; ".join(f"{lab.lab_label(s)} (train {s['is']['sharpe']:.2f}, fresh {s['fwd']['sharpe']:.2f}, {s['fwd']['n']} bars)" for s in S["strategies"] if s["stage"] == "promoted" and s.get("fwd"))[:900] or "(none yet)"
    dead = "; ".join(lab.lab_label(lab.by_id[i]) for i in S["graveyard"][-8:] if i in lab.by_id) or "(none yet)"
    less = "\n".join("  - " + x["text"] for x in S["lessons"][-8:]) or "  (none yet)"
    reg = []
    for sym, c in zip(lab.symbols, lab.c):
        n = len(c)
        r20 = c[-1] / c[-21] - 1 if n > 21 else 0
        r60 = c[-1] / c[-61] - 1 if n > 61 else 0
        rets = [c[i] / c[i - 1] - 1 for i in range(max(1, n - 20), n)]
        m = sum(rets) / len(rets)
        vol = math.sqrt(sum((x - m) ** 2 for x in rets) / max(1, len(rets) - 1)) * math.sqrt(252)
        dd = 1 - c[-1] / max(c[-252:])
        reg.append(f"  {sym}: 20d {r20:+.1%}, 60d {r60:+.1%}, 20d vol {vol:.0%}, {dd:.0%} below 1y high")
    fams = "\n".join(f'  "{f}" ({FNAME[f]}): ' + ", ".join(f"{k} in [{a},{b}]{' integer' if st >= 1 else ''}" for k, (a, b, st) in SPEC[f].items()) for f in FAMS)
    return f"""Date: {lab.today}. Symbols by index: {", ".join(f"{i}={n}" for i, n in enumerate(lab.symbols))}.
Strategy families (each idea also has sl stop-loss percent 1-8, tp take-profit percent 3-20 or 0, short true/false, sym index):
{fams}
Current market regime:
{chr(10).join(reg)}
Results by family:
{fam}
Results by source:
{src}
Top rejection reasons: {reasons}
Promoted so far: {prom}
Recently retired (do not repeat these neighbourhoods): {dead}
Recent lessons from the Archivist:
{less}
Current desk agenda: {S.get("agenda") or "(none yet)"}"""


def _ask(lab, chat, agent, user, expect):
    """One persona turn. Returns parsed JSON of the expected type, or None. Logs the turn."""
    task = user.split("]", 1)[0].replace("[TASK:", "")
    lab.activity(agent, {"propose": "drafting new strategy ideas", "critique": "reading the ideas and writing a critique", "revise": "answering the critiques",
                         "rule": "deciding which ideas to back and setting the agenda", "reflect": "reflecting on recent outcomes",
                         "coach": "turning reflections into playbook rules"}.get(task, "thinking"))
    try:
        reply = chat(system_prompt(lab, agent), user)
    except (LimitReached, LoginNeeded):
        raise
    except Exception as e:
        lab.log(agent, f"API error: {type(e).__name__}: {str(e)[:160]}", "bad")
        return None
    finally:
        lab.activity(agent, None)
    out = extract_json(reply)
    if not isinstance(out, expect):
        lab.log(agent, "Reply was not usable JSON; turn skipped.", "bad")
        return None
    return out


def _idea_line(i, o):
    p = ", ".join(f"{k}={v}" for k, v in (o.get("p") or {}).items())
    return f"[{i}] {o.get('fam')} sym={o.get('sym')} {p} sl={o.get('sl')} tp={o.get('tp')} short={o.get('short')} tf={o.get('tf', 0)} vt={o.get('vt', 0)} :: {str(o.get('hypothesis', ''))[:150]}"


def propose_debate(lab, chat, rounds=1):
    ev = evidence(lab)
    transcript = []

    def say(agent, text):
        text = str(text)[:400]
        transcript.append({"agent": agent, "text": text})
        lab.log(agent, text, "info")

    ideas = _ask(lab, chat, "quant", f"[TASK:propose]\n{ev}\n\nPropose 4 or 5 new candidate strategies as hypotheses. Mix families and symbols; follow the desk agenda. Return a JSON array of objects: "
                 '{"fam":string,"p":{...exactly the family params},"sl":number,"tp":number,"short":boolean,"sym":integer,"tf":0 or 1 (optional: trend filter, long only above the 200-day average and short only below),"vt":0, 8, 12 or 16 (optional: volatility target in % a year; sizes the position down when markets are wild),"hypothesis":string (at most 150 chars: the mechanism and why it should work now)}.', list)
    ideas = [o for o in (ideas or []) if isinstance(o, dict) and lab.validate_idea(o)][:5]
    if not ideas:
        return None
    for i, o in enumerate(ideas):
        say("quant", _idea_line(i, o))
    kills = {i: [] for i in range(len(ideas))}
    for rnd in range(rounds):
        alive = [i for i, o in enumerate(ideas) if not o.get("_dropped")]
        if not alive:
            break
        listing = "\n".join(_idea_line(i, ideas[i]) for i in alive)
        notes = {}
        ask_text = (f"[TASK:critique]\n{ev}\n\nIdeas under debate:\n{listing}\n\nCritique each idea from your role. Return a JSON array, one object per idea: "
                    '{"i":index,"verdict":"keep"|"revise"|"kill","comment":string (at most 200 chars, specific),"fix":string (optional, what you would change)}.')
        # the three critics read the same ideas, so they answer at the same time
        with ThreadPoolExecutor(3) as ex:
            futs = {who: ex.submit(_ask, lab, chat, who, ask_text, list) for who in ("trader", "skeptic", "riskmgr")}
            results = {}
            for who, f in futs.items():
                try:
                    results[who] = f.result() or []
                except LimitReached:
                    raise
        for who in ("trader", "skeptic", "riskmgr"):
            crit = results.get(who, [])
            for c in crit:
                try:
                    i = int(c["i"])
                    if i in alive:
                        notes.setdefault(i, []).append((who, str(c.get("verdict", "keep")), str(c.get("comment", ""))[:200], str(c.get("fix", ""))[:150]))
                        if c.get("verdict") == "kill":
                            kills[i].append(who)
                        say(who, f"on [{i}] {c.get('verdict')}: {str(c.get('comment', ''))[:200]}")
                except Exception:
                    continue
        crit_text = "\n".join(f"[{i}] " + " | ".join(f"{w} {v}: {c} {('(fix: ' + f + ')') if f else ''}" for w, v, c, f in notes.get(i, [])) for i in alive)
        rev = _ask(lab, chat, "quant", f"[TASK:revise]\n{ev}\n\nYour ideas:\n{listing}\n\nCritiques:\n{crit_text}\n\nRespond to each critique. Return a JSON array, one object per idea: "
                   '{"i":index,"action":"keep"|"revise"|"drop","reply":string (at most 200 chars),"idea":object (only when action is revise: the full revised idea with the same fields)}.', list) or []
        for r in rev:
            try:
                i = int(r["i"])
                if i not in alive:
                    continue
                say("quant", f"re [{i}] {r.get('action')}: {str(r.get('reply', ''))[:200]}")
                if r.get("action") == "drop":
                    kills[i].append("quant")
                    ideas[i] = dict(ideas[i], _dropped=True)
                elif r.get("action") == "revise" and isinstance(r.get("idea"), dict) and lab.validate_idea(r["idea"]):
                    ideas[i] = r["idea"]
            except Exception:
                continue
    live = [i for i, o in enumerate(ideas) if not o.get("_dropped")]
    listing = "\n".join(_idea_line(i, ideas[i]) + f" (kill votes: {', '.join(kills[i]) or 'none'})" for i in live)
    ruling = _ask(lab, chat, "chair", f"[TASK:rule]\n{ev}\n\nFinal ideas after debate:\n{listing}\n\nDecide. Approve at most 4. Ideas with two or more kill votes need a strong reason. Return a JSON object: "
                  '{"approve":[indices],"reasons":{"index":string (at most 150 chars)},"agenda":string (at most 220 chars: what the desk should explore or avoid next cycle)}.', dict)
    if not ruling:
        return None
    approve = []
    for i in ruling.get("approve", []):
        try:
            if int(i) in live:
                approve.append(int(i))
        except Exception:
            pass
    reasons = ruling.get("reasons") or {}
    say("chair", f"Approved {len(approve)} of {len(live)}. Agenda: {str(ruling.get('agenda', ''))[:220]}")
    if ruling.get("agenda"):
        lab.S["agenda"] = str(ruling["agenda"])[:220]
    lab.submit_ideas([ideas[i] for i in approve], src="researcher",
                     note_fn=lambda k, o: f"Debate-approved ({', '.join(kills[approve[k]]) or 'no'} kill votes). Chair: {str(reasons.get(str(approve[k]), reasons.get(approve[k], '')))[:120]} | {str(o.get('hypothesis', ''))[:120]}")
    D = lab.S.setdefault("debates", [])
    D.append({"d": lab.today, "ideas": len(ideas), "approved": len(approve), "agenda": lab.S.get("agenda", ""), "transcript": transcript})
    del D[:-30]
    return D[-1]


def reflect(lab, chat):
    """After new promotions or retirements, agents explain what they got wrong; the Coach distils playbook entries."""
    S = lab.S
    n, seen = S.get("lesson_n", 0), S.setdefault("meta", {}).get("lesson_seen", 0)
    if n - seen < 3:
        return None
    outcomes = "\n".join("- " + x["text"] for x in S["lessons"][-min(n - seen, 12):])
    ev = evidence(lab)
    notes = {}
    q = (f"[TASK:reflect]\n{ev}\n\nNew outcomes since you last met:\n{outcomes}\n\nFrom your role: what did you get right or wrong, and what will you do differently? "
         'Return a JSON object {"reflection":string (at most 300 chars)}.')
    with ThreadPoolExecutor(4) as ex:
        futs = {who: ex.submit(_ask, lab, chat, who, q, dict) for who in ("quant", "trader", "skeptic", "riskmgr")}
        outs = {who: f.result() for who, f in futs.items()}
    for who in ("quant", "trader", "skeptic", "riskmgr"):
        out = outs[who]
        if out and out.get("reflection"):
            notes[who] = str(out["reflection"])[:300]
            lab.log(who, "Reflection: " + notes[who], "lesson")
    if notes:
        text = "\n".join(f"{w}: {t}" for w, t in notes.items())
        co = _ask(lab, chat, "coach", f"[TASK:coach]\nOutcomes:\n{outcomes}\n\nReflections:\n{text}\n\nWrite at most 2 new heuristics for each agent (quant, trader, skeptic, riskmgr, chair), one sentence each, concrete and testable, not already in their playbook. "
                  'Return a JSON object mapping agent name to an array of strings.', dict)
        if co:
            for who in ("quant", "trader", "skeptic", "riskmgr", "chair"):
                pb = S.setdefault("playbooks", {}).setdefault(who, [])
                for h in (co.get(who) or [])[:2]:
                    h = str(h).strip()[:160]
                    if h and h not in pb:
                        pb.append(h)
                del pb[:-MAX_PLAYBOOK]
            lab.log("coach", "Updated playbooks: " + "; ".join(f"{w} {len(S['playbooks'].get(w, []))}" for w in S.get("playbooks", {})), "ok")
    S["meta"]["lesson_seen"] = n
    return True


def run_session(lab, chat, cfg, deadline=None):
    """One debate, plus a reflection if outcomes have arrived. Never raises."""
    try:
        d = propose_debate(lab, chat, rounds=cfg.get("debate_rounds", 1))
        reflect(lab, chat)
        return d
    except LimitReached as e:
        lab.log("chair", f"Usage limit reached ({str(e)[:80]}). Debates stop for this run and resume next run.", "bad")
        lab.S["meta"]["limit_hit"] = lab.today
        return "LIMIT"
    except LoginNeeded:
        lab.log("chair", "Claude sign-in expired, so debates stop. Research carries on. Close this window and double-click "
                "start-lab.bat: it will sign you in again.", "bad")
        lab.S["meta"]["claude_ok"] = False
        return "LIMIT"
    except Exception as e:
        lab.log("chair", f"Debate failed: {type(e).__name__}: {str(e)[:100]}", "bad")
        return None


def render_markdown(S, n=4):
    L = ["# Desk debates", ""]
    pb = S.get("playbooks", {})
    if S.get("agenda"):
        L += [f"**Current agenda:** {S['agenda']}", ""]
    for who, items in pb.items():
        L += [f"**{TITLES.get(who, who)} playbook**"] + [f"- {x}" for x in items] + [""]
    for d in S.get("debates", [])[-n:][::-1]:
        L += [f"## {d['d']}: {d['approved']} of {d['ideas']} ideas approved", ""]
        L += [f"- **{TITLES.get(t['agent'], t['agent'])}:** {t['text']}" for t in d["transcript"]] + [""]
    return "\n".join(L)
