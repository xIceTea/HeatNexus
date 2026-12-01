"""Das Release-Paket, das der Marketplace lädt.

hacs.json verlangt ein ZIP am Release; der Workflow „Paket“ muss genau diese Datei bauen und anhängen,
sonst schlägt jede Installation der Fassung fehl.
"""

from __future__ import annotations

import json
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]


def _workflow() -> dict:
    return yaml.safe_load(
        (REPO / ".github" / "workflows" / "paket.yml").read_text(encoding="utf-8")
    )


def test_marketplace_laedt_das_zip_der_fassung():
    hacs = json.loads((REPO / "hacs.json").read_text(encoding="utf-8"))
    assert hacs["zip_release"] is True
    assert hacs["filename"] == "heatnexus.zip"


def test_workflow_haengt_das_paket_an_jedes_veroeffentlichte_release():
    workflow = _workflow()
    ausloeser = workflow.get("on") or workflow.get(True)
    assert ausloeser["release"]["types"] == ["published"]
    befehle = "\n".join(s.get("run", "") for s in workflow["jobs"]["paket"]["steps"])
    dateiname = json.loads((REPO / "hacs.json").read_text(encoding="utf-8"))["filename"]
    assert f'zip -r -9 "$GITHUB_WORKSPACE/{dateiname}"' in befehle
    assert f'gh release upload "$TAG" {dateiname}' in befehle


def test_paket_enthaelt_die_integration_ohne_unterordner():
    """HACS entpackt das ZIP direkt nach custom_components/heatnexus/."""
    schritte = _workflow()["jobs"]["paket"]["steps"]
    bauen = next(s for s in schritte if s.get("name") == "Paket bauen")
    assert bauen["working-directory"] == "custom_components/heatnexus"
