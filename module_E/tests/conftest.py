import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

from pieces_exigees import charger_sortie_b  # noqa: E402
from referentiel import Referentiel  # noqa: E402

EXEMPLE_B = RACINE / "data" / "exemples" / "agora_rabat" / "result_module_b.json"


@pytest.fixture(scope="session")
def ref():
    return Referentiel.charger()


@pytest.fixture(scope="session")
def dce():
    return charger_sortie_b(EXEMPLE_B)
