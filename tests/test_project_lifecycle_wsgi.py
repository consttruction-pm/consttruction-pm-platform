import io
import json
from datetime import datetime, timezone

from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import AuthenticatedSession, ProjectSummary, ProjectLifecycleService
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.http.project_lifecycle_routes import ProjectLifecycleHttpRoutes
from construction_pm.http.wsgi import ProjectLifecycleWsgiApp

class Sessions:
    def get(self, sid):
        return AuthenticatedSession(sid,"u1","t1",frozenset({"viewer"}),datetime(2030,1,1,tzinfo=timezone.utc)) if sid=="s1" else None
class Projects:
    def list_for_user(self,t,u): return (ProjectSummary("p1",t,"P1",0),)
    def get_for_user(self,t,p,u): return ProjectSummary(p,t,"P1",0) if p=="p1" else None
    def create_for_user(self,t,u,p,n,**_): return ProjectSummary(p,t,n,0)
class Clock:
    def now(self): return datetime(2026,1,1,tzinfo=timezone.utc)

def app():
    service=ProjectLifecycleService(Sessions(),Projects(),default_project_policy())
    return ProjectLifecycleWsgiApp(ProjectLifecycleHttpRoutes(ProjectLifecycleAPI(service),Clock()))

def call(path,cookie="s1",extra_environ=None):
    environ={"REQUEST_METHOD":"GET","PATH_INFO":path,"HTTP_COOKIE":f"cp_session={cookie}","CONTENT_LENGTH":"0","wsgi.input":io.BytesIO(b"")}
    environ.update(extra_environ or {})
    seen={}
    def start(status,headers): seen["status"]=status; seen["headers"]=headers
    body=b"".join(app()(environ,start))
    return seen,body

def test_wsgi_translates_session_route():
    seen,body=call("/api/session")
    assert seen["status"].startswith("200 ")
    assert json.loads(body)["tenant_id"]=="t1"

def test_wsgi_preserves_unauthenticated_boundary():
    seen,body=call("/api/session",cookie="")
    assert seen["status"].startswith("401 ")
    assert json.loads(body)["code"]=="SESSION_REQUIRED"

class HeaderCaptureRoutes:
    def __init__(self):
        self.headers=None

    def handle(self, method, path, *, cookies, body, headers):
        self.headers=headers
        return 200,{"Content-Type":"application/json"},b"{}"

def test_wsgi_forwards_http_headers_to_route_boundary():
    routes=HeaderCaptureRoutes()
    wsgi=ProjectLifecycleWsgiApp(routes)
    environ={
        "REQUEST_METHOD":"POST",
        "PATH_INFO":"/api/v1/sync/mutations",
        "HTTP_COOKIE":"cp_session=s1",
        "HTTP_IDEMPOTENCY_KEY":"idem-1",
        "HTTP_X_PROJECT_REVISION":"2",
        "CONTENT_LENGTH":"0",
        "wsgi.input":io.BytesIO(b""),
    }
    seen={}
    def start(status,headers): seen["status"]=status
    body=b"".join(wsgi(environ,start))
    assert seen["status"].startswith("200 ")
    assert body==b"{}"
    assert routes.headers=={"Idempotency-Key":"idem-1","X-Project-Revision":"2"}

class PathCaptureRoutes:
    def __init__(self):
        self.paths=[]

    def handle(self, method, path, *, cookies, body, headers):
        self.paths.append(path)
        return 200,{"Content-Type":"application/json"},b"{}"

def test_wsgi_carries_report_query_filters_to_the_route_boundary():
    routes=PathCaptureRoutes()
    wsgi=ProjectLifecycleWsgiApp(routes)
    environ={
        "REQUEST_METHOD":"GET",
        "PATH_INFO":"/api/projects/p1/reports",
        "QUERY_STRING":"subject=resources&search=crew",
        "HTTP_COOKIE":"cp_session=s1",
        "CONTENT_LENGTH":"0",
        "wsgi.input":io.BytesIO(b""),
    }
    seen={}
    def start(status,headers): seen["status"]=status
    body=b"".join(wsgi(environ,start))
    assert seen["status"].startswith("200 ")
    assert body==b"{}"
    assert routes.paths==["/api/projects/p1/reports?subject=resources&search=crew"]

