"""Gemini AI Economic Advisor & Policy Copilot for Reality Engine.
Analyzes world telemetry, divergence vectors, demographic cohorts, and policy bottlenecks.
Provides grounded economic diagnosis tagged with FACT / INFERENCE / SUGGESTION,
and formulates validated executable policy commands.
"""
import os
import json
import logging
import urllib.request
import urllib.error
from typing import Dict, Any, List, Optional
from . import engine as E

logger = logging.getLogger(__name__)
clamp = lambda v, a, b: min(b, max(a, v))

def diagnose_economy(w: Dict[str, Any], goal: Optional[str] = None) -> Dict[str, Any]:
    m = w['m']
    pop = w['pop']
    un = m['un']
    infl = m['infl']
    tre = w['treasury']
    net = m['net']
    poll = m['poll']
    tr = m['tr']
    eR = m['eR']
    tax = w['tax']
    svc = w['svc']
    c = E.counts(w)
    housing = m['housing']

    # Identify key bottlenecks
    facts: List[Dict[str, str]] = []
    inferences: List[Dict[str, str]] = []
    suggestions: List[Dict[str, str]] = []
    proposed_commands: List[Dict[str, Any]] = []

    # 1. Fiscal telemetry
    facts.append({
        'tag': 'FACT',
        'text': f"Treasury stands at ${tre:,.0f} with a daily net budget of {'+' if net >= 0 else ''}${net:,.0f}/day (Tax: {tax*100:.0f}%, Services: ${svc:.0f}/person)."
    })
    if tre < 0:
        inferences.append({
            'tag': 'INFERENCE',
            'text': "Negative treasury has cut municipal service quality by 50%, depressing citizen satisfaction and health."
        })
        if tax < 0.28:
            new_tax = min(0.35, round(tax + 0.05, 2))
            suggestions.append({
                'tag': 'SUGGESTION',
                'text': f"Raise income tax to {new_tax*100:.0f}% to restore fiscal equilibrium."
            })
            proposed_commands.append({'type': 'SET_TAX', 'v': new_tax})
    elif net > 5000 and tax > 0.24:
        inferences.append({
            'tag': 'INFERENCE',
            'text': "City is running an excessive surplus; surplus capital could be reinvested or returned to citizens to stimulate spending."
        })
        new_tax = max(0.20, round(tax - 0.03, 2))
        suggestions.append({
            'tag': 'SUGGESTION',
            'text': f"Consider easing income tax to {new_tax*100:.0f}% to encourage commercial retail spending."
        })
        proposed_commands.append({'type': 'SET_TAX', 'v': new_tax})

    # 2. Labor & Employment telemetry
    facts.append({
        'tag': 'FACT',
        'text': f"Unemployment is {un*100:.1f}% (Natural rate benchmark: 7.0%). Total jobs: {m['jobs']:,}, Labor force: {m['labor']:,}."
    })
    if un > 0.09:
        inferences.append({
            'tag': 'INFERENCE',
            'text': "Labor surplus is driving down municipal real wages and depressing consumer purchasing power."
        })
        # Propose adding commercial or industrial jobs
        free_lots = [i for i, t in enumerate(w['grid']) if not t]
        if free_lots and tre > 15000:
            lot = free_lots[0]
            suggestions.append({
                'tag': 'SUGGESTION',
                'text': f"Zone an Industrial plant on lot {lot} (+260 jobs, export revenue)."
            })
            proposed_commands.append({'type': 'BUILD', 'k': lot, 't': 'I'})
    elif un < 0.04:
        inferences.append({
            'tag': 'INFERENCE',
            'text': "Severe labor shortage is risking wage-push inflation and choking commercial capacity."
        })
        free_lots = [i for i, t in enumerate(w['grid']) if not t]
        if free_lots and tre > 8000:
            lot = free_lots[0]
            suggestions.append({
                'tag': 'SUGGESTION',
                'text': f"Zone Residential Housing on lot {lot} (+500 residents to expand labor supply)."
            })
            proposed_commands.append({'type': 'BUILD', 'k': lot, 't': 'R'})

    # 3. Energy & Infrastructure telemetry
    facts.append({
        'tag': 'FACT',
        'text': f"Energy coverage: {eR*100:.0f}% of peak demand. Commuter traffic load: {tr*100:.0f}% of road capacity."
    })
    if eR < 0.98:
        inferences.append({
            'tag': 'INFERENCE',
            'text': "Energy deficit is actively throttling factory production and commercial service output!"
        })
        free_lots = [i for i, t in enumerate(w['grid']) if not t]
        if free_lots and tre > 25000:
            lot = free_lots[0]
            suggestions.append({
                'tag': 'SUGGESTION',
                'text': f"Construct an emergency Power Plant on lot {lot} to eliminate energy bottleneck."
            })
            proposed_commands.append({'type': 'BUILD', 'k': lot, 't': 'E'})

    if tr > 1.05:
        inferences.append({
            'tag': 'INFERENCE',
            'text': "Severe traffic gridlock is deteriorating transit efficiency and citizen satisfaction."
        })
        free_lots = [i for i, t in enumerate(w['grid']) if not t]
        if free_lots and tre > 20000:
            lot = free_lots[0]
            suggestions.append({
                'tag': 'SUGGESTION',
                'text': f"Build a Transit Hub on lot {lot} (+700 commuter capacity)."
            })
            proposed_commands.append({'type': 'BUILD', 'k': lot, 't': 'T'})

    # 4. Environmental & Quality of Life
    if poll > 45:
        inferences.append({
            'tag': 'INFERENCE',
            'text': f"Pollution level ({poll:.0f}/100) is increasing mortality rates and driving resident dissatisfaction."
        })
        free_lots = [i for i, t in enumerate(w['grid']) if not t]
        if free_lots and tre > 4000:
            lot = free_lots[0]
            suggestions.append({
                'tag': 'SUGGESTION',
                'text': f"Create an urban green Park on lot {lot} (-6 pollution, boosts citizen satisfaction)."
            })
            proposed_commands.append({'type': 'BUILD', 'k': lot, 't': 'P'})

    # Proactive strategic growth for balanced baseline
    if not inferences:
        inferences.append({
            'tag': 'INFERENCE',
            'text': "Macroeconomic baseline is stable near natural unemployment (7%). Ample fiscal capacity for strategic expansion."
        })
    if not suggestions:
        free_lots = [i for i, t in enumerate(w['grid']) if not t]
        if free_lots and tre >= 12000:
            lot = free_lots[0]
            suggestions.append({
                'tag': 'SUGGESTION',
                'text': f"Zone Commercial retail on lot {lot} (+180 jobs, expanding daily GDP and sales tax)."
            })
            proposed_commands.append({'type': 'BUILD', 'k': lot, 't': 'C'})
        else:
            new_tax = 0.24 if tax != 0.24 else 0.22
            suggestions.append({
                'tag': 'SUGGESTION',
                'text': f"Tune income tax to {new_tax*100:.0f}% for optimal long-term fiscal yield."
            })
            proposed_commands.append({'type': 'SET_TAX', 'v': new_tax})

    # Demographic Cohort sentiment calculations
    cohorts = {
        'tech': round(clamp(0.35 * (1.2 - min(1.2, tr)) + 0.35 * min(1.0, m['ssi'] / 80) + 0.30 * min(1.0, svc / 6), 0.05, 1.0) * 100),
        'worker': round(clamp(0.40 * (1.0 - un * 2.5) + 0.35 * min(1.0, w['wage'] / 60) + 0.25 * min(1.0, housing / max(1, pop)), 0.05, 1.0) * 100),
        'business': round(clamp(0.40 * min(1.0, m['gdp'] / 80000) + 0.35 * (1.0 - tax * 1.5) + 0.25 * (1.0 - min(1.0, abs(infl) * 10)), 0.05, 1.0) * 100),
        'retiree': round(clamp(0.40 * min(1.0, svc / 6) + 0.35 * (1.0 - poll / 100) + 0.25 * (1.0 - min(1.0, abs(infl) * 10)), 0.05, 1.0) * 100)
    }

    voices = [
        {'role': 'Tech Worker', 'sentiment': cohorts['tech'],
         'quote': "Gridlock is choking commutes to the business district." if tr > 1.0 else "Fiber networks and green spaces make this a great place to innovate."},
        {'role': 'Industrial Worker', 'sentiment': cohorts['worker'],
         'quote': "We need more factory jobs and affordable homes." if un > 0.08 else "Job security is solid and manufacturing wages are steady."},
        {'role': 'Business Owner', 'sentiment': cohorts['business'],
         'quote': "High taxes are eating away our operating margins." if tax > 0.28 else "Foot traffic and local consumer spending are healthy."},
        {'role': 'Retiree', 'sentiment': cohorts['retiree'],
         'quote': "Healthcare services and air quality need urgent investment." if (poll > 40 or svc < 5) else "Peaceful parks and accessible clinics keep our community strong."}
    ]

    headline = (
        "Fiscal Emergency: Immediate Stabilization Required" if tre < 0 else
        "Energy Crisis: Grid Bottleneck Restricting Economy" if eR < 0.95 else
        "High Unemployment: Economic Stimulus Recommended" if un > 0.09 else
        "Balanced Economy: Ready for Sustainable Expansion"
    )

    # Optional Gemini LLM enhancement if key is provided
    gemini_key = os.getenv('GEMINI_API_KEY')
    llm_commentary = None
    if gemini_key:
        try:
            llm_commentary = query_gemini_advisor(gemini_key, w, headline, facts, suggestions, goal)
        except Exception as exc:
            logger.warning('Gemini advisor request failed; falling back to local commentary: %s', exc)

    return {
        'world_id': w['id'],
        'day': w['day'],
        'headline': headline,
        'llm_commentary': llm_commentary,
        'analysis': facts + inferences + suggestions,
        'cohorts': cohorts,
        'voices': voices,
        'proposed_plan': {
            'title': 'Mayor Copilot Optimization Plan',
            'commands': proposed_commands[:3]  # limit to top 3 focused actions
        }
    }

def query_gemini_advisor(api_key: str, w: Dict[str, Any], headline: str, facts: list, suggestions: list, goal: Optional[str]) -> Optional[str]:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}"
    system_prompt = (
        "You are the Chief Economic Advisor for Reality Engine, a deterministic city simulation. "
        "Provide a concise 2-sentence executive advisory briefing to the Mayor. "
        "Strictly adhere to simulation facts. Do not invent numbers."
    )
    user_prompt = f"City: {w['name']}, Day: {w['day']}. Headline: {headline}. Facts: {json.dumps(facts)}. Suggestions: {json.dumps(suggestions)}. Goal: {goal or 'Prosperity'}."
    payload = {
        "contents": [{"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 200}
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode('utf-8'),
        headers={'Content-Type': 'application/json'},
        method='POST'
    )
    with urllib.request.urlopen(req, timeout=5) as response:
        res_data = json.loads(response.read().decode('utf-8'))
        return res_data['candidates'][0]['content']['parts'][0]['text'].strip()
