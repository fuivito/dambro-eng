"""Microsoft Graph access: sign-in (device code, delegated, read-only) and the three calls mailsync needs.

Only Mail.Read and User.Read are requested. Nothing here can send, move, flag or delete mail."""
import json
import os
import time

GRAPH = "https://graph.microsoft.com/v1.0"
SCOPES = ["Mail.Read", "User.Read"]
# Folders never read: deleted, junk, unsent drafts, the outbox and Teams/Skype history.
EXCLUDED_FOLDERS = ("deleteditems", "junkemail", "drafts", "outbox", "conversationhistory")
LIST_FIELDS = ("id,internetMessageId,conversationId,subject,from,sender,toRecipients,ccRecipients,"
               "sentDateTime,receivedDateTime,parentFolderId,isDraft")
PAGE = 200
BATCH = 20
TEXT_BODY = 'outlook.body-content-type="text"'


class GraphError(RuntimeError):
    pass


class Auth:
    """Delegated sign-in with a device code. The token cache stays in ~/.dambro (outside OneDrive and the repo)."""

    def __init__(self, client_id, tenant_id, cache_path):
        import msal
        self.cache_path = cache_path
        self.cache = msal.SerializableTokenCache()
        if os.path.exists(cache_path):
            with open(cache_path) as fh:
                self.cache.deserialize(fh.read())
        self.app = msal.PublicClientApplication(client_id, authority=f"https://login.microsoftonline.com/{tenant_id}",
                                                token_cache=self.cache)

    def _save(self):
        if self.cache.has_state_changed:
            os.makedirs(os.path.dirname(self.cache_path), exist_ok=True)
            with open(self.cache_path, "w") as fh:
                fh.write(self.cache.serialize())
            os.chmod(self.cache_path, 0o600)

    def token(self, interactive=True):
        accounts = self.app.get_accounts()
        res = self.app.acquire_token_silent(SCOPES, account=accounts[0]) if accounts else None
        if not res:
            if not interactive:
                raise GraphError("not signed in: run `python3 -m mailsync login` first")
            flow = self.app.initiate_device_flow(scopes=SCOPES)
            if "user_code" not in flow:
                raise GraphError(f"could not start the sign-in: {flow.get('error_description') or flow}")
            print(flow["message"], flush=True)
            res = self.app.acquire_token_by_device_flow(flow)
        self._save()
        if "access_token" not in res:
            raise GraphError(f"sign-in failed: {res.get('error_description') or res.get('error')}")
        return res["access_token"]


class GraphClient:
    def __init__(self, token_provider, session=None, max_retries=6):
        import requests
        self.token_provider = token_provider
        self.http = session or requests.Session()
        self.max_retries = max_retries

    def _request(self, method, url, **kw):
        url = url if url.startswith("http") else GRAPH + url
        for attempt in range(self.max_retries + 1):
            headers = dict(kw.pop("headers", {}) or {})
            headers["Authorization"] = "Bearer " + self.token_provider()
            r = self.http.request(method, url, headers=headers, timeout=120, **kw)
            kw["headers"] = {k: v for k, v in headers.items() if k != "Authorization"}
            if r.status_code in (429, 503, 504) and attempt < self.max_retries:
                time.sleep(min(float(r.headers.get("Retry-After") or 2 ** attempt), 60))
                continue
            if r.status_code >= 400:
                raise GraphError(f"{method} {url.split('?')[0]} failed: {r.status_code} {r.text[:300]}")
            return r.json() if r.content else {}
        raise GraphError(f"{method} {url.split('?')[0]}: still throttled after {self.max_retries} retries")

    def me(self):
        d = self._request("GET", "/me?$select=mail,userPrincipalName,displayName")
        return {"address": (d.get("mail") or d.get("userPrincipalName") or "").lower(), "name": d.get("displayName")}

    def excluded_folder_ids(self):
        ids = set()
        for wk in EXCLUDED_FOLDERS:
            try:
                ids.add(self._request("GET", f"/me/mailFolders/{wk}?$select=id")["id"])
            except GraphError:
                pass                                   # a folder this mailbox does not have
        return ids

    def list_messages(self, since_utc, until_utc):
        """Every message received in [since, until), all folders, oldest first. Headers only, no bodies."""
        url = (f"/me/messages?$filter=receivedDateTime ge {since_utc} and receivedDateTime lt {until_utc}"
               f"&$orderby=receivedDateTime asc&$select={LIST_FIELDS}&$top={PAGE}")
        while url:
            page = self._request("GET", url)
            yield from page.get("value", [])
            url = page.get("@odata.nextLink")

    def get_bodies(self, ids):
        """{id: {"unique": text, "body": text}} for the given messages, 20 per $batch request."""
        out, todo = {}, list(ids)
        tries = 0
        while todo and tries <= self.max_retries:
            retry, wait = [], 0
            for i in range(0, len(todo), BATCH):
                chunk = todo[i:i + BATCH]
                reqs = [{"id": str(n), "method": "GET", "headers": {"Prefer": TEXT_BODY},
                         "url": f"/me/messages/{mid}?$select=uniqueBody,body"} for n, mid in enumerate(chunk)]
                res = self._request("POST", "/$batch", json={"requests": reqs})
                for sub in res.get("responses", []):
                    mid = chunk[int(sub["id"])]
                    st = sub.get("status")
                    if st == 200:
                        b = sub.get("body") or {}
                        out[mid] = {"unique": (b.get("uniqueBody") or {}).get("content"), "body": (b.get("body") or {}).get("content")}
                    elif st in (429, 503, 504):
                        retry.append(mid)
                        wait = max(wait, float((sub.get("headers") or {}).get("Retry-After") or 5))
                    else:
                        out[mid] = {"error": f"{st}"}
            todo, tries = retry, tries + 1
            if todo:
                time.sleep(min(wait, 60))
        for mid in todo:
            out[mid] = {"error": "throttled"}
        return out


def load_config(path):
    cfg = {}
    if path and os.path.exists(path):
        with open(path) as fh:
            cfg = json.load(fh)
    for key, env in (("client_id", "DAMBRO_CLIENT_ID"), ("tenant_id", "DAMBRO_TENANT_ID"), ("master", "DAMBRO_MASTER"), ("owner", "DAMBRO_OWNER")):
        if os.environ.get(env):
            cfg[key] = os.environ[env]
    return cfg
