"""AD assessment subsystem: identity generation and the domain-level data model."""

from __future__ import annotations

import json

import pytest

from aiszx.ad import identity
from aiszx.ad.store import AdStore


# -- identity ---------------------------------------------------------------

def test_username_formats_full_name():
    assert identity.username_formats("john", "smith") == [
        "john.smith", "jsmith", "johnsmith", "john_smith", "smith.john", "johns", "smithj", "john",
    ]


def test_username_formats_single_name():
    assert identity.username_formats("john", "") == ["john"]


def test_normalise_name():
    assert identity.normalise_name("  John   SMITH ") == "john smith"


def test_candidates_for_carries_upn():
    cands = identity.candidates_for("John Smith", upn="jsmith@lab.local")
    assert cands[0] == {"name": "john smith", "username": "john.smith", "upn": "jsmith@lab.local"}
    assert {c["username"] for c in cands} >= {"john.smith", "jsmith", "john"}


def test_import_csv_name_and_email():
    rows = identity.import_csv("name,email\nJohn Smith,jsmith@lab.local\nJane Doe,\n")
    assert rows == [{"name": "John Smith", "email": "jsmith@lab.local"},
                    {"name": "Jane Doe", "email": None}]


def test_import_csv_first_last_columns():
    assert identity.import_csv("first,last\njohn,smith\n") == [{"name": "john smith", "email": None}]


# -- store ------------------------------------------------------------------

def test_store_roundtrip(services, db):
    store = AdStore(db)
    eng = services["default"]

    did = store.upsert_domain(eng.id, "Lab.Local", netbios_name="LAB", domain_sid="S-1-5-21-1")
    assert store.get_domain(eng.id, "lab.local")["netbios_name"] == "LAB"
    store.upsert_domain(eng.id, "lab.local", domain_sid="S-1-5-21-2")  # updates, not duplicates
    assert len(store.domains(eng.id)) == 1
    assert store.get_domain(eng.id, "lab.local")["domain_sid"] == "S-1-5-21-2"

    store.record_object(did, "user", "Administrator", sam_account="Administrator", sid="S-1-5-21-2-500")
    store.record_object(did, "group", "Domain Admins", sam_account="Domain Admins")
    store.record_object(did, "computer", "DC01$", sam_account="DC01$")

    store.record_coverage(did, "domain_identification", "completed", note="via RootDSE")
    store.record_relationship(did, "Administrator", "member_of", "Domain Admins")

    assert store.add_identity(eng.id, "John Smith", "jsmith", source="osint") is True
    assert store.add_identity(eng.id, "John Smith", "jsmith") is False  # deduped
    added = store.import_identities(eng.id, [{"name": "Jane Doe", "email": "jdoe@lab.local"}])
    assert added == 8  # jane.doe, jdoe, janedoe, jane_doe, doe.jane, janed, doej, jane

    st = store.status(eng.id)
    assert st["domains"] == 1
    assert st["objects_by_kind"] == {"user": 1, "group": 1, "computer": 1, "other": 0}
    assert st["identities"] == 9
    assert st["coverage_checks"] == 1


# -- CLI --------------------------------------------------------------------

def test_cli_ad_status_and_identities(cli, tmp_path):
    assert cli("init") == 0
    assert cli("-e", "default", "ad", "status") == 0
    assert cli("-e", "default", "ad", "domains") == 0
    assert cli("-e", "default", "ad", "users") == 0

    csv_path = tmp_path / "names.csv"
    csv_path.write_text("name,email\nJohn Smith,jsmith@lab.local\n", encoding="utf-8")
    assert cli("-e", "default", "ad", "identities", "import", str(csv_path)) == 0
    assert cli("-e", "default", "ad", "identities", "list") == 0
    assert cli("-e", "default", "ad", "status", "--json") == 0


# -- parsers ----------------------------------------------------------------