def test_wsgi_carries_tracking_layout_query_to_the_route_boundary():
    routes=PathCaptureRoutes()
    wsgi=ProjectLifecycleWsgiApp(routes)
    environ={
        "REQUEST_METHOD":"GET",
        "PATH_INFO":"/api/projects/p1/tracking/read",
        "QUERY_STRING":"scale=month&group_by=wbs&sort=total_float&direction=desc",
        "HTTP_COOKIE":"cp_session=s1",
        "CONTENT_LENGTH":"0",
        "wsgi.input":io.BytesIO(b""),
    }
    seen={}
    def start(status,headers): seen["status"]=status
    body=b"".join(wsgi(environ,start))
    assert seen["status"].startswith("200 ")
    assert body==b"{}"
    assert routes.paths==[
        "/api/projects/p1/tracking/read?scale=month&group_by=wbs&sort=total_float&direction=desc"
    ]

def test_wsgi_carries_external_application_query_to_the_route_boundary():
    # Help v26 Ch. 11 puts the Tools menu rules in the request: VisibleInMenu hides a row
    # (corpus 23092), a token that needs an open project disables the row when none is open
    # (23048, 23089-23091), and the guarded delete names the revision only as a query
    # parameter. The in-process route tests call handle() with the query already on the path,
    # so only this boundary test can catch the query being dropped before the route sees it.
    routes=PathCaptureRoutes()
    wsgi=ProjectLifecycleWsgiApp(routes)
    query="open_projects=p1%2Cp2&selected_project=p1&selected_baseline=bl-9&project_codes=CUBI-1&language=fa"
    environ={
        "REQUEST_METHOD":"GET",
        "PATH_INFO":"/api/projects/p1/external-applications/status-report/resolve",
        "QUERY_STRING":query,
        "HTTP_COOKIE":"cp_session=s1",
        "CONTENT_LENGTH":"0",
        "wsgi.input":io.BytesIO(b""),
    }
    seen={}
    def start(status,headers): seen["status"]=status
    body=b"".join(wsgi(environ,start))
    assert seen["status"].startswith("200 ")
    assert body==b"{}"
    assert routes.paths==[
        f"/api/projects/p1/external-applications/status-report/resolve?{query}"
    ]

def test_wsgi_carries_external_application_guard_query_to_the_route_boundary():
    routes=PathCaptureRoutes()
    wsgi=ProjectLifecycleWsgiApp(routes)
    environ={
        "REQUEST_METHOD":"DELETE",
        "PATH_INFO":"/api/projects/p1/external-applications/project/status%20report",
        "QUERY_STRING":"expected_revision=3&reason=retiring%20the%20entry",
        "HTTP_COOKIE":"cp_session=s1",
        "CONTENT_LENGTH":"0",
        "wsgi.input":io.BytesIO(b""),
    }
    seen={}
    def start(status,headers): seen["status"]=status
    body=b"".join(wsgi(environ,start))
    assert seen["status"].startswith("200 ")
    assert body==b"{}"
    assert routes.paths==[
        "/api/projects/p1/external-applications/project/status%20report"
        "?expected_revision=3&reason=retiring%20the%20entry"
    ]

def test_wsgi_carries_resource_explorer_query_to_the_route_boundary():
    # Help v26 Ch. 8 puts the whole Resource Explorer under this one read: Select View
    # (By Resource / By Role), Filter By, Group and Sort By and the clicked element all
    # arrive as query parameters (printed pp. 13, 16 and 17 of 31). Dropping the query
    # here would answer every pane control with the default resource view, which the
    # live preview did until this test existed.
    routes=PathCaptureRoutes()
    wsgi=ProjectLifecycleWsgiApp(routes)
    query="view=role&filter=customize&group=primary_role&scale=month&filter_rows=%5B%7B%22field%22%3A%22name%22%2C%22is%22%3A%22is+one+of%22%2C%22value%22%3A%22a%2Cb%22%7D%5D&selected=role%3AROLE-1"
    environ={
        "REQUEST_METHOD":"GET",
        "PATH_INFO":"/api/projects/p1/tracking/resource-explorer",
        "QUERY_STRING":query,
        "HTTP_COOKIE":"cp_session=s1",
        "CONTENT_LENGTH":"0",
        "wsgi.input":io.BytesIO(b""),
    }
    seen={}
    def start(status,headers): seen["status"]=status
    body=b"".join(wsgi(environ,start))
    assert seen["status"].startswith("200 ")
    assert body==b"{}"
    assert routes.paths==[
        f"/api/projects/p1/tracking/resource-explorer?{query}"
    ]
