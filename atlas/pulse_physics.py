from dataclasses import dataclass

from atlas.contracts.marts import ClimateRow, PulseRow

MONTH_STARTS = [1, 32, 60, 91, 121, 152, 182, 213, 244, 274, 305, 335]
MAX_LAG_MONTHS = 3  # plan section 13: monsoon rivers peak 0-3 months after the wettest month


@dataclass(frozen=True)
class Lag:
    point_id: str
    wettest_month: int
    peak_month: int
    lag_months: int

    @property
    def ok(self) -> bool:
        return self.lag_months <= MAX_LAG_MONTHS


def month_of(day: int) -> int:
    return max(i for i, start in enumerate(MONTH_STARTS, start=1) if start <= day)


def lags(pulse: list[PulseRow], climate: list[ClimateRow]) -> list[Lag]:
    wettest = {c.point_id: c.wettest_month for c in climate}
    found = []
    for row in pulse:
        if row.point_id not in wettest:
            continue
        peak = month_of(max(row.curve, key=lambda c: c.p50).day)
        found.append(Lag(row.point_id, wettest[row.point_id], peak, (peak - wettest[row.point_id]) % 12))
    return sorted(found, key=lambda lag: lag.point_id)


def report(found: list[Lag]) -> str:
    lines = [
        "# pulse_physics",
        "",
        "Typical peak discharge month vs the wettest month of ERA5 rain at the pin (a stand-in for rain upstream).",
        f"Monsoon rivers should peak 0–{MAX_LAG_MONTHS} months after it; anything else needs a look.",
        "",
        "| Point | Wettest month | Peak flow month | Lag (months) | Result |",
        "|---|---|---|---|---|",
    ]
    lines += [
        f"| {g.point_id} | {g.wettest_month} | {g.peak_month} | {g.lag_months} | {'ok' if g.ok else 'inspect'} |"
        for g in found
    ]
    return "\n".join(lines) + "\n"