def test_objects_from_ldif():
    from aiszx.ad import parsers
    from aiszx.modules import _svc

    entries = _svc.parse_ldif(
        "dn: CN=Administrator,CN=Users,DC=lab,DC=local\n"
        "objectClass: user\n"
        "sAMAccountName: Administrator\n"
        "userPrincipalName: administrator@lab.local\n"
        "description: Built-in account\n"
        "\n"
        "dn: CN=Domain Admins,CN=Users,DC=lab,DC=local\n"
        "objectClass: group\n"
        "sAMAccountName: Domain Admins\n"
        "\n"
        "dn: CN=DC01,OU=Domain Controllers,DC=lab,DC=local\n"
        "objectClass: computer\n"
        "sAMAccountName: DC01$\n\n")
    objs = parsers.objects_from_ldif(entries)
    assert {o["name"]: o["kind"] for o in objs} == {
        "Administrator": "user", "Domain Admins": "group", "DC01$": "computer"}
    admin = next(o for o in objs if o["name"] == "Administrator")
    assert admin["upn"] == "administrator@lab.local" and admin["sam_account"] == "Administrator"


def test_bloodhound_to_inventory():
    from aiszx.ad import parsers

    data = {"data": [
        {"label": "User", "ObjectIdentifier": "S-1-5-21-1-500",
         "Properties": {"name": "ADMINISTRATOR@LAB.LOCAL", "samaccountname": "Administrator"}},
        {"label": "Group", "ObjectIdentifier": "S-1-5-21-1-512",
         "Properties": {"name": "DOMAIN ADMINS@LAB.LOCAL", "samaccountname": "Domain Admins"}},
        {"label": "Computer", "ObjectIdentifier": "S-1-5-21-1-1000",
         "Properties": {"name": "DC01.LAB.LOCAL", "samaccountname": "DC01$"}},
    ]}
    objs = parsers.bloodhound_to_inventory(data)
    assert {o["kind"] for o in objs} == {"user", "group", "computer"}
    assert next(o for o in objs if o["kind"] == "user")["sid"] == "S-1-5-21-1-500"


# -- inventory --------------------------------------------------------------

def test_ingest_directory(services, db):
    from aiszx.ad.inventory import ingest_directory

    summary = ingest_directory(AdStore(db), services["default"].id, "lab.local", [
        {"kind": "user", "name": "Administrator", "sam_account": "Administrator"},
        {"kind": "group", "name": "Domain Admins"},
        {"kind": "computer", "name": "DC01$", "sam_account": "DC01$"},
    ], relationships=[{"subject": "Administrator", "relation": "member_of", "object": "Domain Admins"}],
        checks={"domain_identification": "completed"})

    assert summary["objects"] == {"user": 1, "group": 1, "computer": 1, "other": 0}
    store = AdStore(db)
    st = store.status(services["default"].id)
    assert st["domains"] == 1 and st["coverage_checks"] == 1
    assert len(store.relationships(store.domains(services["default"].id)[0]["id"])) == 1


def test_run_ldap_inventory(services, db, fakerunner):
    from aiszx.ad.inventory import run_ldap_inventory

    fakerunner.on("ldapsearch", "-LLL", "-x", "-H", "ldap://10.10.10.5:389", "-o", "nettimeout=10",
                  "-s", "base", "-b", "", "(objectClass=*)", "defaultNamingContext",
                  stdout="dn:\ndefaultNamingContext: DC=lab,DC=local\n\n")
    fakerunner.on("ldapsearch", "-LLL", "-x", "-H", "ldap://10.10.10.5:389", "-o", "nettimeout=10",
                  "-s", "sub", "-b", "DC=lab,DC=local", "(objectClass=user)",
                  "sAMAccountName", "userPrincipalName", "description",
                  stdout="dn: CN=Administrator,CN=Users,DC=lab,DC=local\nobjectClass: user\nsAMAccountName: Administrator\n\n")
    fakerunner.on("ldapsearch", "-LLL", "-x", "-H", "ldap://10.10.10.5:389", "-o", "nettimeout=10",
                  "-s", "sub", "-b", "DC=lab,DC=local", "(objectClass=group)",
                  "sAMAccountName", "userPrincipalName", "description",
                  stdout="dn: CN=Domain Admins,CN=Users,DC=lab,DC=local\nobjectClass: group\nsAMAccountName: Domain Admins\n\n")

    summary = run_ldap_inventory(AdStore(db), services["default"].id, "10.10.10.5", runner=fakerunner)
    assert summary["ok"] is True and summary["domain"] == "lab.local"
    assert summary["objects"]["user"] == 1 and summary["objects"]["group"] == 1
    assert AdStore(db).status(services["default"].id)["domains"] == 1


