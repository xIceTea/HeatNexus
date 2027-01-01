"""Der Client ist aus Mixins gebaut: Kein Name darf einen anderen verdecken."""

from __future__ import annotations

from .conftest import requires_ha

pytestmark = requires_ha()


def test_kein_mixin_verdeckt_einen_namen_eines_anderen():
    from custom_components.heatnexus.client import WindhagerHttpClient

    belegt: dict[str, str] = {}
    doppelt = []
    klassen = [k for k in WindhagerHttpClient.__mro__ if k is not object]
    for klasse in klassen:
        for name in vars(klasse):
            if name.startswith("__") and name.endswith("__"):
                continue
            if name in belegt:
                doppelt.append(f"{name}: {belegt[name]} und {klasse.__name__}")
            belegt[name] = klasse.__name__
    assert len(klassen) > 10
    assert doppelt == []
