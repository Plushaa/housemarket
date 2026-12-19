"""Deterministic asking-price comparison; no hidden market coefficients."""
from __future__ import annotations
import csv
import hashlib
import json
import math
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from statistics import median
from urllib.parse import urlparse

class CaseError(ValueError):
    pass

def number(value):
    if isinstance(value, bool) or value is None:
        raise CaseError("Expected a finite number, not null/bool")
    try:
        n = Decimal(str(value))
    except InvalidOperation as exc:
        raise CaseError("Invalid number") from exc
    if not n.is_finite():
        raise CaseError("Non-finite number")
    return n

def money(n):
    return int(number(n).quantize(Decimal('1'), rounding=ROUND_HALF_UP))

def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')

def fingerprint(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()

def valid_url(url, source=None, demo=False):
    try:
        u = urlparse(url)
        host = (u.hostname or '').lower()
        if demo and host.endswith('.invalid'):
            return u.scheme == 'https'
        allowed = {'avito': 'avito.ru', 'cian': 'cian.ru'}
        domains = [allowed[source]] if source in allowed else list(allowed.values())
        return u.scheme == 'https' and not u.username and not u.password and any(host == d or host.endswith('.' + d) for d in domains)
    except (ValueError, TypeError):
        return False

KEYS = ['city', 'submarket', 'area_m2', 'land_sotka', 'segment', 'rights', 'condition', 'material', 'gas', 'water', 'sewer']

def analyze(case):
    if case.get('schema_version') != 1:
        raise CaseError('schema_version must be 1')
    as_of = date.fromisoformat(case['as_of'])
    demo = case.get('demo') is True
    subject = case['subject']
    warnings = []
    for key in ['city', 'area_m2', 'land_sotka', 'segment', 'rights', 'condition']:
        if subject.get(key) in (None, ''):
            warnings.append(f'Не заполнена характеристика объекта: {key}')
    for key in ['area_m2', 'land_sotka']:
        if subject.get(key) is not None and number(subject[key]) <= 0:
            raise CaseError(f'Subject {key} must be positive')
    if subject.get('unknown_critical'):
        warnings.append('Критичные неизвестные: ' + ', '.join(subject['unknown_critical']))
    sources = case.get('collection', {}).get('sources', {})
    for source in ['avito', 'cian']:
        info = sources.get(source, {})
        if info.get('status') != 'complete':
            warnings.append(f'Неполное покрытие {source}: {info.get("status", "нет данных")}')
        if not demo and (not info.get('observed_at') or not info.get('query_urls') or not info.get('scope')):
            warnings.append(f'Недостаточно свидетельств охвата {source}')
    comps = case.get('comparables', [])
    ids = [c['id'] for c in comps]
    if len(ids) != len(set(ids)):
        raise CaseError('Duplicate comparable id')
    by_id = {c['id']: c for c in comps}
    evidence = case.get('evidence', [])
    if len({e['id'] for e in evidence}) != len(evidence):
        raise CaseError('Duplicate evidence id')
    ev = {e['id']: e for e in evidence}
    for e in evidence:
        if e.get('status') not in ['supported', 'scenario'] or not e.get('summary') or not e.get('sources'):
            raise CaseError(f'Incomplete evidence {e["id"]}')
        for ref in e['sources']:
            if ref not in by_id and not valid_url(ref, demo=demo):
                raise CaseError(f'Unresolvable evidence reference: {ref}')
    def check_refs(refs):
        if not refs or any(r not in ev for r in refs):
            raise CaseError('Missing or unknown evidence_ids')
        return all(ev[r]['status'] == 'supported' for r in refs)
    adjustments = {}
    for a in case.get('adjustments', []):
        cid = a['comparable_id']
        if cid not in by_id:
            raise CaseError('Adjustment refers to absent comparable')
        check_refs(a.get('evidence_ids', []))
        if a.get('unit') not in ['rub', 'percent']:
            raise CaseError('Adjustment unit must be rub or percent')
        lo, mid, hi = [number(a.get(k, a.get('value'))) for k in ['low', 'value', 'high']]
        if not lo <= mid <= hi:
            raise CaseError('Adjustment interval is inverted')
        adjustments.setdefault(cid, []).append(a)
    audit, excluded = [], []
    seen_urls = set()
    for c in comps:
        cid = c['id']
        if not valid_url(c.get('url'), c.get('source'), demo):
            raise CaseError(f'Invalid listing URL: {cid}')
        review = c.get('review', {})
        decision = review.get('decision', 'unreviewed')
        if c.get('duplicate_of'):
            if c['duplicate_of'] not in by_id or c['duplicate_of'] == cid or by_id[c['duplicate_of']].get('duplicate_of'):
                raise CaseError('Invalid or chained duplicate_of')
            excluded.append({'id': cid, 'reason': 'Дубль ' + c['duplicate_of']})
            continue
        if decision != 'core':
            excluded.append({'id': cid, 'reason': review.get('rationale') or decision})
            continue
        if not review.get('rationale'):
            raise CaseError(f'Core comparable needs review rationale: {cid}')
        canonical = urlparse(c['url'])._replace(query='', fragment='').geturl().rstrip('/')
        if canonical in seen_urls:
            raise CaseError('Repeated listing URL in core; deduplicate explicitly')
        seen_urls.add(canonical)
        p = number(c.get('price_ask_rub'))
        if p <= 0:
            raise CaseError('Asking price must be positive')
        observed = date.fromisoformat(c['observed_at'][:10])
        age = (as_of - observed).days
        if age < 0:
            raise CaseError('Comparable observation is after valuation date')
        if age > 30:
            warnings.append(f'{cid}: цена наблюдалась {age} дней назад, нужна перепроверка')
        for field in KEYS:
            if c.get(field) is None or subject.get(field) is None:
                warnings.append(f'{cid}: неизвестно сравнение по {field}')
        actual = {f for f in KEYS if c.get(f) is not None and subject.get(f) is not None and c[f] != subject[f]}
        declared = set(review.get('differences', []))
        if actual - declared:
            raise CaseError(f'{cid}: undeclared differences: {sorted(actual-declared)}')
        rows = adjustments.get(cid, [])
        factors, groups = set(), set()
        amounts = []
        for a in rows:
            factor, group = a['factor'], a.get('overlap_group', a['factor'])
            if factor in factors or group in groups:
                raise CaseError(f'{cid}: overlapping adjustment: {factor}/{group}')
            factors.add(factor)
            groups.add(group)
            supported = check_refs(a['evidence_ids'])
            if not supported:
                warnings.append(f'{cid}: сценарная поправка {factor}')
            multiplier = p / 100 if a['unit'] == 'percent' else Decimal(1)
            lo, mid, hi = [number(a.get(k, a['value'])) * multiplier for k in ['low', 'value', 'high']]
            amounts.append({'factor': factor, 'low_rub': money(lo), 'value_rub': money(mid), 'high_rub': money(hi), 'evidence_ids': a['evidence_ids'], 'supported': supported})
        unadjusted = (actual | declared) - factors
        equivalences = review.get('equivalence_evidence', {})
        for f in unadjusted:
            if f not in equivalences:
                raise CaseError(f'{cid}: difference {f} has no adjustment or equivalence evidence')
            if not check_refs(equivalences[f]):
                warnings.append(f'{cid}: сценарная эквивалентность {f}')
        # Exact arithmetic precedes rounding; output line items are whole roubles.
        low = p + sum(number(a['low_rub']) for a in amounts)
        mid = p + sum(number(a['value_rub']) for a in amounts)
        high = p + sum(number(a['high_rub']) for a in amounts)
        if low <= 0:
            raise CaseError(f'{cid}: non-positive adjusted price')
        gross = sum(abs(number(a['value_rub'])) for a in amounts) / p
        if gross > Decimal('.25'):
            warnings.append(f'{cid}: большие суммарные поправки ({gross:.1%}); проверить сопоставимость')
        audit.append({'id': cid, 'source': c['source'], 'url': c['url'], 'price_ask_rub': money(p), 'low_rub': money(low), 'adjusted_rub': money(mid), 'high_rub': money(high), 'gross_adjustment_ratio': float(gross), 'adjustments': amounts, 'rationale': review['rationale']})
    if not audit:
        raise CaseError('No reviewed core comparables; cannot calculate a price')
    if len(audit) < 5:
        warnings.append('Меньше 5 основных аналогов: ограниченная опора на рынок')
    for source in ['avito', 'cian']:
        if not any(c['source'] == source for c in comps):
            warnings.append(f'Нет прочитанных карточек {source}')
    vals = [Decimal(a['adjusted_rub']) for a in audit]
    center = median(vals)
    loo = []
    if len(vals) > 1:
        for i, a in enumerate(audit):
            v = median(vals[:i] + vals[i+1:])
            loo.append({'excluded_id': a['id'], 'center_rub': money(v), 'delta_rub': money(v-center)})
    sale = []
    for s in case.get('negotiation', []):
        d = number(s['discount'])
        if not 0 <= d < 1:
            raise CaseError('Discount must be a fraction in [0,1)')
        verified = s.get('basis') == 'verified'
        if verified:
            check_refs(s.get('evidence_ids', []))
            if any(ev[e]['kind'] != 'verified_ask_sale_pairs' or ev[e]['status'] != 'supported' for e in s['evidence_ids']):
                raise CaseError('Verified negotiation requires supported ask/sale evidence')
            discounts=[]
            for eid in s['evidence_ids']:
                for pair in ev[eid].get('ask_sale_pairs',[]):
                    if pair.get('city') != subject['city'] or pair.get('segment') != subject['segment'] or not pair.get('sale_source'):
                        raise CaseError('Verified negotiation pair must match subject city/segment and cite sale evidence')
                    ask,paid=number(pair['ask_rub']),number(pair['sale_rub'])
                    if not 0 < paid <= ask:
                        raise CaseError('Invalid ask/sale pair')
                    discounts.append(1-paid/ask)
            if not discounts or abs(median(discounts)-d)>Decimal('.000001'):
                raise CaseError('Verified discount must equal median documented ask/sale pair discounts')
        sale.append({'label': s['label'], 'discount': float(d), 'basis': 'verified' if verified else 'scenario', 'center_rub': money(center*(1-d)), 'low_rub': money(min(Decimal(a['low_rub']) for a in audit)*(1-d)), 'high_rub': money(max(Decimal(a['high_rub']) for a in audit)*(1-d))})
    recommendation = case.get('recommendation')
    if recommendation and recommendation.get('asking_price_rub') is not None:
        if not recommendation.get('rationale') or not recommendation.get('comparable_ids') or any(i not in by_id for i in recommendation['comparable_ids']):
            raise CaseError('Recommendation needs rationale and existing competitor references')
        if number(recommendation['asking_price_rub']) <= 0:
            raise CaseError('Recommended price must be positive')
    else:
        recommendation = None
        warnings.append('Цена размещения ещё не обоснована конкурентами')
    if not any(s['basis'] == 'verified' for s in sale):
        warnings.append('Фактический торг не подтверждён: цены сделок представлены только как сценарии')
    warnings = list(dict.fromkeys(warnings))
    status = 'demo' if demo else ('draft' if warnings else 'ready')
    return {'schema_version': 1, 'input_sha256': fingerprint(case), 'as_of': case['as_of'], 'status': status,
        'offer_center_rub': money(center), 'offer_spread_rub': [money(min(vals)), money(max(vals))],
        'adjustment_scenario_rub': [money(median([Decimal(a['low_rub']) for a in audit])), money(median([Decimal(a['high_rub']) for a in audit]))],
        'envelope_rub': [min(a['low_rub'] for a in audit), max(a['high_rub'] for a in audit)],
        'core_count': len(audit), 'audit': audit, 'excluded': excluded, 'leave_one_out': loo,
        'sale_scenarios': sale, 'recommendation': recommendation, 'warnings': warnings,
        'collection': case.get('collection', {})}

def write_result(case, out):
    result = analyze(case)
    out = Path(out)
    save(out/'result.json', result)
    with (out/'audit.csv').open('w', encoding='utf-8-sig', newline='') as f:
        cols = ['id','source','price_ask_rub','low_rub','adjusted_rub','high_rub','gross_adjustment_ratio','url']
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore')
        w.writeheader()
        w.writerows(result['audit'])
    return result

def calibrate(case, spec):
    comps = {c['id']: c for c in case['comparables']}
    factor = spec['factor']
    if factor not in ['area_m2', 'land_sotka']:
        raise CaseError('v1 calibration supports area_m2 or land_sotka')
    matched = spec.get('matched_on', [])
    if not {'city','segment','rights','condition'}.issubset(matched) or factor in matched:
        raise CaseError('Calibration requires matched city, segment, rights, condition')
    obs, used = [], set()
    for pair in spec['pairs']:
        hi, lo = comps[pair['higher_id']], comps[pair['lower_id']]
        if hi['id'] in used or lo['id'] in used or hi.get('duplicate_of') or lo.get('duplicate_of'):
            raise CaseError('Calibration pairs must be independent, nonduplicate objects')
        used.update([hi['id'],lo['id']])
        if hi.get('city') != case['subject']['city'] or hi.get('segment') != case['subject']['segment']:
            raise CaseError('Calibration must use subject city and segment')
        for k in matched:
            if hi.get(k) is None or lo.get(k) is None or hi[k] != lo[k]:
                raise CaseError(f'Pair mismatch/unknown: {k}')
        dx = number(hi[factor])-number(lo[factor])
        if dx <= 0:
            raise CaseError('higher_id must have strictly larger factor')
        slope = (number(hi['price_ask_rub'])-number(lo['price_ask_rub']))/dx
        obs.append({'higher_id':hi['id'],'lower_id':lo['id'],'coefficient':float(slope),'difference_units':float(dx)})
    if not obs:
        raise CaseError('No calibration pairs')
    values = [number(o['coefficient']) for o in obs]
    return {'factor':factor,'basis':'asking_prices','status':'requires_semantic_review','pairs':obs,
        'coefficient':float(median(values)), 'range':[float(min(values)),float(max(values))],
        'warnings':['Связь в ценах предложений; не подтверждает причинный эффект или цены сделок.'] + (['Меньше 3 независимых пар: использовать как сценарий.'] if len(obs)<3 else [])}

def compare(before, after):
    def index(data):
        return {(c['source'],str(c['id'])):c for c in data.get('cards',[])}
    a,b=index(before),index(after)
    return {'added':[list(k) for k in sorted(b.keys()-a.keys())], 'not_reobserved':[list(k) for k in sorted(a.keys()-b.keys())],
        'changed':[{'source':k[0],'id':k[1],'before':a[k].get('price_ask_rub'),'after':b[k].get('price_ask_rub')} for k in sorted(a.keys() & b.keys()) if a[k].get('price_ask_rub') != b[k].get('price_ask_rub')],
        'note':'Не наблюдался повторно не означает продан. Сопоставьте scope и ошибки источников.'}