def test_render_report(services, db):
    from aiszx.ad.inventory import ingest_directory, render_report

    ingest_directory(AdStore(db), services["default"].id, "lab.local",
                     [{"kind": "user", "name": "Administrator"}],
                     checks={"domain_identification": "completed"})
    md = render_report(AdStore(db), services["default"].id)
    assert "# Active Directory assessment" in md
    assert "## Domain lab.local" in md
    assert "Administrator" in md
    assert "domain_identification: completed" in md


# -- CLI inventory/report ---------------------------------------------------

@pytest.fixture
def ad_cli(cli, fakerunner, monkeypatch):
    monkeypatch.setattr("aiszx.app.AppContext.runner", lambda self: fakerunner)
    return cli


def test_cli_ad_inventory_and_report(ad_cli, fakerunner):
    assert ad_cli("init") == 0
    fakerunner.on("ldapsearch", "-LLL", "-x", "-H", "ldap://10.10.10.5:389", "-o", "nettimeout=10",
                  "-s", "base", "-b", "", "(objectClass=*)", "defaultNamingContext",
                  stdout="dn:\ndefaultNamingContext: DC=lab,DC=local\n\n")
    fakerunner.on("ldapsearch", "-LLL", "-x", "-H", "ldap://10.10.10.5:389", "-o", "nettimeout=10",
                  "-s", "sub", "-b", "DC=lab,DC=local", "(objectClass=user)",
                  "sAMAccountName", "userPrincipalName", "description",
                  stdout="dn: x\nobjectClass: user\nsAMAccountName: Administrator\n\n")
    fakerunner.on("ldapsearch", "-LLL", "-x", "-H", "ldap://10.10.10.5:389", "-o", "nettimeout=10",
                  "-s", "sub", "-b", "DC=lab,DC=local", "(objectClass=group)",
                  "sAMAccountName", "userPrincipalName", "description", stdout="")

    assert ad_cli("-e", "default", "ad", "inventory", "10.10.10.5") == 0
    assert ad_cli("-e", "default", "ad", "status", "--json") == 0
    assert ad_cli("-e", "default", "ad", "report") == 0


# -- authenticated collectors (BloodHound / Certipy) -------------------------

def test_bloodhound_relationships():
    from aiszx.ad import parsers

    data = {"data": [
        {"label": "Group", "ObjectIdentifier": "S-1-5-21-1-512",
         "Properties": {"name": "DOMAIN ADMINS@LAB.LOCAL", "samaccountname": "Domain Admins"},
         "Members": [{"ObjectIdentifier": "S-1-5-21-1-500", "ObjectType": "User"}]},
        {"label": "User", "ObjectIdentifier": "S-1-5-21-1-500",
         "Properties": {"name": "ADMINISTRATOR@LAB.LOCAL", "samaccountname": "Administrator"}},
    ]}
    rels = parsers.bloodhound_relationships(data)
    assert rels == [{"subject": "DOMAIN ADMINS@LAB.LOCAL", "relation": "has_member",
                     "object": "ADMINISTRATOR@LAB.LOCAL"}]


def test_ingest_bloodhound(services, db):
    from aiszx.ad.inventory import ingest_bloodhound

    data = {"data": [
        {"label": "Group", "ObjectIdentifier": "S-1-5-21-1-512",
         "Properties": {"name": "DOMAIN ADMINS@LAB.LOCAL", "samaccountname": "Domain Admins"},
         "Members": [{"ObjectIdentifier": "S-1-5-21-1-500"}]},
        {"label": "User", "ObjectIdentifier": "S-1-5-21-1-500",
         "Properties": {"name": "ADMINISTRATOR@LAB.LOCAL", "samaccountname": "Administrator",
                        "userprincipalname": "administrator@lab.local"}},
    ]}
    summary = ingest_bloodhound(AdStore(db), services["default"].id, data)
    assert summary["ok"] is True and summary["domain"] == "lab.local"
    assert summary["relationships"] == 1
    store = AdStore(db)
    st = store.status(services["default"].id)
    assert st["objects_by_kind"]["user"] == 1 and st["objects_by_kind"]["group"] == 1


