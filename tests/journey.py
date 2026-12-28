"""The steps a person takes through the API, for tests in one process and against the running stack."""

from __future__ import annotations

import time
import uuid

PASSWORD = "correct horse battery"


class Journey:
    """``http`` is an ``httpx`` client or FastAPI's test client."""

    def __init__(self, http, patience: float = 0) -> None:
        self.http, self.patience, self.headers = http, patience, {}
        self.project: str = ""

    # -- plumbing --------------------------------------------------------------
    def call(self, method: str, path: str, expect: int | None = None, **kw):
        r = self.http.request(method, f"/api/v1{path}", headers=self.headers, **kw)
        if expect is None:
            assert r.status_code < 300, f"{method} {path}: {r.status_code} {r.text[:1500]}"
        else:
            assert r.status_code == expect, f"{method} {path}: {r.status_code} {r.text[:1500]}"
        return r.json() if "json" in r.headers.get("content-type", "") else r.content

    def get(self, path, **kw):
        return self.call("GET", path, **kw)

    def post(self, path, body=None, **kw):
        return self.call("POST", path, json=body if body is not None else {}, **kw)

    def job(self, job_id: str, expect: str = "SUCCEEDED") -> dict:
        end = time.time() + self.patience
        while True:
            j = self.get(f"/jobs/{job_id}")
            if j["status"] not in ("QUEUED", "RUNNING") or time.time() > end:
                break
            time.sleep(0.4)
        assert j["status"] == expect, f"{j['workflow']}: {j['status']} {j['error']} {j['issues']}"
        return j

    # -- steps -------------------------------------------------------------------
    def register(self, name: str = "Test Architect") -> str:
        email = f"{uuid.uuid4().hex[:12]}@example.com"
        out = self.post("/auth/register", {"email": email, "name": name, "password": PASSWORD})
        self.headers = {"Authorization": f"Bearer {out['access_token']}"}
        return email

    def new_project(self, name: str = "Test house", **more) -> str:
        self.project = self.post("/projects", {"name": name, **more})["id"]
        return self.project

    def upload(self, data: bytes, name: str = "plan.dxf") -> list[dict]:
        out = self.call("POST", "/drawings/upload", data={"project_id": self.project}, files={"file": (name, data)})
        for j in out["jobs"]:
            self.job(j["job_id"])
        return [self.get(f"/drawings/{d['id']}") for d in out["drawings"]]

    def confirm(self, drawing: dict) -> dict:
        """Accept what was detected, as a reviewer would after looking at it."""
        a = drawing["analysis"]
        views = [{"view_id": v["view_id"], "drawing_type": v["drawing_type"], "floor_index": v["floor_index"]} for v in a["views"]]
        body = {"metres_per_unit": a["scale"]["metres_per_unit"], "views": views}
        return self.call("PATCH", f"/drawings/{drawing['id']}/confirm", json=body)

    def reconstruct(self) -> str:
        job = self.job(self.post(f"/projects/{self.project}/reconstruct")["job_id"], "WAITING_FOR_USER")
        assert job["waiting_for"] == "geometry_review", job
        return job["subject_id"]

    def complete(self, building: str, north: float | None = 90, front: float = 270) -> dict:
        turn = {"front_direction": front} | ({"north_angle": north} if north is not None else {"north_unknown": True})
        self.call("PATCH", f"/orientation/{building}/confirm", json=turn)
        heights = self.get(f"/buildings/{building}/height-suggestions")
        out = self.call("PUT", f"/buildings/{building}/heights", json=heights)
        warned = [i for i in out["uabm"]["issues"] if i["needs_user"] and i["severity"] == "ERROR"]
        if warned:
            edits = [{"op": "CONFIRM_ISSUE", "code": i["code"], "element_ids": i["element_ids"]} for i in warned]
            out = self.post(f"/buildings/{building}/edits", {"edits": edits})
        return self.post(f"/buildings/{building}/approve")

    def building(self, data: bytes, name: str = "plan.dxf") -> str:
        for d in self.upload(data, name):
            assert not self.confirm(d)["open_points"]
        building = self.reconstruct()
        self.complete(building)
        return building

    def concepts(self, building: str, **preferences) -> list[dict]:
        self.job(self.post("/concepts/generate", {"building_id": building, "preferences": preferences})["job_id"])
        return self.get(f"/projects/{self.project}/concepts")

    def approve_concept(self, concept_id: str) -> dict:
        c = self.get(f"/concepts/{concept_id}")["concept"]
        accepted = [a["assumption_id"] for a in c["assumptions"]]
        return self.post(f"/concepts/{concept_id}/approve", {"accepted_assumptions": accepted})

    def model(self, concept_id: str) -> dict:
        self.job(self.post("/models/generate", {"concept_id": concept_id})["job_id"])
        return self.get(f"/models/{self.get(f'/projects/{self.project}/models')[0]['id']}")

    def revise(self, concept_id: str, text: str, expect: str = "WAITING_FOR_USER") -> dict:
        r = self.post("/revisions", {"concept_id": concept_id, "text": text})
        self.job(r["job"]["job_id"], expect)
        return self.get(f"/revisions/{r['id']}")

    def accept(self, revision: dict) -> dict:
        c = self.get(f"/concepts/{revision['result_id']}")["concept"]
        # What was accepted before, word for word, is not asked again.
        open_ones = [a["assumption_id"] for a in c["assumptions"] if a["approval_status"] == "PENDING"]
        self.post(f"/revisions/{revision['id']}/accept", {"accepted_assumptions": open_ones})
        self.job(revision["job"]["job_id"])
        return self.get(f"/projects/{self.project}/models")[0]

    def render(self, model_id: str, views: list[str], quality: str = "DRAFT") -> dict:
        r = self.post(f"/models/{model_id}/render", {"views": views, "quality": quality})
        self.job(r["job_id"])
        return next(x for x in self.get(f"/projects/{self.project}/renders") if x["id"] == r["id"])

    def export(self, model_id: str, formats: list[str]) -> bytes:
        r = self.post(f"/models/{model_id}/export", {"formats": formats})
        self.job(r["job_id"])
        return self.get(f"/exports/{r['id']}/download")
