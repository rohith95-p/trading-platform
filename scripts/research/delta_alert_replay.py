"""Compare competing Delta alerts on synthetic data, with optional NVIDIA explanations."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
import json
import math
import os
from pathlib import Path
import re

from dotenv import dotenv_values
import requests


NVIDIA_ENDPOINT = "https://integrate.api.nvidia.com/v1/chat/completions"
DELTA_TESTNET_TICKER = "https://cdn-ind.testnet.deltaex.org/v2/tickers/BTCUSD"
DEFAULT_MODEL = "nvidia/nemotron-3-ultra-550b-a55b"


@dataclass(frozen=True)
class Alert:
    identifier: str
    win_probability: float
    gross_win: float
    gross_loss: float
    round_trip_cost: float
    planned_loss: float


def compare(alerts: tuple[Alert, ...], available_risk: float) -> dict:
    """Apply one shared risk gate, then compare arrival priority and expected net P&L."""
    if not math.isfinite(available_risk) or available_risk < 0:
        raise ValueError("Available risk must be finite and nonnegative")
    if len({alert.identifier for alert in alerts}) != len(alerts):
        raise ValueError("Alert identifiers must be unique")

    rows = []
    for alert in alerts:
        probability = alert.win_probability
        gross_win, gross_loss = alert.gross_win, alert.gross_loss
        cost, planned_loss = alert.round_trip_cost, alert.planned_loss
        if (not all(map(math.isfinite, (probability, gross_win, gross_loss, cost, planned_loss)))
                or not 0 <= probability <= 1 or min(gross_win, gross_loss, planned_loss) <= 0 or cost < 0):
            raise ValueError(f"Invalid alert inputs for {alert.identifier}")
        expected_net = probability * gross_win - (1 - probability) * gross_loss - cost
        total_risk = planned_loss + cost
        rows.append({"alert": alert.identifier, "expected_net_usd": round(expected_net, 4),
                     "planned_risk_usd": round(total_risk, 4), "eligible": total_risk <= available_risk})

    eligible = [row for row in rows if row["eligible"]]
    preferred = max(eligible, key=lambda row: row["expected_net_usd"], default=None)
    selected = preferred["alert"] if preferred and preferred["expected_net_usd"] > 0 else None
    first_eligible = eligible[0]["alert"] if eligible else None
    return {"available_risk_usd": available_risk, "first_eligible_alert": first_eligible,
            "ranked_alert": selected, "candidates": rows}


def explainable_facts(decision: dict) -> dict[str, str]:
    selected = decision["ranked_alert"]
    reason = (f"Ranked {selected} first among alerts with positive expected net P&L within the risk budget."
              if selected else "Skipped all alerts. None had both positive expected net P&L and enough available risk.")
    evidence = {"decision": reason}
    for index, row in enumerate(decision["candidates"], 1):
        expected, risk = row["expected_net_usd"], row["planned_risk_usd"]
        eligibility = "within budget" if row["eligible"] else "over budget"
        evidence[f"candidate_{index}"] = (
            f"{row['alert']} has expected net P&L of ${expected:.2f} and planned risk of "
            f"${risk:.2f} including costs ({eligibility})."
        )
    return evidence


def nvidia_explanation(evidence: dict[str, str], key: str, model: str) -> list[str]:
    """Let the cloud model prioritize the explanation while rendering verified facts locally."""
    response = requests.post(
        NVIDIA_ENDPOINT,
        headers={"Authorization": f"Bearer {key}"},
        json={"model": model, "temperature": 0, "max_tokens": 384, "stream": False,
              "chat_template_kwargs": {"enable_thinking": False},
              "response_format": {"type": "json_object"},
              "messages": [
                  {"role": "system", "content": "Select the facts most useful for understanding this synthetic "
                   "alert decision. Return only a JSON object with one key, evidence_ids, holding a list of "
                   'one to three distinct IDs from the supplied facts. Put decision first. Do not add text. '
                   'Example: {"evidence_ids":["decision","candidate_1"]}.'},
                  {"role": "user", "content": json.dumps(evidence)},
              ]},
        timeout=(8, 20),
        allow_redirects=False,
    )
    if response.status_code != 200:
        raise ValueError(f"NVIDIA completion returned HTTP {response.status_code}")
    try:
        message = response.json()["choices"][0]["message"]["content"]
        fenced = re.fullmatch(r"\s*```(?:json)?\s*(.*?)\s*```\s*", message, re.DOTALL)
        if fenced:
            message = fenced[1]
        ids = json.loads(message)["evidence_ids"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise ValueError("NVIDIA returned an unreadable explanation") from None
    if (not isinstance(ids, list) or not 1 <= len(ids) <= 3 or ids[0] != "decision"
            or not all(isinstance(item, str) and item in evidence for item in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError("NVIDIA returned invalid evidence references")
    return [evidence[item] for item in ids]


def demo(use_nvidia: bool, model: str) -> dict:
    contenders = (
        Alert("Breakout", 0.54, 18, 12, 1.25, 12),
        Alert("Trend pullback", 0.62, 20, 12, 1.35, 12),
        Alert("Range fade", 0.72, 26, 20, 1.50, 20),
    )
    decision = compare(contenders, available_risk=15)
    evidence = explainable_facts(decision)
    result = {"market": "BTCUSD perpetual", "data": "synthetic", "decision": decision,
              "explanation_source": "local", "explanation": list(evidence.values())}
    if not use_nvidia:
        return result

    local_config = Path(__file__).resolve().parents[2] / ".env.local"
    key = os.environ.get("NVIDIA_API_KEY")
    if not key and local_config.is_file():
        key = dotenv_values(local_config, interpolate=False).get("NVIDIA_API_KEY")
    if not key:
        return result | {"nvidia_status": "NVIDIA_API_KEY is missing"}
    try:
        explanation = nvidia_explanation(evidence, key, model)
    except requests.RequestException:
        return result | {"nvidia_status": "NVIDIA network request failed"}
    except ValueError as error:
        return result | {"nvidia_status": str(error)}
    return result | {"explanation_source": "NVIDIA NIM", "explanation": explanation}


def delta_testnet_quote() -> dict:
    """Get the public testnet quote without sending an alert or order."""
    reply = requests.get(DELTA_TESTNET_TICKER, timeout=(6, 12), allow_redirects=False)
    if reply.status_code != 200:
        raise ValueError(f"Delta testnet quote returned HTTP {reply.status_code}")
    try:
        payload = reply.json()
        ticker = payload["result"]
        bid = Decimal(ticker["quotes"]["best_bid"])
        ask = Decimal(ticker["quotes"]["best_ask"])
        observed = datetime(1970, 1, 1, tzinfo=UTC) + timedelta(microseconds=int(ticker["timestamp"]))
    except (KeyError, TypeError, ValueError, InvalidOperation, OverflowError):
        raise ValueError("Delta testnet returned an unreadable quote") from None
    if (payload.get("success") is not True or ticker.get("symbol") != "BTCUSD"
            or ticker.get("contract_type") != "perpetual_futures"
            or not bid.is_finite() or not ask.is_finite() or not 0 < bid <= ask):
        raise ValueError("Delta testnet returned the wrong contract or invalid prices")
    age = (datetime.now(UTC) - observed).total_seconds()
    if not -5 <= age <= 120:
        raise ValueError("Delta testnet quote timestamp is outside the freshness window")
    return {"symbol": "BTCUSD", "timestamp_utc": observed.isoformat(), "bid": str(bid),
            "ask": str(ask), "spread": str(ask - bid)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nvidia", action="store_true", help="Send only synthetic evidence to NVIDIA")
    parser.add_argument("--testnet-quote", action="store_true", help="Check Delta's public demo quote separately")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    args = parser.parse_args()
    result = demo(args.nvidia, args.model)
    if args.testnet_quote:
        try:
            result["delta_testnet_quote"] = delta_testnet_quote()
        except requests.RequestException:
            result["delta_testnet_status"] = "Delta testnet network request failed"
        except ValueError as error:
            result["delta_testnet_status"] = str(error)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