def test_ingest_certipy(services, db):
    from aiszx.ad.inventory import ingest_certipy

    summary = ingest_certipy(AdStore(db), services["default"].id, "lab.local",
                             [{"template": None, "esc": "ESC1"}])
    assert summary["adcs_findings"] == 1
    store = AdStore(db)
    did = store.domains(services["default"].id)[0]["id"]
    assert len(store.relationships(did)) == 1
    assert store.coverage(did)[0]["check_key"] == "adcs_review"


def test_run_bloodhound_inventory(services, db, fakerunner, tmp_path):
    from aiszx.ad.inventory import run_bloodhound_inventory

    out = tmp_path / "bh"
    out.mkdir()
    (out / "groups.json").write_text(json.dumps({"data": [
        {"label": "Group", "ObjectIdentifier": "S-1-5-21-1-512",
         "Properties": {"name": "DOMAIN ADMINS@LAB.LOCAL"}}]}), encoding="utf-8")
    (out / "users.json").write_text(json.dumps({"data": [
        {"label": "User", "ObjectIdentifier": "S-1-5-21-1-500",
         "Properties": {"name": "ADMINISTRATOR@LAB.LOCAL"}}]}), encoding="utf-8")
    fakerunner.on("bloodhound-python", "-c", "All", "-u", "svc", "-p", "x", "-d", "lab.local",
                  "-dc", "10.10.10.5", "--dns-tcp", "-o", str(out))

    summary = run_bloodhound_inventory(AdStore(db), services["default"].id, "10.10.10.5",
                                       domain="lab.local", username="svc", password="x",
                                       runner=fakerunner, out_dir=out)
    assert summary["ok"] is True and summary["domain"] == "lab.local"
    assert AdStore(db).status(services["default"].id)["domains"] == 1


def test_run_certipy_assessment(services, db, fakerunner):
    from aiszx.ad.inventory import run_certipy_assessment

    fakerunner.on("certipy", "find", "-u", "svc@lab.local", "-p", "x", "-dc-ip", "10.10.10.5",
                  "-vulnerable", "-stdout", "-enabled",
                  stdout="[*] ESC1 vulnerable template found\n")
    summary = run_certipy_assessment(AdStore(db), services["default"].id, "10.10.10.5",
                                     domain="lab.local", username="svc", password="x",
                                     runner=fakerunner)
    assert summary["ok"] is True and summary["adcs_findings"] >= 1
    store = AdStore(db)
    did = store.domains(services["default"].id)[0]["id"]
    assert store.coverage(did)[0]["check_key"] == "adcs_review"


def test_bloodhound_trusts():
    from aiszx.ad import parsers

    data = {"domains": [
        {"label": "Domain", "ObjectIdentifier": "S-1-5-21-1",
         "Properties": {"name": "LAB.LOCAL", "domainsid": "S-1-5-21-1"},
         "Trusts": [
             {"TargetDomainSid": "S-1-5-21-2", "TrustDirection": "Bidirectional", "TrustType": "ParentChild"},
             {"TargetDomainSid": "S-1-5-21-3", "TrustDirection": "Inbound", "TrustType": "External"},
         ]},
    ]}
    assert parsers.bloodhound_trusts(data) == [
        {"subject": "LAB.LOCAL", "relation": "trusts", "object": "S-1-5-21-2 (Bidirectional ParentChild)"},
        {"subject": "LAB.LOCAL", "relation": "trusts", "object": "S-1-5-21-3 (Inbound External)"},
    ]


