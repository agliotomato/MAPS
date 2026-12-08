"""Code-derived evidence delivery/citation audit, not proof of model reasoning."""
from independent_reasoning import ROLES, PREFIXES, digest


def evidence_trace(sources, items, excluded, records, payload, initial, forecasts, condition):
    """Keep source, observation, analyst interpretation and citation identities distinct."""
    basis = payload['basis']
    lookup = {key: {o.get('evidence_id', key): o for o in value.get('observations', [value])}
              for key, value in basis.items()}

    def citations(value):
        if not isinstance(value, dict):
            return []
        result = []
        roles = value.get('evidence_roles')
        if roles is None:  # Old contracts identify basis groups, not individual observations.
            keys = value.get('basis_ids')
            roles = [dict(basis_id=k, observation_ids=list(lookup.get(k, {})))
                     for k in keys if isinstance(k, str)] if isinstance(keys, list) else []
        if not isinstance(roles, list):
            return []
        for role in roles:
            if not isinstance(role, dict):
                continue
            key = role.get('basis_id')
            key = key if isinstance(key, str) else None
            ids = role.get('observation_ids')
            for oid in ids if isinstance(ids, list) else []:
                oid = oid if isinstance(oid, str) else None
                obs = lookup.get(key, {}).get(oid)
                result.append(dict(basis_id=key, observation_id=oid,
                    source_id=obs['source_id'] if obs else None, reference_valid=obs is not None,
                    effect_direction=role.get('effect_direction'), relative_role=role.get('role'),
                    analyst_interpretation_available=bool(key in basis and basis[key].get('impact_channel')),
                    news_admission=obs.get('news_admission') if obs else None))
        return result

    horizons = {}
    for horizon in ('1', '7', '30'):
        raw = initial.get('d'+horizon) if isinstance(initial, dict) else None
        final = getattr(forecasts, 'd'+horizon)
        horizons[horizon] = dict(initial_citations=citations(raw),
            accepted_citations=citations(final.model_dump()) if final else [],
            status='validation_failed' if final is None else 'abstained' if final.direction == 'ABSTAIN' else 'accepted')
    trace = dict(version='evidence_lineage_v1', condition=condition, source_sha256=digest(sources),
        final_payload_sha256=digest(payload), scope='Observed delivery and explicit citations only; no causal effect or comprehension claim',
        horizons=horizons, roles={})
    for role in ROLES:
        prefix = PREFIXES[role]
        original = [s for s in sources if s['id'].startswith(prefix)]
        admitted = [oid for oid, obs in items.items() if obs['source_id'].startswith(prefix)]
        groups = {key: [oid for oid, obs in values.items() if obs['source_id'].startswith(prefix)]
                  for key, values in lookup.items()}
        groups = {key: ids for key, ids in groups.items() if ids}
        analysis = next((r for r in records if r['role'] == role), None)
        summaries = []
        for source in original:
            meta = source.get('metadata', {})
            summaries.append(dict(source_id=source['id'], kind=source['kind'], title=meta.get('title'),
                url=meta.get('url'), published_at=meta.get('published_at') or meta.get('published_date') or meta.get('as_of'),
                source_scope=source.get('source_scope'), text_source=meta.get('source_scope') or meta.get('text_source'),
                canonical_text_sha256=digest(source['text']), admitted_observation_ids=[k for k in admitted if items[k]['source_id'] == source['id']],
                news_admission={k: items[k]['news_admission'] for k in admitted
                    if items[k]['source_id'] == source['id'] and 'news_admission' in items[k]}))
        per_horizon = {}
        for h, data in horizons.items():
            selected = {name: [c for c in data[name] if c['source_id'] and c['source_id'].startswith(prefix)]
                        for name in ('initial_citations', 'accepted_citations')}
            per_horizon[h] = dict(**selected, status=data['status'],
                not_explicitly_cited=bool(groups) and not selected['accepted_citations'])
        warnings = []
        if not original:
            warnings.append('no_source_returned')
        elif not admitted:
            warnings.append('no_observation_admitted')
        if analysis is not None and not analysis['analysis']['findings']:
            warnings.append('no_retained_analyst_finding')
        if admitted and not groups:
            warnings.append('admitted_but_not_forwarded_to_final')
        if groups and not per_horizon['7']['accepted_citations']:
            warnings.append('not_explicitly_cited_in_accepted_d7')
        trace['roles'][role] = dict(sources=summaries,
            analysis_mode='single_full_input' if condition == 'single_llm' else 'domain_analyst',
            admitted_observation_ids=admitted,
            excluded_source_ids=[s for s in excluded['excluded_source_ids'] if s.startswith(prefix)],
            blocked_observations={k: v for k, v in excluded['blocked_evidence'].items() if k.startswith(prefix)},
            retained_analyst_findings=analysis['analysis']['findings'] if analysis else [],
            withheld_analyst_findings=analysis.get('withheld_findings', []) if analysis else [],
            analyst_review=analysis.get('finding_review', {}) if analysis else {},
            final_basis={key: dict(observation_ids=ids, analysis_status=basis[key].get('analysis_status',
                                      'analyst_interpretation' if basis[key].get('impact_channel') else 'raw_observation'),
                                  interpretation_sha256=digest({k: basis[key][k] for k in ('impact_channel', 'counter_condition', 'uncertainty') if k in basis[key]}))
                         for key, ids in groups.items()},
            final_source_ids=sorted({lookup[key][oid]['source_id'] for key, ids in groups.items() for oid in ids}),
            horizons=per_horizon, warnings=warnings)
    return trace
