"""Learning plans use live skill evidence and fixed provider destinations."""
from types import SimpleNamespace
from urllib.parse import urlsplit

from app.services.learning import _RESOURCES, build_learning_plan


def profile(*skills):
    return SimpleNamespace(profile_json={"skills": list(skills)}, skills="")


def posting(required, preferred=()):
    return SimpleNamespace(required_skills=required, preferred_skills=preferred)


def test_recommendations_follow_profile_edits_and_the_selected_role():
    person = profile("PY", "Extract Transform Load")
    job = posting(["Python", "SQL", "ML", "sql"], ["Structured Query Language", "ETL", "K8s"])
    report = build_learning_plan(person, job)
    assert report["matched_skills"] == ["Python"]
    assert report["missing_skills"] == ["SQL", "Machine Learning"]
    assert report["preferred_missing"] == ["Kubernetes"]
    assert report["preferred_matched"] == ["ETL"]
    sql, ml, kube = report["learning_plan"]
    assert sql["priority"] == "required" and sql["url"] == "https://cs50.harvard.edu/sql/"
    assert "Python" in ml["advice"] and kube["priority"] == "preferred"

    person.profile_json["skills"].extend(["Machine Learning", "SQL", "K8s"])
    assert not build_learning_plan(person, job)["learning_plan"]
    assert build_learning_plan(person, posting(["Electronics"]))["learning_plan"][0]["provider"] == "MIT OpenCourseWare"


def test_custom_skill_names_never_become_external_links():
    person = SimpleNamespace(profile_json={}, skills="React.js, SQL")
    unknown = "Custom workflow private@example.test"
    result = build_learning_plan(person, posting(["React", "SQL", unknown]))
    item, = result["learning_plan"]
    assert item["kind"] == "catalog"
    assert unknown in item["advice"]
    assert item["url"] == "https://www.coursera.org/browse"
    assert build_learning_plan(person, posting([]))["learning_plan"] == []


def test_resource_integrity():
    seen = set()
    for skills, provider, course, url, exercise, kind, related in _RESOURCES:
        location = urlsplit(url)
        assert location.scheme == "https" and location.hostname and not location.query
        assert provider and course and exercise and kind in {"catalog", "course", "guide"}
        for name in skills.split("|"):
            assert name.casefold() not in seen
            seen.add(name.casefold())