def test_bloodhound_delegation():
    from aiszx.ad import parsers

    data = {"data": [
        {"label": "Computer", "ObjectIdentifier": "S-1-5-21-1-1000",
         "Properties": {"name": "DC01.LAB.LOCAL", "unconstraineddelegation": True}},
        {"label": "User", "ObjectIdentifier": "S-1-5-21-1-500",
         "Properties": {"name": "ADMINISTRATOR@LAB.LOCAL", "allowedtodelegate": ["S-1-5-21-1-1000"]}},
        {"label": "Computer", "ObjectIdentifier": "S-1-5-21-1-2000",
         "Properties": {"name": "WEB01.LAB.LOCAL", "allowedtoact": ["S-1-5-21-1-500"]}},
    ]}
    rels = parsers.bloodhound_delegation(data)
    assert {"subject": "DC01.LAB.LOCAL", "relation": "unconstrained_delegation", "object": ""} in rels
    assert {"subject": "ADMINISTRATOR@LAB.LOCAL", "relation": "allowed_to_delegate",
            "object": "S-1-5-21-1-1000"} in rels
    assert {"subject": "WEB01.LAB.LOCAL", "relation": "allowed_to_act",
            "object": "S-1-5-21-1-500"} in rels


def test_ingest_bloodhound_trusts_and_delegation(services, db):
    from aiszx.ad.inventory import ingest_bloodhound

    data = {"data": [
        {"label": "Group", "ObjectIdentifier": "S-1-5-21-1-512",
         "Properties": {"name": "DOMAIN ADMINS@LAB.LOCAL"},
         "Members": [{"ObjectIdentifier": "S-1-5-21-1-500"}]},
        {"label": "User", "ObjectIdentifier": "S-1-5-21-1-500",
         "Properties": {"name": "ADMINISTRATOR@LAB.LOCAL", "userprincipalname": "administrator@lab.local"}},
        {"label": "Computer", "ObjectIdentifier": "S-1-5-21-1-1000",
         "Properties": {"name": "DC01.LAB.LOCAL", "unconstraineddelegation": True}},
        {"label": "Domain", "ObjectIdentifier": "S-1-5-21-1",
         "Properties": {"name": "LAB.LOCAL"},
         "Trusts": [{"TargetDomainSid": "S-1-5-21-2", "TrustDirection": "Inbound",
                     "TrustType": "External"}]},
    ]}
    summary = ingest_bloodhound(AdStore(db), services["default"].id, data)
    assert summary["ok"] is True and summary["domain"] == "lab.local"
    assert summary["relationships"] == 3  # membership + trust + unconstrained delegation
    assert summary["coverage"]["trust_enumeration"] == "completed"
    assert summary["coverage"]["delegation_review"] == "completed"


def test_run_bloodyad_inspection(services, db, fakerunner):
    from aiszx.ad.inventory import run_bloodyad_inspection

    fakerunner.on("bloodyAD", "--host", "10.10.10.5", "-d", "lab.local", "-u", "svc", "-p", "x",
                  "get", "trusts", stdout="[*] 2 trusts found\nlab.local -> child.lab.local\n")
    summary = run_bloodyad_inspection(AdStore(db), services["default"].id, "10.10.10.5",
                                      domain="lab.local", username="svc", password="x",
                                      runner=fakerunner)
    assert summary["ok"] is True and summary["check"] == "bloodyad_trusts"
    store = AdStore(db)
    did = store.domains(services["default"].id)[0]["id"]
    assert store.coverage(did)[0]["check_key"] == "bloodyad_trusts"


def test_bloodhound_acls():
    from aiszx.ad import parsers

    data = {"data": [
        {"label": "User", "ObjectIdentifier": "S-1-5-21-1-500",
         "Properties": {"name": "ADMINISTRATOR@LAB.LOCAL"}},
        {"label": "Group", "ObjectIdentifier": "S-1-5-21-1-512",
         "Properties": {"name": "DOMAIN ADMINS@LAB.LOCAL"},
         "Aces": [{"PrincipalSID": "S-1-5-21-1-500", "PrincipalType": "User", "RightName": "GenericAll"}]},
        {"label": "Domain", "ObjectIdentifier": "S-1-5-21-1",
         "Properties": {"name": "LAB.LOCAL"},
         "Aces": [{"PrincipalSID": "S-1-5-21-1-512", "PrincipalType": "Group", "RightName": "GetChanges"}]},
    ]}
    rels = parsers.bloodhound_acls(data)
    assert {"subject": "DOMAIN ADMINS@LAB.LOCAL", "relation": "acl_genericall",
            "object": "ADMINISTRATOR@LAB.LOCAL (User)"} in rels
    assert {"subject": "LAB.LOCAL", "relation": "acl_getchanges",
            "object": "DOMAIN ADMINS@LAB.LOCAL (Group)"} in rels


