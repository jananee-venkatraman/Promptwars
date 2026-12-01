from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from ..models import PriorityBreakdown, PriorityFactor, PriorityTier


@dataclass(frozen=True)
class ScoringWeights:
    people_max: float = 35.0
    damage_evidence_max: float = 25.0
    affected_buildings_max: float = 15.0
    road_access_penalty_max: float = 15.0
    facility_distance_max: float = 10.0


DEFAULT_WEIGHTS = ScoringWeights()


def compute_priority_score(
    verified_people_count: int,
    possible_damage_flag: bool,
    affected_buildings_count: int,
    road_access_status: str,  # "unverified" | "disrupted_reported" | "baseline_route_only"
    nearest_facility_km: Optional[float],
    detection_confidence: float,
    geolocation_status: str,
    weights: ScoringWeights = DEFAULT_WEIGHTS,
) -> PriorityBreakdown:
    """
    Transparent, deterministic priority scoring in ordinary code.
    Every factor exposes its raw value, weight, contribution, and explicit uncertainty.
    Never claims confirmed structural damage from ordinary object detection alone.
    """
    # 1. Verified people detections (0..35)
    # Saturates around 5+ people in one scene/cluster
    people_ratio = min(1.0, max(0, verified_people_count) / 5.0)
    people_contrib = round(people_ratio * weights.people_max, 2)
    people_uncertainty = (
        "Low uncertainty (visual detector confidence {:.0%})".format(detection_confidence)
        if verified_people_count > 0
        else "No person detected in this bounding record"
    )

    # 2. Possible damage / needs review evidence (0..25)
    # Ordinary YOLO detection cannot prove structural collapse -> discounted with explicit review flag
    damage_ratio = 0.75 if possible_damage_flag else 0.0
    damage_contrib = round(damage_ratio * weights.damage_evidence_max, 2)
    damage_uncertainty = (
        "High uncertainty: labeled 'possible damage / needs review' — requires human analyst verification"
        if possible_damage_flag
        else "No damage indicator flagged on this detection"
    )

    # 3. Affected buildings / structures count (0..15)
    bld_ratio = min(1.0, max(0, affected_buildings_count) / 6.0)
    bld_contrib = round(bld_ratio * weights.affected_buildings_max, 2)
    bld_uncertainty = (
        "Moderate uncertainty: structure count from visual/spatial context"
        if affected_buildings_count > 0
        else "No nearby affected structures counted"
    )

    # 4. Road access / connectivity factor (0..15)
    # Higher score when road access is unverified or disrupted (harder access -> higher response urgency)
    if road_access_status == "disrupted_reported":
        road_ratio = 1.0
        road_expl = "Reported access disruption near site increases urgency."
        road_unc = "Moderate uncertainty: dependent on authority/field confirmation."
    elif road_access_status == "unverified":
        road_ratio = 0.65
        road_expl = "Road condition is unverified; baseline route only."
        road_unc = "High uncertainty: baseline OSM/routing geometry does not confirm passability."
    else:
        road_ratio = 0.45
        road_expl = "Baseline road network route computed; field passability still unverified."
        road_unc = "Moderate uncertainty: passability unconfirmed without field check."
    road_contrib = round(road_ratio * weights.road_access_penalty_max, 2)

    # 5. Distance to nearest response facility (0..10)
    if nearest_facility_km is None:
        dist_ratio = 0.5
        dist_expl = "Geolocation unavailable; facility distance cannot be computed."
        dist_unc = "High uncertainty: geolocation missing ('location unavailable')."
    else:
        dist_ratio = min(1.0, max(0.0, nearest_facility_km) / 15.0)
        dist_expl = f"Nearest response facility is ~{nearest_facility_km:.2f} km away."
        dist_unc = (
            "Moderate uncertainty (approximate coordinates)"
            if geolocation_status == "approximate"
            else "Low-moderate uncertainty from facility coordinates"
        )
    dist_contrib = round(dist_ratio * weights.facility_distance_max, 2)

    total = round(min(100.0, people_contrib + damage_contrib + bld_contrib + road_contrib + dist_contrib), 2)

    if total >= 70.0:
        tier: PriorityTier = "CRITICAL"
    elif total >= 48.0:
        tier = "HIGH"
    elif total >= 25.0:
        tier = "MEDIUM"
    else:
        tier = "LOW"

    factors = [
        PriorityFactor(
            name="Verified People Detections",
            raw_value=verified_people_count,
            weight=weights.people_max,
            contribution=people_contrib,
            max_contribution=weights.people_max,
            uncertainty=people_uncertainty,
            explanation=f"{verified_people_count} person detection(s) weighted at {weights.people_max} max pts.",
        ),
        PriorityFactor(
            name="Possible Damage Evidence",
            raw_value=possible_damage_flag,
            weight=weights.damage_evidence_max,
            contribution=damage_contrib,
            max_contribution=weights.damage_evidence_max,
            uncertainty=damage_uncertainty,
            explanation="Weighted conservatively (75% cap) until human analyst confirms structural impact.",
        ),
        PriorityFactor(
            name="Affected Buildings / Structures",
            raw_value=affected_buildings_count,
            weight=weights.affected_buildings_max,
            contribution=bld_contrib,
            max_contribution=weights.affected_buildings_max,
            uncertainty=bld_uncertainty,
            explanation=f"{affected_buildings_count} structure(s) in context window.",
        ),
        PriorityFactor(
            name="Road Connectivity / Access Risk",
            raw_value=road_access_status,
            weight=weights.road_access_penalty_max,
            contribution=road_contrib,
            max_contribution=weights.road_access_penalty_max,
            uncertainty=road_unc,
            explanation=road_expl,
        ),
        PriorityFactor(
            name="Distance to Response Facility",
            raw_value=f"{nearest_facility_km:.2f} km" if nearest_facility_km is not None else "unavailable",
            weight=weights.facility_distance_max,
            contribution=dist_contrib,
            max_contribution=weights.facility_distance_max,
            uncertainty=dist_unc,
            explanation=dist_expl,
        ),
    ]

    overall_uncertainty = (
        "High — missing geolocation or unverified damage indicator; analyst verification required."
        if (geolocation_status in ("location unavailable", "approximate") or possible_damage_flag)
        else "Moderate — detection confidence & baseline road geometry subject to field confirmation."
    )

    return PriorityBreakdown(
        total_score=total,
        tier=tier,
        factors=factors,
        overall_uncertainty=overall_uncertainty,
        methodology_note=(
            "Deterministic weighted sum (0–100) computed in backend Python code. "
            "Not an automated emergency dispatch command."
        ),
    )
