import os
import shutil
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from masterdb import masterdb as mdb  # noqa: E402

TEMPLATE = os.path.join(ROOT, "tests", "fixtures", "template.xlsx")


@pytest.fixture
def master(tmp_path):
    """A small synthetic master: two companies with leads, one with two mandates."""
    path = tmp_path / "db" / "Dambro_Master_Database.xlsx"
    path.parent.mkdir()
    shutil.copy(TEMPLATE, path)
    db = mdb.Master(str(path))
    acme = db.append("Companies", {"Company name": "Acme Dental GmbH", "Country": "Germany", "Website": "https://www.acme-dental.de", "Domain": "acme-dental.de", "Type": "Company"})
    beta = db.append("Companies", {"Company name": "Beta Implants SL", "Country": "Spain", "Website": "beta-implants.es", "Domain": "beta-implants.es", "Type": "Company"})
    db.append("Companies", {"Company name": "No Lead Ltd", "Country": "UK", "Domain": "nolead.co.uk", "Type": "Company"})
    db.append("Contacts", {"Company ID": acme["Company ID"], "Name": "Anna Example", "Email": "anna@acme-dental.de"})
    db.append("Contacts", {"Company ID": beta["Company ID"], "Name": "Bruno Example", "Email": "bruno.private@gmail.com"})
    db.append("Leads", {"Company ID": acme["Company ID"], "Mandate": "Test mandate A", "Owner": "Alice", "Fit": "Fit", "Stage": "To contact"})
    db.append("Leads", {"Company ID": beta["Company ID"], "Mandate": "Test mandate A", "Owner": "Alice", "Fit": "Fit", "Stage": "To contact"})
    db.append("Leads", {"Company ID": beta["Company ID"], "Mandate": "Test mandate B", "Owner": "Bob", "Fit": "Fit", "Stage": "To contact"})
    db.save("Alice")
    return str(path)