def test_bloodhound_gpo_links():
    from aiszx.ad import parsers

    data = {"data": [
        {"label": "GPO", "ObjectIdentifier": "S-1-5-21-1-1234",
         "Properties": {"name": "{6AC1786C-016F-11D2-945F-00C04FB984F9}",
                        "displayname": "Default Domain Policy"}},
        {"label": "OU", "ObjectIdentifier": "S-1-5-21-1-5678",
         "Properties": {"name": "WORKSTATIONS@LAB.LOCAL"},
         "Links": [{"GUID": "{6AC1786C-016F-11D2-945F-00C04FB984F9}", "IsEnforced": False}]},
    ]}
    assert parsers.bloodhound_gpo_links(data) == [
        {"subject": "WORKSTATIONS@LAB.LOCAL", "relation": "linked_to",
         "object": "Default Domain Policy"}]


def test_bloodhound_to_inventory_gpo_kind():
    from aiszx.ad import parsers

    data = {"data": [
        {"label": "GPO", "ObjectIdentifier": "S-1-5-21-1-1234",
         "Properties": {"name": "{6AC1786C-016F-11D2-945F-00C04FB984F9}",
                        "displayname": "Default Domain Policy"}},
        {"label": "OU", "ObjectIdentifier": "S-1-5-21-1-5678",
         "Properties": {"name": "WORKSTATIONS@LAB.LOCAL"}},
    ]}
    objs = parsers.bloodhound_to_inventory(data)
    assert {o["kind"] for o in objs} == {"other"}
    assert {o["name"] for o in objs} == {"Default Domain Policy", "WORKSTATIONS@LAB.LOCAL"}


def test_bloodhound_containers():
    from aiszx.ad import parsers

    data = {"data": [
        {"label": "OU", "ObjectIdentifier": "S-1-5-21-1-5678",
         "Properties": {"name": "WORKSTATIONS@LAB.LOCAL",
                        "distinguishedname": "OU=Workstations,DC=lab,DC=local"}},
        {"label": "Computer", "ObjectIdentifier": "S-1-5-21-1-1000",
         "Properties": {"name": "PC01.LAB.LOCAL",
                        "distinguishedname": "CN=PC01,OU=Workstations,DC=lab,DC=local"}},
        {"label": "Computer", "ObjectIdentifier": "S-1-5-21-1-1001",
         "Properties": {"name": "DC01.LAB.LOCAL",
                        "distinguishedname": "CN=DC01,OU=Domain Controllers,DC=lab,DC=local"}},
    ]}
    rels = parsers.bloodhound_containers(data)
    assert {"subject": "lab", "relation": "contains", "object": "WORKSTATIONS@LAB.LOCAL"} in rels
    assert {"subject": "WORKSTATIONS@LAB.LOCAL", "relation": "contains", "object": "PC01.LAB.LOCAL"} in rels
    assert {"subject": "Domain Controllers", "relation": "contains", "object": "DC01.LAB.LOCAL"} in rels


# -- attack paths / findings / unification ------------------------------------

def test_find_paths_and_high_value():
    from aiszx.ad.paths import find_paths, high_value_nodes

    rels = [
        {"subject": "DOMAIN ADMINS@LAB.LOCAL", "relation": "has_member", "object": "SVC@LAB.LOCAL"},
        {"subject": "LAB.LOCAL", "relation": "acl_getchanges", "object": "DOMAIN ADMINS@LAB.LOCAL"},
    ]
    objects = [{"kind": "group", "name": "DOMAIN ADMINS@LAB.LOCAL"}]
    targets = high_value_nodes(rels, objects)
    assert targets == {"DOMAIN ADMINS@LAB.LOCAL"}
    paths = find_paths(rels, ["SVC@LAB.LOCAL"], targets)
    assert paths == [{"target": "DOMAIN ADMINS@LAB.LOCAL", "length": 1,
                      "path": ["SVC@LAB.LOCAL", "DOMAIN ADMINS@LAB.LOCAL"]}]


