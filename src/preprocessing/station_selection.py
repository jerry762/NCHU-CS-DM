"""Single source of truth for AQ station identity and fixed-cohort selection.
Pure functions: no file access, historical scanning, or report writing.
"""
from dataclasses import dataclass
import math
import re


def norm(value):
    return ' '.join(str(value or '').strip().replace('台', '臺').casefold().split())


# Explicit aliases observed in AQ archives (including the legacy English
# Taoyuan County label). Never infer a county from a missing value.
_COUNTY_ALIASES = {
    '臺北市': ('taipei city',), '新北市': ('new taipei city',),
    '基隆市': ('keelung city',), '桃園市': ('taoyuan city', 'taoyuan county'),
    '新竹市': ('hsinchu city',), '新竹縣': ('hsinchu county',),
    '苗栗縣': ('miaoli county',), '臺中市': ('taichung city', 'taichung', 'taichung county', '臺中縣'),
    '彰化縣': ('changhua county',), '南投縣': ('nantou county',),
    '雲林縣': ('yunlin county',), '嘉義市': ('chiayi city',),
    '嘉義縣': ('chiayi county',), '臺南市': ('tainan city',),
    '高雄市': ('kaohsiung city',), '屏東縣': ('pingtung county',),
    '宜蘭縣': ('yilan county',), '花蓮縣': ('hualien county',),
    '臺東縣': ('taitung county',), '澎湖縣': ('penghu county',),
    '金門縣': ('kinmen county',), '連江縣': ('lienchiang county',),
}
_COUNTY_LOOKUP = {norm(alias): canonical for canonical, aliases in _COUNTY_ALIASES.items()
                  for alias in (canonical, *aliases)}


def county_key(value):
    key = norm(value)
    return _COUNTY_LOOKUP.get(key, key)


def normalize_station_id(value):
    sid = str(value).strip()
    if not re.fullmatch(r'[0-9]+', sid):
        raise ValueError(f'Invalid station ID: {value!r}')
    return sid


def normalize_station_type(value):
    t = norm(value)
    return {'一般測站': '一般站', '交通測站': '交通站'}.get(t, t)


def configured_ids(config):
    raw = config.get('aq_station_ids')
    if not isinstance(raw, list) or not raw or any(not isinstance(x, str) or x != x.strip() for x in raw):
        raise ValueError('aq_station_ids must be a nonempty list of station ID strings')
    ids = frozenset(normalize_station_id(x) for x in raw)
    if len(ids) != len(raw):
        raise ValueError('Duplicate aq_station_ids')
    return ids


def selected_ids(config, available):
    """Downstream cohort check; historical eligibility is evaluated separately.
    Legacy configurations without explicit IDs retain their original behavior.
    """
    available = {normalize_station_id(x) for x in available}
    if not available:
        raise ValueError('No available AQ stations')
    ids = configured_ids(config) if 'aq_station_ids' in config else available
    if ids - available:
        raise ValueError(f'Unknown AQ station IDs: {sorted(ids-available)}')
    return sorted(ids)


@dataclass(frozen=True)
class StationSelectionPolicy:
    county: str
    configured_ids: frozenset
    allowed_types: frozenset
    min_completeness: float
    require_all_months: bool


def load_selection_policy(cfg):
    county = county_key(cfg['county'])
    if county != '臺中市':
        raise ValueError('This project supports Taichung')
    types = cfg['aq_station_types']
    if not isinstance(types, list) or not types or not all(isinstance(t, str) and norm(t) for t in types):
        raise ValueError('aq_station_types must be a nonempty list of names')
    threshold = cfg['min_aq_completeness']
    if not isinstance(threshold, (int, float)) or isinstance(threshold, bool):
        raise ValueError('min_aq_completeness must be numeric')
    if not math.isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError('Invalid completeness threshold')
    all_months = cfg['require_all_months']
    if not isinstance(all_months, bool):
        raise ValueError('require_all_months must be boolean')
    return StationSelectionPolicy(county, configured_ids(cfg),
                                  frozenset(normalize_station_type(t) for t in types),
                                  float(threshold), all_months)


@dataclass(frozen=True)
class StationEvidence:
    station_id: str
    has_metadata: bool
    in_current_county: bool
    in_historical_county: bool
    station_type: str
    observed_days: int
    county_consistent: bool
    unexpected_names: tuple
    has_historical_name: bool
    valid_months: int
    expected_months: int
    valid_days: int
    expected_days: int
    conflict_days: int
    unresolved_identity: bool

    @property
    def completeness(self):
        return self.valid_days / self.expected_days


@dataclass(frozen=True)
class StationDecision:
    station_id: str
    configured: bool
    eligible: bool
    status: str
    reasons: tuple


def evaluate_station(e, policy):
    """Evaluate evidence without discovering or mutating any observations."""
    in_cfg = e.station_id in policy.configured_ids
    allowed = normalize_station_type(e.station_type) in policy.allowed_types
    issues = []
    if not e.in_historical_county: issues.append('no_taichung_observation_in_period')
    if not e.has_metadata: issues.append('missing_latest_metadata')
    elif not e.in_current_county: issues.append('latest_metadata_county_mismatch')
    if not allowed: issues.append('station_type_not_allowed_in_latest_metadata')
    if e.observed_days and not e.county_consistent: issues.append('historical_county_inconsistent')
    if e.unexpected_names: issues.append('historical_name_requires_review')
    if e.in_historical_county and not e.has_historical_name: issues.append('no_historical_station_name')
    if policy.require_all_months and e.valid_months != e.expected_months: issues.append('not_all_months_have_valid_observations')
    if e.completeness < policy.min_completeness: issues.append('below_completeness_threshold')
    if e.conflict_days: issues.append('conflicting_observations')
    if e.unresolved_identity: issues.append('unresolved_historical_identity')
    eligible = not issues
    identity_issues = {'missing_latest_metadata', 'latest_metadata_county_mismatch',
                       'historical_county_inconsistent', 'historical_name_requires_review',
                       'no_historical_station_name', 'unresolved_historical_identity'}
    review = (in_cfg != eligible or e.unresolved_identity or
              (e.in_historical_county and bool(identity_issues.intersection(issues))) or
              (e.in_historical_county and allowed and not eligible))
    status = 'REVIEW' if review else ('INCLUDE' if eligible else 'EXCLUDE')
    return StationDecision(e.station_id, in_cfg, eligible, status, tuple(issues))


def evaluate_cohort(evidence, policy):
    return [evaluate_station(e, policy) for e in evidence]


def validate_fixed_cohort(decisions, policy, historical_ids, current_ids,
                          archive_scope_ok, unresolved_identity_ids):
    """Centralized gate, including evidence-quality flags from discovery."""
    eligible = {d.station_id for d in decisions if d.eligible}
    reasons = []
    if policy.configured_ids != eligible: reasons.append('configured_cohort_differs_from_eligible')
    if set(historical_ids) - set(current_ids): reasons.append('historical_ids_missing_from_current_city_metadata')
    if any(d.status == 'REVIEW' for d in decisions): reasons.append('station_level_review_needed')
    if not archive_scope_ok: reasons.append('archive_scope_not_supported_by_nonlocal_records')
    if unresolved_identity_ids: reasons.append('unresolved_historical_identity')
    return eligible, reasons