def test_store_owned(services, db):
    from aiszx.ad.store import AdStore

    store = AdStore(db)
    did = store.upsert_domain(services["default"].id, "lab.local")
    assert store.add_owned(did, "SVC@LAB.LOCAL") is True
    assert store.add_owned(did, "SVC@LAB.LOCAL") is False
    assert [o["name"] for o in store.owned(did)] == ["SVC@LAB.LOCAL"]
    assert store.remove_owned(did, "SVC@LAB.LOCAL") is True
    assert store.owned(did) == []


def test_finding_drafts(services, db):
    from aiszx.ad.findings import finding_drafts
    from aiszx.ad.store import AdStore

    store = AdStore(db)
    eng = services["default"]
    did = store.upsert_domain(eng.id, "lab.local")
    store.record_object(did, "group", "DOMAIN ADMINS@LAB.LOCAL")
    store.record_relationship(did, "DC01.LAB.LOCAL", "unconstrained_delegation", "")
    store.record_relationship(did, "LAB.LOCAL", "acl_getchanges", "DOMAIN ADMINS@LAB.LOCAL")
    store.record_relationship(did, "PC01.LAB.LOCAL", "acl_genericall", "ADMINISTRATOR@LAB.LOCAL")
    store.record_relationship(did, "WebServer", "adcs_vulnerable", "ESC1")
    store.record_relationship(did, "LAB.LOCAL", "trusts", "S-1-5-21-2 (Inbound External)")

    by_rule: dict[str, list] = {}
    for d in finding_drafts(store, eng.id):
        by_rule.setdefault(d.rule_id, []).append(d)
    assert set(by_rule) == {"AD-010", "AD-013", "AD-014", "AD-015", "ADCS-001"}
    assert by_rule["ADCS-001"][0].title == "ADCS template WebServer vulnerable to ESC1"
    assert by_rule["ADCS-001"][0].classification == "confirmed_observation"


def test_parse_bloodyad_trusts():
    from aiszx.ad import parsers

    text = "child.lab.local (ParentChild)\nother.corp.example (External)\n"
    assert parsers.parse_bloodyad_trusts(text) == ["child.lab.local", "other.corp.example"]


def test_followup_candidates(services, db):
    from aiszx.ad.planner_feed import followup_candidates
    from aiszx.ad.store import AdStore

    store = AdStore(db)
    did = store.upsert_domain(services["default"].id, "lab.local")
    store.record_relationship(did, "LAB.LOCAL", "acl_getchanges", "DOMAIN ADMINS@LAB.LOCAL")
    store.record_relationship(did, "PC01.LAB.LOCAL", "acl_genericall", "ADMINISTRATOR@LAB.LOCAL")
    store.record_relationship(did, "WebServer", "adcs_vulnerable", "ESC1")

    items = followup_candidates(store, services["default"].id)
    dcsync = next(i for i in items if i["relation"] == "acl_getchanges")
    assert dcsync["intent"] == "dcsync" and dcsync["gate"] == "allow_dcsync"
    genericall = next(i for i in items if i["relation"] == "acl_genericall")
    assert genericall["intent"] is None and "blocked" in genericall["note"]
    adcs = next(i for i in items if i["relation"] == "adcs_vulnerable")
    assert adcs["intent"] == "adcs_enrol" and adcs["gate"] == "allow_adcs_enrolment"


def test_owned_from_offensive_empty(db):
    from aiszx.ad.planner_feed import owned_from_offensive

    assert owned_from_offensive(db, "does-not-exist") == set()


def test_cli_ad_owned_paths_followups(cli):
    assert cli("init") == 0
    assert cli("-e", "default", "ad", "owned", "add", "SVC@LAB.LOCAL") == 0
    assert cli("-e", "default", "ad", "owned", "list") == 0
    assert cli("-e", "default", "ad", "owned", "list", "--json") == 0
    assert cli("-e", "default", "ad", "paths") == 0
    assert cli("-e", "default", "ad", "followups") == 0
    assert cli("-e", "default", "ad", "followups", "--json") == 0

